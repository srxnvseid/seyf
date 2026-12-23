"""Notices when data disappears between two backups.

A backup tool that keeps deleting old copies will, some weeks after an accident, have only
copies of the damage left. So when a table vanishes, empties or shrinks a lot, Seyf says so
and keeps every old backup until the owner confirms that the change was intended.
"""
from __future__ import annotations

SHRUNK_TO = 0.5  # half of the rows or fewer
SMALL = 20  # below this, changes are normal life


def losses(before: dict[str, int], after: dict[str, int], unit: str = "rows") -> list[str]:
    found = []
    for table, had in sorted(before.items()):
        if table not in after:
            if had:
                found.append(f"{table} is gone. It had {had:,} {unit}.")
        elif had >= SMALL and after[table] <= had * SHRUNK_TO:
            found.append(f"{table} went from {had:,} to {after[table]:,} {unit}.")
    return found
