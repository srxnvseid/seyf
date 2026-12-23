"""Loads a backup into an empty PostgreSQL database or a new Supabase project."""
from __future__ import annotations

import re
import subprocess
import threading
from typing import Any

import psycopg
from psycopg import sql

from ..rows import CHUNK, NO_WINDOW, opened, pg_script
from ..sources import SourceError
from ..sources.postgres import connect, count_rows, describe, find_pg_tool, ident, major_of, parse_db_url, schemas_of, tool_env
from ..sources.supabase import MANAGED_SCHEMAS, parse_address
from . import Backup, Progress, State, few

_ERROR = re.compile(r"^(?:psql:.*?:\d+: )?(?:ERROR|FATAL|PANIC):\s+(.*)$", re.MULTILINE)
# Said on every restore, and nothing is lost by it
_EXPECTED = re.compile(r'schema ".*" already exists|must be owner of (?:extension|schema)|permission denied to change default privileges|'
                       r'unrecognized configuration parameter "\w+_timeout"')  # newer tools, older server


class PostgresTarget:
    def __init__(self, url: str, pg_bin: str = ""):
        self.where = parse_db_url(url)
        self.url, self.pg_bin = url, pg_bin
        self.notes: list[str] = []
        self.supabase = False

    def close(self) -> None:
        pass

    def prepare(self, backup: Backup) -> None:
        if not find_pg_tool("psql", self.pg_bin) or not find_pg_tool("pg_restore", self.pg_bin):
            raise SourceError("psql and pg_restore were not found. Choose the PostgreSQL tools folder in Settings.")
        if ".supabase." in self.where.host:
            self.where = parse_address(self.url)
        with connect(self.where) as conn:
            self.supabase = conn.execute("select to_regclass('auth.users') is not null and exists "
                                         "(select 1 from pg_namespace where nspname = 'storage')").fetchone()[0]
            if backup.item("auth.dump") and not self.supabase:
                raise SourceError("This backup comes from Supabase and needs a new, empty Supabase project. "
                                  "A plain PostgreSQL server has no place for its users.")
            schemas = self._schemas(conn)
            found = [n for n, in conn.execute(
                "select n.nspname || '.' || c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace where "
                "c.relkind::text = any('{r,p,v,m,S}') and n.nspname = any(%s) and not exists (select 1 from pg_depend d where "
                "d.objid = c.oid and d.deptype = 'e') order by 1", (schemas,))]
            if found:
                raise SourceError(f"That database is not empty: it has {few(found, 3)}. Seyf only restores into a new, "
                                  "empty database, so it can never overwrite one that is in use.")
            if self.supabase and backup.item("auth.dump") and conn.execute("select count(*) from auth.users").fetchone()[0]:
                raise SourceError("That Supabase project already has users. Seyf only restores into a new, empty project.")
            have, want = conn.info.server_version // 10000, major_of(backup.info["server"])
            if have < want:
                raise SourceError(f"The backup comes from PostgreSQL {want} and that server is version {have}. Use {want} or newer.")

    def _schemas(self, conn: psycopg.Connection) -> list[str]:
        return schemas_of(conn, without=MANAGED_SCHEMAS if self.supabase else frozenset())

    # ------------------------------------------------------------ loading

    def load(self, backup: Backup, progress: Progress) -> None:
        progress("Loading the database", 0, 0)
        self._roles(backup.info.get("roles", []))
        if backup.item("extensions.sql"):
            self._run(backup, "extensions.sql", script=True)
        if backup.item("auth.dump"):
            progress("Loading the users", 0, 0)
            self._run(backup, "auth.dump", quiet=True)
        progress("Loading the database", 0, 0)
        self._run(backup, "database.dump", quiet=self.supabase)

    def _roles(self, wanted: list[str]) -> None:
        """Access rules name roles, and those belong to the old server."""
        with connect(self.where, autocommit=True) as conn:
            have = {r for r, in conn.execute("select rolname from pg_roles")}
            made, refused = [], []
            for role in wanted:
                if role not in have:
                    try:
                        conn.execute(sql.SQL("create role {} nologin").format(sql.Identifier(role)))
                        made.append(role)
                    except psycopg.Error:
                        refused.append(role)
        if made:
            self.notes.append(f"These database roles were made without a password: {few(made)}. Give them one if your app signs in with them.")
        if refused:
            self.notes.append(f"These database roles could not be made: {few(refused)}. Rules that name them are missing.")

    def _run(self, backup: Backup, name: str, *, script: bool = False, quiet: bool = False) -> None:
        """Send a dump through psql. Errors are collected; look() decides what they mean."""
        psql = find_pg_tool("psql", self.pg_bin)
        proc = subprocess.Popen([psql, "-X", "-q", "--no-password", "-f", "-"], env=tool_env(self.where), stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        errors: list[bytes] = []
        reader = threading.Thread(target=lambda: errors.append(proc.stderr.read()), daemon=True)
        reader.start()
        item = backup.item(name)
        source = opened(backup.vault, item, backup.identity) if script else pg_script(
            backup.vault, item, backup.identity, find_pg_tool("pg_restore", self.pg_bin, major_of(backup.info["server"])), "--no-owner")
        try:
            with source as stream:
                if quiet:  # the new project's own triggers must not react to old rows
                    proc.stdin.write(b"SET session_replication_role = replica;\n")
                while data := stream.read(CHUNK):
                    proc.stdin.write(data)
            proc.stdin.close()
            proc.wait()
        except OSError:
            pass  # psql ended early and says why
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            reader.join()
        text = self.where.hide(b"".join(errors).decode("utf-8", "replace"))
        found = [m for m in dict.fromkeys(_ERROR.findall(text)) if not _EXPECTED.search(m)]
        if proc.returncode:
            raise SourceError("The connection to the new database broke off. Empty it before you try again. "
                              + (found[-1] if found else text.strip()[-200:]))
        if found:
            self.notes.append(f"The new database refused {len(found)} steps of {name}: {few(found, 3)}")

    def finish(self, backup: Backup) -> None:
        if backup.item("after.sql"):
            self._run(backup, "after.sql", script=True)
        owners = [(f["meta"]["owner"], f["bucket"], f["name"]) for f in backup.files if f["meta"].get("owner")]
        if owners and self.supabase:
            try:
                with connect(self.where) as conn, conn.cursor() as cursor:
                    cursor.executemany("update storage.objects set owner_id = %s where bucket_id = %s and name = %s", owners)
            except psycopg.Error:
                self.notes.append("Supabase did not let Seyf set who uploaded each file. Rules that ask for the owner of a file will not match.")
        cron = backup.item("cron.sql")
        if cron and cron["size"] > 100:
            self.notes.append("Scheduled database jobs are not switched on. They are in cron.sql when you take the data out.")
        with connect(self.where, autocommit=True) as conn:
            conn.execute("analyze")

    # ------------------------------------------------------------ checking

    def look(self, backup: Backup) -> State:
        broken: dict[str, str] = {}
        with connect(self.where, autocommit=True) as conn:
            schemas = [s for s in backup.info.get("schemas", []) or self._schemas(conn)]
            shape: dict[str, Any] = describe(conn, schemas)
            tables, _ = count_rows(conn, schemas)
            if "auth.users" in backup.manifest.get("tables", {}):
                tables["auth.users"] = conn.execute("select count(*) from auth.users").fetchone()[0]
            for view in shape["objects"]["views"]:
                name = ".".join(ident(p) for p in view.split(".", 1))
                try:
                    conn.execute(f"select * from {name} limit 1")
                except psycopg.Error as exc:
                    broken[view] = type(exc).__name__
        return State(tables, shape, broken)
