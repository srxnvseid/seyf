"""Runs a backup from start to finish."""
from __future__ import annotations

import logging
import time
from collections import Counter, deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import httpx

from . import crypto, guard, links
from .files import Busy, ProcessLock, write_atomic
from .howto import steps
from .projects import Project, State
from .remote import Remote
from .rows import chunks, pg_script, rows_of
from .schedule import plan
from .sources import Gone, Item, Source, SourceError, open_source
from .vault import Report, Snapshot, StoredObject, Vault

log = logging.getLogger("seyf")
RECHECK_EVERY = timedelta(days=7)
FILE_ATTEMPTS = 3
AT_ONCE = 8  # files copied at the same time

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


class _Copy:
    """Collects what a source yields. Files are fetched several at a time, everything else in order."""

    def __init__(self, vault: Vault, state: State, progress: Progress):
        self.vault, self.state, self.progress = vault, state, progress
        self.objects: list[StoredObject] = []
        self.entries: list[dict] = []
        self.problems: list[str] = []
        self.reasons: Counter[tuple[str, str]] = Counter()
        self.used: set[str] = set()
        self.fresh: set[str] = set()
        self.files: list[tuple[str, str]] = []  # every file the source has, copied or not
        self._waiting: deque[tuple[Item, str, Future]] = deque()

    def run(self, items) -> None:
        with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="file") as pool:
            try:
                for item in items:
                    if item.kind != "file":
                        self.progress("Copying the users" if item.kind == "auth" else "Copying the database", 0, 0)
                        self._add(item, "", _store(self.vault, item))  # without the database there is no backup
                        continue
                    self.progress("Copying files", len(self.files), 0)
                    mark = self.vault.fingerprint(*item.version) if item.version else ""
                    known = self.state.catalog.get(mark)
                    if known and self.vault.object_path(known["id"]).exists():
                        item.meta.update(known.get("meta", {}))
                        self._add(item, mark, StoredObject(known["id"], known["size"], known["sha256"], known["plain_size"], False))
                        continue
                    self._waiting.append((item, mark, pool.submit(_store_file, self.vault, item)))
                    if len(self._waiting) >= AT_ONCE * 2:
                        self._finish_one()
                while self._waiting:
                    self._finish_one()
            except BaseException:
                pool.shutdown(wait=True, cancel_futures=True)
                raise

    def _finish_one(self) -> None:
        item, mark, job = self._waiting.popleft()
        try:
            self._add(item, mark, job.result())
        except Gone:
            return
        except Exception as exc:
            log.error("A file could not be copied: %s", type(exc).__name__)
            self.files.append((item.bucket, item.name))
            self.problems.append(f"{item.bucket}/{item.name}: {friendly(exc)}")
            self.reasons[item.bucket, friendly(exc)] += 1

    def _add(self, item: Item, mark: str, stored: StoredObject) -> None:
        if stored.new:
            self.fresh.add(stored.id)
        if mark:
            self.used.add(mark)
            self.state.catalog[mark] = {"id": stored.id, "size": stored.size, "sha256": stored.sha256,
                                        "plain_size": stored.plain_size, "meta": item.meta}
        self.objects.append(stored)
        self.entries.append({"kind": item.kind, "name": item.name, "bucket": item.bucket, "object": stored.id,
                             "size": stored.plain_size, "meta": item.meta})
        if item.kind == "file":
            self.files.append((item.bucket, item.name))


def copy_from(source: Source, kind: str, vault: Vault, state: State, trigger: str, now: datetime, progress: Progress,
              ) -> tuple[Snapshot, set[str], list[str]]:
    """One backup: everything the source has, the check of the links, and the signed list of contents."""
    copy = _Copy(vault, state, progress)
    try:
        copy.run(source.items())
    finally:
        source.close()
    progress("Checking that rows and files belong together", 0, 0)
    found = source.links.check(copy.files, state.data["links"]) if copy.files or state.data["links"] else []
    counts = {**source.counts, "files": sum(e["kind"] == "file" for e in copy.entries),
              "links": sum(f["names"] for f in found), "links_missing": sum(f["missing"] for f in found)}
    snap = vault.commit(
        created=now, state="partial" if copy.problems else "complete", trigger=trigger, counts=counts,
        manifest={"items": copy.entries, "kind": kind, "info": source.info, "counts": counts,
                  "tables": source.tables, "estimated": source.estimated, "shape": source.shape, "links": found,
                  "missing": copy.problems},
        objects=copy.objects)
    buckets: dict[str, int] = {}
    for bucket, _ in copy.files:
        buckets[bucket] = buckets.get(bucket, 0) + 1
    before = state.data
    before["losses"] = guard.losses(before["tables"], source.tables) + guard.losses(before["buckets"], buckets, "files")
    before |= {"tables_now": source.tables, "buckets_now": buckets, "links": [links.key(f) for f in found]}
    if not before["losses"]:  # otherwise keep comparing with the last good state
        before |= {"tables": source.tables, "buckets": buckets}
    state.save_catalog(copy.used)
    # the names of the files are only in the encrypted list, because this is saved readable on the PC
    return snap, copy.fresh, [f"{bucket}: {n} {'file' if n == 1 else 'files'}. {why}" for (bucket, why), n in copy.reasons.items()]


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
            snap, fresh, problems = copy_from(open_source(project), project.kind, vault, state, due.trigger, now, progress)
        report = vault.verify(snap, only=fresh, progress=lambda d, t, _: progress("Checking the backup", d, t))
        if not report.ok:
            raise SourceError("The backup did not pass its check: " + " ".join(report.problems[:3]))
        run["waiting_for_upload"] = bool(project.copy_to) and not problems
        remote = Remote(project) if project.copy_to else None
        if remote:
            remote.upload(vault, snap, lambda d, t, _: progress("Copying to the cloud", d, t))
        if problems:
            outcome = Outcome("partial", "Some files could not be copied.", snap, problems)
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
        state.data |= {"losses": [], "tables": state.data.get("tables_now", {}), "buckets": state.data.get("buckets_now", {})}
        state.save()


def _retry_from(run: dict) -> datetime:
    """Windows wakes Seyf every half hour; do not hammer a project that keeps failing."""
    wait = {"failed": timedelta(hours=1), "partial": timedelta(hours=12)}.get(run["result"], timedelta())
    return datetime.fromisoformat(run["finished"]) + wait


def friendly(exc: Exception) -> str:
    if isinstance(exc, (SourceError, crypto.CryptoError)) or type(exc).__name__ == "VaultError":
        return str(exc)
    if isinstance(exc, httpx.HTTPError):
        return "The connection broke off. Seyf will try again by itself."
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
    """Decrypt everything, read every row of the database and compare the numbers with the original."""
    manifest = vault.read_manifest(snap, identity)
    problems, items = [], manifest["items"]
    for i, item in enumerate(items, 1):
        try:
            if item["kind"] in ("database", "auth") and (pg_restore or item["meta"].get("format", "postgres") != "postgres"):
                _read_rows(vault, item, identity, pg_restore, manifest)
            else:
                vault.decrypt_item(item, _Discard(), identity)
        except (crypto.CryptoError, SourceError, OSError, ValueError) as exc:
            problems.append(f"{item['name']}: {exc}")
        progress("Opening every file", i, len(items))
    return Report(len(items), problems)


def _read_rows(vault: Vault, item: dict, identity: str, pg_restore: str, manifest: dict) -> None:
    if item["kind"] == "auth" or "tables" not in manifest:  # users are copied without their sessions, so numbers differ
        with pg_script(vault, item, identity, pg_restore) as script:
            for _ in chunks(script):
                pass
        return
    found: dict[str, int] = {}
    for table, _ in rows_of(vault, item, identity, pg_restore):
        found[table] = found.get(table, 0) + 1
    for table, rows in manifest["tables"].items():
        if table not in manifest["estimated"] and table != "auth.users" and found.get(table, 0) != rows:
            raise SourceError(f"{table} has {found.get(table, 0):,} rows in the backup and had {rows:,} in the database.")


def export(vault: Vault, snap: Snapshot, identity: str, dest: Path, progress: Progress) -> Path:
    out = vault.export(snap, identity, dest, lambda d, t, _: progress("Decrypting", d, t))
    write_atomic(out / "HOW-TO-RESTORE.txt", steps(vault.read_manifest(snap, identity)).encode())
    return out
