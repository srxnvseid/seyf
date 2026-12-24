"""New versions from GitHub Releases, and going back to an earlier one.

Nothing is installed without a click. An installer only runs if its SHA-256 is the one GitHub lists for it.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from . import __version__
from .files import Busy, ProcessLock, app_home, remove_folder
from .projects import load_projects
from .sources import SourceError

REPO = "srxnvseid/seyf"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
PAGE = f"https://github.com/{REPO}/releases"
MAX_SIZE = 500_000_000
PARTS, TRIES, PAUSE = 8, 4, 1  # the pause is in seconds and grows with every try
_HEADERS = {"User-Agent": "Seyf", "Accept": "application/vnd.github+json"}


@dataclass(frozen=True)
class Release:
    version: str
    date: str
    url: str
    sha256: str
    size: int = 0


def number(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


def parse(listed: list[dict[str, Any]]) -> list[Release]:
    """Finished releases with an installer we can verify, newest first."""
    found = []
    for item in listed:
        tag = re.fullmatch(r"v(\d+\.\d+\.\d+)", item.get("tag_name", ""))
        if not tag or item.get("draft") or item.get("prerelease"):
            continue
        version = tag[1]
        name = f"Seyf-Setup-{version}.exe"
        for asset in item.get("assets", []):
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", asset.get("digest") or "")
            if asset.get("name") == name and digest and asset.get("browser_download_url") == f"{PAGE}/download/v{version}/{name}":
                found.append(Release(version, (item.get("published_at") or "")[:10], asset["browser_download_url"], digest[1], asset.get("size") or 0))
    return sorted(found, key=lambda r: number(r.version), reverse=True)


def fetch() -> list[Release]:
    try:
        response = httpx.get(API, headers=_HEADERS, timeout=20)
        response.raise_for_status()
        return parse(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise SourceError("GitHub could not be reached. Try again later.") from exc


def can_install() -> bool:
    """Only a copy made by the installer can replace itself."""
    return bool(getattr(sys, "frozen", False)) and (Path(sys.executable).parent / "unins000.exe").exists()


def backup_running() -> bool:
    for project in load_projects():
        try:
            with ProcessLock(project.folder / "run.lock"):
                pass
        except Busy:
            return True
    return False


def _target(release: Release) -> Path:
    return app_home() / "updates" / f"Seyf-Setup-{release.version}.exe"


def _sha256(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def ready(release: Release) -> Path | None:
    """The installer from an earlier download, if it is still the published file."""
    try:
        return _target(release) if _sha256(_target(release)) == release.sha256 else None
    except OSError:
        return None


class _NoRanges(Exception):
    """The server sends the whole file only."""


def _read_part(url: str, path: Path, first: int, last: int, stop: threading.Event, add: Callable[[int], None]) -> None:
    """One piece of the file. After a dropped connection it goes on from the last byte."""
    at, tries = first, 0
    with open(path, "r+b") as out:
        while at <= last:
            try:
                headers = {"User-Agent": "Seyf", "Range": f"bytes={at}-{last}"}
                with httpx.stream("GET", url, headers=headers, timeout=30, follow_redirects=True) as response:
                    response.raise_for_status()
                    if response.status_code != 206:
                        raise _NoRanges
                    out.seek(at)
                    for block in response.iter_raw(1 << 16):
                        if stop.is_set():
                            return
                        if at + len(block) > last + 1:
                            raise _NoRanges
                        out.write(block)
                        at += len(block)
                        add(len(block))
                    if at <= last:
                        raise OSError("the connection was closed early")
            except (OSError, httpx.HTTPError):
                tries += 1
                if tries == TRIES or stop.wait(tries * PAUSE):
                    raise


def _read_parts(url: str, path: Path, size: int, progress: Callable[[str, int, int], None]) -> None:
    with open(path, "wb") as out:
        out.truncate(size)
    stop, lock, done, problems = threading.Event(), threading.Lock(), 0, []
    step = -(-size // PARTS)

    def add(count: int) -> None:
        nonlocal done
        with lock:
            done += count
            progress("Downloading, MB", done >> 20, size >> 20)

    def run(first: int) -> None:
        try:
            _read_part(url, path, first, min(first + step, size) - 1, stop, add)
        except Exception as exc:
            problems.append(exc)
            stop.set()

    # daemon threads, so that quitting never waits for a download
    threads = [threading.Thread(target=run, args=(first,), daemon=True) for first in range(0, size, step)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if problems:
        raise problems[0]


def _read_whole(url: str, path: Path, progress: Callable[[str, int, int], None]) -> None:
    done = 0
    with httpx.stream("GET", url, headers={"User-Agent": "Seyf"}, timeout=60, follow_redirects=True) as response, open(path, "wb") as out:
        response.raise_for_status()
        total = int(response.headers.get("content-length") or 0)
        for block in response.iter_bytes(1 << 20):
            done += len(block)
            if done > MAX_SIZE:
                raise SourceError("The download is far too large, so it was stopped.")
            out.write(block)
            progress("Downloading, MB", done >> 20, total >> 20)


def download(release: Release, progress: Callable[[str, int, int], None]) -> Path:
    """GitHub can be slow for one connection, so the file comes in several parts at once."""
    if found := ready(release):
        return found
    if release.size > MAX_SIZE:
        raise SourceError("The download is far too large, so it was stopped.")
    target = _target(release)
    if target.parent.exists():
        remove_folder(target.parent)
    target.parent.mkdir(parents=True)
    part = target.with_suffix(".part")
    try:
        try:
            if not release.size:
                raise _NoRanges
            _read_parts(release.url, part, release.size, progress)
        except _NoRanges:
            _read_whole(release.url, part, progress)
        digest = _sha256(part)
    except (OSError, httpx.HTTPError) as exc:
        raise SourceError("The download was interrupted. Nothing was changed.") from exc
    if digest != release.sha256:
        part.unlink()
        raise SourceError("The downloaded file is not the one that was published, so it was deleted. Nothing was changed.")
    part.replace(target)
    return target


def start_installer(installer: Path) -> None:
    """Replaces this program and opens it again. The caller must quit right after."""
    if backup_running():
        raise SourceError("A backup is being made. Try again when it is finished.")
    # the installer must not inherit the folder it is about to replace
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI")} | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}
    subprocess.Popen([str(installer), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/RELAUNCH=1"],
                     cwd=installer.parent, env=env, close_fds=True)


def summary(releases: list[Release], skip: str) -> dict[str, Any]:
    """What the screens need. After going back from a version, only a newer one than that is announced."""
    mine = number(__version__)
    newest = next((r for r in releases if number(r.version) > mine), None)
    return {"newest": newest.version if newest else "", "date": newest.date if newest else "",
            "announce": bool(newest and newest.version != skip),
            "earlier": [{"version": r.version, "date": r.date} for r in releases if number(r.version) < mine][:5]}
