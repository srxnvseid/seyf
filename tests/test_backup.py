import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from conftest import PASSPHRASE

from seyf import crypto, engine
from seyf.projects import State
from seyf.sources.demo import DemoSource
from seyf.vault import Vault


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(engine, "open_source", lambda project: DemoSource(files=5, delay=0))


def objects(project):
    return list((Path(project.vault_path) / "objects").rglob("*.age"))


def test_backup_opens_with_passphrase_and_recovery_key(project, identity, tmp_path):
    outcome = engine.run_backup(project, manual=True)
    assert outcome.result == "complete"
    root = Path(project.vault_path)
    assert Vault.unlock(root, PASSPHRASE) == Vault.unlock(root, identity) == identity
    out = engine.export(engine.vault_of(project), outcome.snapshot, identity, tmp_path / "out", lambda *_: None)
    assert (out / "database.dump").read_bytes().startswith(b"-- demo database")


def test_wrong_passphrase(project):
    with pytest.raises(crypto.WrongPassphrase):
        Vault.unlock(Path(project.vault_path), "some other words here")


def test_nothing_readable_in_the_vault(project):
    engine.run_backup(project, manual=True)
    everything = b"".join(p.read_bytes() for p in Path(project.vault_path).rglob("*") if p.is_file())
    for word in (b"demo database", b"listing-photos", b"photo-00"):
        assert word not in everything


def test_unchanged_files_are_stored_once(project):
    engine.run_backup(project, manual=True)
    first = len(objects(project))
    engine.run_backup(project, manual=True)
    assert len(objects(project)) == first + 2  # only the two database copies are new


def test_damage_is_found_and_repaired(project):
    engine.run_backup(project, manual=True)
    for path in objects(project):
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)
    assert not engine.check_newest(project).ok
    assert engine.run_backup(project, manual=True).result == "complete"
    assert engine.check_newest(project).ok


def test_repair_also_heals_older_backups(project, identity):
    first = engine.run_backup(project, manual=True).snapshot
    vault = engine.vault_of(project)
    photo = next(i for i in vault.read_manifest(first, identity)["items"] if i["kind"] == "file")
    vault.object_path(photo["object"]).write_bytes(b"broken")
    engine.check_newest(project)
    engine.run_backup(project, manual=True)
    assert engine.vault_of(project).verify(first).ok


def test_unnoticed_damage_is_not_signed_as_good(project, identity):
    first = engine.run_backup(project, manual=True).snapshot
    vault = engine.vault_of(project)
    photo = next(i for i in vault.read_manifest(first, identity)["items"] if i["kind"] == "file")
    vault.object_path(photo["object"]).write_bytes(b"broken")
    State(project).save_catalog(set())  # forces every file to be copied again
    second = engine.run_backup(project, manual=True).snapshot
    assert second.name > first.name
    assert engine.deep_check(engine.vault_of(project), second, identity, "", lambda *_: None).ok


def test_lost_rows_keep_old_backups_until_accepted(project, monkeypatch):
    engine.run_backup(project, manual=True)
    pruned = []
    monkeypatch.setattr(Vault, "prune", lambda self, *a: pruned.append(1) or ([], []))

    def emptied(_):
        source = DemoSource(files=5, delay=0)
        source.tables = {"public.orders": 0, "public.products": 412, "auth.users": 41}
        return source

    monkeypatch.setattr(engine, "open_source", emptied)
    assert engine.run_backup(project, manual=True).losses
    assert engine.run_backup(project, manual=True).losses  # still there on the next run
    assert not pruned
    engine.accept_losses(project)
    assert not engine.run_backup(project, manual=True).losses
    assert pruned


def test_prune_removes_read_only_folders(project):
    engine.run_backup(project, manual=True)
    engine.run_backup(project, manual=True)
    vault = engine.vault_of(project)
    for folder in (vault.root / "snapshots").iterdir():
        subprocess.run(["attrib", "+R", str(folder)], check=True)
    later = datetime.now().astimezone() + timedelta(days=60)
    gone, _ = vault.prune(30, later)
    good, bad = vault.snapshots()
    assert len(gone) == 1 and len(good) == 1 and not bad


def test_not_due_twice(project):
    project.since = (datetime.now().astimezone() - timedelta(days=8)).isoformat()
    assert engine.run_backup(project).result == "complete"
    assert engine.run_backup(project).result == "nothing-due"
    assert len(State(project).data["runs"]) == 1
