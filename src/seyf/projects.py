"""Project settings (plain JSON) and secrets (Windows Credential Manager)."""
from __future__ import annotations

import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Any

from .files import app_home, read_json, write_json
from .schedule import Schedule

_memory: dict[tuple[str, str], str] = {}


class Secrets:
    """Keys never go into a settings file. The demo and the tests keep them in memory only."""

    def __init__(self, project_id: str):
        self.service = f"Seyf/{project_id}"

    def get(self, name: str) -> str:
        if os.environ.get("SEYF_SECRETS") == "memory":
            return _memory.get((self.service, name), "")
        import keyring

        return keyring.get_password(self.service, name) or ""

    def set(self, name: str, value: str) -> None:
        if os.environ.get("SEYF_SECRETS") == "memory":
            _memory[(self.service, name)] = value
            return
        import keyring

        keyring.set_password(self.service, name, value)

    def remove(self, name: str) -> None:
        if os.environ.get("SEYF_SECRETS") == "memory":
            _memory.pop((self.service, name), None)
            return
        import keyring

        if self.get(name):
            keyring.delete_password(self.service, name)


@dataclass
class Bucket:
    """An S3-compatible place: Cloudflare R2, Amazon S3, Backblaze B2, Google Cloud Storage, MinIO."""
    endpoint: str = ""
    region: str = "auto"
    names: list[str] = field(default_factory=list)
    prefix: str = "seyf"


@dataclass
class Project:
    id: str
    name: str
    vault_path: str
    kind: str = "supabase"  # one of sources.KINDS
    recipient: str = ""  # public key, pinned here so a swapped vault file is noticed
    supabase_url: str = ""
    days: list[int] = field(default_factory=lambda: [1, 3, 5])
    at: str = "02:00"
    scheduled: bool = True
    keep_days: int = 30
    pg_bin: str = ""
    since: str = ""
    copy_to: Bucket | None = None  # second, off-site copy of the vault
    media: Bucket | None = None  # extra buckets whose files are part of the backup
    options: dict[str, str] = field(default_factory=dict)  # where the database is, when that is no secret: path, account, ...

    def __post_init__(self) -> None:
        self.copy_to = Bucket(**self.copy_to) if isinstance(self.copy_to, dict) else self.copy_to
        self.media = Bucket(**self.media) if isinstance(self.media, dict) else self.media

    @property
    def secrets(self) -> Secrets:
        return Secrets(self.id)

    @property
    def schedule(self) -> Schedule:
        return Schedule(tuple(self.days), time.fromisoformat(self.at))

    @property
    def folder(self) -> Path:
        return app_home() / "projects" / self.id


def new_project_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "project"
    return f"{slug}-{uuid.uuid4().hex[:6]}"


def load_projects() -> list[Project]:
    return [Project(**p) for p in read_json(app_home() / "projects.json", [])]


def save_project(project: Project) -> None:
    if not project.since:
        project.since = datetime.now().astimezone().isoformat()
    others = [p for p in load_projects() if p.id != project.id]
    write_json(app_home() / "projects.json", [asdict(p) for p in [*others, project]])


class State:
    """What happened so far: finished slots, recent runs, and which files are already stored."""

    def __init__(self, project: Project):
        self._runs = project.folder / "state.json"
        self._catalog = project.folder / "catalog.json"
        self.data: dict[str, Any] = {"done": [], "runs": [], "last_check": None, "tables": {}, "buckets": {}, "links": [],
                                     "losses": [], **read_json(self._runs, {})}
        self.catalog: dict[str, dict[str, Any]] = read_json(self._catalog, {})

    def save(self) -> None:
        self.data["done"] = sorted(self.data["done"])[-200:]
        self.data["runs"] = self.data["runs"][-100:]
        write_json(self._runs, self.data)

    def save_catalog(self, used: set[str]) -> None:
        self.catalog = {k: v for k, v in self.catalog.items() if k in used}
        write_json(self._catalog, self.catalog)
