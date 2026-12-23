"""Encryption. The file format is age (https://age-encryption.org/v1), through pyrage.

One key pair per vault:
- the public key ("recipient") encrypts. It is stored in plain text, so a scheduled
  backup can run while nobody is there to type a passphrase;
- the secret key ("identity") decrypts. It is only ever stored wrapped by the passphrase.

The MAC key proves that Seyf wrote an index. It is derived one way from the secret key,
so keeping it on the PC for scheduled runs does not help anyone decrypt a backup.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

import pyrage
from pyrage import passphrase as _passphrase
from pyrage import x25519

SECRET_PREFIX = "AGE-SECRET-KEY-1"
MIN_PASSPHRASE = 12


class CryptoError(RuntimeError):
    pass


class WrongPassphrase(CryptoError):
    pass


class Sink(Protocol):
    def write(self, data: bytes) -> int: ...


def new_identity() -> str:
    return str(x25519.Identity.generate())


def recipient_of(identity: str) -> str:
    return str(x25519.Identity.from_str(identity).to_public())


def mac_key_of(identity: str) -> bytes:
    return hmac.new(identity.encode(), b"seyf/mac/v1", hashlib.sha256).digest()


def mac(key: bytes, data: bytes) -> str:
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def mac_ok(key: bytes, data: bytes, expected: str) -> bool:
    return hmac.compare_digest(mac(key, data), expected.strip())


def wrap_identity(identity: str, passphrase: str) -> bytes:
    if len(passphrase) < MIN_PASSPHRASE:
        raise CryptoError(f"Use a passphrase of at least {MIN_PASSPHRASE} characters.")
    return _passphrase.encrypt(identity.encode(), passphrase)


def unwrap_identity(wrapped: bytes, secret: str) -> str:
    """Accepts the passphrase or the recovery key (the secret key itself)."""
    candidate = secret.strip().upper()
    if candidate.startswith(SECRET_PREFIX):
        try:
            return str(x25519.Identity.from_str(candidate))
        except pyrage.IdentityError as exc:
            raise WrongPassphrase("That recovery key is incomplete or mistyped.") from exc
    try:
        return _passphrase.decrypt(wrapped, secret).decode()
    except pyrage.DecryptError as exc:
        raise WrongPassphrase("That passphrase does not open this vault.") from exc


@dataclass(frozen=True)
class Sealed:
    plain_sha256: str
    plain_size: int
    sha256: str
    size: int


class _Hashing:
    """Counts and hashes everything that passes through, in either direction."""

    def __init__(self, inner):
        self.inner, self.hash, self.size = inner, hashlib.sha256(), 0
        self.error: Exception | None = None  # pyrage turns every error into one of its own; this is the real one

    def _seen(self, data: bytes) -> None:
        self.hash.update(data)
        self.size += len(data)

    def read(self, n: int = -1) -> bytes:
        try:
            data = self.inner.read(n)
        except Exception as exc:
            self.error = exc
            raise
        self._seen(data)
        return data

    def write(self, data: bytes) -> int:
        self._seen(data)
        self.inner.write(data)
        return len(data)

    def flush(self) -> None:
        if hasattr(self.inner, "flush"):
            self.inner.flush()


def encrypt_to_file(src: BinaryIO, dst: Path, recipient: str) -> Sealed:
    """Encrypt a stream straight into a file. The plain bytes never reach the disk."""
    reader = _Hashing(src)
    with open(dst, "wb") as f:
        writer = _Hashing(f)
        try:
            pyrage.encrypt_io(reader, writer, [x25519.Recipient.from_str(recipient)])
        except pyrage.EncryptError:
            if reader.error:
                raise reader.error
            raise
        f.flush()
        os.fsync(f.fileno())
    return Sealed(reader.hash.hexdigest(), reader.size, writer.hash.hexdigest(), writer.size)


def decrypt_file(src: Path, sink: Sink, identity: str) -> tuple[str, int]:
    """Decrypt into a sink; returns the SHA-256 and size of the plain bytes."""
    writer = _Hashing(sink)
    try:
        with open(src, "rb") as f:
            pyrage.decrypt_io(f, writer, [x25519.Identity.from_str(identity)])
    except (pyrage.DecryptError, OSError) as exc:
        raise CryptoError(f"{src.name} is damaged or was made with another key.") from exc
    return writer.hash.hexdigest(), writer.size


def encrypt_bytes(data: bytes, recipient: str) -> bytes:
    return pyrage.encrypt(data, [x25519.Recipient.from_str(recipient)])


def decrypt_bytes(data: bytes, identity: str) -> bytes:
    try:
        return pyrage.decrypt(data, [x25519.Identity.from_str(identity)])
    except pyrage.DecryptError as exc:
        raise CryptoError("This backup is damaged or was made with another key.") from exc


def file_sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
