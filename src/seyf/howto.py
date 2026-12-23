"""The instructions that go into every unencrypted copy, so it can be loaded without Seyf."""
from __future__ import annotations

from typing import Any

_START = """\
This folder is NOT encrypted. Delete it when you are done.

Seyf can load a backup into a new, empty database by itself: Restore, "Restore into a new
database". It also checks the result. These steps are for doing it by hand.
Never use them on your live database.
"""

_POSTGRES = """
How to load it into a NEW, EMPTY PostgreSQL database
  $db = "postgresql://user:password@host:5432/name"
  1. If it belongs to other roles than you, create them first: {roles}
  2. pg_restore --no-owner -f database.sql database.dump
     psql $db -f database.sql
     The message 'schema "public" already exists' is expected.
"""

_SUPABASE = """
What is inside
  database.dump    your tables, data, functions and policies
  auth.dump        your users with their password hashes (no sessions)
  extensions.sql   run first
  after.sql        run last
  cron.sql         optional; the jobs start at once

How to load it into a NEW, EMPTY Supabase project
  1. In the new project open Connect and copy the Session pooler address. In PowerShell:
       $db = "postgresql://..."
  2. psql $db -f extensions.sql
  3. pg_restore --no-owner -f auth.sql auth.dump
     psql $db -v ON_ERROR_STOP=1 -1 -c "SET session_replication_role = replica" -f auth.sql
  4. pg_restore --no-owner -f database.sql database.dump
     psql $db -c "SET session_replication_role = replica" -f database.sql
     The message 'schema "public" already exists' is expected.
  5. psql $db -f after.sql
  6. Create the buckets again and upload the folders in files/.

Not in any backup: Edge Functions, their secrets, Vault secrets and dashboard settings.
"""

_MYSQL = """
How to load it into a NEW, EMPTY {server} database
  mysql --default-character-set=utf8mb4 -h host -u user -p name < database.sql    (in cmd.exe)
  events.sql, if it is there, holds timed events. They start running as soon as it is loaded.
"""

_SQLITE = """
How to make a database file from it
  sqlite3 new.db ".read database.sql"
How to load it into a new, empty Cloudflare D1 database
  npx wrangler d1 execute <name> --remote --file=database.sql
"""


def steps(manifest: dict[str, Any]) -> str:
    kind, info = manifest.get("kind", "supabase"), manifest["info"]
    text = {"supabase": _SUPABASE, "postgres": _POSTGRES, "mysql": _MYSQL}.get(kind, _SQLITE)
    text = text.replace("{roles}", ", ".join(info.get("roles", [])) or "none").replace("{server}", info.get("server", "MySQL"))
    if any(i["kind"] == "file" for i in manifest["items"]):
        text += "\nfiles/ holds the files, one folder per bucket.\n"
    return _START + text
