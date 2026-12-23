"""Fills the setup form from a project's .env file, so keys are not copied by hand."""
from __future__ import annotations

import re
from pathlib import Path

_LINE = re.compile(r"""^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$""")
_NAMES = {
    "supabase_url": ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL", "VITE_SUPABASE_URL", "PUBLIC_SUPABASE_URL"),
    "service_key": ("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_KEY"),
    "db_url": ("SUPABASE_DB_URL", "DATABASE_URL", "POSTGRES_URL_NON_POOLING", "DIRECT_URL"),
    "pg_bin": ("PG_BIN_DIR",),
}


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
    env = read_env(path)
    form: dict = {field: next((env[n] for n in names if env.get(n)), "") for field, names in _NAMES.items()}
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
