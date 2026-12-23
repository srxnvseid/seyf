import pytest

from seyf import winsched
from seyf.envfile import setup_form
from seyf.files import safe_relative
from seyf.guard import losses
from seyf.person import matches
from seyf.rows import rows_in
from seyf.sources import SourceError
from seyf.sources.supabase import parse_address


def test_losses():
    before = {"a": 100, "b": 100, "c": 5, "d": 40}
    assert losses(before, {"a": 51, "b": 50, "c": 0, "e": 1}) == ["b went from 100 to 50 rows.", "d is gone. It had 40 rows."]


@pytest.mark.parametrize("end", ["\n", "\r\n"])  # pg_restore writes \r\n on Windows
def test_rows_in(end):
    dump = ['COPY public.t (id, "user", bio) FROM stdin;', r"1	\N	a\tb\nc\\d", "2	x	", "\\.", "",
            "COPY public.u (id) FROM stdin;", "3", "\\."]
    assert list(rows_in(line + end for line in dump)) == [
        ("public.t", {"id": "1", "user": None, "bio": "a\tb\nc\\d"}),
        ("public.t", {"id": "2", "user": "x", "bio": ""}),
        ("public.u", {"id": "3"})]


def test_matches():
    user = {"id": "00000000-0000-4000-8000-000000000007", "email": "A@example.com", "phone": "994501234567"}
    for query in ("a@example.com", "050 123 45 67", "050-123-45-67", "+994 50 123 45 67", user["id"]):
        assert matches(user, query)
    assert not matches(user, "1234567")
    assert not matches(user, "")


def test_db_url():
    assert parse_address("postgresql://u.ref:p[a]@ss@h:6543/postgres").password == "p[a]@ss"
    with pytest.raises(SourceError):
        parse_address("postgresql://postgres:x@db.abc.supabase.co:5432/postgres")


def test_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SUPABASE_URL='https://x.supabase.co'\n# note\nSUPABASE_SERVICE_ROLE_KEY=k\nSUPABASE_DB_URL=postgresql://d\n"
                   "R2_ACCOUNT_ID=acc\nR2_ACCESS_KEY_ID=i\nR2_SECRET_ACCESS_KEY=s\nR2_MEDIA_BUCKETS=m1,m2\n")
    form = setup_form(env)
    assert (form["supabase_url"], form["service_key"]) == ("https://x.supabase.co", "k")
    assert form["media"] == {"endpoint": "https://acc.r2.cloudflarestorage.com", "names": "m1,m2", "key_id": "i", "secret": "s"}
    assert form["kind"] == "supabase" and "copy_to" not in form


@pytest.mark.parametrize(("text", "expected"), [
    ("DATABASE_URL=postgres://u:p@h/d", {"kind": "postgres", "db_url": "postgres://u:p@h/d", "pg_bin": ""}),
    ("DB_CONNECTION=mysql\nDB_HOST=h\nDB_DATABASE=shop\nDB_USERNAME=u\nDB_PASSWORD='p@/x'",
     {"kind": "mysql", "db_url": "mysql://u:p%40%2Fx@h:3306/shop"}),
    ("CLOUDFLARE_ACCOUNT_ID=a\nCLOUDFLARE_DATABASE_ID=b\nCLOUDFLARE_D1_TOKEN=c",
     {"kind": "d1", "account": "a", "database": "b", "d1_token": "c"}),
    ("PORT=3000", {}),
])
def test_env_file_of_other_databases(tmp_path, text, expected):
    (tmp_path / ".env").write_text(text)
    assert setup_form(tmp_path / ".env") == expected


def test_env_file_with_a_sqlite_file(tmp_path):
    (tmp_path / ".env").write_text('DATABASE_URL="file:./dev.db?mode=rwc"')
    assert setup_form(tmp_path / ".env") == {"kind": "sqlite", "path": str((tmp_path / "dev.db").resolve())}


@pytest.mark.parametrize("name", ["../../evil", "/etc/passwd", "C:/x", "a/../../b", "con", "a:b"])
def test_names_stay_inside_the_folder(name, tmp_path):
    try:
        path = safe_relative(name)
    except ValueError:
        return
    assert (tmp_path / path).resolve().is_relative_to(tmp_path.resolve())


def test_another_settings_folder_never_touches_the_windows_schedule(monkeypatch, tmp_path):
    monkeypatch.setenv("SEYF_HOME", str(tmp_path))
    monkeypatch.setattr(winsched.subprocess, "run", lambda *a, **k: pytest.fail("called schtasks"))
    assert not winsched.available() and not winsched.installed()
    winsched.remove()
    with pytest.raises(RuntimeError):
        winsched.install()
