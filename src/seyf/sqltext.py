"""Reads SQL dumps piece by piece, so their size does not matter."""
from __future__ import annotations

import codecs
import re
import sqlite3
from collections.abc import Iterable, Iterator

_LEADING = re.compile(r"(?:\s+|--[^\n]*(?:\n|$)|/\*(?!!).*?\*/)*", re.DOTALL)
_BLANK = re.compile(r"\s*")
_TRIGGER = re.compile(r"CREATE\s+(?:TEMP\s+|TEMPORARY\s+)?TRIGGER\b", re.IGNORECASE)
_DELIMITER = re.compile(r"[ \t]*DELIMITER[ \t]+(\S+)[ \t]*\r?\n", re.IGNORECASE)


class Splitter:
    """Cuts a stream of SQL text into statements.

    `backslash` is for MySQL: \\' does not end a text there, and DELIMITER lines count.
    Without it, triggers are kept whole the way SQLite does it.
    """

    def __init__(self, backslash: bool = False):
        self._backslash = backslash
        self._buffer, self._at, self._inside = "", 0, ""
        self._until(";")
        self._decoder = codecs.getincrementaldecoder("utf-8")("surrogateescape")

    def _until(self, end: str) -> None:
        self._end = end
        self._next = re.compile(rf"""{re.escape(end[0])}|['"`]|--|/\*""")

    def feed(self, data: bytes, last: bool = False) -> Iterator[str]:
        self._buffer += self._decoder.decode(data, last)
        start = 0
        while True:
            if not self._inside and self._backslash and self._at == start:
                word = _BLANK.match(self._buffer, start).end()
                if word == len(self._buffer):
                    break
                if "DELIMITER".startswith(self._buffer[word:word + 9].upper()):
                    if match := _DELIMITER.match(self._buffer, word):
                        self._until(match[1])
                        start = match.end()
                        self._at = start
                        continue
                    if not last:
                        break
            if self._inside:
                if not self._leave(last):
                    break
                continue
            match = self._next.search(self._buffer, self._at)
            if not match:
                # a "-" or "/" at the very end could be the first half of a comment
                self._at = max(self._at, len(self._buffer) - (0 if last else 1))
                break
            found = match[0]
            if found[0] != self._end[0]:
                self._inside, self._at = found, match.end()
                continue
            if not self._buffer.startswith(self._end, match.start()):
                if len(self._buffer) - match.start() < len(self._end) and not last:
                    self._at = match.start()
                    break
                self._at = match.end()
                continue
            text = self._buffer[start:match.start()]
            self._at = match.start() + len(self._end)
            if not self._backslash and _TRIGGER.match(text, _LEADING.match(text).end()) and not sqlite3.complete_statement(text + ";"):
                continue
            start = self._at
            if text := text[_LEADING.match(text).end():].rstrip():
                yield text
        self._buffer, self._at = self._buffer[start:], self._at - start
        if last and (text := self._buffer[_LEADING.match(self._buffer).end():].strip()):
            self._buffer = ""
            yield text

    def _leave(self, last: bool) -> bool:
        """Move past the end of a text, a quoted name or a comment. False: the end is not here yet."""
        inside, size = self._inside, len(self._buffer)
        if inside in ("--", "/*"):
            end = "\n" if inside == "--" else "*/"
            at = self._buffer.find(end, self._at)
            if at < 0:
                self._at = size if last else max(self._at, size - 1)
                return False
            self._at = at + len(end)
        else:
            while True:
                at = self._buffer.find(inside, self._at)
                slash = self._buffer.find("\\", self._at, at if at >= 0 else size) if self._backslash and inside != "`" else -1
                if slash >= 0:
                    if slash + 1 >= size:
                        self._at = slash
                        return False
                    self._at = slash + 2
                    continue
                if at < 0:
                    self._at = size
                    return False
                self._at = at + 1
                break
        self._inside = ""
        return True


def statements(chunks: Iterable[bytes], backslash: bool = False) -> Iterator[str]:
    splitter = Splitter(backslash)
    for chunk in chunks:
        yield from splitter.feed(chunk)
    yield from splitter.feed(b"", last=True)


# ------------------------------------------------------------ the INSERT lines that Seyf writes for MySQL

_INSERT = re.compile(r"INSERT INTO `((?:[^`]|``)+)` \(((?:`(?:[^`]|``)+`(?:, )?)+)\) VALUES\s*")
_NAME = re.compile(r"`((?:[^`]|``)+)`")
_VALUE = re.compile(r"\s*,?\s*\(?\s*(?:(NULL)|'((?:[^'\\]|\\.)*)'|(0x[0-9A-Fa-f]+)|([-+0-9.eE]+))\s*(\))?", re.DOTALL)
_ESCAPED = re.compile(r"\\(.)", re.DOTALL)
_MEANING = {"n": "\n", "r": "\r", "0": "\0", "Z": "\x1a", "t": "\t", "b": "\b"}


def mysql_rows(statement: str) -> Iterator[tuple[str, dict[str, str | None]]]:
    match = _INSERT.match(statement)
    if not match:
        return
    table = match[1].replace("``", "`")
    columns = [n.replace("``", "`") for n in _NAME.findall(match[2])]
    row, at = [], match.end()
    while at < len(statement):
        value = _VALUE.match(statement, at)
        if not value:
            raise ValueError(f"A row of {table} cannot be read.")
        if value[1]:
            row.append(None)
        elif value[2] is not None:
            row.append(_ESCAPED.sub(lambda m: _MEANING.get(m[1], m[1]), value[2]) if "\\" in value[2] else value[2])
        else:
            row.append(value[3] or value[4])
        at = value.end()
        if value[5]:
            if len(row) != len(columns):
                raise ValueError(f"A row of {table} is incomplete.")
            yield table, dict(zip(columns, row))
            row = []
