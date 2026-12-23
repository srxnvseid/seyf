import json
import re

import pytest

from seyf import engine
from seyf.sources import Item
from seyf.ui.controller import TERMS, TERMS_FOLDER, Controller


def test_terms_say_the_same_in_both_languages():
    az, en = ((TERMS_FOLDER / f"{x}.md").read_text(encoding="utf-8") for x in ("az", "en"))
    for mark in (r"^## ", r"^- ", r"^\*\*", r"^\d\. "):
        assert len(re.findall(mark, az, re.M)) == len(re.findall(mark, en, re.M)), mark
    assert f"Versiya {TERMS} " in az and f"Version {TERMS} " in en


def test_nothing_is_asked_of_github_before_the_terms_are_accepted(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("SEYF_HOME", str(tmp_path))
    monkeypatch.setattr("seyf.updates.can_install", lambda: True)
    from seyf.ui import app

    qt = app._application()  # noqa: F841  must stay alive
    asked = []
    monkeypatch.setattr(Controller, "checkUpdates", lambda self: asked.append(1))
    controller = Controller()
    controller._look_for_updates()
    assert not controller._accepted() and not asked
    controller.acceptTerms()
    assert controller._accepted() and asked
    assert Controller()._accepted()
    (tmp_path / "terms.json").write_text(json.dumps({"version": TERMS - 1}))
    assert not Controller()._accepted()


def test_names_of_files_are_not_saved_readable(monkeypatch):
    copy = engine._Copy.__new__(engine._Copy)
    monkeypatch.setattr(engine, "_store_file", lambda *_: (_ for _ in ()).throw(OSError("no")))
    copy.__init__(type("V", (), {"fingerprint": lambda *_: "x"})(), type("S", (), {"catalog": {}})(), lambda *_: None)
    copy.run([Item("file", f"ali-{i}/passport.jpg", None, bucket="photos") for i in range(3)])
    assert copy.problems[0].startswith("photos/ali-0/passport.jpg")
    assert list(copy.reasons.values()) == [3] and "passport" not in str(copy.reasons)
