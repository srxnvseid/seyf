"""Made-up data, so the app can be tried and developed without a Supabase project."""
from __future__ import annotations

import io
import random
import time
from collections.abc import Iterator
from contextlib import contextmanager

from . import Item


class DemoSource:
    def __init__(self, files: int = 60, delay: float = 0.03):
        self.files, self.delay = files, delay
        self.info = {"project": "demo", "server": "17.6 (made up)", "by_hand": ["Edge Functions and their secrets"]}
        self.counts = {"tables": 14, "rows": 5230, "users": 41}
        self.tables = {"public.orders": 3180, "public.products": 412, "auth.users": 41}

    def items(self) -> Iterator[Item]:
        now = str(time.time())
        yield self._item("database", "database.dump", f"-- demo database {now}\n".encode() * 4000)
        yield self._item("auth", "auth.dump", f"-- demo users {now}\n".encode() * 200)
        yield self._item("sql", "extensions.sql", b'CREATE EXTENSION IF NOT EXISTS "pg_trgm";\n')
        for i in range(self.files):
            data = random.Random(i).randbytes(random.Random(i).randint(4_000, 90_000))
            yield self._item("file", f"photos/{i % 7}/photo-{i:03}.jpg", data, bucket="listing-photos", version=(i,))

    def _item(self, kind: str, name: str, data: bytes, bucket: str = "", version: tuple = ()) -> Item:
        @contextmanager
        def opened():
            time.sleep(self.delay)
            yield io.BytesIO(data)

        return Item(kind, name, opened, bucket, len(data), version)

    def close(self) -> None:
        pass
