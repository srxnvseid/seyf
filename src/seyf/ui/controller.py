"""The bridge between the screens and the engine. Slow work runs in a thread."""
from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, time
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from .. import __version__, crypto, engine, person, updates, winsched
from ..envfile import setup_form
from ..files import app_home, read_json, write_atomic, write_json
from ..projects import Bucket, Project, load_projects, new_project_id, save_project
from ..remote import Remote
from ..sources import SourceError
from ..sources.supabase import INCLUDED_TOOLS, SupabaseSource, find_pg_tool
from ..vault import Vault
from ..viewmodel import _backup, describe

log = logging.getLogger("seyf")
LOCK_AFTER_MS = 10 * 60 * 1000
DEMO_PASSPHRASE = "demo passphrase"


def _region(endpoint: str) -> str:
    """Amazon and Backblaze name the region in the address. R2 wants "auto"."""
    found = re.search(r"//(?:[\w-]+\.)?s3[.-]([a-z]{2}-[a-z0-9-]+)\.", endpoint)
    return found[1] if found else "auto"


def _local(url: str) -> Path:
    return Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)


class Controller(QObject):
    viewChanged = Signal()
    busyChanged = Signal()
    unlockedChanged = Signal()
    finished = Signal(str, str)  # title, text
    said = Signal(str, str)  # "good" or "bad", text
    tested = Signal(bool, str)
    copyTested = Signal(bool, str)
    setUp = Signal()
    updatesChanged = Signal()
    _checked = Signal(object, str)
    _done = Signal(object, object, object)
    _progress = Signal(str, int, int)

    def __init__(self, demo: bool = False):
        super().__init__()
        self._demo = demo
        self._project: Project | None = None
        self._view: dict[str, Any] = {}
        self._busy, self._step, self._at, self._of = "", "", 0, 0
        self._identity = ""  # the secret key, only while the vault is unlocked
        self._found: dict[str, Any] | None = None  # one person's data, only while unlocked
        self._new_identity = ""  # during setup, until the vault exists
        self._open_vault: Vault | None = None
        self._snaps: dict[str, Any] = {}
        self._done.connect(self._on_done)
        self._progress.connect(self._on_progress)
        self._releases: list[updates.Release] = []
        self._update_text, self._checking = "", False
        self._checked.connect(self._on_checked)
        self._lock_timer = QTimer(self, singleShot=True, interval=LOCK_AFTER_MS)
        self._lock_timer.timeout.connect(self.lock)
        if demo:
            self._make_demo()
        projects = load_projects()
        self._project = projects[0] if projects else None
        self.refresh()
        if any(p.scheduled for p in projects) and winsched.available() and not demo and not winsched.installed():
            self._apply_schedule()  # Seyf was installed again, or the task was lost
        self._refresh_timer = QTimer(self, interval=30_000)  # scheduled runs happen in another process
        self._refresh_timer.timeout.connect(self.refresh)
        self._refresh_timer.start()
        self._update_timer = QTimer(self, interval=24 * 60 * 60 * 1000)
        self._update_timer.timeout.connect(self._look_for_updates)
        self._update_timer.start()
        QTimer.singleShot(3000, self._look_for_updates)

    # ------------------------------------------------------------ what the screens read

    view = Property("QVariantMap", lambda self: self._view, notify=viewChanged)
    demo = Property(bool, lambda self: self._demo, constant=True)
    hasProject = Property(bool, lambda self: self._project is not None, notify=viewChanged)
    projects = Property("QVariantList", lambda self: [{"id": p.id, "name": p.name} for p in load_projects()], notify=viewChanged)
    busy = Property(str, lambda self: self._busy, notify=busyChanged)
    step = Property(str, lambda self: self._step, notify=busyChanged)
    at = Property(int, lambda self: self._at, notify=busyChanged)
    of = Property(int, lambda self: self._of, notify=busyChanged)
    unlocked = Property(bool, lambda self: bool(self._identity), notify=unlockedChanged)
    openBackups = Property("QVariantList", lambda self: self._open_list(), notify=unlockedChanged)
    person = Property(str, lambda self: person.summary(self._found) if self._found else "", notify=unlockedChanged)
    defaultFolder = Property(str, lambda self: str(Path.home() / "Seyf backups"), constant=True)
    version = Property(str, lambda self: __version__, constant=True)
    toolsIncluded = Property(bool, lambda self: bool(INCLUDED_TOOLS) and self.pgDump.startswith(INCLUDED_TOOLS), notify=viewChanged)
    pgDump = Property(str, lambda self: find_pg_tool("pg_dump", self._project.pg_bin if self._project else ""), notify=viewChanged)

    def _open_list(self) -> list[dict[str, Any]]:
        now = datetime.now().astimezone()
        return [_backup(s, now) for s in self._snaps.values()]

    # ------------------------------------------------------------ background work

    def _work(self, name: str, job: Callable[[], Any], then: Callable[[Any], None],
              failed: Callable[[str], None] | None = None) -> None:
        if self._busy:
            return
        self._busy, self._step, self._at, self._of = name, "", 0, 0
        self.busyChanged.emit()

        def run() -> None:
            try:
                self._done.emit(then, job(), None)
            except Exception as exc:
                if not isinstance(exc, (SourceError, crypto.CryptoError)):
                    log.exception("%s failed", name)
                self._done.emit(failed or (lambda text: self.said.emit("bad", text)), None, engine.friendly(exc))

        threading.Thread(target=run, daemon=True, name=name).start()

    def _on_done(self, then, result, error) -> None:
        self._busy = ""
        self.busyChanged.emit()
        then(error if error is not None else result)
        self.refresh()

    def _on_progress(self, step: str, at: int, of: int) -> None:
        self._step, self._at, self._of = step, at, of
        self.busyChanged.emit()

    @Slot()
    def refresh(self) -> None:
        self._view = describe(self._project) if self._project else {}
        self.viewChanged.emit()

    @Slot(str)
    def selectProject(self, project_id: str) -> None:
        self.lock()
        self._project = next((p for p in load_projects() if p.id == project_id), self._project)
        self.refresh()

    # ------------------------------------------------------------ updates

    def _update_choices(self) -> dict[str, Any]:
        return {"check": True, "skip": ""} | read_json(app_home() / "updates.json", {})

    updates = Property("QVariantMap", lambda self: updates.summary(self._releases, self._update_choices()["skip"]) | {
        "check": self._update_choices()["check"], "text": self._update_text, "checking": self._checking,
        "canInstall": updates.can_install()}, notify=updatesChanged)

    def _look_for_updates(self) -> None:
        if not self._demo and updates.can_install() and self._update_choices()["check"]:
            self.checkUpdates()

    @Slot()
    def checkUpdates(self) -> None:
        if self._checking or self._demo:
            return
        self._checking = True
        self.updatesChanged.emit()

        def run() -> None:
            try:
                self._checked.emit(updates.fetch(), "")
            except SourceError as exc:
                self._checked.emit(None, str(exc))

        threading.Thread(target=run, daemon=True, name="updates").start()

    def _on_checked(self, releases, problem: str) -> None:
        self._checking = False
        if releases is not None:
            self._releases = releases
        newest = updates.summary(self._releases, "")["newest"]
        self._update_text = problem or (f"Version {newest} is available." if newest else "You have the newest version.")
        self.updatesChanged.emit()

    @Slot(bool)
    def setUpdateCheck(self, on: bool) -> None:
        write_json(app_home() / "updates.json", self._update_choices() | {"check": on})
        self.updatesChanged.emit()

    @Slot(str)
    def installVersion(self, version: str) -> None:
        release = next((r for r in self._releases if r.version == version), None)
        if not release or not updates.can_install():
            return

        def then(installer: Path) -> None:
            try:
                updates.start_installer(installer)
            except (SourceError, OSError) as exc:
                self.said.emit("bad", engine.friendly(exc))
                return
            if updates.number(version) < updates.number(__version__):  # do not offer it again at once
                write_json(app_home() / "updates.json", self._update_choices() | {"skip": self._releases[0].version})
            QGuiApplication.quit()

        self._work("update", lambda: updates.download(release, self._progress.emit), then)

    @Slot()
    def showReleases(self) -> None:
        QDesktopServices.openUrl(QUrl(updates.PAGE))

    # ------------------------------------------------------------ backup and check

    @Slot()
    def backUp(self) -> None:
        project = self._project
        if not project:
            return

        def then(outcome: engine.Outcome) -> None:
            if outcome.losses:
                self.finished.emit("Data disappeared", outcome.losses[0])
            elif outcome.result == "complete":
                self.finished.emit("Backup made", f"{project.name} is backed up.")
            else:
                self.finished.emit("Backup problem", outcome.message)
                if outcome.result == "busy":
                    self.said.emit("bad", outcome.message)

        self._work("backup", lambda: engine.run_backup(project, manual=True, progress=self._progress.emit), then)

    @Slot()
    def checkFiles(self) -> None:
        def then(report) -> None:
            if report is None:
                self.said.emit("bad", "There is no backup to check yet.")
            elif report.ok:
                self.said.emit("good", f"All {report.checked} files are present and unchanged.")
            else:
                self.said.emit("bad", " ".join(report.problems[:3]))

        self._work("check", lambda: engine.check_newest(self._project, self._progress.emit), then)

    @Slot()
    def acceptLosses(self) -> None:
        self._work("accept", lambda: engine.accept_losses(self._project),
                   lambda _: self.said.emit("good", "Noted. Old backups are removed on schedule again."))

    # ------------------------------------------------------------ setup

    @Slot(str, result="QVariantMap")
    def readEnv(self, url: str) -> dict[str, Any]:
        try:
            found = setup_form(_local(url))
        except (OSError, UnicodeDecodeError):
            self.said.emit("bad", "That file could not be read.")
            return {}
        if not any(found.values()):
            self.said.emit("bad", "No Supabase settings were found in that file.")
        return found

    def _fill(self, project: Project, form: dict[str, Any]) -> None:
        """Copy form fields onto a project. Secrets go to the credential store, blank ones are left alone."""
        if "at" in form:
            time.fromisoformat(form["at"].strip())  # before anything changes: a bad time must not stay behind
        for name in ("name", "supabase_url", "pg_bin", "at"):
            if name in form:
                setattr(project, name, form[name].strip())
        for name in ("days", "keep_days", "scheduled"):
            if name in form:
                setattr(project, name, [int(d) for d in form[name]] if name == "days" else form[name])
        for field, prefix in (("copy_to", "copy"), ("media", "media")):
            if field in form:
                b = form[field]
                names = [n.strip() for n in b.get("names", "").split(",") if n.strip()]
                setattr(project, field, Bucket(b["endpoint"].strip(), _region(b["endpoint"]), names, b.get("prefix") or "seyf")
                        if names else None)
                for part in ("key_id", "secret"):
                    if not names:
                        project.secrets.remove(f"{prefix}_{part}")
                    elif b.get(part, "").strip():
                        project.secrets.set(f"{prefix}_{part}", b[part].strip())
        for name in ("service_key", "db_url"):
            if form.get(name, "").strip():
                project.secrets.set(name, form[name].strip())

    @Slot("QVariantMap")
    def testConnection(self, form: dict[str, Any]) -> None:
        class Unsaved:
            """Looks like a project, keeps the typed secrets in memory only."""
            supabase_url, pg_bin, media = form["supabase_url"].strip(), form.get("pg_bin", ""), None
            secrets = type("Typed", (), {"get": staticmethod(lambda name: form.get(name, "").strip())})

        def job() -> str:
            source = SupabaseSource(Unsaved)
            try:
                found = source.check()
            finally:
                source.close()
            return f"Connected: {found['database']}, {found['storage']}."

        self._work("test", job, lambda text: self.tested.emit(True, text), lambda text: self.tested.emit(False, text))

    @Slot("QVariantMap")
    def testCopy(self, form: dict[str, Any]) -> None:
        saved = self._project.secrets if self._project else None

        class Unsaved:
            copy_to = Bucket(form["endpoint"].strip(), _region(form["endpoint"]), [form["names"].strip()], form.get("prefix") or "seyf")
            secrets = type("Typed", (), {"get": staticmethod(
                lambda name: form.get(name.removeprefix("copy_"), "").strip() or (saved.get(name) if saved else ""))})

        self._work("test", lambda: Remote(Unsaved).check(), lambda _: self.copyTested.emit(True, "The bucket works."),
                   lambda text: self.copyTested.emit(False, text))

    @Slot(result=str)
    def newRecoveryKey(self) -> str:
        self._new_identity = crypto.new_identity()
        return self._new_identity

    @Slot(str)
    def saveRecoveryKey(self, url: str) -> None:
        text = ("Seyf recovery key\n\n" + self._new_identity + "\n\nThis key opens your backups without the passphrase.\n"
                "Keep it away from the PC and from the backups: on paper or in a password manager.\n")
        write_atomic(_local(url), text.encode())
        self.said.emit("good", "Saved. Move this file off this PC.")

    @Slot("QVariantMap")
    def finishSetup(self, form: dict[str, Any]) -> None:
        identity = self._new_identity

        def job() -> Project:
            project = Project(new_project_id(form["name"]), form["name"].strip(), str(_local(form["vault_path"])),
                              recipient=crypto.recipient_of(identity))
            Vault.create(Path(project.vault_path), identity, form["passphrase"])
            project.secrets.set("mac_key", crypto.mac_key_of(identity).hex())
            self._fill(project, form)
            save_project(project)
            return project

        def then(project: Project) -> None:
            self._project, self._new_identity = project, ""
            self._apply_schedule()
            self.refresh()
            self.setUp.emit()

        self._work("setup", job, then)

    @Slot("QVariantMap", result=str)
    def saveSettings(self, form: dict[str, Any]) -> str:
        try:
            self._fill(self._project, form)
        except (ValueError, KeyError):
            return "Write the time as hours and minutes, for example 02:00."
        save_project(self._project)
        error = self._apply_schedule()
        self.refresh()
        return error

    def _apply_schedule(self) -> str:
        if self._demo or not winsched.available():
            return ""
        try:
            winsched.install() if any(p.scheduled for p in load_projects()) else winsched.remove()
            return ""
        except (RuntimeError, OSError) as exc:
            log.error("%s", exc)
            self.said.emit("bad", str(exc))
            return str(exc)

    # ------------------------------------------------------------ unlock and take data out

    @Slot(str, str)
    def unlock(self, folder: str, secret: str) -> None:
        root = _local(folder) if folder else Path(self._project.vault_path)

        def job():
            identity = Vault.unlock(root, secret)
            vault = Vault(root, crypto.mac_key_of(identity))
            return identity, vault, vault.snapshots()

        def then(result) -> None:
            self._identity, self._open_vault, (good, bad) = result
            self._snaps = {s.name: s for s in good}
            self._lock_timer.start()
            self.unlockedChanged.emit()
            if bad:
                self.said.emit("bad", bad[0])

        self._work("unlock", job, then)

    @Slot()
    def lock(self) -> None:
        if self._busy in ("open", "export", "person"):
            self._lock_timer.start()
            return
        self._identity, self._open_vault, self._snaps, self._found = "", None, {}, None
        self.unlockedChanged.emit()

    @Slot(str)
    def openEverything(self, name: str) -> None:
        vault, identity, snap = self._open_vault, self._identity, self._snaps[name]
        tool = "" if self._demo else find_pg_tool("pg_restore", self._project.pg_bin if self._project else "")

        def then(report) -> None:
            if not report.ok:
                self.said.emit("bad", " ".join(report.problems[:3]))
            elif tool or self._demo:
                self.said.emit("good", f"All {report.checked} files open, and the database copy reads to the end.")
            else:
                self.said.emit("good", f"All {report.checked} files open. pg_restore was not found, so the database copy was only decrypted.")

        self._lock_timer.start()
        self._work("open", lambda: engine.deep_check(vault, snap, identity, tool, self._progress.emit), then)

    @Slot(str, str)
    def exportTo(self, name: str, folder: str) -> None:
        vault, identity, snap = self._open_vault, self._identity, self._snaps[name]

        def then(out: Path) -> None:
            self.said.emit("good", f"Decrypted to {out}. Delete that folder when you are done.")
            self.showFolder(str(out))

        self._lock_timer.start()
        self._work("export", lambda: engine.export(vault, snap, identity, _local(folder), self._progress.emit), then)

    @Slot(str, str)
    def findPerson(self, name: str, query: str) -> None:
        vault, identity, snap = self._open_vault, self._identity, self._snaps[name]
        tool = find_pg_tool("pg_restore", self._project.pg_bin if self._project else "")
        self._found = None
        self.unlockedChanged.emit()

        def then(found: dict[str, Any]) -> None:
            self._found = found
            self.unlockedChanged.emit()

        self._lock_timer.start()
        self._work("person", lambda: person.find(vault, snap, identity, query, tool), then)

    @Slot(str)
    def savePerson(self, folder: str) -> None:
        vault, identity, found = self._open_vault, self._identity, self._found
        if not found:
            return

        def then(out: Path) -> None:
            self.said.emit("good", f"Saved to {out}. It is not encrypted, so delete it when you are done.")
            self.showFolder(str(out))

        self._work("person", lambda: person.save(vault, found, identity, _local(folder)), then)

    # ------------------------------------------------------------ small things

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)

    @Slot(str)
    def showFolder(self, path: str) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot()
    def showLogs(self) -> None:
        self.showFolder(str(app_home() / "logs"))

    @Slot(str, result=str)
    def localPath(self, url: str) -> str:
        return str(_local(url))

    # ------------------------------------------------------------ demo

    def _make_demo(self) -> None:
        import shutil
        from datetime import timedelta

        home = app_home()
        if (home / "projects.json").exists():  # secrets were only in memory, so start over
            for part in ("projects", "vault"):
                shutil.rmtree(home / part, ignore_errors=True)
            (home / "projects.json").unlink()
        identity = crypto.new_identity()
        now = datetime.now().astimezone().replace(microsecond=0)
        project = Project("demo", "Example shop", str(home / "vault"), kind="demo", recipient=crypto.recipient_of(identity),
                          since=(now - timedelta(days=24)).isoformat())
        vault = Vault.create(Path(project.vault_path), identity, DEMO_PASSPHRASE)
        project.secrets.set("mac_key", crypto.mac_key_of(identity).hex())
        save_project(project)
        self._demo_history(project, vault, now)

    @staticmethod
    def _demo_history(project: Project, vault: Vault, now: datetime) -> None:
        """Three weeks of made-up backups, with one that was missed and covered later."""
        from datetime import timedelta

        from ..projects import State
        from ..schedule import key
        from ..sources.demo import DemoSource

        state = State(project)
        slots = project.schedule.between(datetime.fromisoformat(project.since), now)
        for i, slot in enumerate(slots):
            state.data["done"].append(key(slot))
            if i == 4:
                continue  # the PC was off
            source = DemoSource(files=40 + i * 2, delay=0)
            items = list(source.items())
            stored = [engine._store(vault, item) for item in items]
            snap = vault.commit(
                created=slot + timedelta(minutes=2), state="complete", trigger="catch-up" if i == 5 else "scheduled",
                counts={**source.counts, "rows": source.counts["rows"] - (len(slots) - i) * 37, "files": 40 + i * 2},
                manifest={"items": [{"kind": it.kind, "name": it.name, "bucket": it.bucket, "object": o.id,
                                     "size": o.plain_size, "meta": {}} for it, o in zip(items, stored)],
                          "info": source.info, "counts": source.counts, "missing": []},
                objects=stored)
            state.data["runs"].append({"started": snap.created_at, "finished": snap.created_at, "trigger": snap.trigger,
                                       "result": "complete", "message": "", "problems": [], "snapshot": snap.name})
        state.save()
