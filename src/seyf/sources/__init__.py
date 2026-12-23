"""Where the data comes from. A source yields items; the engine encrypts and stores them."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager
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
    meta: dict[str, Any] = field(default_factory=dict)


class Source(Protocol):
    info: dict[str, Any]
    counts: dict[str, int]
    tables: dict[str, int]  # rows per table

    def items(self) -> Iterator[Item]: ...
    def close(self) -> None: ...


class IterReader:
    """Gives an iterator of byte chunks a read() method."""

    def __init__(self, chunks: Iterable[bytes]):
        self._chunks, self._buffer = iter(chunks), b""

    def read(self, n: int = -1) -> bytes:
        while n < 0 or len(self._buffer) < n:
            chunk = next(self._chunks, None)
            if chunk is None:
                break
            self._buffer += chunk
        if n < 0:
            n = len(self._buffer)
        data, self._buffer = self._buffer[:n], self._buffer[n:]
        return data


def open_source(project) -> Source:
    if project.kind == "demo":
        from .demo import DemoSource

        return DemoSource()
    from .supabase import SupabaseSource

    return SupabaseSource(project)
