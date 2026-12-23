# How Seyf works

## Who it is for

One person or a small team with a Supabase project and a Windows PC. They do not want to run a server to have
backups. They want to know one thing: if everything is gone tomorrow, am I safe?

## Principles

1. **Say the truth in one sentence.** The home screen never says "backed up" when a file is missing.
2. **Only read from the project.** Seyf never writes to it.
3. **Keep old data when in doubt.** A failed or partial backup never replaces a good one.
4. **No lock-in.** Everything opens with `age` and PostgreSQL's own tools.

## The parts

| File | Job |
|---|---|
| `crypto.py` | The only place that touches keys and `age` |
| `vault.py` | The backup folder: store once, check, export, remove old ones |
| `sources/` | Where data comes from: Supabase, S3 buckets, demo |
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
2. Open one database snapshot. The table dump, the user dump and the row counts all describe that moment.
3. Encrypt the dumps and files as they arrive. Skip files that have not changed.
4. Write the snapshot, then read the new files back and compare them.
5. Upload to the cloud, if set up. The index goes last, so a half-finished upload never looks complete.
6. Compare row counts with the last accepted backup. If data disappeared, warn and keep every old backup.
7. Otherwise remove backups older than the limit.

A failed backup is tried again after an hour, a partial one after twelve. If only the upload failed, the next
run finishes the upload and does not copy the database again. Every week the newest backup is read again in full.

## The schedule

One Windows task per user starts `seyf run --due` every 30 minutes. It needs no administrator rights and works
while the PC is locked. It does not run after you sign out, because Windows only opens Credential Manager for a
signed-in user. The next run catches up.

## Finding one person

Starting from the user's id, Seyf reads the database copy twice: first for rows that contain the id, then for
rows that point to those rows. The second group is kept apart as "linked", because it can include what other
people wrote. Check it before you send it to anyone. Columns with password, token or secret in their name are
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
