"""Any PostgreSQL database: your own server, Neon, Amazon RDS, Google Cloud SQL, Render and so on.

pg_dump writes into a pipe that goes straight into encryption. The dump, the row counts and the
search for file names all use one exported snapshot, so they describe one moment.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from .. import shape
from ..links import Links
from . import Item, IterReader, SourceError, address, files

# The installed app brings pg_dump, pg_restore and psql along
INCLUDED_TOOLS = str(Path(sys.executable).parent / "pgsql" / "bin") if getattr(sys, "frozen", False) else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EXACT_COUNT_BELOW = 20_000_000
SAMPLE = 500
# What a connection string may add, and how pg_dump wants to hear it
OPTIONS = {"sslmode": "PGSSLMODE", "sslrootcert": "PGSSLROOTCERT", "channel_binding": "PGCHANNELBINDING", "options": "PGOPTIONS"}
_NOT_FROM_EXTENSIONS = "not exists (select 1 from pg_depend d where d.objid = {}.oid and d.deptype = 'e')"


def parse_db_url(url: str) -> address.Address:
    where = address.parse(url, ("postgresql", "postgres"), 5432)
    where.database = where.database or "postgres"
    return where


def find_pg_tool(name: str, pg_bin: str = "", major: int = 0) -> str:
    """The folder from settings, the tools that came with Seyf, PATH, then the newest PostgreSQL installation.
    With `major`, the first of these that knows that version; if none does, the first there is."""
    exe = f"{name}.exe" if os.name == "nt" else name
    installed = sorted(Path(r"C:\Program Files\PostgreSQL").glob(f"*/bin/{exe}"),
                       key=lambda p: int(re.sub(r"\D", "", p.parts[-3]) or 0), reverse=True)
    places = [*(Path(folder) / exe for folder in (pg_bin, INCLUDED_TOOLS) if folder), Path(shutil.which(name) or "?"), *installed]
    found = [str(p) for p in places if p.is_file()]
    if major and len(found) > 1:
        return next((f for f in found if tool_major(f) >= major), found[0])
    return found[0] if found else ""


def major_of(server: str) -> int:
    """17 of "PostgreSQL 17.4 (Debian)" """
    match = re.search(r"\d+", server)
    return int(match[0]) if match else 0


def tool_major(path: str) -> int:
    out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
    match = re.search(r"(\d+)", out.stdout)
    return int(match.group(1)) if match else 0


def ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _options(where: address.Address) -> dict[str, str]:
    chosen = {k: v for k, v in where.options.items() if k in OPTIONS}
    # Local servers often have no encryption. Everything else has to.
    return {"sslmode": "prefer" if where.local else "require", **chosen}


def connect(where: address.Address, **more: Any) -> psycopg.Connection:
    try:
        return psycopg.connect(host=where.host, port=where.port, user=where.user, password=where.password or None,
                               dbname=where.database, connect_timeout=20, application_name="seyf", **_options(where), **more)
    except psycopg.OperationalError as exc:
        text = where.hide(str(exc)).strip()
        if "password authentication failed" in text:
            raise SourceError("The database refused the password.") from exc
        raise SourceError("The database could not be reached. Check your internet connection and the database "
                          f"address. ({text.splitlines()[0] if text else type(exc).__name__})") from exc


def tool_env(where: address.Address) -> dict[str, str]:
    """The address for pg_dump and psql. In the environment, because other programs can see arguments."""
    return {**os.environ, "PGHOST": where.host, "PGPORT": str(where.port), "PGUSER": where.user, "PGPASSWORD": where.password,
            "PGDATABASE": where.database, "PGCONNECT_TIMEOUT": "20", "PGAPPNAME": "seyf", "PGCLIENTENCODING": "UTF8",
            **{OPTIONS[k]: v for k, v in _options(where).items()}}


def schemas_of(conn: psycopg.Connection, without: set[str] = frozenset()) -> list[str]:
    """Schemas that hold something of the owner, so not PostgreSQL's own and not those of extensions."""
    return [n for n, in conn.execute(
        rf"select nspname from pg_namespace n where nspname not like 'pg\_%' and nspname <> 'information_schema' "
        rf"and {_NOT_FROM_EXTENSIONS.format('n')} order by 1") if n not in without]


def describe(conn: psycopg.Connection, schemas: list[str]) -> dict[str, Any]:
    """See shape.py. Things that extensions made are left out: they come back with the extension."""
    def names(query: str) -> list[str]:
        return sorted(n for n, in conn.execute(query, {"s": schemas}))

    def relations(kinds: str) -> list[str]:
        return names("select n.nspname || '.' || c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                     f"where n.nspname = any(%(s)s) and c.relkind::text = any('{{{kinds}}}') and {_NOT_FROM_EXTENSIONS.format('c')}")

    objects = {
        "tables": relations("r,p"), "views": relations("v,m"), "indexes": relations("i,I"), "sequences": relations("S"),
        "functions": names("select n.nspname || '.' || p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')' "
                           "from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = any(%(s)s) and "
                           + _NOT_FROM_EXTENSIONS.format("p")),
        "triggers": names("select n.nspname || '.' || c.relname || '.' || t.tgname from pg_trigger t join pg_class c on "
                          "c.oid = t.tgrelid join pg_namespace n on n.oid = c.relnamespace join pg_proc p on p.oid = t.tgfoid "
                          "join pg_namespace pn on pn.oid = p.pronamespace where not t.tgisinternal and "
                          "(n.nspname = any(%(s)s) or pn.nspname = any(%(s)s))"),
        "rules": names("select n.nspname || '.' || c.relname || '.' || k.conname from pg_constraint k join pg_class c on "
                       "c.oid = k.conrelid join pg_namespace n on n.oid = c.relnamespace where n.nspname = any(%(s)s) and k.contype <> 'n'"),
        "policies": names("select schemaname || '.' || tablename || '.' || policyname from pg_policies where schemaname = any(%(s)s)"),
        "types": names("select n.nspname || '.' || t.typname from pg_type t join pg_namespace n on n.oid = t.typnamespace "
                       "where n.nspname = any(%(s)s) and t.typtype::text = any('{e,d,r}') and " + _NOT_FROM_EXTENSIONS.format("t")),
    }
    links = conn.execute(
        "select n.nspname || '.' || c.relname, array(select a.attname::text from unnest(k.conkey) with ordinality u(num, i) "
        "join pg_attribute a on a.attrelid = k.conrelid and a.attnum = u.num order by u.i), fn.nspname || '.' || fc.relname, "
        "array(select a.attname::text from unnest(k.confkey) with ordinality u(num, i) join pg_attribute a on "
        "a.attrelid = k.confrelid and a.attnum = u.num order by u.i) from pg_constraint k join pg_class c on c.oid = k.conrelid "
        "join pg_namespace n on n.oid = c.relnamespace join pg_class fc on fc.oid = k.confrelid join pg_namespace fn on "
        "fn.oid = fc.relnamespace where k.contype = 'f' and k.conparentid = 0 and n.nspname = any(%(s)s) order by 1, 2",
        {"s": schemas}).fetchall()
    return {"objects": objects, "broken": {},
            "relations": [dict(zip(("table", "columns", "to", "to_columns"), r)) for r in links]}


def count_rows(conn: psycopg.Connection, schemas: list[str]) -> tuple[dict[str, int], list[str]]:
    """(rows per table, tables where that is an estimate because counting would take minutes)."""
    counts, estimated = {}, []
    for schema, table, estimate in conn.execute(
            "select n.nspname, c.relname, c.reltuples::bigint from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            f"where c.relkind = 'r' and n.nspname = any(%s) and {_NOT_FROM_EXTENSIONS.format('c')} order by 1, 2", (schemas,)).fetchall():
        name = f"{schema}.{table}"
        if estimate >= EXACT_COUNT_BELOW:
            counts[name] = estimate
            estimated.append(name)
        else:
            counts[name] = conn.execute(sql.SQL("select count(*) from {}").format(sql.Identifier(schema, table))).fetchone()[0]
    return counts, estimated


class PostgresSource:
    def __init__(self, project):
        self.project = project
        self.where = parse_db_url(project.secrets.get("db_url"))
        self.info: dict[str, Any] = {"project": self.where.database}
        self.counts: dict[str, int] = {}
        self.tables: dict[str, int] = {}
        self.estimated: list[str] = []
        self.shape = shape.empty()
        self.links = Links()
        self.conn: psycopg.Connection | None = None

    def close(self) -> None:
        self._close_db()

    def _close_db(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    def check(self) -> list[str]:
        """Try everything a backup needs. Raises SourceError with the first problem."""
        with connect(self.where) as conn:
            server = conn.execute("show server_version").fetchone()[0]
            count = conn.execute("select count(*) from pg_tables where schemaname <> all('{pg_catalog,information_schema}')").fetchone()[0]
        self._pg_dump_for(server)
        return [f"PostgreSQL {server.split(' ')[0]} with {count} tables", *files.check(self.project)]

    def _pg_dump_for(self, server: str) -> str:
        major = major_of(server)
        tool = find_pg_tool("pg_dump", self.project.pg_bin, major)
        if not tool:
            raise SourceError(f"pg_dump was not found. Install the PostgreSQL {major} command line tools, or choose "
                              "their folder in Settings.")
        if (have := tool_major(tool)) < major:
            raise SourceError(f"Your database is PostgreSQL {major}, but the PostgreSQL tools on this PC are version {have}. "
                              f"Install version {major} from postgresql.org; only its command line tools are needed. Seyf finds them by itself.")
        return tool

    # ------------------------------------------------------------ items

    def items(self) -> Iterator[Item]:
        yield from self._database()
        self._close_db()  # do not hold a transaction open while files download
        yield from files.items(self.project)

    def _database(self) -> Iterator[Item]:
        base = self._begin()
        schemas = schemas_of(self.conn)
        self._study(schemas)
        yield Item("database", "database.dump", self._dump(base), meta={"format": "postgres"})

    def _begin(self) -> list[str]:
        """Fix the moment that everything describes. Returns the start of the pg_dump command."""
        self.conn = connect(self.where)
        self.conn.execute("set transaction isolation level repeatable read, read only")
        server = self.conn.execute("show server_version").fetchone()[0]
        self.info["server"] = f"PostgreSQL {server}"
        tool = self._pg_dump_for(server)
        snapshot = self.conn.execute("select pg_export_snapshot()").fetchone()[0]
        return [tool, "--format=custom", "--no-password", f"--snapshot={snapshot}"]

    def _study(self, schemas: list[str]) -> None:
        self.info["schemas"] = schemas
        self.shape = describe(self.conn, schemas)
        self.tables, self.estimated = count_rows(self.conn, schemas)
        self.counts = {"tables": len(self.tables), "rows": sum(self.tables.values())}
        # Roles belong to the server, not to the database, so a new server does not have them
        self.info["roles"] = [r for r, in self.conn.execute(
            "select distinct r.rolname from pg_shdepend d join pg_roles r on r.oid = d.refobjid where d.refclassid = "
            "'pg_authid'::regclass and d.dbid = (select oid from pg_database where datname = current_database()) "
            r"and r.rolname not like 'pg\_%' order by 1")]
        self._look_for_file_names(schemas)

    def _look_for_file_names(self, schemas: list[str]) -> None:
        """Only columns whose first values look like file names are read in full."""
        columns = self.conn.execute(
            "select n.nspname, c.relname, a.attname, t.typname from pg_attribute a join pg_class c on c.oid = a.attrelid "
            "join pg_namespace n on n.oid = c.relnamespace join pg_type t on t.oid = a.atttypid where c.relkind = 'r' and "
            "a.attnum > 0 and not a.attisdropped and n.nspname = any(%s) and "
            "t.typname = any('{text,varchar,bpchar,citext,json,jsonb,_text,_varchar}')", (schemas,)).fetchall()
        for schema, table, column, kind in columns:
            name = sql.Identifier(column)
            text = sql.SQL("to_json({})::text" if kind[0] == "_" else "{}::text").format(name)
            query = sql.SQL("select {} from {} where {} is not null").format(text, sql.Identifier(schema, table), name)
            see = self.links.watch(f"{schema}.{table}", column)
            sample = self.conn.execute(query + sql.SQL(" limit {}").format(SAMPLE)).fetchall()
            for value, in sample:
                see(value)
            if len(sample) < SAMPLE or not self.links.interesting(f"{schema}.{table}", column):
                continue
            with self.conn.cursor(name="seyf_names") as cursor:
                cursor.itersize = 20_000
                for value, in cursor.execute(query + sql.SQL(r" and {} ~ '\.[A-Za-z0-9]{{2,5}}'").format(text)):
                    see(value)

    def _dump(self, args: list[str]):
        @contextmanager
        def opened():
            # stderr goes to a file: an unread pipe could fill up and freeze pg_dump
            with tempfile.TemporaryFile() as errors:
                proc = subprocess.Popen(args, env=tool_env(self.where), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=errors, creationflags=NO_WINDOW)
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
                    text = self.where.hide(errors.read().decode(errors="replace")).strip()
                    raise SourceError(f"pg_dump stopped: {text[-600:] or f'exit code {code}'}")

        return opened
