# How Seyf works

## Who it is for

One person or a small team with a database and a Windows PC. They do not want to run a server to have
backups. They want to know one thing: if everything is gone tomorrow, am I safe?

## Principles

1. **Say the truth in one sentence.** The home screen never says "backed up" when a file is missing.
2. **Only read from the source.** Seyf never writes to the database it backs up, and restores only into an empty one.
3. **Keep old data when in doubt.** A failed or partial backup never replaces a good one.
4. **No lock-in.** Everything opens with `age` and the database's own tools.

## The parts

| File | Job |
|---|---|
| `crypto.py` | The only place that touches keys and `age` |
| `vault.py` | The backup folder: store once, check, export, remove old ones |
| `sources/` | Where data comes from: one file per kind of database, plus S3 buckets and folders |
| `targets/` | The way back: loads a backup into a new database or storage |
| `restore.py` | One restore from start to finish, with the comparison at the end |
| `links.py` | Which columns name files, and which of those files are missing |
| `shape.py` | The list of tables, views, triggers and links that a restore is compared with |
| `rows.py`, `sqltext.py` | Read the rows of any database copy, as a stream |
| `engine.py` | One backup from start to finish |
| `schedule.py` | Which planned backups are owed |
| `guard.py` | Notices tables that vanished or shrank |
| `person.py` | Finds one person's data in a backup |
| `remote.py` | The cloud copy |
| `winsched.py` | The Windows task |
| `updates.py` | New versions from GitHub Releases, and going back |
| `viewmodel.py` | Turns the state into what the screens show |
| `ui/` | PySide6 and Qt Quick. No backup logic. |
| `packaging/` | Makes the exe and the installer ([how](BUILD.md)) |

## One backup

1. Work out which planned backups are owed. One backup covers all that were missed.
2. Open one database snapshot. The copy of the tables, the row counts and the list of links all describe that moment.
   While the rows go by, collect every value that looks like the name of a file.
3. Encrypt the dumps and files as they arrive. Skip files that have not changed.
4. Compare the names in the rows with the files that were copied, and write down what is missing.
5. Write the snapshot, then read the new files back and compare them.
6. Upload to the cloud, if set up. The index goes last, so a half-finished upload never looks complete.
7. Compare row counts with the last accepted backup. If data disappeared, warn and keep every old backup.
8. Otherwise remove backups older than the limit.

A failed backup is tried again after an hour, a partial one after twelve. If only the upload failed, the next
run finishes the upload and does not copy the database again. Every week the newest backup is read again in full.

## Each kind of database

| Kind | How one moment is copied | The copy |
|---|---|---|
| PostgreSQL, Supabase | `pg_dump` on an exported snapshot | `pg_dump` file |
| MySQL, MariaDB | `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` | SQL script |
| SQLite | A read transaction on the file | SQL script |
| Cloudflare D1 | Cloudflare's own export, which stops other requests while it runs | SQL script |

Only InnoDB tables take part in a MySQL snapshot. Others are named in the backup as "not one moment".

## Rows and files

Nobody has to say which columns hold photos. A column counts when at least a fifth of its values match files in the
backup, as a full address, a path, or a list inside JSON. From then on, every name in it without a file is reported.

## One restore

1. Check the backup. If it is damaged, stop.
2. Look at the new database. If it is not empty, or older than the backup, stop.
3. Load the structure and the rows. Triggers do not react to old rows.
4. Put the files back, several at a time.
5. Compare with what was written down when the backup was made: rows per table, every table, view, function, trigger, index
   and rule, whether each row finds the rows it points to, and every file.

The result says what is not the same. Seyf never calls a restore complete because nothing complained.

## Adding a database

A new kind needs three things:

1. A class in `sources/` with `check()`, `items()` and `close()`, that fills `counts`, `tables`, `shape` and `links`. Add it to `KINDS`.
2. A way to read its rows in `rows.py`. With that, tests of a backup and "Find one person" work.
3. A class in `targets/` with `prepare()`, `load()`, `finish()` and `look()`. `prepare()` must refuse a database that is not empty.

Storage for files needs `takes()`, `prepare()` and `put()` in `targets/files.py`, and an item list in `sources/`.

## The schedule

One Windows task per user starts `seyf run --due` every 30 minutes. It needs no administrator rights and works
while the PC is locked. It does not run after you sign out, because Windows only opens Credential Manager for a
signed-in user. The next run catches up.

## Finding one person

Seyf first finds the rows that hold the email, phone number or id. From there it follows the links between tables, as far
as they go: a person's listings, then the photos and views of those listings. What only hangs on their rows is kept apart
as "linked", because it can include what other people wrote. Check it before you send it to anyone. Columns with password, token or secret in their name are
left out.

## Updates

The installed app asks GitHub for the list of releases when it starts and once a day. It never installs by itself,
because it holds the keys to a database. After a click it downloads the installer, compares its SHA-256 with the one
GitHub lists, and refuses to continue if they differ or a backup is running. The installer replaces the program and
opens it again.

Going back is the same with an older release. The version you left is not announced again, only a newer one.

What this does not protect from: someone who takes over the project's GitHub account could publish a bad version.
A signature made with a key that is not on GitHub would, and is on the [roadmap](ROADMAP.md).

## The screens

They follow Windows 11: the accent colour and light or dark mode come from Windows Settings, the icons come from the
icon font that Windows itself uses, and settings are rows with the control on the right. As in Windows Settings, a
change is saved at once. Only forms with keys have a Save button.

## Why these tools

- **PySide6 with Qt Quick:** the only Python toolkit we found with a native Windows 11 look, dark mode, screen
  reader support, a tray icon and translation built in. The LGPL allows an MIT app.
- **age:** a small, documented format with several independent implementations.
- **pg_dump:** the tool PostgreSQL itself recommends. Writing our own would be worse.
- **Our own script for MySQL and SQLite:** `mysqldump` cannot be shipped with an MIT app without its GPL terms, and it differs
  between MySQL and MariaDB. The script is compared with the original after every restore.
