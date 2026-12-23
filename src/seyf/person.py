"""Finds everything about one person in a backup, for a data request or to undo a mistake.

It works for any database: starting from the user's id it collects the rows that contain that
id, then the rows that refer to those rows. Rows of the second kind can belong to other people
too (a review somebody else wrote), so they are kept apart as "linked".
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from . import crypto
from .files import safe_relative, write_json
from .sources import SourceError
from .vault import Snapshot, Vault

_COPY = re.compile(r'^COPY (.+?) \((.*)\) FROM stdin;$')
_UUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
_ESCAPE = re.compile(r"\\(.)")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}
_SECRET_COLUMNS = re.compile(r"password|token|secret", re.IGNORECASE)

Row = dict[str, str | None]


def rows_in(lines: Iterable[str]) -> Iterator[tuple[str, Row]]:
    """Read the COPY blocks of a plain SQL dump, one row at a time."""
    table, columns = "", []
    for line in lines:
        line = line.rstrip("\r\n")  # pg_restore writes \r\n on Windows; inside values both are escaped
        if not table:
            if match := _COPY.match(line):
                table = match[1].replace('"', "")
                columns = [c.strip().strip('"') for c in match[2].split(",")]
        elif line == "\\.":
            table = ""
        else:
            yield table, {c: None if v == "\\N" else _ESCAPE.sub(lambda m: _ESCAPES.get(m[1], m[1]), v)
                          for c, v in zip(columns, line.split("\t"))}


def _dump_rows(vault: Vault, item: dict[str, Any], identity: str, pg_restore: str) -> Iterator[tuple[str, Row]]:
    """Decrypt a dump into pg_restore and read its rows. Nothing is written to the disk."""
    proc = subprocess.Popen([pg_restore, "--data-only", "--file=-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    failure: list[Exception] = []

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

    feeder = threading.Thread(target=feed, daemon=True)
    feeder.start()
    try:
        yield from rows_in(line.decode("utf-8", "replace") for line in proc.stdout)
        feeder.join()
        if proc.wait():
            raise SourceError(f"PostgreSQL cannot read {item['name']} in this backup.")
        if failure:
            raise failure[0]
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def matches(user: Row, query: str) -> bool:
    query = query.strip().lower()
    phone = _digits(query)
    return (query in ((user.get("id") or "").lower(), (user.get("email") or "").lower())
            # local and international forms of a number share their last nine digits
            or (len(phone) >= 9 and "@" not in query and not _UUID.match(query) and _digits(user.get("phone"))[-9:] == phone[-9:]))


def _clean(row: Row) -> Row:
    return {k: v for k, v in row.items() if not _SECRET_COLUMNS.search(k)}


def find(vault: Vault, snap: Snapshot, identity: str, query: str, pg_restore: str) -> dict[str, Any]:
    if not query.strip():
        raise SourceError("Type an email address, a phone number or a user id.")
    if not pg_restore:
        raise SourceError("pg_restore was not found. Choose the PostgreSQL tools folder in Settings.")
    items = vault.read_manifest(snap, identity)["items"]
    dump = {i["kind"]: i for i in items if i["kind"] in ("database", "auth")}
    people = [r for t, r in _dump_rows(vault, dump["auth"], identity, pg_restore) if t == "auth.users" and matches(r, query)]
    if not people:
        raise SourceError("Nobody in this backup has that email, phone number or id.")
    if len(people) > 1:
        raise SourceError(f"{len(people)} people match. Use the user id instead.")
    uid = people[0]["id"]

    own: dict[str, list[Row]] = {}
    ids = set()
    for table, row in _dump_rows(vault, dump["database"], identity, pg_restore):
        if uid in row.values():
            own.setdefault(table, []).append(_clean(row))
            if _UUID.match(row.get("id") or "") and row["id"] != uid:
                ids.add(row["id"])
    linked: dict[str, list[Row]] = {}
    if ids:
        for table, row in _dump_rows(vault, dump["database"], identity, pg_restore):
            if uid not in row.values() and not ids.isdisjoint(v for c, v in row.items() if c != "id"):
                linked.setdefault(table, []).append(_clean(row))

    mentioned = json.dumps([own, linked, people[0]], ensure_ascii=False)
    files = [i for i in items if i["kind"] == "file" and (uid in i["name"] or i["name"] in mentioned)]
    return {"account": _clean(people[0]), "own": own, "linked": linked, "files": files}


def summary(found: dict[str, Any]) -> str:
    own = sum(map(len, found["own"].values()))
    linked = sum(map(len, found["linked"].values()))
    name = found["account"].get("email") or found["account"].get("phone") or found["account"]["id"]
    return (f"{name}: {own:,} rows of their own in {len(found['own'])} tables, {linked:,} linked rows, "
            f"{len(found['files']):,} files.")


def save(vault: Vault, found: dict[str, Any], identity: str, dest: Path) -> Path:
    """Write one person's data as JSON and normal files. The result is NOT encrypted."""
    out = dest / f"person-{found['account']['id'][:8]}"
    if out.exists():
        raise SourceError(f"{out} already exists. Choose another place or remove it first.")
    write_json(out / "account.json", found["account"])
    for part in ("own", "linked"):
        for table, rows in found[part].items():
            write_json(out / part / f"{safe_relative(table)}.json", rows)
    for item in found["files"]:
        target = out / "files" / safe_relative(item["bucket"]) / safe_relative(item["name"])
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as f:
            vault.decrypt_item(item, f, identity)
    return out
