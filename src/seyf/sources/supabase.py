"""A Supabase project: database, users, Storage files and optional extra S3 buckets.

pg_dump writes into a pipe that goes straight into encryption. The database dump, the
user dump and the row counts all use one exported snapshot, so they describe one moment.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import httpx
import psycopg
import psycopg.sql

from . import Gone, Item, IterReader, SourceError
from . import s3 as s3_source

# The installed app brings pg_dump, pg_restore and psql along
INCLUDED_TOOLS = str(Path(sys.executable).parent / "pgsql" / "bin") if getattr(sys, "frozen", False) else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIST_PAGE = 1000
EXACT_COUNT_BELOW = 1_000_000

# Created and owned by Supabase; a new project already has them.
MANAGED_SCHEMAS = {
    "auth", "storage", "realtime", "_realtime", "extensions", "graphql", "graphql_public", "vault", "cron",
    "pgbouncer", "pgsodium", "pgsodium_masks", "supabase_functions", "supabase_migrations", "net", "_analytics",
    "pgtle", "information_schema",
}
# Sessions and one-time secrets. Copying them would let a leaked backup sign in as a user.
AUTH_SKIP = [
    "sessions", "refresh_tokens", "one_time_tokens", "flow_state", "mfa_challenges", "mfa_amr_claims",
    "audit_log_entries", "schema_migrations", "saml_relay_states", "oauth_authorizations", "oauth_client_states",
    "webauthn_challenges",
]


def parse_db_url(url: str) -> dict[str, str]:
    """Split a connection string by hand: urlparse() breaks on passwords that contain [ or ]."""
    if "://" not in url:
        raise SourceError("The database address should start with postgresql://")
    userinfo, _, hostpart = url.split("://", 1)[1].rpartition("@")
    user, _, password = userinfo.partition(":")
    hostport, _, path = hostpart.partition("/")
    host, _, port = hostport.partition(":")
    if not host or not password:
        raise SourceError("The database address is missing its host or password.")
    if "[YOUR-PASSWORD]" in url:
        raise SourceError("Replace [YOUR-PASSWORD] in the database address with your database password.")
    if host.startswith("db.") and host.endswith(".supabase.co"):
        raise SourceError("This is the direct address, which most home networks cannot reach. In Supabase, open "
                          "Connect and copy the Session pooler address instead.")
    return {"host": host, "port": port or "5432", "user": unquote(user or "postgres"),
            "password": unquote(password), "dbname": path.split("?", 1)[0] or "postgres"}


def find_pg_tool(name: str, pg_bin: str = "") -> str:
    """The folder from settings, the tools that came with Seyf, PATH, then the newest PostgreSQL installation."""
    exe = f"{name}.exe" if os.name == "nt" else name
    for folder in filter(None, (pg_bin, INCLUDED_TOOLS)):
        if (Path(folder) / exe).exists():
            return str(Path(folder) / exe)
    if found := shutil.which(name):
        return found
    installed = Path(r"C:\Program Files\PostgreSQL").glob(f"*/bin/{exe}")
    newest = max(installed, key=lambda p: int(re.sub(r"\D", "", p.parts[-3]) or 0), default=None)
    return str(newest) if newest else ""


def tool_major(path: str) -> int:
    out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
    match = re.search(r"(\d+)", out.stdout)
    return int(match.group(1)) if match else 0


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class SupabaseSource:
    def __init__(self, project):
        self.project = project
        secret = project.secrets
        self.db = parse_db_url(secret.get("db_url"))
        self.url = project.supabase_url.rstrip("/")
        service_key = secret.get("service_key")
        self.http = httpx.Client(headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
                                 timeout=httpx.Timeout(60, connect=20), follow_redirects=True)
        self.info: dict = {"project": (urlparse(self.url).hostname or "").split(".")[0]}
        self.counts: dict[str, int] = {}
        self.tables: dict[str, int] = {}
        self.conn: psycopg.Connection | None = None

    def close(self) -> None:
        self.http.close()
        self._close_db()

    def _close_db(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    # ------------------------------------------------------------ connection test

    def _connect(self) -> psycopg.Connection:
        try:
            return psycopg.connect(**self.db, sslmode="require", connect_timeout=20, application_name="seyf")
        except psycopg.OperationalError as exc:
            text = str(exc).replace(self.db["password"], "***").strip()
            if "password authentication failed" in text:
                raise SourceError("The database refused the password.") from exc
            raise SourceError("The database could not be reached. Check your internet connection and the database "
                              f"address. ({text.splitlines()[0]})") from exc

    def check(self) -> dict[str, str]:
        """Try everything a backup needs. Raises SourceError with the first problem."""
        with self._connect() as conn:
            server = conn.execute("show server_version").fetchone()[0]
        self._pg_dump_for(server)
        buckets = self._buckets()
        return {"database": f"PostgreSQL {server}", "storage": f"{len(buckets)} buckets"}

    def _pg_dump_for(self, server: str) -> str:
        major = int(server.split(".")[0])
        tool = find_pg_tool("pg_dump", self.project.pg_bin)
        if not tool:
            raise SourceError(f"pg_dump was not found. Install the PostgreSQL {major} command line tools, or choose "
                              "their folder in Settings.")
        if (have := tool_major(tool)) < major:
            raise SourceError(f"Your database is PostgreSQL {major} but pg_dump is version {have}. "
                              f"Install the PostgreSQL {major} tools.")
        return tool

    # ------------------------------------------------------------ items

    def items(self) -> Iterator[Item]:
        self.conn = self._connect()
        self.conn.execute("set transaction isolation level repeatable read, read only")
        server = self.conn.execute("show server_version").fetchone()[0]
        self.info["server"] = server
        tool = self._pg_dump_for(server)
        snapshot = self.conn.execute("select pg_export_snapshot()").fetchone()[0]
        schemas = [r[0] for r in self.conn.execute(
            r"select nspname from pg_namespace where nspname not like 'pg\_%' order by 1") if r[0] not in MANAGED_SCHEMAS]
        self.info["schemas"] = schemas
        self._count(schemas)

        base = [tool, "--format=custom", "--no-password", f"--snapshot={snapshot}"]
        yield Item("database", "database.dump", self._dump([*base, *[f"--schema={_ident(s)}" for s in schemas]]))
        yield Item("auth", "auth.dump", self._dump(
            [*base, "--data-only", "--schema=auth", *[f"--exclude-table=auth.{t}" for t in AUTH_SKIP]]))
        for name, text in (("extensions.sql", self._extensions()), ("after.sql", self._after(schemas)),
                           ("cron.sql", self._cron())):
            yield Item("sql", name, _text(text))
        self._close_db()  # do not hold a transaction open while files download

        yield from self._storage()
        if self.project.media:
            secret = self.project.secrets
            s3 = s3_source.client(self.project.media, secret.get("media_key_id"), secret.get("media_secret"))
            for name in self.project.media.names:
                yield from s3_source.bucket_items(s3, name)

    def _dump(self, args: list[str]):
        env = {**os.environ, "PGHOST": self.db["host"], "PGPORT": self.db["port"], "PGUSER": self.db["user"],
               "PGPASSWORD": self.db["password"], "PGDATABASE": self.db["dbname"], "PGSSLMODE": "require",
               "PGCONNECT_TIMEOUT": "20", "PGAPPNAME": "seyf"}

        @contextmanager
        def opened():
            # stderr goes to a file: an unread pipe could fill up and freeze pg_dump
            with tempfile.TemporaryFile() as errors:
                proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
                                        creationflags=NO_WINDOW)
                try:
                    yield proc.stdout
                    code = proc.wait(timeout=120)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.stdout.close()
                    proc.wait()
                if code:
                    errors.seek(0)
                    text = errors.read().decode(errors="replace").replace(self.db["password"], "***").strip()
                    raise SourceError(f"pg_dump stopped: {text[-600:] or f'exit code {code}'}")

        return opened

    def _count(self, schemas: list[str]) -> None:
        tables = self.conn.execute(
            "select n.nspname, c.relname, c.reltuples::bigint from pg_class c join pg_namespace n "
            "on n.oid = c.relnamespace where c.relkind = 'r' and n.nspname = any(%s)", (schemas,)).fetchall()
        per_table = {}
        for schema, table, estimate in tables:
            per_table[f"{schema}.{table}"] = estimate if estimate >= EXACT_COUNT_BELOW else self.conn.execute(
                psycopg.sql.SQL("select count(*) from {}").format(psycopg.sql.Identifier(schema, table))).fetchone()[0]
        users = self.conn.execute("select count(*) from auth.users").fetchone()[0]
        self.counts = {"tables": len(tables), "rows": sum(per_table.values()), "users": users}
        self.tables = {**per_table, "auth.users": users}

    # ------------------------------------------------------------ SQL that pg_dump leaves out

    def _extensions(self) -> str:
        rows = self.conn.execute(
            "select e.extname, n.nspname from pg_extension e join pg_namespace n on n.oid = e.extnamespace "
            "where e.extname <> 'plpgsql' order by 1").fetchall()
        lines = ["-- Run first. Extensions the database uses."]
        for name, schema in rows:
            lines.append(f"CREATE SCHEMA IF NOT EXISTS {_ident(schema)};")
            lines.append(f"CREATE EXTENSION IF NOT EXISTS {_ident(name)} WITH SCHEMA {_ident(schema)};")
        return "\n".join(lines) + "\n"

    def _after(self, schemas: list[str]) -> str:
        """Triggers and policies you added to Supabase's own tables, such as a trigger on auth.users."""
        lines = ["-- Run last. Your triggers and policies on Supabase's own tables."]
        for schema, table, name, definition in self.conn.execute(
                "select n.nspname, c.relname, t.tgname, pg_get_triggerdef(t.oid, true) from pg_trigger t "
                "join pg_class c on c.oid = t.tgrelid join pg_namespace n on n.oid = c.relnamespace "
                "join pg_proc p on p.oid = t.tgfoid join pg_namespace pn on pn.oid = p.pronamespace "
                "where not t.tgisinternal and n.nspname <> all(%s) and pn.nspname = any(%s) order by 1, 2, 3",
                (schemas, schemas)):
            lines += [f"DROP TRIGGER IF EXISTS {_ident(name)} ON {_ident(schema)}.{_ident(table)};", f"{definition};"]
        for schema, table, name, permissive, roles, command, using, check in self.conn.execute(
                "select schemaname, tablename, policyname, permissive, roles::text[], cmd, qual, with_check "
                "from pg_policies where schemaname = 'storage' order by 2, 3"):
            to = ", ".join("PUBLIC" if r == "public" else _ident(r) for r in roles)
            on = f"{_ident(schema)}.{_ident(table)}"
            lines += [f"DROP POLICY IF EXISTS {_ident(name)} ON {on};",
                      f"CREATE POLICY {_ident(name)} ON {on} AS {permissive} FOR {command} TO {to}"
                      + (f" USING ({using})" if using else "") + (f" WITH CHECK ({check})" if check else "") + ";"]
        return "\n".join(lines) + "\n"

    def _cron(self) -> str:
        lines = ["-- Optional. Scheduled jobs; they start running as soon as this is applied."]
        if self.conn.execute("select 1 from pg_extension where extname = 'pg_cron'").fetchone():
            for name, schedule, command, active in self.conn.execute(
                    "select coalesce(jobname, 'job-' || jobid), schedule, command, active from cron.job order by jobid"):
                literal = [psycopg.sql.Literal(v).as_string(self.conn) for v in (name, schedule, command)]
                lines.append(("" if active else "-- was switched off: ")
                             + f"SELECT cron.schedule({', '.join(literal)});".replace("\n", " " if not active else "\n"))
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------ Storage

    def _request(self, method: str, path: str, **kwargs):
        try:
            response = self.http.request(method, f"{self.url}/storage/v1{path}", **kwargs)
        except httpx.HTTPError as exc:
            raise SourceError(f"Supabase could not be reached at {self.url} ({type(exc).__name__}).") from exc
        if response.status_code in (400, 401, 403):
            raise SourceError("Supabase refused the secret key. Copy the service_role or sb_secret key again.")
        response.raise_for_status()
        return response.json()

    def _buckets(self) -> list[dict]:
        return self._request("GET", "/bucket")

    def _storage(self) -> Iterator[Item]:
        buckets = self._buckets()
        self.info["buckets"] = [{k: b.get(k) for k in ("id", "public", "file_size_limit", "allowed_mime_types")}
                                for b in buckets]
        for b in buckets:
            yield from self._walk(b["id"], "")

    def _walk(self, bucket: str, prefix: str) -> Iterator[Item]:
        offset = 0
        while True:
            page = self._request("POST", f"/object/list/{quote(bucket, safe='')}", json={
                "prefix": prefix, "limit": LIST_PAGE, "offset": offset, "sortBy": {"column": "name", "order": "asc"}})
            for entry in page:
                path = f"{prefix}/{entry['name']}" if prefix else entry["name"]
                if entry.get("id") is None:  # a folder
                    yield from self._walk(bucket, path)
                    continue
                meta = entry.get("metadata") or {}
                yield Item("file", path, self._download(bucket, path), bucket=bucket, size=meta.get("size"),
                           version=("storage", bucket, path, meta.get("eTag"), meta.get("size"), entry.get("updated_at")),
                           meta={"type": meta.get("mimetype")})
            if len(page) < LIST_PAGE:
                return
            offset += LIST_PAGE

    def _download(self, bucket: str, path: str):
        @contextmanager
        def opened():
            address = f"{self.url}/storage/v1/object/{quote(bucket, safe='')}/{quote(path)}"
            with self.http.stream("GET", address) as response:
                if response.status_code in (400, 404) and "not_found" in response.read().decode(errors="replace").lower():
                    raise Gone(path)
                response.raise_for_status()
                yield IterReader(response.iter_bytes(256 * 1024))

        return opened


def _text(value: str):
    @contextmanager
    def opened():
        yield io.BytesIO(value.encode("utf-8"))

    return opened
