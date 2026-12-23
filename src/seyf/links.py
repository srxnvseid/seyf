"""Checks that rows and files belong together.

A listing without its photo is half a listing. While the rows go by, Seyf collects every value
that looks like the name or address of a file. When the files are known, it works out which
columns hold names of backed-up files, and which of those names have no file.

Nobody has to say which columns these are: a column counts when enough of its values match.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import unquote

LEARN = 2000  # after this many values without a single file name, a column is left alone
LIMIT = 500_000  # file names remembered per column
OURS = 0.2  # share of matches from which on a column counts as holding our files
_URL = re.compile(r"https?://[^\s\"'<>()\\]+")
_PATH = re.compile(r"^[^\s\"'<>|{}\\][^\"'<>|{}\\\n]{0,1000}\.[A-Za-z0-9]{2,5}$")


def file_names(value: str) -> Iterable[str]:
    """Everything in a value that could be the name or address of a file."""
    if len(value) < 5 or "." not in value:
        return
    if value[0] in "[{":
        try:
            yield from _inside(json.loads(value))
            return
        except (ValueError, RecursionError):
            pass
    if value.startswith(("http://", "https://")) and " " not in value:
        yield value
    elif len(value) <= 1000 and "://" not in value and "@" not in value and _PATH.match(value):
        yield value
    else:
        yield from _URL.findall(value)


def _inside(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield from file_names(value)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _inside(v)
    elif isinstance(value, list):
        for v in value:
            yield from _inside(v)


def split_address(name: str) -> tuple[str, str]:
    """("host", "path/of/file.jpg") of an address; the host of a plain name is empty."""
    host, path = "", name
    if "://" in name:
        host, _, path = name.split("://", 1)[1].partition("/")
        path = path.split("?", 1)[0].split("#", 1)[0]
        path = unquote(path)
    return host.lower(), path.strip("/")


class Files:
    """The backed-up files, findable by the many ways a row can name them."""

    def __init__(self, files: Iterable[tuple[str, str]]):
        self.by_name: dict[str, tuple[str, str]] = {}
        folders: dict[str, None] | None = {}
        for bucket, name in files:
            self.by_name.setdefault(name, (bucket, name))
            self.by_name[f"{bucket}/{name}"] = (bucket, name)
            if folders is not None:
                parts = name.split("/")[:-1]
                for i in range(len(parts)):
                    folders["/".join(parts[:i + 1])] = None
                if len(folders) > 300:
                    folders = None  # names are not in a few fixed folders, so there is no common start to find
        self._folders = list(folders or ())

    def find(self, name: str, start: str = "") -> tuple[str, str] | None:
        _, path = split_address(name)
        if start:
            return self.by_name.get(f"{start}/{path}")
        if hit := self.by_name.get(path):
            return hit
        parts = path.split("/")
        for i in range(1, len(parts) - 1):  # .../storage/v1/object/public/<bucket>/<name>
            if hit := self.by_name.get("/".join(parts[i:])):
                return hit
        return None

    def common_start(self, names: list[str]) -> str:
        """Rows may leave out a folder: "2026/05/a.jpg" for "uploads/2026/05/a.jpg"."""
        best = max(self._folders, key=lambda f: sum(self.find(n, f) is not None for n in names), default="")
        return best if best and any(self.find(n, best) for n in names) else ""


class Links:
    def __init__(self) -> None:
        self._names: dict[str, dict[str, None]] = {}
        self._seen: dict[str, int] = {}
        self.cut: set[str] = set()  # columns with more names than are remembered

    def watch(self, table: str, column: str) -> Callable[[str], None]:
        """Give each value of the column to the function that comes back."""
        key = f"{table}.{column}"
        names = self._names.setdefault(key, {})

        def see(value: str) -> None:
            if not names:
                seen = self._seen.get(key, 0)
                if seen > LEARN:
                    return
                self._seen[key] = seen + 1
            for name in file_names(value):
                if len(names) < LIMIT:
                    names[name] = None
                else:
                    self.cut.add(key)

        return see

    def interesting(self, table: str, column: str) -> bool:
        return bool(self._names.get(f"{table}.{column}"))

    def check(self, files: Iterable[tuple[str, str]], known: Iterable[str] = ()) -> list[dict[str, Any]]:
        """One entry per column (and web host) that names our files. `known`: columns that did last time."""
        have, known, result = Files(files), set(known), []
        for column, names in sorted(self._names.items()):
            groups: dict[str, list[str]] = {}
            for name in names:
                groups.setdefault(split_address(name)[0], []).append(name)
            for host, group in sorted(groups.items()):
                missing = [n for n in group if not have.find(n)]
                start = ""
                if len(missing) > len(group) * (1 - OURS) and (start := have.common_start(missing[:50])):
                    missing = [n for n in missing if not have.find(n, start)]
                key = f"{column} {host}".strip()
                if len(group) - len(missing) >= max(1, len(group) * OURS) or key in known:
                    result.append({"column": column, "host": host, "start": start, "names": len(group),
                                   "missing": len(missing), "examples": missing[:100], "cut": column in self.cut})
        return result


def key(link: dict[str, Any]) -> str:
    return f"{link['column']} {link['host']}".strip()
