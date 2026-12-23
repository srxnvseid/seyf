"""Puts the files of a backup back: into a folder, into S3-compatible buckets or into Supabase Storage."""
from __future__ import annotations

import io
import mimetypes
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

import httpx
from botocore.exceptions import BotoCoreError, ClientError

from ..files import safe_relative
from ..projects import Bucket
from ..rows import chunks, opened
from ..sources import SourceError, s3, supabase
from . import Backup

IN_MEMORY = 32 * 1024 * 1024


class FileTarget(Protocol):
    def takes(self, bucket: str) -> bool: ...
    def prepare(self, backup: Backup, buckets: list[str]) -> None: ...
    def put(self, backup: Backup, item: dict[str, Any]) -> None: ...


def _type(item: dict[str, Any]) -> str:
    return item["meta"].get("type") or mimetypes.guess_type(item["name"])[0] or "application/octet-stream"


def _content(backup: Backup, item: dict[str, Any]) -> io.BytesIO:
    data = io.BytesIO()
    backup.vault.decrypt_item(item, data, backup.identity)
    data.seek(0)
    return data


class _OneWay:
    """A stream that can only be read. A pipe on Windows says that it can seek, and boto3 believes it."""

    def __init__(self, stream):
        self.read = stream.read


class FolderFiles:
    """One folder per bucket."""

    def __init__(self, path: str):
        self.path = Path(path)

    def takes(self, bucket: str) -> bool:
        return True

    def prepare(self, backup: Backup, buckets: list[str]) -> None:
        if self.path.exists() and any(self.path.iterdir()):
            raise SourceError(f"{self.path} is not empty. Choose a new or empty folder for the files.")
        self._places: dict[tuple[str, str], Path] = {}
        used: set[str] = set()
        for item in backup.files:
            place = safe_relative(item["bucket"]) / safe_relative(item["name"])
            while str(place).lower() in used:  # Windows ignores case; storage does not
                place = place.with_name(f"_{place.name}")
            used.add(str(place).lower())
            self._places[item["bucket"], item["name"]] = place

    def put(self, backup: Backup, item: dict[str, Any]) -> None:
        target = self.path / self._places[item["bucket"], item["name"]]
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as f:
            backup.vault.decrypt_item(item, f, backup.identity)


class BucketFiles:
    """Buckets that exist already and are empty: one for each bucket of the backup, in the same order."""

    def __init__(self, bucket: Bucket, key_id: str, secret: str):
        self.names = bucket.names
        self.s3 = s3.client(bucket, key_id, secret)

    def takes(self, bucket: str) -> bool:
        return True

    def prepare(self, backup: Backup, buckets: list[str]) -> None:
        if len(self.names) != len(buckets):
            raise SourceError(f"The backup has files from {len(buckets)} buckets ({', '.join(buckets)}). Name one new bucket for each, "
                              "in this order, with commas between them.")
        self._to = dict(zip(buckets, self.names))
        for name in self.names:
            try:
                if self.s3.list_objects_v2(Bucket=name, MaxKeys=1).get("KeyCount"):
                    raise SourceError(f"The bucket {name} is not empty. Seyf only restores into empty buckets.")
            except (ClientError, BotoCoreError) as exc:
                raise SourceError(s3.explain(exc, name)) from exc

    def put(self, backup: Backup, item: dict[str, Any]) -> None:
        bucket = self._to[item["bucket"]]
        try:
            if item["size"] <= IN_MEMORY:
                self.s3.put_object(Bucket=bucket, Key=item["name"], Body=_content(backup, item), ContentType=_type(item))
            else:
                with opened(backup.vault, item, backup.identity) as stream:
                    self.s3.upload_fileobj(_OneWay(stream), bucket, item["name"], ExtraArgs={"ContentType": _type(item)})
            if self.s3.head_object(Bucket=bucket, Key=item["name"])["ContentLength"] != item["size"]:
                raise SourceError("it arrived incomplete")
        except (ClientError, BotoCoreError) as exc:
            raise SourceError(s3.explain(exc, bucket)) from exc


class SupabaseFiles:
    def __init__(self, url: str, service_key: str):
        self.url = url.strip().rstrip("/") + "/storage/v1"
        self.http = supabase.client(service_key.strip())
        self._own: set[str] = set()

    def takes(self, bucket: str) -> bool:
        return bucket in self._own

    def prepare(self, backup: Backup, buckets: list[str]) -> None:
        wanted = {b["id"]: b for b in backup.info.get("buckets", [])}
        self._own = set(wanted)
        have = {b["id"] for b in self._ask("GET", "/bucket")}
        for name, bucket in wanted.items():
            if name not in have:
                self._ask("POST", "/bucket", {"id": name, "name": name, **{k: v for k, v in bucket.items() if k != "id" and v is not None}})
            elif self._ask("POST", f"/object/list/{quote(name, safe='')}", {"prefix": "", "limit": 1}):
                raise SourceError(f"The bucket {name} in that project is not empty. Seyf only restores into a new project.")

    def _ask(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            answer = self.http.request(method, self.url + path, json=body)
        except httpx.HTTPError as exc:
            raise SourceError(f"The new Supabase project could not be reached ({type(exc).__name__}).") from exc
        if answer.status_code >= 400:
            raise SourceError(f"The new Supabase project answered: {_reason(answer)}")
        return answer.json()

    def put(self, backup: Backup, item: dict[str, Any]) -> None:
        address = f"{self.url}/object/{quote(item['bucket'], safe='')}/{quote(item['name'])}"
        headers = {"Content-Type": _type(item), "x-upsert": "false", "Content-Length": str(item["size"])}
        if item["meta"].get("cache"):
            headers["Cache-Control"] = item["meta"]["cache"]
        if item["size"] <= IN_MEMORY:
            answer = self.http.post(address, content=_content(backup, item).getvalue(), headers=headers)
        else:
            with opened(backup.vault, item, backup.identity) as stream:
                answer = self.http.post(address, content=chunks(stream), headers=headers, timeout=1800)
        if answer.status_code >= 400:
            raise SourceError(_reason(answer))


def _reason(answer: httpx.Response) -> str:
    try:
        return str(answer.json().get("message") or answer.status_code)
    except (ValueError, AttributeError):
        return str(answer.status_code)
