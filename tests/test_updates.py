import hashlib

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
