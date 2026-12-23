"""A MySQL or MariaDB database.

The copy is a normal SQL script for the `mysql` program. It is read inside one read-only
transaction, so all tables show the same moment. Seyf writes the script itself instead of using
mysqldump: that keeps every digit of FLOAT values, needs no extra program, and lets Seyf look at
the rows on their way into encryption.
"""
from __future__ import annotations

import re
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pymysql
from pymysql.constants import FIELD_TYPE as F
from pymysql.cursors import SSCursor

from .. import shape
from ..links import Links
from . import Item, IterReader, SourceError, address, files, text_item

BATCH = 256 * 1024
_NUMBERS = {F.DECIMAL, F.NEWDECIMAL, F.TINY, F.SHORT, F.LONG, F.LONGLONG, F.INT24, F.FLOAT, F.DOUBLE, F.YEAR}
_TEXTS = {F.VARCHAR, F.VAR_STRING, F.STRING, F.BLOB, F.TINY_BLOB, F.MEDIUM_BLOB, F.LONG_BLOB, F.JSON, F.ENUM, F.SET}
_SPECIAL = re.compile(rb"[\\'\0\n\r\x1a]")
_ESCAPED = {b"\\": b"\\\\", b"'": b"\\'", b"\0": b"\\0", b"\n": b"\\n", b"\r": b"\\r", b"\x1a": b"\\Z"}
_DEFINER = re.compile(r"\sDEFINER\s*=\s*(?:`(?:[^`]|``)*`|'[^']*'|[^\s@]+)@(?:`(?:[^`]|``)*`|'[^']*'|\S+)", re.IGNORECASE)
_BINARY = 63  # the character set number that marks raw bytes
_CLIENT_ERRORS = {
    1044: "This user may not open that database.", 1045: "The database refused the user or the password.",
    1049: "There is no database with that name on this server.",
}


def ident(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def quoted(value: bytes) -> bytes:
    return b"'" + (_SPECIAL.sub(lambda m: _ESCAPED[m[0]], value) if _SPECIAL.search(value) else value) + b"'"


def parse(url: str) -> address.Address:
    where = address.parse(url, ("mysql", "mariadb", "mysql2"), 3306)
    if not where.database:
        raise SourceError("Add the name of the database to the end of the address: mysql://user:password@host:3306/name")
    return where


def connect(where: address.Address) -> pymysql.Connection:
    """Encrypted unless the server is on this PC or the local network and does not offer it."""
    mode = where.options.get("ssl-mode", where.options.get("sslmode", "")).lower().replace("-", "_")
    options: dict[str, Any] = {}
    if mode in ("disabled", "disable"):
        options["ssl_disabled"] = True
    elif mode in ("verify_ca", "verify_identity", "verify_full"):
        context = ssl.create_default_context(cafile=where.options.get("ssl-ca") or None)
        context.check_hostname = mode != "verify_ca"
        options["ssl"] = context
    elif not where.local or mode in ("required", "require"):
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        options["ssl"] = context
    try:
        conn = pymysql.connect(host=where.host, port=where.port, user=where.user, password=where.password,
                               database=where.database, charset="utf8mb4", use_unicode=False, conv={}, autocommit=True,
                               connect_timeout=20, read_timeout=900, write_timeout=900, program_name="seyf", **options)
    except pymysql.err.MySQLError as exc:
        code = exc.args[0] if exc.args else 0
        text = where.hide(str(exc.args[-1] if exc.args else exc))
        raise SourceError(_CLIENT_ERRORS.get(code) or "The database could not be reached. Check your internet connection "
                          f"and the database address. ({text})") from exc
    except RuntimeError as exc:  # the driver needs another package to send this kind of password unencrypted
        raise SourceError("The server wants an encrypted connection. Add ?ssl-mode=required to the database address.") from exc
    run(conn, "SET SESSION sql_mode = '', time_zone = '+00:00', sql_quote_show_create = 1")
    for setting in ("net_write_timeout = 900", "net_read_timeout = 900", "group_concat_max_len = 1000000"):
        run(conn, f"SET SESSION {setting}")
    return conn


def run(conn: pymysql.Connection, sql: str | bytes) -> None:
    conn.query(sql)


def ask(conn: pymysql.Connection, sql: str) -> list[tuple[Any, ...]]:
    """Small answers, as text."""
    with conn.cursor() as cursor:
        cursor.execute(sql)
        return [tuple(v.decode("utf-8", "replace") if isinstance(v, bytes) else v for v in row) for row in cursor.fetchall()]


def objects_of(conn: pymysql.Connection) -> dict[str, list[tuple[str, ...]]]:
    """Everything in the database, by kind."""
    found: dict[str, list[tuple[str, ...]]] = {"tables": [], "views": [], "sequences": []}
    for name, kind, engine in ask(conn, "SELECT TABLE_NAME, TABLE_TYPE, ENGINE FROM information_schema.TABLES "
                                        "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME"):
        part = "views" if "VIEW" in kind else "sequences" if kind == "SEQUENCE" else "tables"
        found[part].append((name, engine or ""))
    found["routines"] = ask(conn, "SELECT ROUTINE_NAME, ROUTINE_TYPE FROM information_schema.ROUTINES "
                                  "WHERE ROUTINE_SCHEMA = DATABASE() ORDER BY 1, 2")
    found["triggers"] = ask(conn, "SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = "
                                  "DATABASE() ORDER BY EVENT_OBJECT_TABLE, ACTION_TIMING, EVENT_MANIPULATION, ACTION_ORDER")
    found["events"] = ask(conn, "SELECT EVENT_NAME FROM information_schema.EVENTS WHERE EVENT_SCHEMA = DATABASE() ORDER BY 1")
    return found


def describe(conn: pymysql.Connection) -> dict[str, Any]:
    """See shape.py."""
    found = objects_of(conn)
    relations: dict[tuple[str, str], dict[str, Any]] = {}
    for table, name, column, to, to_column in ask(
            conn, "SELECT TABLE_NAME, CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                  "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_SCHEMA = "
                  "DATABASE() ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION"):
        r = relations.setdefault((table, name), {"table": table, "columns": [], "to": to, "to_columns": []})
        r["columns"].append(column)
        r["to_columns"].append(to_column)
    indexes = ask(conn, "SELECT DISTINCT TABLE_NAME, INDEX_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE()")
    return {"objects": {
        "tables": [n for n, _ in found["tables"]], "views": [n for n, _ in found["views"]],
        "functions": [f"{n} ({k.lower()})" for n, k in found["routines"]], "triggers": [n for n, _ in found["triggers"]],
        "indexes": sorted(f"{t}.{i}" for t, i in indexes), "sequences": [n for n, _ in found["sequences"]],
    }, "relations": list(relations.values()), "broken": {}}


def _block(code: str) -> str:
    """Code with ; inside, for the `mysql` program: it needs another sign for the end."""
    end = next(e for e in (";;", "$$", "//", "~~~~") if e not in code)
    return f"DELIMITER {end}\n{code}{end}\nDELIMITER ;\n"


class Dump:
    def __init__(self, conn: pymysql.Connection, counts: dict[str, int], links: Links):
        self.conn, self.counts, self.links = conn, counts, links
        self.found = objects_of(conn)

    def _create(self, what: str, name: str, column: int) -> tuple[str, tuple[Any, ...]]:
        row = ask(self.conn, f"SHOW CREATE {what} {ident(name)}")[0]
        if not row[column]:
            raise SourceError(f"This database user may not read the code of {name}, so the backup would be incomplete. "
                              "Use the user that owns the database, or run: GRANT SHOW_ROUTINE ON *.* TO the user.")
        # The user who made it may not exist on another server. Whoever restores it becomes the owner.
        return _DEFINER.sub("", row[column], count=1), row

    def script(self) -> Iterator[bytes]:
        charset, collation = ask(self.conn, "SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME FROM "
                                            "information_schema.SCHEMATA WHERE SCHEMA_NAME = DATABASE()")[0]
        yield ("-- Load it into an empty database: mysql name < database.sql\nSET NAMES utf8mb4;\nSET time_zone = '+00:00';\n"
               "SET foreign_key_checks = 0;\nSET unique_checks = 0;\nSET sql_mode = 'NO_AUTO_VALUE_ON_ZERO';\n"
               f"ALTER DATABASE CHARACTER SET {charset} COLLATE {collation};\n").encode()
        for name, _ in self.found["sequences"]:
            yield f"{self._create('SEQUENCE', name, 1)[0]};\n".encode()
            following = ask(self.conn, f"SELECT next_not_cached_value FROM {ident(name)}")[0][0]
            yield f"DO SETVAL({ident(name)}, {following}, 0);\n".encode()
        for name, _ in self.found["tables"]:
            yield f"{self._create('TABLE', name, 1)[0]};\n".encode()
            yield from self._rows(name)
        yield from self._code("FUNCTION", [n for n, k in self.found["routines"] if k == "FUNCTION"])
        yield from self._code("PROCEDURE", [n for n, k in self.found["routines"] if k != "FUNCTION"])
        yield from self._views()
        yield from self._code("TRIGGER", [n for n, _ in self.found["triggers"]])
        yield b"SET unique_checks = 1;\nSET foreign_key_checks = 1;\n"

    def _rows(self, table: str) -> Iterator[bytes]:
        columns = ask(self.conn, "SELECT COLUMN_NAME, DATA_TYPE, GENERATION_EXPRESSION FROM information_schema.COLUMNS WHERE "
                                 f"TABLE_SCHEMA = DATABASE() AND TABLE_NAME = {quoted(table.encode()).decode()} ORDER BY ORDINAL_POSITION")
        columns = [(name, kind.lower()) for name, kind, computed in columns if not computed]
        wanted = [f"{ident(n)}+0e0" if k == "float" else f"CAST({ident(n)} AS CHAR)" if k in ("uuid", "inet4", "inet6")
                  else ident(n) for n, k in columns]  # a plain FLOAT comes back rounded to six digits
        head = f"INSERT INTO {ident(table)} ({', '.join(ident(n) for n, _ in columns)}) VALUES ".encode()
        rows: list[bytes] = []
        size = total = 0
        with self.conn.cursor(SSCursor) as cursor:
            cursor.execute(f"SELECT {', '.join(wanted)} FROM {ident(table)}")
            writers = [self._writer(table, name, field) for (name, _), field in zip(columns, cursor._result.fields)]
            for row in cursor:
                rows.append(b"(" + b", ".join([b"NULL" if v is None else w(v) for w, v in zip(writers, row)]) + b")")
                size += len(rows[-1])
                total += 1
                if size > BATCH:
                    yield head + b", ".join(rows) + b";\n"
                    rows, size = [], 0
        if rows:
            yield head + b", ".join(rows) + b";\n"
        self.counts[table] = total

    def _writer(self, table: str, column: str, field):
        if field.type_code in _NUMBERS:
            return bytes
        if field.type_code in _TEXTS and (field.charsetnr != _BINARY or field.type_code == F.JSON):
            see = self.links.watch(table, column)

            def text(value: bytes) -> bytes:
                if b"." in value:
                    see(value.decode("utf-8", "replace"))
                return quoted(value)

            return text
        if field.type_code in _TEXTS or field.type_code in (F.BIT, F.GEOMETRY) or field.charsetnr == _BINARY and \
                field.type_code not in (F.DATE, F.NEWDATE, F.TIME, F.DATETIME, F.TIMESTAMP):
            return lambda value: b"0x" + value.hex().encode() if value else b"''"
        return quoted

    def _code(self, what: str, names: list[str]) -> Iterator[bytes]:
        for name in names:
            code, row = self._create(what, name, 2)
            yield f"SET sql_mode = {quoted((row[1] or '').encode()).decode()};\n{_block(code)}".encode()
        yield b"SET sql_mode = 'NO_AUTO_VALUE_ON_ZERO';\n"

    def _views(self) -> Iterator[bytes]:
        """First stand-ins for all, then the real ones, because views can use each other in any order."""
        names = [n for n, _ in self.found["views"]]
        for name in names:
            columns = ask(self.conn, f"SHOW COLUMNS FROM {ident(name)}")
            yield f"CREATE VIEW {ident(name)} AS SELECT {', '.join(f'1 AS {ident(c[0])}' for c in columns)};\n".encode()
        for name in names:
            code, _ = self._create("VIEW", name, 1)
            yield (re.sub(r"^CREATE\s+", "CREATE OR REPLACE ", code, count=1) + ";\n").encode()

    def events(self) -> str:
        lines = ["-- Optional. Timed events; they start running as soon as this is loaded.\n"]
        for name, in self.found["events"]:
            code, row = self._create("EVENT", name, 3)
            lines.append(f"SET sql_mode = {quoted((row[1] or '').encode()).decode()};\nSET time_zone = "
                         f"{quoted((row[2] or 'SYSTEM').encode()).decode()};\n{_block(code)}")
        return "".join(lines) if len(lines) > 1 else ""


class MysqlSource:
    def __init__(self, project):
        self.project = project
        self.where = parse(project.secrets.get("db_url"))
        self.info: dict[str, Any] = {"project": self.where.database}
        self.counts: dict[str, int] = {}
        self.tables: dict[str, int] = {}
        self.estimated: list[str] = []
        self.shape = shape.empty()
        self.links = Links()
        self.conn: pymysql.Connection | None = None

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    def check(self) -> list[str]:
        self.conn = connect(self.where)
        version = ask(self.conn, "SELECT VERSION()")[0][0]
        count = len(objects_of(self.conn)["tables"])
        return [f"{product(version)} with {count} tables", *files.check(self.project)]

    def items(self) -> Iterator[Item]:
        self.conn = connect(self.where)
        self.info["server"] = product(ask(self.conn, "SELECT VERSION()")[0][0])
        run(self.conn, "SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        run(self.conn, "START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        self.shape = describe(self.conn)
        dump = Dump(self.conn, self.tables, self.links)
        # Old table types know no transactions, so rows written during the backup may be half in
        self.info["not_one_moment"] = [n for n, engine in dump.found["tables"] if engine.lower() not in ("innodb", "rocksdb", "")]
        yield Item("database", "database.sql", self._opened(dump), meta={"format": "mysql"})
        self.counts = {"tables": len(self.tables), "rows": sum(self.tables.values())}
        if events := dump.events():
            yield text_item("sql", "events.sql", events)
        self.close()  # do not hold a transaction open while files download
        yield from files.items(self.project)

    def _opened(self, dump: Dump):
        @contextmanager
        def opened():
            try:
                yield IterReader(dump.script())
            except pymysql.err.MySQLError as exc:
                raise SourceError(f"The database stopped the copy: {exc.args[-1] if exc.args else exc}") from exc

        return opened


def product(version: str) -> str:
    number = version.split("-")[0]
    return f"MariaDB {number}" if "mariadb" in version.lower() else f"MySQL {number}"
