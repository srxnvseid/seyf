"""Loads a backup into an empty MySQL or MariaDB database."""
from __future__ import annotations

import pymysql

from ..rows import chunks, opened
from ..sources import SourceError
from ..sources.mysql import ask, connect, describe, ident, objects_of, parse, product
from ..sqltext import statements
from . import Backup, Progress, State, few


class MysqlTarget:
    def __init__(self, url: str):
        self.where = parse(url)
        self.notes: list[str] = []

    def close(self) -> None:
        pass

    def prepare(self, backup: Backup) -> None:
        conn = connect(self.where)
        try:
            found = [o[0] for part in objects_of(conn).values() for o in part]
            if found:
                raise SourceError(f"That database is not empty: it has {few(found, 3)}. Seyf only restores into a new, empty "
                                  "database, so it can never overwrite one that is in use.")
            have, want = product(ask(conn, "SELECT VERSION()")[0][0]), backup.info["server"]
            if have.split()[0] != want.split()[0]:
                self.notes.append(f"The backup comes from {want} and the new server is {have}. The two are close but not the same.")
        finally:
            conn.close()

    def load(self, backup: Backup, progress: Progress) -> None:
        item, done = backup.item("database.sql"), 0
        conn = connect(self.where)
        try:
            with opened(backup.vault, item, backup.identity) as stream:
                for statement in statements(chunks(stream), backslash=True):
                    done += len(statement)
                    progress("Loading the database", min(done // 1024, item["size"] // 1024), item["size"] // 1024 + 1)
                    try:
                        conn.query(statement.encode("utf-8", "surrogateescape"))
                    except pymysql.err.MySQLError as exc:
                        what = " ".join(statement.split("(")[0].split()[:4])[:60]
                        raise SourceError(f"The new database refused a step ({what}): {exc.args[-1] if exc.args else exc}. "
                                          "Empty it before you try again.") from exc
        finally:
            conn.close()

    def finish(self, backup: Backup) -> None:
        if backup.item("events.sql"):
            self.notes.append("Timed events are not switched on. They are in events.sql when you take the data out.")

    def look(self, backup: Backup) -> State:
        conn, broken = connect(self.where), {}
        try:
            shape = describe(conn)
            tables = {t: int(ask(conn, f"SELECT COUNT(*) FROM {ident(t)}")[0][0]) for t in shape["objects"]["tables"]}
            for view in shape["objects"]["views"]:
                try:
                    ask(conn, f"SELECT * FROM {ident(view)} LIMIT 1")
                except pymysql.err.MySQLError as exc:
                    broken[view] = str(exc.args[-1] if exc.args else exc)[:100]
            for r in shape["relations"]:  # rows are loaded without this check, so do it now
                same = " AND ".join(f"p.{ident(b)} = c.{ident(a)}" for a, b in zip(r["columns"], r["to_columns"]))
                filled = " AND ".join(f"c.{ident(a)} IS NOT NULL" for a in r["columns"])
                lost = int(ask(conn, f"SELECT COUNT(*) FROM {ident(r['table'])} c WHERE {filled} AND NOT EXISTS "
                                     f"(SELECT 1 FROM {ident(r['to'])} p WHERE {same})")[0][0])
                if lost:
                    shape["broken"][f"{r['table']} ({', '.join(r['columns'])})"] = lost
        finally:
            conn.close()
        return State(tables, shape, broken)
