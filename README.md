<p align="center"><img src="src/seyf/ui/qml/icons/app.svg" width="88" alt=""></p>
<h1 align="center">Seyf</h1>
<p align="center"><b>Encrypted backups of your Supabase project, on your own PC.</b><br>
English · <a href="README.az.md">Azərbaycanca</a></p>

Seyf is a Windows app that copies your Supabase database, your users and your files to a folder you
choose, encrypts everything, and tells you in one sentence whether you are safe. *Seyf* is the
Azerbaijani word for a safe.

![The home screen: "Your data is backed up", a four week calendar and what the newest backup contains](docs/images/home.png)

> **Early version (0.1).** Backing up, checking and exporting work, and a restore into an empty
> PostgreSQL 17 database gave back identical data. It has not been through a restore into a hosted
> Supabase project yet. Until then, keep whatever backup you have now.

## What it does

- **Copies everything that matters.** Tables, functions, policies, users with their password hashes,
  Supabase Storage, and files you keep in your own R2 or S3 buckets.
- **Runs without your passphrase.** Scheduled backups only need the public half of a key. The half that
  opens them is locked with your passphrase, so nobody can open a backup with what is saved on the PC.
- **Never writes readable data to the disk while backing up.** The database goes from the network
  straight into encryption.
- **Catches up.** If the PC was off at 02:00, the backup is made when it is back.
- **Warns when data disappears.** If a table vanishes or loses half of its rows, Seyf tells you and stops
  deleting old backups until you say it was intended.
- **Finds one person.** Type an email address, a phone number or an id to get that user's account, rows
  and files out of a backup. Useful for data requests and accounts deleted by mistake.
- **Tests backups.** It opens every file and reads the database copy to the end, without touching your project.
- **Does not lock you in.** Files are in the open [age](https://age-encryption.org) format and the database
  copy is a normal `pg_dump` file. You can open both without Seyf.
- **Stores a file once.** Unchanged photos are not copied again.
- **Optional cloud copy** to R2, S3 or B2. It is encrypted before it leaves your PC.

- **Updates and going back.** The installed app tells you about a new version and installs it when you say so. If it
  does not work for you, Settings takes you back to an earlier one.

There is no account, no server and no tracking. The only thing Seyf contacts besides your own project and cloud copy
is GitHub, to ask for new versions. You can turn that off.

## Install

Download `Seyf-Setup` from [Releases](https://github.com/srxnvseid/seyf/releases) and run it. It needs 64-bit
Windows 10 or 11 and nothing else: Python and the PostgreSQL tools are inside. It installs only for you, without an
administrator password.

**Windows may say "Windows protected your PC".** The installer is not signed yet, so Windows does not know who made
it. If you downloaded it from this page and the SHA-256 matches the one in the release, choose **More info**, then
**Run anyway**. If you would rather not, [run it from source](#run-it-from-source).
[What we are doing about it](docs/BUILD.md#the-windows-warning).

## Use it with your project

1. Open Seyf and follow the five steps. You can fill in the keys from a `.env` file.
2. Store the recovery key away from the PC. Without the passphrase and the recovery key, nobody can open
   your backups, including us.

## Run it from source

You need [Python 3.11 or newer](https://www.python.org/downloads/).

```powershell
git clone https://github.com/srxnvseid/seyf
cd seyf
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\seyf demo
```

The demo uses made-up data and does not connect to anything. For a real project, also install the
[PostgreSQL command line tools](https://www.postgresql.org/download/windows/), the same version as your database
or newer. To make the installer yourself, see [docs/BUILD.md](docs/BUILD.md).

| Command | What it does |
|---|---|
| `seyf` | Opens the app |
| `seyf run` | Makes a backup now |
| `seyf status` | Shows how each project is doing |
| `seyf demo` | Opens the app with made-up data |

## What is not in a backup

Edge Functions and their secrets, Vault secrets, dashboard settings, and sign-in sessions. After a restore
your users keep their passwords but have to sign in again.

## Learn more

[How it is encrypted, and what that does not protect you from](docs/ENCRYPTION.md) ·
[How it works](docs/DESIGN.md) · [What comes next](docs/ROADMAP.md) · [Report a security problem](SECURITY.md)

## Licence

[MIT](LICENSE). Seyf uses PySide6 (Qt) and psycopg, which are LGPL ([full list](docs/THIRD-PARTY.md)). Seyf is not made by or connected to Supabase.
