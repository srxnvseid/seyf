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
_HEADERS = {"User-Agent": "Seyf", "Accept": "application/vnd.github+json"}


@dataclass(frozen=True)
class Release:
    version: str
    date: str
    url: str
    sha256: str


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
                found.append(Release(version, (item.get("published_at") or "")[:10], asset["browser_download_url"], digest[1]))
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


def download(release: Release, progress: Callable[[str, int, int], None]) -> Path:
    folder = app_home() / "updates"
    if folder.exists():
        remove_folder(folder)
    folder.mkdir(parents=True)
    target, digest, size = folder / f"Seyf-Setup-{release.version}.exe", hashlib.sha256(), 0
    part = target.with_suffix(".part")
    try:
        with httpx.stream("GET", release.url, headers={"User-Agent": "Seyf"}, timeout=60, follow_redirects=True) as response, open(part, "wb") as out:
            response.raise_for_status()
            total = int(response.headers.get("content-length", 0))
            for block in response.iter_bytes(1 << 20):
                size += len(block)
                if size > MAX_SIZE:
                    raise SourceError("The download is far too large, so it was stopped.")
                digest.update(block)
                out.write(block)
                progress("Downloading, MB", size >> 20, total >> 20)
    except httpx.HTTPError as exc:
        raise SourceError("The download was interrupted. Nothing was changed.") from exc
    if digest.hexdigest() != release.sha256:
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
