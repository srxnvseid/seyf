"""Finds everything about one person in a backup, for a data request or to undo a mistake.

It works for any database. It starts at the rows that hold the person's email, phone number or id,
and follows the links between tables from there: profile, then listings, then the photos and views
of those listings, as far as it goes. Files that any of these rows name come along.

Rows that belong to the person directly are "own". Rows further away can hold what other people
wrote (a message about the listing), so they are kept apart as "linked".
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .files import safe_relative, write_json
from .links import Files, file_names
from .rows import Row, rows_of
from .sources import SourceError
from .vault import Snapshot, Vault

_UUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
_SECRET_COLUMNS = re.compile(r"password|token|secret", re.IGNORECASE)
TOO_MANY = 50  # rows that match directly; more than that is not one person
DEEPEST = 15


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _phone(query: str) -> str:
    """The last nine digits, which local and international forms of a number share."""
    digits = _digits(query)
    return digits[-9:] if len(digits) >= 9 and "@" not in query and not _UUID.match(query) else ""


def matches(user: Row, query: str) -> bool:
    query = query.strip().lower()
    phone = _phone(query)
    return query in ((user.get("id") or "").lower(), (user.get("email") or "").lower()) or \
        bool(phone) and _digits(user.get("phone"))[-9:] == phone


def _holds(row: Row, query: str, phone: str) -> bool:
    for value in row.values():
        if value and (value.lower() == query or phone and len(value) <= 24 and _digits(value)[-9:] == phone):
            return True
    return False


def _clean(row: Row) -> Row:
    return {k: v for k, v in row.items() if not _SECRET_COLUMNS.search(k)}


class _Trail:
    """Which rows are reached, and how many steps away they are."""

    def __init__(self, relations: list[dict[str, Any]]):
        self.found: dict[tuple[str, int], tuple[int, Row]] = {}
        self._from: dict[str, list[tuple[list[str], tuple[str, tuple[str, ...]]]]] = {}
        self._keys: dict[tuple[str, tuple[str, ...]], dict[tuple, int]] = {}
        self._wanted: dict[str, set[tuple[str, ...]]] = {}
        self._ids: dict[str, int] = {}  # ids that are unique in the whole world count without a declared link
        for r in relations:
            target = (r["to"].lower(), tuple(r["to_columns"]))
            self._from.setdefault(r["table"].lower(), []).append((r["columns"], target))
            self._wanted.setdefault(target[0], set()).add(target[1])
            self._keys.setdefault(target, {})

    def add(self, table: str, number: int, row: Row, steps: int) -> None:
        self.found[table, number] = (steps, row)
        for columns in self._wanted.get(table.lower(), ()):
            self._keys[table.lower(), columns].setdefault(tuple(row.get(c) for c in columns), steps)
        if _UUID.match(row.get("id") or ""):
            self._ids.setdefault(row["id"], steps)

    def steps_to(self, table: str, row: Row) -> int | None:
        near = [self._keys[target].get(tuple(row.get(c) for c in columns)) for columns, target in self._from.get(table.lower(), ())]
        near += [self._ids.get(v) for v in row.values() if v in self._ids]
        return min((n + 1 for n in near if n is not None), default=None)


def find(vault: Vault, snap: Snapshot, identity: str, query: str, pg_restore: str) -> dict[str, Any]:
    query = query.strip().lower()
    phone = _phone(query)
    if not ("@" in query or phone or _UUID.match(query)):
        raise SourceError("Type an email address, a phone number or a long user ID.")
    manifest = vault.read_manifest(snap, identity)
    items = manifest["items"]
    dump = {i["kind"]: i for i in items if i["kind"] in ("database", "auth")}
    trail = _Trail(manifest.get("shape", {}).get("relations", []))
    if "auth" in dump:  # Supabase keeps one list of users
        people = [("auth.users", i, r) for i, (t, r) in enumerate(rows_of(vault, dump["auth"], identity, pg_restore))
                  if t == "auth.users" and matches(r, query)]
        if len(people) > 1:
            raise SourceError(f"{len(people)} people match. Use the user id instead.")
    else:
        people = [(t, i, r) for i, (t, r) in enumerate(rows_of(vault, dump["database"], identity, pg_restore)) if _holds(r, query, phone)]
        if len(people) > TOO_MANY:
            raise SourceError(f"{len(people):,} rows match. Use something that only one person has.")
    if not people:
        raise SourceError("Nobody in this backup has that email, phone number or id.")
    for table, number, row in people:
        trail.add(table, -number - 1 if table == "auth.users" else number, row, 0)

    for _ in range(DEEPEST):  # one reading finds the next ring of rows, often several
        before = len(trail.found)
        for number, (table, row) in enumerate(rows_of(vault, dump["database"], identity, pg_restore)):
            if (table, number) not in trail.found and (steps := trail.steps_to(table, row)) is not None:
                trail.add(table, number, row, steps)
        if len(trail.found) == before:
            break

    # the row that most others point to is the account itself
    linked_to = {r["to"].lower() for r in manifest.get("shape", {}).get("relations", [])}
    first = min(people, key=lambda p: (p[0].lower() not in linked_to, "id" not in p[2]))
    account_at = (first[0], -first[1] - 1 if first[0] == "auth.users" else first[1])
    own: dict[str, list[Row]] = {}
    linked: dict[str, list[Row]] = {}
    for at, (steps, row) in trail.found.items():
        if at != account_at:
            (own if steps <= 1 else linked).setdefault(at[0], []).append(_clean(row))
    return {"account": _clean(first[2]), "own": own, "linked": linked,
            "files": _files(manifest, first[2].get("id") or "", [row for _, row in trail.found.values()])}


def _files(manifest: dict[str, Any], uid: str, rows: list[Row]) -> list[dict[str, Any]]:
    items = {(i["bucket"], i["name"]): i for i in manifest["items"] if i["kind"] == "file"}
    have = Files(items)
    starts = ["", *{f["start"] for f in manifest.get("links", []) if f["start"]}]
    wanted = {at: None for at in items if _UUID.match(uid) and uid in at[1]}
    for row in rows:
        for value in filter(None, row.values()):
            for name in file_names(value):
                for start in starts:
                    if hit := have.find(name, start):
                        wanted[hit] = None
    return [items[at] for at in wanted]


def summary(found: dict[str, Any]) -> str:
    own = sum(map(len, found["own"].values()))
    linked = sum(map(len, found["linked"].values()))
    account = found["account"]
    name = account.get("email") or account.get("phone") or account.get("id") or "This person"
    return (f"{name}: {own:,} rows of their own in {len(found['own'])} tables, {linked:,} linked rows, "
            f"{len(found['files']):,} files.")


def save(vault: Vault, found: dict[str, Any], identity: str, dest: Path) -> Path:
    """Write one person's data as JSON and normal files. The result is NOT encrypted."""
    account = found["account"]
    label = re.sub(r"[^A-Za-z0-9]", "", str(account.get("id") or next(filter(None, account.values()), "")))[:8]
    out = dest / f"person-{label or 'data'}"
    if out.exists():
        raise SourceError(f"{out} already exists. Choose another place or remove it first.")
    write_json(out / "account.json", account)
    for part in ("own", "linked"):
        for table, rows in found[part].items():
            write_json(out / part / f"{safe_relative(table)}.json", rows)
    for item in found["files"]:
        target = out / "files" / safe_relative(item["bucket"]) / safe_relative(item["name"])
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as f:
            vault.decrypt_item(item, f, identity)
    return out
