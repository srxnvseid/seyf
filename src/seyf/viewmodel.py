"""Turns stored facts into the words and marks the screens show. No Qt in here."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .engine import friendly, vault_of
from .projects import Project, State
from .schedule import key, plan
from .vault import Snapshot

KIND_NAMES = {"supabase": "Supabase project", "postgres": "PostgreSQL database", "mysql": "MySQL or MariaDB database", "sqlite": "SQLite database",
              "d1": "Cloudflare D1 database", "demo": "Demo, made-up data"}

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def when(moment: datetime, now: datetime) -> str:
    day = moment.astimezone().date()
    gap = (day - now.date()).days
    clock = f"{moment.astimezone():%H:%M}"
    if gap == 0:
        return f"today at {clock}"
    if gap == -1:
        return f"yesterday at {clock}"
    if gap == 1:
        return f"tomorrow at {clock}"
    if 1 < gap < 7:
        return f"{DAYS[day.weekday()]} at {clock}"
    return f"{day.day} {day:%B}" + (f" {day.year}" if day.year != now.year else "") + f" at {clock}"


def size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB") or n >= 100 else f"{n:.1f} {unit}"
        n /= 1000
    raise AssertionError("unreachable")


def number(n: int) -> str:
    return f"{n:,}"


def plural(n: int, one: str, many: str) -> str:
    return f"{number(n)} {one if n == 1 else many}"


def _backup(snap: Snapshot, now: datetime) -> dict[str, Any]:
    c = snap.counts
    text = when(snap.created, now)
    return {
        "name": snap.name, "when": text[0].upper() + text[1:], "state": snap.state,
        "trigger": {"manual": "Started by you", "scheduled": "On schedule", "catch-up": "Caught up later"}[snap.trigger],
        "size": size(snap.bytes),
        "contents": ", ".join(plural(c[key], one, many) for key, one, many in (
            ("tables", "table", "tables"), ("rows", "row", "rows"), ("users", "user", "users"), ("files", "file", "files")) if key in c),
    }


def _covered(counts: dict[str, int]) -> list[dict[str, str]]:
    """What the newest backup holds."""
    rows = [{"icon": "database", "name": "Database",
             "value": f"{plural(counts['tables'], 'table', 'tables')}, {plural(counts['rows'], 'row', 'rows')}"}]
    if "users" in counts:
        rows.append({"icon": "users", "name": "Users", "value": f"{plural(counts['users'], 'account', 'accounts')}, passwords stay hashed"})
    if counts["files"]:
        rows.append({"icon": "file", "name": "Files", "value": plural(counts["files"], "file", "files")})
    if named := counts.get("links"):
        gone = counts["links_missing"]
        rows.append({"icon": "link", "name": "Files named in rows", "value":
                     f"{number(gone)} of {number(named)} were already gone from your storage" if gone else f"All {number(named)} are in the backup"})
    return rows


def _days(project: Project, state: State, good: list[Snapshot], now: datetime) -> list[dict[str, Any]]:
    """The last four weeks, one mark per day: made, missed, or nothing planned."""
    since = datetime.fromisoformat(project.since)
    done, schedule = set(state.data["done"]), project.schedule
    made = {s.created.astimezone().date() for s in good if s.state == "complete"}
    monday = now.date() - timedelta(days=now.weekday() + 21)
    out = []
    for i in range(28):
        day = monday + timedelta(days=i)
        slot = schedule.slot(day)
        label = f"{DAYS[day.weekday()]} {day.day} {day:%B}"
        if day in made:
            mark, text = "made", "backup made"
        elif slot and slot > now:
            mark, text = "planned", "planned"
        elif slot and slot > since and key(slot) not in done:
            mark, text = "missed", "missed"
        elif slot and slot > since:
            mark, text = "covered", "covered by a later backup"
        else:
            mark, text = "none", "nothing planned"
        out.append({"mark": mark, "label": f"{label}: {text}", "today": day == now.date()})
    return out


def _place(bucket) -> dict[str, str] | None:
    return {"endpoint": bucket.endpoint, "names": ", ".join(bucket.names)} if bucket else None


def describe(project: Project, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now().astimezone()
    state, problem, good, bad = State(project), "", [], []
    try:
        good, bad = vault_of(project).snapshots()
    except Exception as exc:
        problem = friendly(exc)
    newest = next((s for s in good if s.state == "complete"), None)
    last = state.data["runs"][-1] if state.data["runs"] else None
    owed = plan(project.schedule, since=datetime.fromisoformat(project.since), done=set(state.data["done"]), now=now)
    upcoming = project.schedule.next(now) if project.scheduled else None
    after = f"Next backup {when(upcoming, now)}." if upcoming else "No schedule is set. Backups are made only when you start one."
    made = f"The last good backup is from {when(newest.created, now)}." if newest else "There is no good backup yet."
    check = state.data["last_check"]

    if problem:
        status = ("bad", "Seyf can’t open the backup folder", problem)
    elif bad or (check and not check["ok"]):
        status = ("bad", "A backup is damaged", (bad or check["problems"])[0] + " Make a new backup now.")
    elif last and last["result"] == "failed":
        status = ("bad", "The last backup failed", f"{last['message']} {made}")
    elif last and last["result"] == "partial":
        status = ("warn", "The last backup is missing some files", f"{last['message']} The database itself is safe.")
    elif not newest:
        status = ("warn", "No backup yet", "Make the first one now. It copies everything, so it takes the longest.")
    elif state.data["losses"]:
        status = ("warn", "Data disappeared since an earlier backup",
                  "The new backup is fine, but some tables lost many rows. Until you decide, no old backup is deleted.")
    elif project.scheduled and owed.trigger == "catch-up":
        status = ("warn", "A backup is overdue", f"{made} Seyf makes the missed one as soon as this PC is online.")
    else:
        status = ("good", "Your data is backed up", f"Last backup {when(newest.created, now)}. {after}")

    counts = newest.counts if newest else {}
    copy = project.copy_to
    return {
        "id": project.id, "name": project.name, "demo": project.kind == "demo", "kind": project.kind,
        "about": KIND_NAMES.get(project.kind, ""),
        "status": dict(zip(("level", "title", "detail"), status)),
        "problems": last["problems"] if last and last["result"] == "partial" else [],
        "losses": state.data["losses"],
        "days": _days(project, state, good, now),
        "covered": _covered(counts) if counts else [],
        "places": [
            {"icon": "folder", "name": "This PC", "value": project.vault_path, "set": True},
            {"icon": "cloud", "name": "Cloud copy", "set": bool(copy),
             "value": f"{copy.names[0]}/{copy.prefix}" if copy else "Not set up. A fire or theft would take the only copy."},
        ],
        "backups": [_backup(s, now) for s in good],
        "checked": f"Last checked {when(datetime.fromisoformat(check['at']), now)}." if check else "Each backup is checked when it is made, then once a week.",
        "settings": {"days": project.days, "at": project.at, "scheduled": project.scheduled, "keep_days": project.keep_days,
                     "vault_path": project.vault_path, "pg_bin": project.pg_bin,
                     "supabase_url": project.supabase_url, **project.options,
                     "copy_to": _place(project.copy_to), "media": _place(project.media)},
    }
