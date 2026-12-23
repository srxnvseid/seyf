"""Runs a backup from start to finish."""
from __future__ import annotations

import logging
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import httpx

from . import crypto, guard
from .files import Busy, ProcessLock, write_atomic
from .projects import Project, State
from .remote import Remote
from .schedule import plan
from .sources import Gone, Item, SourceError, open_source
from .vault import Report, Snapshot, StoredObject, Vault

log = logging.getLogger("seyf")
RECHECK_EVERY = timedelta(days=7)
FILE_ATTEMPTS = 3

# (step, done, total): total 0 means "not known yet"
Progress = Callable[[str, int, int], None]


@dataclass
class Outcome:
    result: str  # "complete", "partial", "failed", "nothing-due" or "busy"
    message: str = ""
    snapshot: Snapshot | None = None
    problems: list[str] = field(default_factory=list)
    losses: list[str] = field(default_factory=list)


def vault_of(project: Project) -> Vault:
    key = project.secrets.get("mac_key")
    if not key:
        raise SourceError("The keys of this project are not on this PC. Set the project up again to add them.")
    return Vault(Path(project.vault_path), bytes.fromhex(key), project.recipient)


def _store(vault: Vault, item: Item) -> StoredObject:
    """Copy one item. It is kept only after its source closed without an error."""
    staged = None
    try:
        with item.open() as src:
            staged = vault.stage(src)
        got = staged[1].plain_size
        if item.size is not None and got != item.size:
            raise SourceError(f"{item.name} arrived incomplete ({got} of {item.size} bytes).")
        if item.kind in ("database", "auth") and got == 0:
            raise SourceError(f"{item.name} came back empty.")
        return vault.keep(staged)
    except BaseException:
        if staged:
            staged[0].unlink(missing_ok=True)
        raise


def _store_file(vault: Vault, item: Item) -> StoredObject:
    for attempt in range(1, FILE_ATTEMPTS + 1):
        try:
            return _store(vault, item)
        except Gone:
            raise
        except Exception:
            if attempt == FILE_ATTEMPTS:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def _copy(project: Project, vault: Vault, state: State, trigger: str, now: datetime, progress: Progress,
          ) -> tuple[Snapshot, set[str], list[str]]:
    source = open_source(project)
    objects, entries, problems, used, fresh = [], [], [], set(), set()
    files = 0
    try:
        for item in source.items():
            label = {"database": "Copying the database", "auth": "Copying the users",
                     "sql": "Copying the database"}.get(item.kind, "Copying files")
            progress(label, files, 0)
            mark = vault.fingerprint(*item.version) if item.version else ""
            known = state.catalog.get(mark)
            if known and vault.object_path(known["id"]).exists():
                stored = StoredObject(**known, new=False)
            else:
                try:
                    stored = _store_file(vault, item) if item.kind == "file" else _store(vault, item)
                except Gone:
                    continue
                except Exception as exc:
                    if item.kind != "file":  # without the database there is no backup
                        raise
                    log.error("%s/%s: %s", item.bucket, item.name, exc)
                    problems.append(f"{item.bucket}/{item.name}: {exc}")
                    continue
                if stored.new:
                    fresh.add(stored.id)
            if mark:
                used.add(mark)
                state.catalog[mark] = {"id": stored.id, "size": stored.size, "sha256": stored.sha256,
                                       "plain_size": stored.plain_size}
            objects.append(stored)
            entries.append({"kind": item.kind, "name": item.name, "bucket": item.bucket, "object": stored.id,
                            "size": stored.plain_size, "meta": item.meta})
            files += item.kind == "file"
        snap = vault.commit(
            created=now, state="partial" if problems else "complete", trigger=trigger,
            counts={**source.counts, "files": files},
            manifest={"items": entries, "info": source.info, "counts": source.counts, "missing": problems},
            objects=objects)
        state.data["losses"] = guard.losses(state.data["tables"], source.tables)
        state.data["tables_now"] = source.tables
        if not state.data["losses"]:  # otherwise keep comparing with the last good state
            state.data["tables"] = source.tables
    finally:
        source.close()
    state.save_catalog(used)
    return snap, fresh, problems


def run_backup(project: Project, *, manual: bool = False, progress: Progress | None = None) -> Outcome:
    """Make a backup if one is due, or at once when manual."""
    progress = progress or (lambda *_: None)
    try:
        with ProcessLock(project.folder / "run.lock"):
            return _run(project, manual, progress)
    except Busy as exc:
        return Outcome("busy", str(exc))


def _run(project: Project, manual: bool, progress: Progress) -> Outcome:
    now = datetime.now().astimezone().replace(microsecond=0)
    state = State(project)
    due = plan(project.schedule, since=datetime.fromisoformat(project.since), done=set(state.data["done"]), now=now,
               manual=manual)
    last = state.data["runs"][-1] if state.data["runs"] else None
    if not due.trigger or (not manual and last and now < _retry_from(last)):
        return Outcome("nothing-due")
    log.info("%s backup of %s started", due.trigger, project.name)
    run = {"started": now.isoformat(), "trigger": due.trigger, "result": "failed", "message": ""}
    snap = None
    try:
        progress("Connecting", 0, 0)
        vault = vault_of(project)
        vault.clear_leftovers()
        if not manual and last and last.get("waiting_for_upload"):
            # Only the cloud copy failed. Finish that one instead of copying the database again.
            snap, fresh, problems = vault.read_index(last["snapshot"]), set(), []
        else:
            snap, fresh, problems = _copy(project, vault, state, due.trigger, now, progress)
        report = vault.verify(snap, only=fresh, progress=lambda d, t, _: progress("Checking the backup", d, t))
        if not report.ok:
            raise SourceError("The backup did not pass its check: " + " ".join(report.problems[:3]))
        run["waiting_for_upload"] = bool(project.copy_to) and not problems
        remote = Remote(project) if project.copy_to else None
        if remote:
            remote.upload(vault, snap, lambda d, t, _: progress("Copying to the cloud", d, t))
        if problems:
            outcome = Outcome("partial", f"{len(problems)} files could not be copied.", snap, problems)
        else:
            state.data["done"] = [*state.data["done"], *due.slots]
            run["waiting_for_upload"] = False
            if state.data["last_check"] and not state.data["last_check"]["ok"]:
                state.data["last_check"] = None  # the damaged files were just copied again
            outcome = Outcome("complete", "", snap, losses=state.data["losses"])
            if not outcome.losses:  # the old backups may be the only place where the lost rows still are
                progress("Removing old backups", 0, 0)
                try:
                    gone = vault.prune(project.keep_days, now)
                    if remote and any(gone):
                        remote.forget(*gone)
                except Exception:  # the backup itself is fine; old files are tried again next time
                    log.exception("Old backups could not be removed")
    except Exception as exc:
        log.exception("Backup failed")
        outcome = Outcome("failed", friendly(exc), snap)
    run |= {"result": outcome.result, "message": outcome.message, "problems": outcome.problems[:20],
            "snapshot": snap.name if snap else "", "finished": datetime.now().astimezone().isoformat()}
    state.data["runs"].append(run)
    state.save()
    log.info("Backup of %s: %s %s", project.name, outcome.result, outcome.message)
    return outcome


def accept_losses(project: Project) -> None:
    """The owner says the missing rows were removed on purpose. Old backups may expire again."""
    with ProcessLock(project.folder / "run.lock"):
        state = State(project)
        state.data |= {"losses": [], "tables": state.data.get("tables_now", {})}
        state.save()


def _retry_from(run: dict) -> datetime:
    """Windows wakes Seyf every half hour; do not hammer a project that keeps failing."""
    wait = {"failed": timedelta(hours=1), "partial": timedelta(hours=12)}.get(run["result"], timedelta())
    return datetime.fromisoformat(run["finished"]) + wait


def friendly(exc: Exception) -> str:
    if isinstance(exc, (SourceError, crypto.CryptoError)) or type(exc).__name__ == "VaultError":
        return str(exc)
    if isinstance(exc, httpx.HTTPError):
        return "The connection to Supabase broke off. Seyf will try again by itself."
    if isinstance(exc, OSError) and exc.errno == 28:
        return "The disk is full. Free some space or choose another folder."
    return f"Something unexpected went wrong ({type(exc).__name__}). The log has the details."


# ------------------------------------------------------------------ checks and taking data out

def recheck_if_due(project: Project) -> Report | None:
    """Re-read the newest backup once a week, to notice a failing disk before it matters."""
    state = State(project)
    last = (state.data["last_check"] or {}).get("at")
    if last and datetime.now().astimezone() - datetime.fromisoformat(last) < RECHECK_EVERY:
        return None
    return check_newest(project)


def check_newest(project: Project, progress: Progress | None = None) -> Report | None:
    with ProcessLock(project.folder / "run.lock"):
        vault = vault_of(project)
        good, bad = vault.snapshots()
        if not good and not bad:
            return None
        report = vault.verify(good[0], progress=lambda d, t, _: progress and progress("Checking the backup", d, t)) \
            if good else Report(0, [])
        report.problems += bad
        state = State(project)
        if report.damaged:
            # Forget damaged files, so the next backup copies them again instead of reusing them.
            for object_id in report.damaged:
                path = vault.object_path(object_id)
                if path.exists():
                    path.replace(path.with_suffix(".damaged"))
            state.save_catalog({k for k, v in state.catalog.items() if v["id"] not in report.damaged})
        state.data["last_check"] = {"at": datetime.now().astimezone().isoformat(), "ok": report.ok,
                                    "problems": report.problems[:20]}
        state.save()
        return report


class _Discard:
    def write(self, data: bytes) -> int:
        return len(data)


def deep_check(vault: Vault, snap: Snapshot, identity: str, pg_restore: str, progress: Progress) -> Report:
    """Decrypt everything, and let pg_restore read both dumps to the end. No database needed."""
    problems, items = [], vault.read_manifest(snap, identity)["items"]
    for i, item in enumerate(items, 1):
        try:
            if item["kind"] in ("database", "auth") and pg_restore:
                _read_dump(vault, item, identity, pg_restore)
            else:
                vault.decrypt_item(item, _Discard(), identity)
        except (crypto.CryptoError, SourceError, OSError) as exc:
            problems.append(f"{item['name']}: {exc}")
        progress("Opening every file", i, len(items))
    return Report(len(items), problems)


def _read_dump(vault: Vault, item: dict, identity: str, pg_restore: str) -> None:
    proc = subprocess.Popen([pg_restore, "--file=-"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    failure = None
    try:
        vault.decrypt_item(item, proc.stdin, identity)
    except crypto.CryptoError as exc:
        failure = exc
    try:
        proc.stdin.close()
    except OSError:
        pass
    errors = proc.stderr.read().decode(errors="replace").strip()
    proc.stderr.close()
    if proc.wait():
        raise SourceError(f"PostgreSQL cannot read it: {errors[-300:]}")
    if failure:
        raise failure


RESTORE_STEPS = """\
This folder is NOT encrypted. Delete it when you are done.

What is inside
  database.dump    your tables, data, functions and policies
  auth.dump        your users with their password hashes (no sessions)
  extensions.sql   run first
  after.sql        run last
  cron.sql         optional; the jobs start at once
  files/           Storage files, one folder per bucket

How to put it into a NEW, EMPTY Supabase project
Seyf does not automate this yet. The steps were tested with a small database on plain
PostgreSQL 17, not yet on a hosted Supabase project. Never use them on your live project.

  1. In the new project open Connect and copy the Session pooler address. In PowerShell:
       $db = "postgresql://..."
  2. psql $db -f extensions.sql
  3. pg_restore --no-owner -f auth.sql auth.dump
     psql $db -v ON_ERROR_STOP=1 -1 -c "SET session_replication_role = replica" -f auth.sql
  4. pg_restore --no-owner -f database.sql database.dump
     psql $db -c "SET session_replication_role = replica" -f database.sql
     The message 'schema "public" already exists' is expected.
  5. psql $db -f after.sql
  6. Create the buckets again and upload the folders in files/.
  7. Delete auth.sql, database.sql and this folder.

Not in any backup: Edge Functions, their secrets, Vault secrets and dashboard settings.
"""


def export(vault: Vault, snap: Snapshot, identity: str, dest: Path, progress: Progress) -> Path:
    out = vault.export(snap, identity, dest, lambda d, t, _: progress("Decrypting", d, t))
    write_atomic(out / "HOW-TO-RESTORE.txt", RESTORE_STEPS.encode())
    return out
