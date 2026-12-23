"""A second copy of the vault in an S3-compatible bucket. It only ever sees encrypted files."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from .sources import SourceError
from .sources import s3 as s3_source
from .vault import Progress, Snapshot, Vault


IN_ONE_PIECE = 100 * 1024 * 1024


class Remote:
    def __init__(self, project):
        self.bucket = project.copy_to.names[0]
        self.prefix = project.copy_to.prefix.strip("/") or "seyf"
        self.s3 = s3_source.client(project.copy_to, project.secrets.get("copy_key_id"), project.secrets.get("copy_secret"))

    def _key(self, relative: str) -> str:
        return f"{self.prefix}/{relative}"

    def _put(self, relative: str, path: Path) -> None:
        if path.stat().st_size > IN_ONE_PIECE:  # sent in parts; the storage checks each one
            self.s3.upload_file(str(path), self.bucket, self._key(relative))
            return
        with open(path, "rb") as f:
            md5 = base64.b64encode(hashlib.file_digest(f, "md5").digest()).decode()
            f.seek(0)
            # The server rejects the upload if a single byte arrives wrong
            self.s3.put_object(Bucket=self.bucket, Key=self._key(relative), Body=f, ContentMD5=md5)

    def check(self) -> None:
        """Write and delete one tiny file, which is exactly what a backup needs to be able to do."""
        key = self._key("connection-test")
        try:
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=b"seyf")
            self.s3.delete_object(Bucket=self.bucket, Key=key)
        except (ClientError, BotoCoreError) as exc:
            raise SourceError(s3_source.explain(exc, self.bucket)) from exc

    def upload(self, vault: Vault, snap: Snapshot, progress: Progress | None = None) -> int:
        """Send what is missing. The index goes last, so an interrupted upload never looks finished."""
        try:
            have = {}
            for page in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=self._key("objects/")):
                have |= {o["Key"].rsplit("/", 1)[1].removesuffix(".age"): o["Size"] for o in page.get("Contents", [])}
            missing = [o for o in snap.objects if have.get(o["id"]) != o["size"]]
            for i, o in enumerate(missing, 1):
                self._put(f"objects/{o['id'][:2]}/{o['id']}.age", vault.object_path(o["id"]))
                if progress:
                    progress(i, len(missing), "Copying to the cloud")
            for name in ("seyf.json", "key.age"):
                self._put(name, vault.root / name)
            for name in ("manifest.age", "index.mac", "index.json"):
                self._put(f"snapshots/{snap.name}/{name}", vault.root / "snapshots" / snap.name / name)
            return len(missing)
        except (ClientError, BotoCoreError) as exc:
            raise SourceError(s3_source.explain(exc, self.bucket)) from exc

    def forget(self, snapshots: list[str], objects: list[str]) -> None:
        keys = [self._key(f"snapshots/{s}/{n}") for s in snapshots for n in ("index.json", "index.mac", "manifest.age")]
        keys += [self._key(f"objects/{o[:2]}/{o}.age") for o in objects]
        for key in keys:
            self.s3.delete_object(Bucket=self.bucket, Key=key)
