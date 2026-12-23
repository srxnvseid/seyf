"""A made-up shop in a real database, so that everything in Seyf can be tried without connecting to anything."""
from __future__ import annotations

import io
import random
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from . import Item, sqlite

SCHEMA = """
CREATE TABLE profiles (id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE, phone TEXT);
CREATE TABLE listings (id INTEGER PRIMARY KEY, owner TEXT NOT NULL REFERENCES profiles(id), title TEXT NOT NULL, price REAL);
CREATE TABLE photos (id INTEGER PRIMARY KEY, listing INTEGER NOT NULL REFERENCES listings(id), path TEXT NOT NULL);
CREATE TABLE listing_views (id INTEGER PRIMARY KEY, listing INTEGER NOT NULL REFERENCES listings(id), day TEXT NOT NULL);
CREATE TABLE messages (id INTEGER PRIMARY KEY, listing INTEGER REFERENCES listings(id), sender TEXT REFERENCES profiles(id), body TEXT);
CREATE INDEX listings_owner ON listings(owner);
CREATE VIEW popular AS SELECT l.id, l.title, count(v.id) AS views FROM listings l JOIN listing_views v ON v.listing = l.id GROUP BY l.id;
CREATE TRIGGER no_empty_title BEFORE INSERT ON listings WHEN NEW.title = '' BEGIN SELECT RAISE(ABORT, 'title is empty'); END;
"""
NAMES = ["Aysel", "Murad", "Leyla", "Orkhan", "Nigar", "Elvin", "Gunel", "Rashad", "Sabina", "Tural"]
THINGS = ["Desk lamp", "Bicycle", "Oak table", "Camera", "Garden chair", "Winter coat", "Guitar", "Bookshelf"]


def photo(i: int) -> str:
    return f"{i % 7}/photo-{i:03}.jpg"


def make(files: int, share: float = 1.0) -> sqlite3.Connection:
    """`share` makes the shop smaller, for the older backups of the demo."""
    r = random.Random(7)
    conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    conn.text_factory = sqlite.text
    conn.executescript(SCHEMA + "BEGIN;")
    people = [str(uuid.UUID(int=r.getrandbits(128), version=4)) for _ in range(41)]
    conn.executemany("INSERT INTO profiles VALUES (?, ?, ?, ?)", [
        (p, NAMES[i % 10], f"{NAMES[i % 10].lower()}{i}@example.com", f"+99455{i:07}") for i, p in enumerate(people)])
    listings = int(412 * share)
    conn.executemany("INSERT INTO listings VALUES (?, ?, ?, ?)", [
        (i, people[i % 41], THINGS[i % 8], round(r.uniform(5, 900), 2)) for i in range(1, listings + 1)])
    conn.executemany("INSERT INTO photos VALUES (?, ?, ?)", [(i + 1, i % listings + 1, photo(i)) for i in range(files)])
    conn.executemany("INSERT INTO listing_views VALUES (?, ?, ?)", [
        (i, r.randint(1, listings), f"2026-{i % 12 + 1:02}-{i % 28 + 1:02}") for i in range(1, int(4200 * share) + 1)])
    conn.executemany("INSERT INTO messages VALUES (?, ?, ?, ?)", [
        (i, r.randint(1, listings), people[r.randrange(41)], "Is it still available?") for i in range(1, int(520 * share) + 1)])
    conn.execute("COMMIT")
    return conn


class DemoSource(sqlite.SqliteSource):
    def __init__(self, project=None, files: int = 60, delay: float = 0.03, share: float = 1.0):
        if project is not None:
            super().__init__(project)
        else:
            super().__init__(type("Nothing", (), {"options": {}, "media": None}))
        self.files, self.delay, self.share = files, delay, share
        self.info = {"project": "demo", "server": "made up"}

    def _connect(self) -> sqlite3.Connection:
        time.sleep(self.delay * 10)
        return make(self.files, self.share)

    def items(self) -> Iterator[Item]:
        yield Item("database", "database.sql", self._opened(self._connect), meta={"format": "sqlite"})
        for i in range(self.files):
            yield self._photo(i)

    def _photo(self, i: int) -> Item:
        r = random.Random(i)
        data = r.randbytes(r.randint(4_000, 90_000))

        @contextmanager
        def opened():
            time.sleep(self.delay)
            yield io.BytesIO(data)

        return Item("file", photo(i), opened, "listing-photos", len(data), (i,), {"type": "image/jpeg"})
