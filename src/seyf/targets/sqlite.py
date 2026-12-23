"""Loads a SQLite or Cloudflare D1 backup into a new database file, or into an empty D1 database."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import httpx

from .. import shape
from ..files import when_unlocked
from ..rows import chunks, opened
from ..sources import SourceError
from ..sources.d1 import D1
from ..sources.sqlite import broken_links, describe, ident, tables
from ..sqltext import statements
from . import Backup, Progress, State, few

LONGEST = 100_000  # bytes in one statement, a limit of Cloudflare
_CONTROL = re.compile(r"(?:BEGIN|COMMIT|END|PRAGMA)\b(?!\s+defer_foreign_keys)", re.IGNORECASE)


def _script(backup: Backup) -> Iterator[str]:
    with opened(backup.vault, backup.item("database.sql"), backup.identity) as stream:
        yield from statements(chunks(stream))


class SqliteTarget:
    def __init__(self, path: str):
        self.path = Path(path)
        self.notes: list[str] = []

    def close(self) -> None:
        pass

    def prepare(self, backup: Backup) -> None:
        if self.path.exists():
            raise SourceError(f"{self.path} already exists. Choose a new name; Seyf does not overwrite databases.")
        if not self.path.parent.is_dir():
            raise SourceError(f"The folder {self.path.parent} does not exist.")

    def load(self, backup: Backup, progress: Progress) -> None:
        unfinished = self.path.with_name(self.path.name + ".unfinished")
        unfinished.unlink(missing_ok=True)
        size, done = backup.item("database.sql")["size"], 0
        conn = sqlite3.connect(unfinished, isolation_level=None)
        try:
            conn.execute("PRAGMA synchronous = OFF")
            for statement in _script(backup):
                done += len(statement)
                progress("Loading the database", min(done, size) // 1024, size // 1024 + 1)
                if not conn.in_transaction and statement[:6].upper() in ("INSERT", "CREATE"):
                    conn.execute("BEGIN")
                conn.execute(statement.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))
            if conn.in_transaction:
                conn.execute("COMMIT")
        except sqlite3.DatabaseError as exc:
            conn.close()
            unfinished.unlink(missing_ok=True)
            raise SourceError(f"SQLite refused a step: {exc}.") from exc
        conn.close()
        with open(unfinished, "rb+") as f:
            os.fsync(f.fileno())
        when_unlocked(lambda: os.rename(unfinished, self.path))

    def finish(self, backup: Backup) -> None:
        pass

    def look(self, backup: Backup) -> State:
        conn, broken = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True), {}
        try:
            if (verdict := conn.execute("PRAGMA integrity_check(1)").fetchone()[0]) != "ok":
                raise SourceError(f"SQLite says that the new file is damaged: {verdict}")
            found = describe(conn)
            found["broken"] = broken_links(conn)
            for view in found["objects"]["views"]:
                try:
                    conn.execute(f"SELECT * FROM {ident(view)} LIMIT 1").fetchone()
                except sqlite3.DatabaseError as exc:
                    broken[view] = str(exc)
            return State({t: conn.execute(f"SELECT count(*) FROM {ident(t)}").fetchone()[0] for t in tables(conn)}, found, broken)
        finally:
            conn.close()


class D1Target:
    def __init__(self, account: str, database: str, token: str):
        self.d1 = D1(account.strip(), database.strip(), token.strip())
        self.notes: list[str] = []

    def close(self) -> None:
        self.d1.close()

    def _objects(self) -> list[dict]:
        return self.d1.rows("SELECT type, name FROM sqlite_schema WHERE name NOT LIKE 'sqlite\\_%' ESCAPE '\\' "
                            "AND name NOT LIKE '\\_cf\\_%' ESCAPE '\\' ORDER BY name")

    def prepare(self, backup: Backup) -> None:
        if backup.info.get("only_sqlite"):
            raise SourceError("This database has search tables, and Cloudflare cannot import those. Restore into a SQLite file instead.")
        if found := [o["name"] for o in self._objects()]:
            raise SourceError(f"That database is not empty: it has {few(found, 3)}. Seyf only restores into a new, empty "
                              "database, so it can never overwrite one that is in use.")

    @staticmethod
    def _pieces(backup: Backup) -> Iterator[bytes]:
        """The script without the lines that Cloudflare does itself."""
        yield b"PRAGMA defer_foreign_keys=TRUE;\n"
        for statement in _script(backup):
            if _CONTROL.match(statement):
                continue
            if "sqlite_schema" in statement[:40]:
                raise SourceError("This database has search tables, and Cloudflare cannot import those. Restore into a SQLite file instead.")
            data = statement.encode("utf-8", "surrogateescape")
            if len(data) > LONGEST:
                raise SourceError("One row is larger than Cloudflare accepts in an import (100 KB). Restore into a SQLite file instead.")
            yield data + b";\n"

    def load(self, backup: Backup, progress: Progress) -> None:
        progress("Preparing the database", 0, 0)
        digest, size = hashlib.md5(), 0  # Cloudflare asks for MD5
        for piece in self._pieces(backup):
            digest.update(piece)
            size += len(piece)
        etag = digest.hexdigest()
        progress("Loading the database", 0, 0)
        start = self.d1.call("POST", "/import", {"action": "init", "etag": etag})
        if start.get("upload_url"):  # missing when Cloudflare already has this very file
            try:
                answer = self.d1.plain.put(start["upload_url"], content=self._pieces(backup), headers={"Content-Length": str(size)})
                answer.raise_for_status()
            except httpx.HTTPError as exc:
                raise SourceError(f"The upload to Cloudflare broke off ({type(exc).__name__}). Nothing was changed.") from exc
            if answer.headers.get("etag", "").strip('"') != etag:
                raise SourceError("The upload to Cloudflare arrived damaged. Nothing was changed. Try again.")
        self.d1.wait("/import", {"action": "ingest", "etag": etag, "filename": start["filename"]}, {"action": "poll"})

    def finish(self, backup: Backup) -> None:
        pass

    def look(self, backup: Backup) -> State:
        found = shape.empty()
        for o in self._objects():
            found["objects"].setdefault("indexes" if o["type"] == "index" else f"{o['type']}s", []).append(o["name"])
        found["relations"] = backup.manifest["shape"]["relations"]  # part of the tables, which are the same script
        names = found["objects"].get("tables", [])
        counts = {t: self.d1.rows(f"SELECT count(*) AS n FROM {ident(t)}")[0]["n"] for t in names}
        try:
            for row in self.d1.rows("PRAGMA foreign_key_check"):
                name = next((shape.relation_name(r) for r in found["relations"] if r["table"] == row.get("table")), row.get("table"))
                found["broken"][name] = found["broken"].get(name, 0) + 1
            checked = True
        except SourceError:
            checked = False
        return State(counts, found, links_checked=checked)
