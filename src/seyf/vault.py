"""The vault: a folder that holds only encrypted data.

    seyf.json                       format, vault id, public key
    key.age                         secret key, wrapped by the passphrase
    objects/ab/<id>.age             one encrypted file each; equal content is stored once
    snapshots/<name>/index.json     time, counts and object hashes; no names, no project data
    snapshots/<name>/index.mac      proof that Seyf wrote the index
    snapshots/<name>/manifest.age   what each object is (encrypted)

An object id is a keyed hash of its content, so it says nothing to someone without the key.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO, Callable, Iterable

from . import crypto
from .files import read_json, remove_folder, safe_relative, when_unlocked, write_atomic, write_json

FORMAT = 1
_SNAPSHOT_NAME = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
_OBJECT_ID = re.compile(r"^[0-9a-f]{64}$")
Progress = Callable[[int, int, str], None]


class VaultError(RuntimeError):
    pass


@dataclass(frozen=True)
class StoredObject:
    id: str
    size: int
    sha256: str
    plain_size: int
    new: bool = True


@dataclass
class Snapshot:
    name: str
    created_at: str
    state: str  # "complete" or "partial"
    trigger: str
    counts: dict[str, int]
    objects: list[dict[str, Any]]
    manifest: dict[str, Any] = field(default_factory=dict)

    @property
    def created(self) -> datetime:
        return datetime.fromisoformat(self.created_at)

    @property
    def bytes(self) -> int:
        return sum(o["size"] for o in self.objects)


@dataclass
class Report:
    checked: int
    problems: list[str]
    damaged: set[str] = field(default_factory=set)

    @property
    def ok(self) -> bool:
        return not self.problems


class Vault:
    def __init__(self, root: Path, mac_key: bytes, recipient: str = ""):
        self.root = Path(root)
        meta = read_json(self.root / "seyf.json", None)
        if not meta:
            raise VaultError(f"There is no Seyf vault in {self.root}. If it is on another drive, connect that drive.")
        if meta.get("format") != FORMAT:
            raise VaultError("This vault was made by a newer version of Seyf. Update the app to open it.")
        if recipient and recipient != meta["recipient"]:
            # Whoever can write to the folder could put in their own key and read every later backup
            raise VaultError("The encryption key in the backup folder was replaced. Seyf stopped to protect your data.")
        self.id: str = meta["vault"]
        self.recipient: str = meta["recipient"]
        self._mac_key = mac_key
        self._signed_cache: dict[str, set[tuple[int, str]]] | None = None

    # ------------------------------------------------------------ create and open

    @classmethod
    def create(cls, root: Path, identity: str, passphrase: str) -> "Vault":
        root = Path(root)
        if root.exists() and any(root.iterdir()):
            raise VaultError(f"{root} is not empty. Choose an empty or new folder.")
        wrapped = crypto.wrap_identity(identity, passphrase)
        write_atomic(root / "key.age", wrapped)
        write_json(root / "seyf.json", {
            "format": FORMAT, "vault": uuid.uuid4().hex, "recipient": crypto.recipient_of(identity),
            "note": "Encrypted with age (age-encryption.org). See docs/ENCRYPTION.md in the Seyf repository.",
        })
        return cls(root, crypto.mac_key_of(identity))

    @staticmethod
    def unlock(root: Path, secret: str) -> str:
        """Passphrase or recovery key in, secret key out."""
        root = Path(root)
        meta = read_json(root / "seyf.json", None)
        if not meta:
            raise VaultError(f"There is no Seyf vault in {root}.")
        key_file = root / "key.age"
        identity = crypto.unwrap_identity(key_file.read_bytes() if key_file.exists() else b"", secret)
        if crypto.recipient_of(identity) != meta["recipient"]:
            raise crypto.WrongPassphrase("That key belongs to a different vault.")
        return identity

    # ------------------------------------------------------------ objects

    def object_path(self, object_id: str) -> Path:
        if not _OBJECT_ID.match(object_id):
            raise VaultError("The index names an object with an invalid id.")
        return self.root / "objects" / object_id[:2] / f"{object_id}.age"

    def stage(self, src: BinaryIO) -> tuple[Path, crypto.Sealed]:
        """Encrypt a stream into a temporary file. Nothing counts until keep()."""
        tmp = self.root / "tmp" / f"{uuid.uuid4().hex}.part"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        try:
            return tmp, crypto.encrypt_to_file(src, tmp, self.recipient)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    def keep(self, staged: tuple[Path, crypto.Sealed]) -> StoredObject:
        tmp, sealed = staged
        object_id = crypto.mac(self._mac_key, sealed.plain_sha256.encode())
        final = self.object_path(object_id)
        if final.exists():
            found = (final.stat().st_size, crypto.file_sha256(final))
            if found in self._signed().get(object_id, ()):
                tmp.unlink()
                return StoredObject(object_id, *found, sealed.plain_size, new=False)
            # Damaged, or left by a run that never finished: the new copy takes its place.
        final.parent.mkdir(parents=True, exist_ok=True)
        when_unlocked(lambda: os.replace(tmp, final))
        return StoredObject(object_id, sealed.size, sealed.sha256, sealed.plain_size)

    def _signed(self) -> dict[str, set[tuple[int, str]]]:
        """Every (size, hash) that a trusted index gives for each object.

        Encrypting the same content twice gives different bytes. So after a repair the older
        backups name bytes that are gone, while a newer index vouches for the new copy.
        """
        if self._signed_cache is None:
            self._signed_cache = {}
            for snap in self.snapshots()[0]:
                for o in snap.objects:
                    self._signed_cache.setdefault(o["id"], set()).add((o["size"], o["sha256"]))
        return self._signed_cache

    def fingerprint(self, *parts: Any) -> str:
        """Keyed name for "this version of this file", used to skip unchanged downloads."""
        return crypto.mac(self._mac_key, json.dumps(parts, default=str).encode())

    # ------------------------------------------------------------ snapshots

    def commit(self, *, created: datetime, state: str, trigger: str, counts: dict[str, int],
               manifest: dict[str, Any], objects: Iterable[StoredObject]) -> Snapshot:
        while any((self.root / "snapshots").glob(f"{created:%Y%m%d-%H%M%S}-*")):
            created += timedelta(seconds=1)  # names sort by time, so two backups never share a second
        name = f"{created:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
        # if one object appears twice, the copy written just now is the one on the disk
        unique = {o.id: {"id": o.id, "size": o.size, "sha256": o.sha256} for o in sorted(objects, key=lambda o: o.new)}
        sealed = crypto.encrypt_bytes(json.dumps(manifest, ensure_ascii=False).encode(), self.recipient)
        building = self.root / "tmp" / name
        write_atomic(building / "manifest.age", sealed)
        snap = Snapshot(name, created.isoformat(), state, trigger, counts, list(unique.values()),
                        {"size": len(sealed), "sha256": crypto.file_sha256(building / "manifest.age")})
        index = json.dumps({"format": FORMAT, "vault": self.id, **asdict(snap)}, indent=1).encode()
        write_atomic(building / "index.json", index)
        write_atomic(building / "index.mac", crypto.mac(self._mac_key, index).encode())
        final = self.root / "snapshots" / name
        final.parent.mkdir(parents=True, exist_ok=True)
        when_unlocked(lambda: os.replace(building, final))
        self._signed_cache = None
        return snap

    def read_index(self, name: str) -> Snapshot:
        if not _SNAPSHOT_NAME.match(name):
            raise VaultError(f"{name} is not a backup name.")
        folder = self.root / "snapshots" / name
        try:
            index, proof = (folder / "index.json").read_bytes(), (folder / "index.mac").read_text()
        except FileNotFoundError as exc:
            raise VaultError(f"Backup {name} is incomplete: {Path(exc.filename).name} is missing.") from exc
        if not crypto.mac_ok(self._mac_key, index, proof):
            raise VaultError(f"The index of backup {name} was changed after Seyf wrote it.")
        data = json.loads(index)
        if data.pop("vault") != self.id or data["name"] != name:
            raise VaultError(f"Backup {name} belongs somewhere else.")
        data.pop("format")
        return Snapshot(**data)

    def snapshots(self) -> tuple[list[Snapshot], list[str]]:
        """Newest first, plus a message for each backup whose index cannot be trusted."""
        good, bad = [], []
        folder = self.root / "snapshots"
        for p in sorted(folder.iterdir(), reverse=True) if folder.exists() else []:
            try:
                good.append(self.read_index(p.name))
            except (VaultError, ValueError, KeyError, TypeError) as exc:
                bad.append(str(exc))
        return good, bad

    def read_manifest(self, snap: Snapshot, identity: str) -> dict[str, Any]:
        raw = (self.root / "snapshots" / snap.name / "manifest.age").read_bytes()
        return json.loads(crypto.decrypt_bytes(raw, identity))

    # ------------------------------------------------------------ check

    def verify(self, snap: Snapshot, *, only: set[str] | None = None, progress: Progress | None = None) -> Report:
        """Check every file against the signed index. Needs no passphrase.

        With `only`, the other objects are checked for presence and size but not re-read.
        """
        problems, damaged = [], set()
        self._signed_cache = None  # another process may have made a backup since
        manifest = self.root / "snapshots" / snap.name / "manifest.age"
        if not manifest.exists() or crypto.file_sha256(manifest) != snap.manifest["sha256"]:
            problems.append("The list of contents is missing or damaged.")
        for i, o in enumerate(snap.objects, 1):
            path = self.object_path(o["id"])
            if not path.exists():
                problems.append(f"File {o['id'][:12]} is missing.")
                damaged.add(o["id"])
            elif path.stat().st_size != o["size"] or (
                    (only is None or o["id"] in only) and crypto.file_sha256(path) != o["sha256"]):
                if (path.stat().st_size, crypto.file_sha256(path)) not in self._signed().get(o["id"], ()):
                    problems.append(f"File {o['id'][:12]} is damaged.")
                    damaged.add(o["id"])
            if progress:
                progress(i, len(snap.objects), "Checking")
        return Report(len(snap.objects), problems, damaged)

    def decrypt_item(self, item: dict[str, Any], sink: crypto.Sink, identity: str) -> None:
        digest, _ = crypto.decrypt_file(self.object_path(item["object"]), sink, identity)
        if crypto.mac(self._mac_key, digest.encode()) != item["object"]:
            raise crypto.CryptoError(f"{item['name']} does not match its id; the file was swapped.")

    # ------------------------------------------------------------ take out

    def export(self, snap: Snapshot, identity: str, dest: Path, progress: Progress | None = None) -> Path:
        """Decrypt a whole backup into a new folder. The result is NOT encrypted."""
        out = Path(dest) / f"seyf-{snap.name}"
        if out.exists():
            raise VaultError(f"{out} already exists. Choose another place or remove it first.")
        items = self.read_manifest(snap, identity)["items"]
        used: set[str] = set()
        for i, item in enumerate(items, 1):
            rel = Path("files") / safe_relative(item["bucket"]) / safe_relative(item["name"]) \
                if item["kind"] == "file" else safe_relative(item["name"])
            while str(rel).lower() in used:  # Windows ignores case; storage does not
                rel = rel.with_name(f"{rel.stem}_{item['object'][:6]}{rel.suffix}") \
                    if item["object"][:6] not in rel.stem else rel.with_name("_" + rel.name)
            used.add(str(rel).lower())
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "wb") as f:
                self.decrypt_item(item, f, identity)
            if progress:
                progress(i, len(items), "Decrypting")
        return out

    # ------------------------------------------------------------ keep tidy

    def prune(self, keep_days: int, now: datetime) -> tuple[list[str], list[str]]:
        """Delete backups older than keep_days, then objects nothing refers to.

        The newest complete backup is never deleted. If any index cannot be read,
        nothing is deleted at all, because its objects could still be needed.
        """
        good, bad = self.snapshots()
        if bad:
            return [], []
        newest = next((s.name for s in good if s.state == "complete"), None)
        if newest is None:
            return [], []
        old = [s for s in good if s.name != newest and now - s.created > timedelta(days=keep_days)]
        gone = {s.name for s in old}
        wanted = {o["id"] for s in good if s.name not in gone for o in s.objects}
        for s in old:
            remove_folder(self.root / "snapshots" / s.name)
        removed = []
        for path in (self.root / "objects").glob("??/*.age"):
            if _OBJECT_ID.match(path.stem) and path.stem not in wanted:
                when_unlocked(path.unlink)
                removed.append(path.stem)
        return sorted(gone), removed

    def clear_leftovers(self) -> None:
        """Remove half-written files of a run that was cut off. Call only while holding the lock."""
        with contextlib.suppress(OSError):  # it is encrypted, and no reason to skip a backup
            remove_folder(self.root / "tmp")
