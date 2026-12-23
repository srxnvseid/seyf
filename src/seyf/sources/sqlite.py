"""A SQLite database file.

The copy is a normal SQL script. It is read inside one transaction, so it shows one moment
even while the program that owns the file keeps writing.
"""
from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .. import shape
from ..links import Links
from . import Item, IterReader, SourceError, files

BATCH = 256 * 1024
_OWN = ("sqlite_", "_cf_")  # tables of SQLite itself and of Cloudflare


def ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bytes):
        return f"X'{value.hex()}'"
    if isinstance(value, float):
        return repr(value) if math.isfinite(value) else "9e999" if value > 0 else "-9e999"
    if isinstance(value, int):
        return str(value)
    try:
        if "\0" not in value:
            value.encode()
            return "'" + value.replace("'", "''") + "'"
    except UnicodeEncodeError:
        pass
    return f"CAST(X'{value.encode('utf-8', 'surrogateescape').hex()}' AS TEXT)"


def _virtual(conn: sqlite3.Connection) -> dict[str, str]:
    """Kind of each table that is not a normal one: "virtual", or "shadow" for the parts behind it."""
    return {name: kind for schema, name, kind, *_ in conn.execute("PRAGMA main.table_list")
            if kind in ("virtual", "shadow")}


def tables(conn: sqlite3.Connection) -> list[str]:
    special = _virtual(conn)
    return [n for n, in conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY rowid")
            if not n.lower().startswith(_OWN) and n not in special]


def describe(conn: sqlite3.Connection) -> dict[str, Any]:
    """See shape.py."""
    objects: dict[str, list[str]] = {"tables": [], "views": [], "indexes": [], "triggers": []}
    special = _virtual(conn)
    for kind, name in conn.execute("SELECT type, name FROM sqlite_schema ORDER BY name"):
        if not name.lower().startswith(_OWN) and special.get(name) != "shadow":
            objects["indexes" if kind == "index" else f"{kind}s"].append(name)
    relations = []
    for table in tables(conn):
        found: dict[int, dict[str, Any]] = {}
        for number, _, to, column, to_column, *_ in conn.execute(f"PRAGMA foreign_key_list({ident(table)})"):
            r = found.setdefault(number, {"table": table, "columns": [], "to": to, "to_columns": []})
            r["columns"].append(column)
            r["to_columns"].append(to_column)
        for r in found.values():
            if None in r["to_columns"]:  # "REFERENCES profiles" means its primary key
                r["to_columns"] = [c for _, c, _, _, _, pk in sorted(
                    conn.execute(f"PRAGMA table_info({ident(r['to'])})"), key=lambda c: c[5]) if pk]
            if r["to_columns"]:
                relations.append(r)
    return {"objects": objects, "relations": relations, "broken": {}}


def broken_links(conn: sqlite3.Connection) -> dict[str, int]:
    """SQLite only enforces links between rows when a program asks for it, so some may point nowhere."""
    broken: dict[str, int] = {}
    names: dict[tuple[str, int], str] = {}
    try:
        for table, _, _, number in conn.execute("PRAGMA foreign_key_check"):
            if (table, number) not in names:
                columns = [r[3] for r in conn.execute(f"PRAGMA foreign_key_list({ident(table)})") if r[0] == number]
                names[table, number] = f"{table} ({', '.join(columns)})"
            broken[names[table, number]] = broken.get(names[table, number], 0) + 1
    except sqlite3.OperationalError:  # a link to a table or key that does not exist
        pass
    return broken


def dump(conn: sqlite3.Connection, counts: dict[str, int], links: Links) -> Iterator[str]:
    """The whole database as SQL. Fills `counts` with the rows that were written."""
    special = _virtual(conn)
    yield "PRAGMA foreign_keys=OFF;\n"
    for name in ("encoding", "application_id", "user_version"):
        value = conn.execute(f"PRAGMA {name}").fetchone()[0]
        yield f"PRAGMA {name}={literal(value)};\n"
    yield "BEGIN TRANSACTION;\n"
    schema = conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_schema WHERE sql NOT NULL ORDER BY rowid").fetchall()
    writable = False
    for kind, name, _, sql in schema:
        if kind != "table" or name.lower().startswith(_OWN):
            continue
        if special.get(name) == "virtual":
            if not writable:
                writable = True
                yield "PRAGMA writable_schema=ON;\n"
            yield ("INSERT INTO sqlite_schema(type,name,tbl_name,rootpage,sql) "
                   f"VALUES('table',{literal(name)},{literal(name)},0,{literal(sql)});\n")
            continue
        yield f"{sql};\n"
        yield from _rows(conn, name, counts, links if name not in special else None, name not in special)
    if conn.execute("SELECT 1 FROM sqlite_schema WHERE name = 'sqlite_sequence'").fetchone():
        yield "DELETE FROM sqlite_sequence;\n"
        for name, seq in conn.execute("SELECT name, seq FROM sqlite_sequence"):
            yield f"INSERT INTO sqlite_sequence(name,seq) VALUES({literal(name)},{literal(seq)});\n"
    for wanted in ("index", "view", "trigger"):  # triggers last, or they would fire on every row
        for kind, name, _, sql in schema:
            if kind == wanted and not name.lower().startswith(_OWN):
                yield f"{sql};\n"
    if writable:
        yield "PRAGMA writable_schema=OFF;\n"
    yield "COMMIT;\n"


def _rows(conn, table: str, counts: dict[str, int], links: Links | None, count: bool) -> Iterator[str]:
    info = conn.execute(f"PRAGMA table_xinfo({ident(table)})").fetchall()
    columns = [c[1] for c in info if c[6] == 0]  # the others are computed by SQLite
    keys = [c for c in info if c[5]]
    has_rowid = not conn.execute("SELECT wr FROM pragma_table_list WHERE schema = 'main' AND name = ?", (table,)).fetchone()[0]
    if has_rowid and not (len(keys) == 1 and keys[0][2].upper() == "INTEGER"):
        # Search tables and some programs refer to rows by this hidden number
        taken = {c.lower() for c in columns}
        if free := next((n for n in ("rowid", "_rowid_", "oid") if n not in taken), None):
            columns.insert(0, free)
    names = [ident(c) for c in columns]
    see = [links.watch(table, c) if links else None for c in columns]
    head = f"INSERT INTO {ident(table)}({','.join(names)}) VALUES("
    total = 0
    for row in conn.execute(f"SELECT {','.join(names)} FROM {ident(table)}"):
        total += 1
        if links:
            for look, value in zip(see, row):
                if type(value) is str:
                    look(value)
        yield f"{head}{','.join(map(literal, row))});\n"
    if count:
        counts[table] = total


def batches(lines: Iterator[str]) -> Iterator[bytes]:
    waiting, size = [], 0
    for line in lines:
        waiting.append(line)
        size += len(line)
        if size > BATCH:
            yield "".join(waiting).encode("utf-8")
            waiting, size = [], 0
    yield "".join(waiting).encode("utf-8")


def text(value: bytes) -> str:
    return value.decode("utf-8", "surrogateescape")


class SqliteSource:
    def __init__(self, project):
        self.project = project
        self.path = project.options.get("path", "").strip()
        self.info: dict[str, Any] = {"project": Path(self.path).name, "server": f"SQLite {sqlite3.sqlite_version}"}
        self.counts: dict[str, int] = {}
        self.tables: dict[str, int] = {}
        self.estimated: list[str] = []
        self.shape = shape.empty()
        self.links = Links()

    def close(self) -> None:
        pass

    def _connect(self) -> sqlite3.Connection:
        path = Path(self.path)
        if not self.path or not path.is_file():
            raise SourceError(f"There is no file at {self.path or 'the given place'}.")
        try:
            conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=30, isolation_level=None,
                                   check_same_thread=False)
            conn.execute("SELECT count(*) FROM sqlite_schema").fetchone()
        except sqlite3.DatabaseError as exc:
            raise SourceError(f"{path.name} could not be opened as a SQLite database ({exc}).") from exc
        conn.text_factory = text
        return conn

    def check(self) -> list[str]:
        conn = self._connect()
        try:
            return [f"SQLite database with {len(tables(conn))} tables", *files.check(self.project)]
        finally:
            conn.close()

    def items(self) -> Iterator[Item]:
        yield Item("database", "database.sql", self._opened(self._connect), meta={"format": "sqlite"})
        yield from files.items(self.project)

    def _opened(self, connect: Callable[[], sqlite3.Connection]):
        @contextmanager
        def opened():
            conn = connect()
            try:
                conn.execute("BEGIN")
                self.shape = describe(conn)  # the first read fixes the moment that everything below sees
                self.shape["broken"] = broken_links(conn)
                self.tables.clear()
                yield IterReader(batches(dump(conn, self.tables, self.links)))
                self.counts = {"tables": len(self.tables), "rows": sum(self.tables.values())}
            except sqlite3.DatabaseError as exc:
                raise SourceError(f"The SQLite database could not be read to the end ({exc}).") from exc
            finally:
                conn.close()

        return opened
