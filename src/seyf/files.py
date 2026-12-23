"""App folders and the few file operations that must be safe on Windows."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any, Callable, TypeVar

T = TypeVar("T")


def app_home() -> Path:
    """Settings, state and logs. SEYF_HOME overrides it (used by the demo and the tests)."""
    override = os.environ.get("SEYF_HOME")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Seyf"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "seyf"


def when_unlocked(action: Callable[[], T], attempts: int = 8) -> T:
    """Antivirus and indexers hold new files open for a moment; wait instead of failing."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.05 * 2**attempt)
    raise AssertionError("unreachable")


def remove_folder(path: Path) -> None:
    """Delete a folder. Windows can mark folders read-only on its own, and then refuses to delete them."""
    for folder in (path, *(p for p in path.rglob("*") if p.is_dir())):
        os.chmod(folder, 0o700)
    when_unlocked(lambda: shutil.rmtree(path))


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    when_unlocked(lambda: os.replace(tmp, path))


def write_json(path: Path, value: Any) -> None:
    write_atomic(path, json.dumps(value, indent=2, ensure_ascii=False).encode("utf-8"))


def read_json(path: Path, default: T) -> T:
    """A missing file gives the default. A damaged one is set aside, never silently reused."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, UnicodeDecodeError):
        os.replace(path, path.with_name(f"{path.name}.damaged-{int(time.time())}"))
        return default


_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.IGNORECASE)


def safe_relative(key: str) -> Path:
    """Turn a storage key into a relative path Windows accepts and that cannot leave its folder."""
    parts = []
    for part in PurePosixPath(key.replace("\\", "/")).parts:
        if part in ("/", "..", "."):
            continue
        part = re.sub(r'[<>:"|?*\x00-\x1f]', "_", part).rstrip(". ") or "_"
        parts.append("_" + part if _RESERVED.match(part) else part)
    return Path(*parts) if parts else Path("_")


class Busy(RuntimeError):
    """Another Seyf process is already working on this project."""


class ProcessLock:
    """Exclusive lock that the operating system releases when the process dies."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self) -> "ProcessLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                self._f.seek(0)
                msvcrt.locking(self._f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self._f.close()
            raise Busy("A backup is already running for this project.") from exc
        return self

    def __exit__(self, *exc) -> None:
        if sys.platform == "win32":
            import msvcrt

            self._f.seek(0)
            msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
        self._f.close()
