import hashlib
import json
import threading

import httpx
import pytest

from seyf import updates
from seyf.sources import SourceError


def release(version, **changes):
    name = f"Seyf-Setup-{version}.exe"
    asset = {"name": name, "digest": "sha256:" + "a" * 64, "browser_download_url": f"{updates.PAGE}/download/v{version}/{name}"}
    return {"tag_name": f"v{version}", "published_at": "2026-12-23T10:00:00Z", "assets": [asset | changes.pop("asset", {})]} | changes


def test_only_verifiable_releases_newest_first():
    listed = [release("0.9.0"), release("0.10.0"), release("1.0.0", draft=True), release("1.1.0", prerelease=True),
              release("1.2.0", asset={"digest": None}), release("1.3.0", asset={"browser_download_url": "https://example.com/x.exe"}),
              release("1.4.0", tag_name="nightly")]
    assert [r.version for r in updates.parse(listed)] == ["0.10.0", "0.9.0"]


def test_a_version_you_went_back_from_is_not_announced(monkeypatch):
    monkeypatch.setattr(updates, "__version__", "0.2.0")
    found = updates.parse([release("0.1.0"), release("0.2.0"), release("0.3.0")])
    assert updates.summary(found, "")["announce"]
    after = updates.summary(found, "0.3.0")
    assert after["newest"] == "0.3.0" and not after["announce"] and [e["version"] for e in after["earlier"]] == ["0.1.0"]
    assert updates.summary(updates.parse([release("0.4.0")]) + found, "0.3.0")["announce"]


@pytest.mark.parametrize("same", [True, False])
def test_download_is_verified(monkeypatch, tmp_path, same):
    monkeypatch.setenv("SEYF_HOME", str(tmp_path))
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b"installer"))
    monkeypatch.setattr(updates.httpx, "stream", lambda *a, **k: httpx.Client(transport=transport).stream(a[0], a[1]))
    wanted = updates.Release("0.2.0", "", "https://example.com/x", hashlib.sha256(b"installer" if same else b"other").hexdigest())
    if same:
        assert updates.download(wanted, lambda *a: None).read_bytes() == b"installer"
    else:
        with pytest.raises(SourceError):
            updates.download(wanted, lambda *a: None)
        assert not list((tmp_path / "updates").iterdir())


@pytest.fixture
def github(monkeypatch, tmp_path):
    """A release on a local server. `drops` connections are cut half way, and `ranges` can be turned off."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace

    monkeypatch.setenv("SEYF_HOME", str(tmp_path))
    state = SimpleNamespace(data=bytes(range(251)) * 4001, drops=0, ranges=True, asked=[])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            wanted, body = self.headers.get("Range"), state.data
            state.asked.append(wanted)
            if state.ranges and wanted:
                first, last = map(int, wanted.removeprefix("bytes=").split("-"))
                body = body[first:last + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(state.data)}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            state.drops -= 1
            self.wfile.write(body[:len(body) // 2] if state.drops >= 0 else body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(updates, "PAUSE", 0)
    state.release = updates.Release("9.0.0", "", f"http://127.0.0.1:{server.server_port}/x", hashlib.sha256(state.data).hexdigest(), len(state.data))
    yield state
    server.shutdown()


def test_parts_are_joined_and_used_again(github):
    seen = []
    assert updates.download(github.release, lambda *a: seen.append(a[-2:])).read_bytes() == github.data
    assert len(github.asked) == updates.PARTS and seen[-1][0] == seen[-1][1]
    assert updates.download(github.release, lambda *a: None).read_bytes() == github.data
    assert len(github.asked) == updates.PARTS  # nothing was downloaded twice


def test_a_dropped_part_goes_on(github):
    github.drops = 3
    assert updates.download(github.release, lambda *a: None).read_bytes() == github.data
    assert len(github.asked) == updates.PARTS + 3


def test_a_server_without_ranges(github):
    github.ranges = False
    assert updates.download(github.release, lambda *a: None).read_bytes() == github.data


def test_a_lost_connection_is_said(github):
    github.drops = 10_000
    with pytest.raises(SourceError):
        updates.download(github.release, lambda *a: None)


def test_a_new_version_is_fetched_but_not_installed(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("SEYF_HOME", str(tmp_path))
    from seyf.ui import app
    from seyf.ui.controller import TERMS, Controller

    qt = app._application()  # noqa: F841  must stay alive
    (tmp_path / "terms.json").write_text(json.dumps({"version": TERMS}))
    monkeypatch.setattr(updates, "can_install", lambda: True)
    monkeypatch.setattr(updates, "start_installer", lambda path: pytest.fail("installed without asking"))
    monkeypatch.setattr(updates, "download", lambda release, progress: tmp_path)
    controller = Controller()
    said = []
    controller.said.connect(lambda level, text: said.append(text))
    controller._tell_updated()
    controller._tell_updated()
    assert said == [f"Updated to version {updates.__version__}."]  # once, although the version was not kept before
    assert not Controller()._updated

    controller.setAutoDownload(False)
    controller._on_checked([updates.Release("99.0.0", "", "", "")], "")
    assert not controller.updates["fetching"]
    controller._on_checked(None, "no")
    assert controller._again.isActive()  # tried again by itself
    controller.setAutoDownload(True)
    assert controller.updates["fetching"]
    for _ in range(200):
        qt.processEvents()
        if not controller.updates["fetching"]:
            break
        threading.Event().wait(0.01)
    assert "ready to install" in controller.updates["text"]
