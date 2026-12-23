"""Fills the setup form from a project's .env file, so keys are not copied by hand."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

_LINE = re.compile(r"""^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$""")
_NAMES = {
    "supabase_url": ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL", "VITE_SUPABASE_URL", "PUBLIC_SUPABASE_URL"),
    "service_key": ("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_KEY"),
    "db_url": ("SUPABASE_DB_URL", "POSTGRES_URL_NON_POOLING", "DATABASE_URL_UNPOOLED", "DIRECT_URL", "DATABASE_URL",
               "POSTGRES_URL", "MYSQL_URL", "MARIADB_URL"),
    "account": ("CLOUDFLARE_ACCOUNT_ID",),
    "database": ("CLOUDFLARE_DATABASE_ID", "CLOUDFLARE_D1_DATABASE_ID", "D1_DATABASE_ID"),
    "d1_token": ("CLOUDFLARE_D1_TOKEN", "CLOUDFLARE_API_TOKEN"),
    "pg_bin": ("PG_BIN_DIR",),
}
_FIELDS = {
    "supabase": ("supabase_url", "service_key", "db_url", "pg_bin"), "postgres": ("db_url", "pg_bin"), "mysql": ("db_url",),
    "sqlite": ("path",), "d1": ("account", "database", "d1_token"),
}
_SCHEMES = {"postgresql": "postgres", "postgres": "postgres", "mysql": "mysql", "mariadb": "mysql"}


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if match := _LINE.match(line):
            value = match[2]
            if value[:1] in "'\"" and len(value) > 1 and value[-1] == value[0]:
                value = value[1:-1]
            values[match[1]] = value
    return values


def setup_form(path: Path) -> dict:
    """The kind of database and its fields, as far as the file tells. Empty when it names no database."""
    env = read_env(path)
    found: dict = {field: next((env[n] for n in names if env.get(n)), "") for field, names in _NAMES.items()}
    found["db_url"] = found["db_url"] or _from_parts(env)
    found["path"] = _sqlite_file(found["db_url"], env, path.parent)
    form: dict = {}
    if kind := _kind(found):
        form = {"kind": kind, **{field: found[field] for field in _FIELDS[kind]}}
    if account := env.get("R2_ACCOUNT_ID"):
        endpoint = f"https://{account}.r2.cloudflarestorage.com"
        keys = {"key_id": env.get("R2_ACCESS_KEY_ID", ""), "secret": env.get("R2_SECRET_ACCESS_KEY", "")}
        if env.get("R2_BUCKET_NAME") and all(keys.values()):
            form["copy_to"] = {"endpoint": endpoint, "names": env["R2_BUCKET_NAME"], **keys}
        media = {"key_id": env.get("R2_MEDIA_ACCESS_KEY_ID") or keys["key_id"],
                 "secret": env.get("R2_MEDIA_SECRET_ACCESS_KEY") or keys["secret"]}
        if env.get("R2_MEDIA_BUCKETS") and all(media.values()):
            form["media"] = {"endpoint": endpoint, "names": env["R2_MEDIA_BUCKETS"], **media}
    return form


def _kind(found: dict[str, str]) -> str:
    if found["supabase_url"]:
        return "supabase"
    if kind := _SCHEMES.get(found["db_url"].partition("://")[0].lower()):
        return kind
    if found["path"]:
        return "sqlite"
    return "d1" if found["database"] else ""


def _from_parts(env: dict[str, str]) -> str:
    """Laravel and others write the address in pieces."""
    scheme = {"mysql": "mysql", "mariadb": "mysql", "pgsql": "postgresql", "postgres": "postgresql"}.get(env.get("DB_CONNECTION", "").lower())
    if not scheme or not env.get("DB_HOST"):
        return ""
    port = env.get("DB_PORT") or ("3306" if scheme == "mysql" else "5432")
    user, password = (quote(env.get(name, ""), safe="") for name in ("DB_USERNAME", "DB_PASSWORD"))
    return f"{scheme}://{user}:{password}@{env['DB_HOST']}:{port}/{quote(env.get('DB_DATABASE', ''), safe='')}"


def _sqlite_file(address: str, env: dict[str, str], folder: Path) -> str:
    """file:./dev.db (Prisma), sqlite:///app.db (SQLAlchemy) or DB_CONNECTION=sqlite (Laravel)."""
    scheme, found, rest = address.partition(":")
    name = rest.partition("?")[0] if found and scheme.lower() in ("file", "sqlite") else ""
    name = name.removeprefix("///") if name.startswith("///") else name.removeprefix("//")
    if not name and env.get("DB_CONNECTION", "").lower() == "sqlite":
        name = env.get("DB_DATABASE") or "database/database.sqlite"
    return str((folder / name).resolve()) if name else ""
