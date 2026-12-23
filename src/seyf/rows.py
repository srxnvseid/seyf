"""Reads the rows of a backed-up database, whatever kind it is. Nothing is written to the disk."""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any, BinaryIO

from . import crypto
from .links import Links
from .sources import SourceError
from .sqltext import Splitter, mysql_rows, statements
from .vault import Vault

CHUNK = 256 * 1024
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
Row = dict[str, str | None]


@contextmanager
def opened(vault: Vault, item: dict[str, Any], identity: str) -> Iterator[BinaryIO]:
    """The decrypted content of an item as a stream. Raises at the end if it was damaged."""
    end, start = os.pipe()
    failure: list[Exception] = []

    def feed() -> None:
        try:
            with open(start, "wb") as sink:
                try:
                    vault.decrypt_item(item, sink, identity)
                except crypto.CryptoError as exc:
                    failure.append(exc)
        except OSError:
            pass  # the reader stopped early

    feeder = threading.Thread(target=feed, daemon=True)
    feeder.start()
    done = False
    with open(end, "rb") as stream:
        yield stream
        done = not stream.read(1)
    feeder.join()
    if done and failure:
        raise failure[0]


def chunks(stream: BinaryIO) -> Iterator[bytes]:
    while data := stream.read(CHUNK):
        yield data


# ------------------------------------------------------------ PostgreSQL

_COPY = re.compile(r'^COPY (.+?) \((.*)\) FROM stdin;$')
_IDENT = re.compile(r'"((?:[^"]|"")*)"|([^\s".,]+)')
_ESCAPE = re.compile(r"\\(.)")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}


def _idents(text: str) -> list[str]:
    return [a.replace('""', '"') or b for a, b in _IDENT.findall(text)]


def rows_in(lines: Iterable[str]) -> Iterator[tuple[str, Row]]:
    """Read the COPY blocks of a plain SQL dump, one row at a time."""
    table, columns = "", []
    for line in lines:
        line = line.rstrip("\r\n")  # pg_restore writes \r\n on Windows; inside values both are escaped
        if not table:
            if match := _COPY.match(line):
                table = ".".join(_idents(match[1]))
                columns = _idents(match[2])
        elif line == "\\.":
            table = ""
        else:
            yield table, {c: None if v == "\\N" else _ESCAPE.sub(lambda m: _ESCAPES.get(m[1], m[1]), v)
                          for c, v in zip(columns, line.split("\t"))}


@contextmanager
def pg_script(vault: Vault, item: dict[str, Any], identity: str, pg_restore: str, *args: str) -> Iterator[BinaryIO]:
    """A pg_dump file turned back into SQL text by pg_restore."""
    if not pg_restore:
        raise SourceError("pg_restore was not found. Choose the PostgreSQL tools folder in Settings.")
    proc = subprocess.Popen([pg_restore, *args, "--file=-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    failure: list[Exception] = []
    errors: list[bytes] = []

    def feed() -> None:
        try:
            vault.decrypt_item(item, proc.stdin, identity)
        except crypto.CryptoError as exc:
            failure.append(exc)
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    threads = [threading.Thread(target=feed, daemon=True),
               threading.Thread(target=lambda: errors.append(proc.stderr.read()), daemon=True)]
    for thread in threads:
        thread.start()
    try:
        yield proc.stdout
        if not proc.stdout.read(1):  # read to the end, so its verdict counts
            for thread in threads:
                thread.join()
            if proc.wait():
                raise SourceError(f"PostgreSQL cannot read {item['name']} in this backup: "
                                  + b"".join(errors).decode(errors="replace").strip()[-300:])
            if failure:
                raise failure[0]
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()


# ------------------------------------------------------------ SQLite and Cloudflare D1

_CREATE = re.compile(r"CREATE\s+TABLE\b", re.IGNORECASE)
_LATER = re.compile(r"CREATE\s+(?:UNIQUE\s+)?(?:INDEX|VIEW|TRIGGER)\b", re.IGNORECASE)
_VIRTUAL = re.compile(r"INSERT\s+INTO\s+sqlite_(?:schema|master)\b.*?VALUES\s*\(\s*'table'\s*,\s*'((?:[^']|'')+)'", re.IGNORECASE | re.DOTALL)
_BEHIND = ("data", "idx", "content", "docsize", "config", "node", "parent", "rowid", "segments", "segdir", "stat")
_INTO = re.compile(r"""INSERT\s+INTO\s+(?:"((?:[^"]|"")+)"|`([^`]+)`|\[([^\]]+)\]|'((?:[^']|'')+)'|([^\s("]+))""", re.IGNORECASE)


class SqliteReader:
    """Lets SQLite itself read the script: each row goes into an empty table in memory and out again."""

    def __init__(self, links: Links | None = None):
        self.db = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self.db.text_factory = lambda b: b.decode("utf-8", "surrogateescape")
        self.counts: dict[str, int] = {}
        self._links = links
        self._splitter = Splitter()
        self._names: dict[str, tuple[str, list[str], list[Any]] | None] = {}
        self._later: list[str] = []
        self._virtual: list[str] = []
        self.db.execute("BEGIN")

    def close(self) -> None:
        self.db.close()

    def feed(self, data: bytes, last: bool = False) -> Iterator[tuple[str, dict[str, Any]]]:
        for statement in self._splitter.feed(data, last):
            if statement[:6].upper() == "INSERT":
                yield from self._insert(statement)
            elif _CREATE.match(statement):
                try:
                    self.db.execute(statement)
                except sqlite3.OperationalError as exc:
                    raise SourceError(f"A table of this database cannot be read ({exc}).") from exc
            elif _LATER.match(statement):
                self._later.append(statement)

    def _tables(self) -> list[str]:
        """Without the parts behind a search table, which SQLite fills by itself."""
        from .sources.sqlite import tables  # sources need this module too

        behind = {f"{v}_{part}" for v in self._virtual for part in _BEHIND}
        return [t for t in tables(self.db) if t not in behind]

    def _table(self, written: str):
        """(name, columns, watchers), or None for tables that hold no data of their own."""
        from .sources.sqlite import ident

        if written not in self._names:
            name = next((t for t in self._tables() if t.lower() == written.lower()), None)
            if name is None:
                self._names[written] = None
            else:
                columns = [c[1] for c in self.db.execute(f"PRAGMA table_xinfo({ident(name)})") if c[6] == 0]
                self._names[written] = (name, columns, [self._links.watch(name, c) for c in columns] if self._links else [])
                self.counts.setdefault(name, 0)
        return self._names[written]

    def _insert(self, statement: str) -> Iterator[tuple[str, dict[str, Any]]]:
        if virtual := _VIRTUAL.match(statement):
            self._virtual.append(virtual[1].replace("''", "'"))
            return
        match = _INTO.match(statement)
        written = next(g for g in match.groups() if g is not None).replace('""', '"')
        table = self._table(written)
        if not table:
            return
        name, columns, watchers = table
        quoted = '"' + name.replace('"', '""') + '"'
        wanted = ",".join('"' + c.replace('"', '""') + '"' for c in columns)
        self.db.execute(statement)
        for row in self.db.execute(f"SELECT {wanted} FROM {quoted}").fetchall():
            self.counts[name] += 1
            for watch, value in zip(watchers, row):
                if type(value) is str:
                    watch(value)
            yield name, dict(zip(columns, row))
        self.db.execute(f"DELETE FROM {quoted}")

    def shape(self) -> dict[str, Any]:
        """See shape.py. Call it after the last piece."""
        from .sources.sqlite import describe

        names = self._tables()
        for name in names:
            self.counts.setdefault(name, 0)
        for statement in self._later:
            try:
                self.db.execute(statement)
            except sqlite3.OperationalError:  # it uses something that only the original has, such as a search table
                pass
        found = describe(self.db)
        found["objects"]["tables"] = sorted([*names, *self._virtual])
        return found


# ------------------------------------------------------------ any of them

def _plain(value: Any) -> str | None:
    if value is None or isinstance(value, str):
        return value
    return "0x" + value.hex() if isinstance(value, bytes) else str(value)


def rows_of(vault: Vault, item: dict[str, Any], identity: str, pg_restore: str) -> Iterator[tuple[str, Row]]:
    """(table, row) for every row of a backed-up database."""
    kind = item["meta"].get("format", "postgres")
    if kind == "postgres":
        with pg_script(vault, item, identity, pg_restore, "--data-only") as script:
            yield from rows_in(line.decode("utf-8", "replace") for line in script)
        return
    with opened(vault, item, identity) as stream:
        if kind == "mysql":
            for statement in statements(chunks(stream), backslash=True):
                yield from mysql_rows(statement)
        else:
            reader = SqliteReader()
            try:
                for chunk in chunks(stream):
                    for table, row in reader.feed(chunk):
                        yield table, {c: _plain(v) for c, v in row.items()}
                for table, row in reader.feed(b"", last=True):
                    yield table, {c: _plain(v) for c, v in row.items()}
            finally:
                reader.close()
