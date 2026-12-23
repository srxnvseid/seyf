"""A Supabase project: a PostgreSQL database plus the users and files that Supabase keeps in its own schemas."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import quote, urlparse

import httpx
import psycopg.sql

from . import Gone, Item, IterReader, SourceError, address, files, text_item
from .postgres import PostgresSource, connect, ident, parse_db_url, schemas_of

LIST_PAGE = 1000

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


def parse_address(url: str) -> address.Address:
    where = parse_db_url(url)
    if where.host.startswith("db.") and where.host.endswith(".supabase.co"):
        raise SourceError("This is the direct address, which most home networks cannot reach. In Supabase, open "
                          "Connect and copy the Session pooler address instead.")
    if not where.password:
        raise SourceError("The database address is missing its password.")
    return where


def client(service_key: str) -> httpx.Client:
    return httpx.Client(headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
                        timeout=httpx.Timeout(60, connect=20), follow_redirects=True)


class SupabaseSource(PostgresSource):
    def __init__(self, project):
        super().__init__(project)
        self.where = parse_address(project.secrets.get("db_url"))
        self.url = project.supabase_url.rstrip("/")
        self.http = client(project.secrets.get("service_key"))
        self.info = {"project": (urlparse(self.url).hostname or "").split(".")[0]}
        self._owners: dict[tuple[str, str], str] = {}

    def close(self) -> None:
        self.http.close()
        super().close()

    def check(self) -> list[str]:
        with connect(self.where) as conn:
            server = conn.execute("show server_version").fetchone()[0]
        self._pg_dump_for(server)
        return [f"PostgreSQL {server.split(' ')[0]}", f"{len(self._buckets())} Storage buckets", *files.check(self.project)]

    # ------------------------------------------------------------ items

    def items(self) -> Iterator[Item]:
        yield from self._database()
        self._close_db()  # do not hold a transaction open while files download
        yield from self._storage()
        yield from files.items(self.project)

    def _database(self) -> Iterator[Item]:
        base = self._begin()
        schemas = schemas_of(self.conn, without=MANAGED_SCHEMAS)
        self._study(schemas)
        users = self.conn.execute("select count(*) from auth.users").fetchone()[0]
        self.counts["users"] = self.tables["auth.users"] = users
        # Access rules often ask who uploaded a file, and only the database knows
        self._owners = {(b, n): o for b, n, o in self.conn.execute(
            "select bucket_id, name, owner_id from storage.objects where owner_id is not null")}

        yield Item("database", "database.dump", self._dump([*base, *[f"--schema={ident(s)}" for s in schemas]]),
                   meta={"format": "postgres"})
        yield Item("auth", "auth.dump", self._dump(
            [*base, "--data-only", "--schema=auth", *[f"--exclude-table=auth.{t}" for t in AUTH_SKIP]]), meta={"format": "postgres"})
        for name, text in (("extensions.sql", self._extensions()), ("after.sql", self._after(schemas)),
                           ("cron.sql", self._cron())):
            yield text_item("sql", name, text)

    # ------------------------------------------------------------ SQL that pg_dump leaves out

    def _extensions(self) -> str:
        rows = self.conn.execute(
            "select e.extname, n.nspname from pg_extension e join pg_namespace n on n.oid = e.extnamespace "
            "where e.extname <> 'plpgsql' order by 1").fetchall()
        lines = ["-- Run first. Extensions the database uses."]
        for name, schema in rows:
            lines.append(f"CREATE SCHEMA IF NOT EXISTS {ident(schema)};")
            lines.append(f"CREATE EXTENSION IF NOT EXISTS {ident(name)} WITH SCHEMA {ident(schema)};")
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
            lines += [f"DROP TRIGGER IF EXISTS {ident(name)} ON {ident(schema)}.{ident(table)};", f"{definition};"]
        for schema, table, name, permissive, roles, command, using, check in self.conn.execute(
                "select schemaname, tablename, policyname, permissive, roles::text[], cmd, qual, with_check "
                "from pg_policies where schemaname = 'storage' order by 2, 3"):
            to = ", ".join("PUBLIC" if r == "public" else ident(r) for r in roles)
            on = f"{ident(schema)}.{ident(table)}"
            lines += [f"DROP POLICY IF EXISTS {ident(name)} ON {on};",
                      f"CREATE POLICY {ident(name)} ON {on} AS {permissive} FOR {command} TO {to}"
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
                           meta={k: v for k, v in (("type", meta.get("mimetype")), ("cache", meta.get("cacheControl")),
                                                   ("owner", self._owners.get((bucket, path)))) if v})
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
