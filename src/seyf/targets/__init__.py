"""Where a backup is loaded again. A target must be new and empty: Seyf never changes a database that is in use.

To add one: write a class with the parts of `Target` and add it to `restore.open_database`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .. import shape
from ..vault import Vault

Progress = Callable[[str, int, int], None]


@dataclass
class Check:
    name: str
    ok: bool
    text: str


@dataclass
class Backup:
    """One opened backup."""
    vault: Vault
    identity: str
    manifest: dict[str, Any]
    pg_bin: str = ""

    @property
    def info(self) -> dict[str, Any]:
        return self.manifest["info"]

    def item(self, name: str) -> dict[str, Any] | None:
        return next((i for i in self.manifest["items"] if i["kind"] != "file" and i["name"] == name), None)

    @property
    def files(self) -> list[dict[str, Any]]:
        return [i for i in self.manifest["items"] if i["kind"] == "file"]


@dataclass
class State:
    """What the new database holds after loading."""
    tables: dict[str, int]
    shape: dict[str, Any]
    broken_views: dict[str, str] = field(default_factory=dict)
    links_checked: bool = True


class Target(Protocol):
    notes: list[str]  # for the person, after it is done

    def prepare(self, backup: Backup) -> None: ...  # refuse before anything is written
    def load(self, backup: Backup, progress: Progress) -> None: ...
    def finish(self, backup: Backup) -> None: ...  # what has to wait until the files are there
    def look(self, backup: Backup) -> State: ...
    def close(self) -> None: ...


def few(names: list[str], at_most: int = 5) -> str:
    return ", ".join(names[:at_most]) + (f" and {len(names) - at_most} more" if len(names) > at_most else "")


def compare(manifest: dict[str, Any], state: State) -> list[Check]:
    """The new database against what was written down when the backup was made."""
    was, now = manifest.get("tables", {}), state.tables
    guessed = set(manifest.get("estimated", []))
    different = [f"{t}: {now.get(t, 0):,} instead of {n:,}" for t, n in sorted(was.items()) if t not in guessed and now.get(t, 0) != n]
    checks = [Check("Rows", not different, f"Different numbers of rows in {few(different)}." if different else
                    f"All {len(was):,} tables have as many rows as the original, {sum(was.values()):,} together.")]

    gone = shape.missing(manifest.get("shape", {}), state.shape)
    broken = [f"{name} ({why})" for name, why in sorted(state.broken_views.items())]
    parts = [f"{len(names)} {shape.WORDS[kind][len(names) != 1]}: {few(names)}" for kind, names in gone.items()]
    parts += [f"views that do not work: {few(broken)}"] if broken else []
    total = sum(map(len, manifest.get("shape", {}).get("objects", {}).values()))
    checks.append(Check("Structure", not parts, f"Missing {'; '.join(parts)}." if parts else
                        f"All {total:,} tables, views, functions, triggers, indexes and rules are there."))

    relations = manifest.get("shape", {}).get("relations", [])
    before, after = manifest.get("shape", {}).get("broken", {}), state.shape.get("broken", {})
    worse = {name: n for name, n in after.items() if n > before.get(name, 0)}
    if relations and state.links_checked:
        text = f"Every row finds the rows it belongs to, over {len(relations):,} kinds of links."
        if worse:
            text = "Rows that point to nothing: " + few([f"{n:,} in {name}" for name, n in worse.items()]) + "."
        elif after:
            text = f"{sum(after.values()):,} rows point to nothing, the same ones as in the original."
        checks.append(Check("Links between tables", not worse, text))
    return checks
