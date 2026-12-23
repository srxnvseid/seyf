"""Files that belong to the project but are not in its database: S3-compatible buckets or a folder."""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import Gone, Item, SourceError, s3


def folder_of(project) -> Path | None:
    chosen = project.options.get("files_folder", "").strip()
    return Path(chosen) if chosen else None


def check(project) -> list[str]:
    found = []
    if folder := folder_of(project):
        if not folder.is_dir():
            raise SourceError(f"The folder {folder} was not found.")
        found.append(f"files in {folder.name}")
    if project.media:
        client = _client(project)
        for name in project.media.names:
            next(s3.bucket_items(client, name), None)
        found.append(f"{len(project.media.names)} buckets")
    return found


def items(project) -> Iterator[Item]:
    if folder := folder_of(project):
        if not folder.is_dir():
            raise SourceError(f"The folder {folder} was not found. If it is on another drive, connect that drive.")
        yield from _walk(folder)
    if project.media:
        client = _client(project)
        for name in project.media.names:
            yield from s3.bucket_items(client, name)


def _client(project):
    return s3.client(project.media, project.secrets.get("media_key_id"), project.secrets.get("media_secret"))


def _walk(root: Path) -> Iterator[Item]:
    def refuse(error: OSError) -> None:
        raise SourceError(f"The folder {error.filename} could not be read.")

    for folder, folders, names in os.walk(root, onerror=refuse):
        folders.sort()
        for name in sorted(names):
            path = Path(folder) / name
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            relative = path.relative_to(root).as_posix()
            yield Item("file", relative, _opener(path), bucket=root.name or "files", size=stat.st_size,
                       version=("folder", str(root), relative, stat.st_size, stat.st_mtime_ns))


def _opener(path: Path):
    @contextmanager
    def opened():
        try:
            f = open(path, "rb")
        except FileNotFoundError as exc:
            raise Gone(str(path)) from exc
        with f:
            yield f

    return opened
