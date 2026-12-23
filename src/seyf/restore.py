"""Loads a whole backup into a new, empty database, puts the files back and checks the result.

The order matters: refuse first, then the database, then the files, then what reacts to files,
then the comparison with what was written down when the backup was made.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

from .projects import Bucket
from .sources import SourceError
from .targets import Backup, Check, Progress, Target, compare, few
from .targets.files import BucketFiles, FileTarget, FolderFiles, SupabaseFiles
from .vault import Snapshot, Vault

log = logging.getLogger("seyf")
AT_ONCE = 8
ATTEMPTS = 3


@dataclass
class Restored:
    checks: list[Check]
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)


def families(kind: str) -> list[str]:
    """What a backup of this kind can be restored into, best first."""
    return {"supabase": ["supabase"], "postgres": ["postgres"], "mysql": ["mysql"], "sqlite": ["sqlite", "d1"],
            "d1": ["d1", "sqlite"], "demo": ["sqlite"]}.get(kind, [])


def inside(manifest: dict[str, Any]) -> dict[str, Any]:
    """What a person has to be asked before this backup can be restored."""
    buckets = list(dict.fromkeys(i["bucket"] for i in manifest["items"] if i["kind"] == "file"))
    if manifest.get("kind") == "supabase":  # its own buckets go to the new project
        own = {b["id"] for b in manifest["info"].get("buckets", [])}
        buckets = [b for b in buckets if b not in own]
    return {"into": families(manifest.get("kind", "")) if "shape" in manifest else [], "buckets": buckets,
            "server": manifest["info"].get("server", ""), "files": sum(i["kind"] == "file" and i["bucket"] in buckets for i in manifest["items"])}


def open_database(form: dict[str, Any], pg_bin: str = "") -> Target:
    """`form["into"]` is one of `families()`."""
    into = form["into"]
    if into in ("postgres", "supabase"):
        from .targets.postgres import PostgresTarget

        return PostgresTarget(form["db_url"], pg_bin)
    if into == "mysql":
        from .targets.mysql import MysqlTarget

        return MysqlTarget(form["db_url"])
    from .targets.sqlite import D1Target, SqliteTarget

    if into == "d1":
        return D1Target(form["account"], form["database"], form["d1_token"])
    return SqliteTarget(form["path"])


def open_files(form: dict[str, Any]) -> list[FileTarget]:
    """Where files go. The first that takes a bucket gets it."""
    found: list[FileTarget] = []
    if form.get("supabase_url") and form.get("service_key"):
        found.append(SupabaseFiles(form["supabase_url"], form["service_key"]))
    if b := form.get("bucket"):
        names = [n.strip() for n in b["names"].split(",") if n.strip()]
        found.append(BucketFiles(Bucket(b["endpoint"].strip(), b.get("region") or "auto", names), b["key_id"].strip(), b["secret"].strip()))
    if form.get("files_folder"):
        found.append(FolderFiles(form["files_folder"]))
    return found


def restore(vault: Vault, snap: Snapshot, identity: str, database: Target, places: list[FileTarget],
            progress: Progress, pg_bin: str = "") -> Restored:
    progress("Checking the backup", 0, 0)
    report = vault.verify(snap, progress=lambda d, t, _: progress("Checking the backup", d, t))
    if not report.ok:
        raise SourceError("This backup is damaged, so nothing was restored. " + " ".join(report.problems[:2]))
    backup = Backup(vault, identity, vault.read_manifest(snap, identity), pg_bin)
    if "shape" not in backup.manifest:
        raise SourceError("This backup was made by an early version of Seyf that did not write down enough to check a restore. "
                          "Take the data out instead.")
    try:
        progress("Looking at the new database", 0, 0)
        database.prepare(backup)
        jobs = _share_out(backup, places)
        database.load(backup, progress)
        lost = _put_files(backup, jobs, progress)
        progress("Checking the new database", 0, 0)
        database.finish(backup)
        checks = compare(backup.manifest, database.look(backup))
    finally:
        database.close()
    checks += _file_checks(backup, jobs, lost)
    notes = [*database.notes, *_address_notes(backup)]
    if skipped := len(backup.files) - len(jobs):
        notes.append(f"{skipped:,} files were not restored, because no place was chosen for them.")
    log.info("Restore finished: %s", ", ".join(f"{c.name} {'ok' if c.ok else 'NOT ok'}" for c in checks))
    return Restored(checks, notes)


def _share_out(backup: Backup, places: list[FileTarget]) -> list[tuple[FileTarget, dict[str, Any]]]:
    left = list(dict.fromkeys(f["bucket"] for f in backup.files))
    owner: dict[str, FileTarget] = {}
    for place in places:
        if isinstance(place, SupabaseFiles):
            place.prepare(backup, left)
        mine = [b for b in left if place.takes(b)]
        if not isinstance(place, SupabaseFiles) and mine:
            place.prepare(backup, mine)
        owner |= {b: place for b in mine}
        left = [b for b in left if b not in mine]
    return [(owner[f["bucket"]], f) for f in backup.files if f["bucket"] in owner]


def _put_files(backup: Backup, jobs, progress: Progress) -> list[str]:
    """Returns the files that did not arrive."""
    def put(place: FileTarget, item: dict[str, Any]) -> str:
        for attempt in range(ATTEMPTS):
            try:
                place.put(backup, item)
                return ""
            except FileExistsError:
                break
            except Exception as exc:
                log.warning("A file could not be put back (%s)", type(exc).__name__)
        return f"{item['bucket']}/{item['name']}"

    lost = []
    with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="file") as pool:
        running = [pool.submit(put, place, item) for place, item in jobs]
        for i, job in enumerate(as_completed(running), 1):
            lost += filter(None, [job.result()])
            progress("Putting the files back", i, len(jobs))
    return sorted(lost)


def _file_checks(backup: Backup, jobs, lost: list[str]) -> list[Check]:
    checks = []
    if jobs:
        checks.append(Check("Files", not lost, f"{len(lost):,} files did not arrive: {few(lost, 3)}." if lost else
                            f"All {len(jobs):,} files are in place."))
    links = backup.manifest.get("links", [])
    if links and jobs:
        named, gone = sum(f["names"] for f in links), sum(f["missing"] for f in links)
        checks.append(Check("Links between rows and files", True,
                            f"All {named:,} files that rows name are in this backup." if not gone else
                            f"{gone:,} of {named:,} files that rows name were already gone when the backup was made: "
                            f"{few([e for f in links for e in f['examples']], 3)}."))
    return checks


def _address_notes(backup: Backup) -> list[str]:
    """Rows with full web addresses still point to the old place."""
    return [f"{f['column']} holds full web addresses at {f['host']}. If the files are served from a new address, "
            "change them there." for f in backup.manifest.get("links", []) if f["host"]]
