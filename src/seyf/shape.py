"""What a database consists of, written down at backup time and compared after a restore.

    {"objects": {"tables": [...], "views": [...], "functions": [...], ...},
     "relations": [{"table": "listings", "columns": ["owner"], "to": "profiles", "to_columns": ["id"]}],
     "broken": {"listings (owner)": 2}}          rows that already pointed nowhere in the original

Objects are plain names. A name says enough to notice that a trigger or an index did not arrive.
"""
from __future__ import annotations

from typing import Any

WORDS = {
    "tables": ("table", "tables"), "views": ("view", "views"), "functions": ("function", "functions"),
    "triggers": ("trigger", "triggers"), "indexes": ("index", "indexes"), "rules": ("rule", "rules"),
    "policies": ("access policy", "access policies"), "sequences": ("counter", "counters"), "types": ("type", "types"),
}


def empty() -> dict[str, Any]:
    return {"objects": {}, "relations": [], "broken": {}}


def relation_name(relation: dict[str, Any]) -> str:
    return f"{relation['table']} ({', '.join(relation['columns'])})"


def missing(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[str]]:
    """Objects of the original that the copy does not have."""
    found = {}
    for kind, names in before.get("objects", {}).items():
        if gone := sorted(set(names) - set(after.get("objects", {}).get(kind, ()))):
            found[kind] = gone
    have = {relation_name(r) for r in after.get("relations", [])}
    if gone := sorted({relation_name(r) for r in before.get("relations", [])} - have):
        found["rules"] = [*found.get("rules", []), *gone]
    return found
