"""Entry point of Seyf.exe. The build runs `Seyf.exe --self-test <file>` to prove nothing was left out."""
import sys


def self_test(report: str) -> int:
    import ssl
    import subprocess
    import traceback
    from pathlib import Path

    def encryption():
        import pyrage

        key = pyrage.x25519.Identity.generate()
        assert pyrage.decrypt(pyrage.encrypt(b"seyf", [key.to_public()]), [key]) == b"seyf"

    def credential_manager():
        import keyring

        assert "Windows" in type(keyring.get_keyring()).__module__, keyring.get_keyring()

    def database_driver():
        import psycopg

        return f"{psycopg.pq.__impl__}, libpq {psycopg.pq.version()}"

    def certificates():
        import certifi

        ssl.create_default_context(cafile=certifi.where())

    def cloud():
        from seyf.projects import Bucket
        from seyf.sources.s3 import client

        client(Bucket("https://example.com", "auto", ["b"]), "id", "secret").get_paginator("list_objects_v2")

    def databases():
        import importlib

        from seyf.sources import KINDS

        for module in {m for m, _ in KINDS.values()}:
            importlib.import_module(f"seyf.sources.{module}")
        for module in ("files", "mysql", "postgres", "sqlite"):
            importlib.import_module(f"seyf.targets.{module}")
        return ", ".join(KINDS)

    def postgres_tools():
        from seyf.sources.postgres import INCLUDED_TOOLS

        return "; ".join(subprocess.run([str(Path(INCLUDED_TOOLS) / f"{t}.exe"), "--version"], capture_output=True, text=True, check=True,
                                        creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip() for t in ("pg_dump", "pg_restore", "psql"))

    def screens():
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuickControls2 import QQuickStyle

        from seyf.ui import app as ui

        app = ui._application()  # noqa: F841  must stay alive
        QQuickStyle.setStyle("FluentWinUI3")
        engine = QQmlEngine()
        for file in sorted(ui.QML.glob("[A-Z]*.qml")):
            if file.stem != "Theme":
                part = QQmlComponent(engine, QUrl.fromLocalFile(str(file)))
                assert not part.isError(), part.errorString()
        assert all((ui.QML.parents[1] / "terms" / f"{x}.md").stat().st_size > 5000 for x in ("az", "en"))

    lines, failed = [], 0
    for check in (encryption, credential_manager, database_driver, certificates, cloud, databases, postgres_tools, screens):
        try:
            lines.append(f"ok    {check.__name__} {check() or ''}".rstrip())
        except Exception:
            failed += 1
            lines.append(f"FAIL  {check.__name__}\n{traceback.format_exc()}")
    Path(report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
    sys.exit(self_test(sys.argv[2]))

from seyf.__main__ import main  # noqa: E402

sys.exit(main())
