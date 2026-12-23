"""Where the data comes from. A source yields items; the engine encrypts and stores them.

To add a database: write a class with the four parts of `Source`, give its "database" item a
`format` that `rows.py` can read, and add it to `KINDS`. `targets/` has the way back.
"""
from __future__ import annotations

import importlib
import io
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from typing import Any, BinaryIO, Protocol


class SourceError(RuntimeError):
    """Something a person can act on. The message is shown as it is."""


class Gone(SourceError):
    """The file was deleted between listing and copying. Not a failure."""


@dataclass
class Item:
    kind: str  # "database", "auth", "sql" or "file"
    name: str
    open: Callable[[], AbstractContextManager[BinaryIO]]
    bucket: str = ""
    size: int | None = None
    version: tuple[Any, ...] = ()  # changes whenever the content does; empty = always copy
    meta: dict[str, Any] = field(default_factory=dict)  # open() may add to it


class Source(Protocol):
    """`counts`, `tables`, `estimated`, `shape` and `links` are complete once every item was read."""
    info: dict[str, Any]  # about the project; goes into the encrypted list of contents
    counts: dict[str, int]
    tables: dict[str, int]  # rows per table
    estimated: list[str]  # tables whose number of rows is not exact
    shape: dict[str, Any]  # "objects" and "relations", see shape.py
    links: Any  # links.Links

    def check(self) -> list[str]: ...
    def items(self) -> Iterator[Item]: ...
    def close(self) -> None: ...


class IterReader:
    """Gives an iterator of byte chunks a read() method."""

    def __init__(self, chunks: Iterable[bytes]):
        self._chunks, self._buffer = iter(chunks), b""

    def read(self, n: int = -1) -> bytes:
        parts, have = [self._buffer], len(self._buffer)
        while n < 0 or have < n:
            chunk = next(self._chunks, None)
            if chunk is None:
                break
            parts.append(chunk)
            have += len(chunk)
        data = b"".join(parts)
        if n < 0:
            n = have
        self._buffer = data[n:]
        return data[:n]


def text_item(kind: str, name: str, value: str, **meta: Any) -> Item:
    @contextmanager
    def opened():
        yield io.BytesIO(value.encode("utf-8"))

    return Item(kind, name, opened, meta=meta)


KINDS = {
    "supabase": ("supabase", "SupabaseSource"),
    "postgres": ("postgres", "PostgresSource"),
    "mysql": ("mysql", "MysqlSource"),
    "sqlite": ("sqlite", "SqliteSource"),
    "d1": ("d1", "D1Source"),
    "demo": ("demo", "DemoSource"),
}


def open_source(project) -> Source:
    if project.kind not in KINDS:
        raise SourceError("This project was set up by a newer version of Seyf. Update the app to back it up.")
    module, name = KINDS[project.kind]
    return getattr(importlib.import_module(f"{__name__}.{module}"), name)(project)
