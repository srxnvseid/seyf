"""The way there and back without a server: SQLite for real, the parts for other databases by themselves."""
import sqlite3

import pytest

from seyf import engine, links, person, restore
from seyf.sources import SourceError, text_item
from seyf.sources.demo import DemoSource
from seyf.sqltext import mysql_rows, statements
from seyf.targets.files import FolderFiles
from seyf.targets.sqlite import SqliteTarget

SCHEMA = """
CREATE TABLE people(id INTEGER PRIMARY KEY, email TEXT, photo TEXT);
CREATE TABLE listings(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES people(id), title TEXT);
CREATE TABLE "odd ""name; --"(a BLOB, b REAL, c TEXT);
CREATE VIEW busy AS SELECT owner, count(*) n FROM listings GROUP BY owner;
CREATE TRIGGER loud AFTER INSERT ON listings BEGIN UPDATE listings SET title = title || '!' WHERE id = new.id; END;
"""


def quiet(*_):
    pass


@pytest.fixture
def shop(project, tmp_path):
    path = tmp_path / "shop.db"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO people VALUES (?, ?, ?)", [(i, f"p{i}@example.com", f"/files/{i}.jpg") for i in range(1, 6)])
    conn.executemany("INSERT INTO listings(owner, title) VALUES (?, ?)", [(i % 5 + 1, f"it's; {i}\n") for i in range(20)])
    conn.execute('INSERT INTO "odd ""name; --" VALUES (?, ?, ?)', (bytes(range(256)), 0.1 + 0.2, "a\x00b 😀"))
    conn.commit()
    conn.close()
    (tmp_path / "files").mkdir()
    for i in range(1, 5):  # number 5 is missing
        (tmp_path / "files" / f"{i}.jpg").write_bytes(b"photo %d" % i)
    project.kind, project.options = "sqlite", {"path": str(path), "files_folder": str(tmp_path / "files")}
    return project


def contents(path):
    conn = sqlite3.connect(path)
    try:
        names = [n for n, in conn.execute("SELECT name FROM sqlite_schema WHERE type IN ('table', 'view') ORDER BY name")]
        return conn.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchall(), {
            n: conn.execute('SELECT * FROM "%s"' % n.replace('"', '""')).fetchall() for n in names}
    finally:
        conn.close()


def test_everything_comes_back(shop, identity, tmp_path):
    outcome = engine.run_backup(shop, manual=True)
    assert outcome.result == "complete" and (outcome.snapshot.counts["links"], outcome.snapshot.counts["links_missing"]) == (5, 1)
    vault, new = engine.vault_of(shop), tmp_path / "new.db"
    assert engine.deep_check(vault, outcome.snapshot, identity, "", quiet).ok
    result = restore.restore(vault, outcome.snapshot, identity, SqliteTarget(str(new)), [FolderFiles(str(tmp_path / "back"))], quiet)
    assert result.ok and contents(new) == contents(shop.options["path"])
    assert sorted(p.read_bytes() for p in (tmp_path / "back").rglob("*.jpg")) == [b"photo %d" % i for i in range(1, 5)]
    with pytest.raises(SourceError):  # it exists now, so it is never written to again
        restore.restore(vault, outcome.snapshot, identity, SqliteTarget(str(new)), [], quiet)


def test_a_wrong_copy_is_noticed(shop, identity, tmp_path):
    snap = engine.run_backup(shop, manual=True).snapshot
    target = SqliteTarget(str(tmp_path / "new.db"))
    load = target.load

    def spoiled(backup, progress):
        load(backup, progress)
        conn = sqlite3.connect(target.path)
        conn.executescript("DROP VIEW busy; DELETE FROM people WHERE id = 2;")
        conn.close()

    target.load = spoiled
    assert [c.name for c in restore.restore(engine.vault_of(shop), snap, identity, target, [], quiet).checks if not c.ok] == [
        "Rows", "Structure", "Links between tables"]


def test_one_person_with_everything(shop, identity):
    snap = engine.run_backup(shop, manual=True).snapshot
    found = person.find(engine.vault_of(shop), snap, identity, "P3@example.com", "")
    rows = {**found["own"], **found["linked"]}
    assert len(rows["listings"]) == 4 and [f["name"] for f in found["files"]] == ["3.jpg"]


def test_demo_restores(project, identity, tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "open_source", lambda _: DemoSource(files=5, delay=0))
    snap = engine.run_backup(project, manual=True).snapshot
    result = restore.restore(engine.vault_of(project), snap, identity, SqliteTarget(str(tmp_path / "n.db")), [], quiet)
    assert result.ok


def test_statements_survive_any_cut():
    script = "SELECT ';''';\n-- it's\nCREATE TRIGGER a;\nDELIMITER $$\nCREATE x BEGIN a; b; END$$\nDELIMITER ;\n/* ; */ SELECT `;`;"
    whole = [s.strip() for s in statements([script.encode()], True)]
    assert len(whole) == 4
    for size in (1, 2, 7):
        assert [s.strip() for s in statements([script.encode()[i:i + size] for i in range(0, len(script), size)], True)] == whole


def test_mysql_rows():
    insert = r"INSERT INTO `t` (`a`, `b`) VALUES (NULL,'it\'s; (1)'),(1,0x00FF)"
    assert list(mysql_rows(insert)) == [("t", {"a": None, "b": "it's; (1)"}), ("t", {"a": "1", "b": "0x00FF"})]


def test_links_need_most_names_to_match():
    watch = links.Links()
    for i in range(20):
        watch.watch("posts", "cover")(f"https://cdn.example.com/covers/{i}.png?w=200")
        watch.watch("posts", "homepage")(f"https://example.org/{i}.html")
    found = watch.check([("media", f"covers/{i}.png") for i in range(19)], [])
    assert [(f["column"], f["names"], f["missing"]) for f in found] == [("posts.cover", 20, 1)]


def test_text_item_reads():
    with text_item("sql", "a.sql", "ə").open() as f:
        assert f.read() == "ə".encode()
