# Rules for AI agents and contributors

Seyf makes encrypted backups of databases and the files that belong to them (PostgreSQL, MySQL, SQLite, Cloudflare D1, Supabase),
and restores them into a new, empty database. It is not a tool for one provider: keep the wording general. Read [docs/DESIGN.md](docs/DESIGN.md) and
[docs/ENCRYPTION.md](docs/ENCRYPTION.md) first.

## Never
- Write readable user data to the disk outside of an explicit export.
- Log or show a key, a password, a connection string or user data. Clean error text from other tools.
- Write to the database that is backed up, or restore into one that is not empty.
- Delete an old backup because a new one exists. Only `Vault.prune` removes backups.
- Store or send something new without saying so in `src/seyf/terms/` (both languages) and the README. Raise `TERMS` in `controller.py` with it.
- Use a real project, key or backup in tests, screenshots or issues. Use `seyf demo`.

## Code
- Python 3.11+, standard library first. Ask before adding a dependency.
- A new database: one file in `sources/`, one in `targets/`, a reader in `rows.py` ([how](docs/DESIGN.md#adding-a-database)).
- Keys and `age` only in `crypto.py`. No backup logic in `ui/`.
- Raise `SourceError` for problems the user can fix, in plain words that say what to do.
- A change to the vault format needs a new `format` number, and old vaults must still open. Say so in the release notes: earlier versions cannot open the new
  format, so nobody can go back past it.

## Screens
- Look like Windows 11: colours from `Theme.qml`, icons by name from `Icon.qml`, rows with `Card`. Text in `qsTr()`. Plain words, no jargon, no emoji.
- One `highlighted` button per screen. Check light, dark and 780×560.
- Do not start a QML property name with `on` and a capital letter. QML reads it as a signal handler.

## Check
`python -m pytest`, then `seyf demo`. For database work use throwaway local servers, and compare the restored database with the original.
