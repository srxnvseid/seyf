import pytest

from seyf import crypto
from seyf.projects import Project, save_project
from seyf.vault import Vault

PASSPHRASE = "four unrelated words here"


@pytest.fixture
def identity():
    return crypto.new_identity()


@pytest.fixture
def project(tmp_path, monkeypatch, identity):
    monkeypatch.setenv("SEYF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SEYF_SECRETS", "memory")
    p = Project("t", "Test", str(tmp_path / "vault"), kind="demo", recipient=crypto.recipient_of(identity))
    Vault.create(tmp_path / "vault", identity, PASSPHRASE)
    p.secrets.set("mac_key", crypto.mac_key_of(identity).hex())
    save_project(p)
    return p
