"""A Cloudflare D1 database, through Cloudflare's own export.

Cloudflare makes the export and gives a short-lived address for it. The script goes from there
straight into encryption. While it passes, Seyf reads along to count rows and collect file names.
"""
from __future__ import annotations

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from .. import shape
from ..links import Links
from ..rows import SqliteReader
from . import Item, IterReader, SourceError, files

API = "https://api.cloudflare.com/client/v4"
WAIT_AT_MOST = 30 * 60


class D1:
    """The few calls that the backup and the restore need."""

    def __init__(self, account: str, database: str, token: str):
        for value, name in ((account, "account ID"), (database, "database ID")):
            if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", value):
                raise SourceError(f"The {name} should be 32 letters and digits. Copy it again from the Cloudflare dashboard.")
        self.path = f"{API}/accounts/{account}/d1/database/{database}"
        self.http = httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=httpx.Timeout(120, connect=20))
        self.plain = httpx.Client(timeout=httpx.Timeout(120, connect=20))  # signed addresses must not see the token

    def close(self) -> None:
        self.http.close()
        self.plain.close()

    def call(self, method: str, part: str = "", body: dict[str, Any] | None = None) -> Any:
        try:
            response = self.http.request(method, self.path + part, json=body)
            answer = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SourceError(f"Cloudflare could not be reached ({type(exc).__name__}).") from exc
        if not answer.get("success"):
            errors = answer.get("errors") or [{}]
            if response.status_code in (401, 403) or errors[0].get("code") == 10000:
                raise SourceError("Cloudflare refused the token. It needs the permission Account, D1, Edit: "
                                  "Cloudflare does not allow exports with less.")
            if response.status_code == 404:
                raise SourceError("Cloudflare does not know this database. Check the account ID and the database ID.")
            raise SourceError(f"Cloudflare answered: {errors[0].get('message') or response.status_code}")
        return answer["result"]

    def rows(self, sql: str) -> list[dict[str, Any]]:
        return self.call("POST", "/query", {"sql": sql})[0]["results"]

    def wait(self, part: str, body: dict[str, Any], again: dict[str, Any]) -> dict[str, Any]:
        """Start a long job and ask until it is done."""
        result, started, pause = self.call("POST", part, body), time.monotonic(), 1.0
        while result.get("status") != "complete":
            if result.get("error") == "Not currently importing anything.":  # how Cloudflare says that it is over
                break
            if result.get("status") == "error" or result.get("error"):
                raise SourceError(f"Cloudflare stopped: {result.get('error') or 'no reason given'}")
            if time.monotonic() - started > WAIT_AT_MOST:
                raise SourceError("Cloudflare did not finish within half an hour.")
            time.sleep(pause)
            pause = min(pause * 1.5, 10)
            result = self.call("POST", part, {**again, "current_bookmark": result.get("at_bookmark")})
        return result


class D1Source:
    def __init__(self, project):
        self.project = project
        self.d1 = D1(project.options.get("account", "").strip(), project.options.get("database", "").strip(),
                     project.secrets.get("d1_token"))
        self.info: dict[str, Any] = {"server": "Cloudflare D1"}
        self.counts: dict[str, int] = {}
        self.tables: dict[str, int] = {}
        self.estimated: list[str] = []
        self.shape = shape.empty()
        self.links = Links()

    def close(self) -> None:
        self.d1.close()

    def check(self) -> list[str]:
        found = self.d1.call("GET")
        return [f"Cloudflare D1 database {found.get('name', '')}".strip(), *files.check(self.project)]

    def items(self) -> Iterator[Item]:
        self.info["project"] = self.d1.call("GET").get("name", "")
        search = self.d1.rows("SELECT count(*) AS n FROM sqlite_schema WHERE sql LIKE 'CREATE VIRTUAL TABLE%'")[0]["n"]
        # Cloudflare exports search tables only in a form that it cannot import again; SQLite can.
        self.info["only_sqlite"] = bool(search)
        yield Item("database", "database.sql", self._export, meta={"format": "sqlite"})
        yield from files.items(self.project)

    @contextmanager
    def _export(self):
        body: dict[str, Any] = {"output_format": "polling"}
        if self.info["only_sqlite"]:
            body["dump_options"] = {"compatibility": "sqlite3_cli_only"}
        result = self.d1.wait("/export", body, body)
        address = result.get("signed_url") or (result.get("result") or {}).get("signed_url")
        if not address:
            raise SourceError("Cloudflare finished the export but gave no address for it.")
        reader = SqliteReader(self.links)
        try:
            with self.d1.plain.stream("GET", address) as response:
                response.raise_for_status()

                def passing() -> Iterator[bytes]:
                    for chunk in response.iter_bytes(256 * 1024):
                        for _ in reader.feed(chunk):
                            pass
                        yield chunk

                yield IterReader(passing())
            for _ in reader.feed(b"", last=True):
                pass
            self.shape = reader.shape()
            self.tables = reader.counts
            self.counts = {"tables": len(self.tables), "rows": sum(self.tables.values())}
        finally:
            reader.close()
