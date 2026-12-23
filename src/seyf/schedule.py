"""Which backups are owed. Times are this PC's local time.

Windows only wakes Seyf now and then; this module decides on its own what is due.
Several missed backups are covered by one new one, because a database can only be
copied as it is now.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

ON_TIME = timedelta(hours=2)
LOOK_BACK = timedelta(days=30)


@dataclass(frozen=True)
class Schedule:
    days: tuple[int, ...]  # 0 = Monday
    at: time

    def slot(self, day: date) -> datetime | None:
        # astimezone() on a naive value applies the PC's rules for that date (summer time included)
        return datetime.combine(day, self.at).astimezone() if day.weekday() in self.days else None

    def between(self, start: datetime, end: datetime) -> list[datetime]:
        """Slots with start < slot <= end."""
        out, day = [], start.astimezone().date()
        while day <= end.astimezone().date():
            slot = self.slot(day)
            if slot and start < slot <= end:
                out.append(slot)
            day += timedelta(days=1)
        return out

    def next(self, after: datetime) -> datetime | None:
        return next(iter(self.between(after, after + timedelta(days=8))), None)


def key(slot: datetime) -> str:
    return slot.strftime("%Y-%m-%dT%H:%M")


@dataclass(frozen=True)
class Plan:
    trigger: str  # "scheduled", "catch-up", "manual" or "" when nothing is due
    slots: tuple[str, ...]


def plan(schedule: Schedule, *, since: datetime, done: set[str], now: datetime, manual: bool = False) -> Plan:
    owed = [s for s in schedule.between(max(since, now - LOOK_BACK), now) if key(s) not in done]
    keys = tuple(key(s) for s in owed)
    if manual:
        return Plan("manual", keys)
    if not owed:
        return Plan("", ())
    on_time = len(owed) == 1 and now - owed[0] <= ON_TIME
    return Plan("scheduled" if on_time else "catch-up", keys)
