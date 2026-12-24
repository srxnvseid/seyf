<p align="center"><img src="src/seyf/ui/qml/icons/app.svg" width="88" alt=""></p>
<h1 align="center">Seyf</h1>
<p align="center"><b>Encrypted backups of your database and its files, on your own PC.</b><br>
PostgreSQL · MySQL and MariaDB · SQLite · Cloudflare D1 · Supabase<br>
English · <a href="README.az.md">Azərbaycanca</a> · <a href="README.ru.md">Русский</a></p>

Seyf is a Windows app that copies your database, and the photos and documents that belong to it, to a folder you
choose. It encrypts everything, checks it, and can put it all back into a new database. *Seyf* is the Azerbaijani
word for a safe.

![The home screen: "Your data is backed up", a four week calendar and what the newest backup contains](docs/images/home.png)

> **Early version (0.1).** Backups were restored into real PostgreSQL, MySQL, MariaDB and SQLite databases and compared
> with the original. Hosted Supabase and Cloudflare D1 were only tried against stand-ins that answer the same way.
> Try a restore of your own data before you rely on Seyf, and until then keep the backup you have now.

## A backup you can really restore

A person has a profile, the profile has listings, a listing has photos and views. A copy of the tables alone brings
back listings without photos. Seyf treats them as one thing:

- **One moment.** All tables are copied as they were at the same instant, so no row points to one that is not there.
- **Rows and their files.** Seyf finds the columns that name files, and tells you when a file they name is missing.
- **Everything around the rows.** Views, functions, triggers, indexes, access rules, sequences and links between tables.
- **Restore into a new database.** One button puts tables, rows and files back. Then Seyf compares the result with
  what it wrote down when the backup was made: every table, every number of rows, every link, every file.
- **Never over your data.** A restore is refused unless the new database is empty.

## What it works with

| Database | Tested with | Goes back into |
|---|---|---|
| PostgreSQL | 16, 17 | PostgreSQL, the same version or newer |
| MySQL, MariaDB | MySQL 9.7, MariaDB 13.1 | MySQL or MariaDB, whichever it came from |
| SQLite | 3 | A new SQLite file, or Cloudflare D1 |
| Cloudflare D1 | A stand-in | A new D1 database, or an SQLite file |
| Supabase | A stand-in with PostgreSQL 17 | A new Supabase project, with its users and Storage |

The PostgreSQL tools inside Seyf are version 17. For a newer server, install its command line tools and Seyf finds them.

**Files** can be in Supabase Storage, in any storage that speaks S3 (Cloudflare R2, Amazon S3, Backblaze B2, Google
Cloud Storage, MinIO) or in a folder. **Data in one service and images in another?** For example Supabase and Cloudflare R2:
[how to connect them and restore both together](docs/GUIDE.md).

Not yet: SQL Server, Oracle, and storage without S3 such as Cloudflare Images or Azure Blob. See the [roadmap](docs/ROADMAP.md).

## What else it does

- **Runs without your passphrase.** Scheduled backups only need the public half of a key. The half that opens them is
  locked with your passphrase, so nobody can open a backup with what is saved on the PC.
- **Never writes readable data to the disk while backing up.** The data goes from the network straight into encryption.
- **Catches up.** If the PC was off at 02:00, the backup is made when it is back.
- **Warns when data disappears.** If a table vanishes or loses half of its rows, Seyf tells you and stops deleting old
  backups until you say it was intended.
- **Finds one person.** Type an email address, a phone number or an id to get that person's rows, everything that hangs
  on them and their files. Useful for data requests and accounts deleted by mistake.
- **Stores a file once.** Unchanged photos are not copied again.
- **Handles large databases.** Rows are streamed, so memory use stays about the same however big a table is.
- **Does not lock you in.** Files are in the open [age](https://age-encryption.org) format, and the database copy is
  what the database's own tools read: a `pg_dump` file or an SQL script. You can open both without Seyf.
- **Optional cloud copy** to R2, S3 or B2. It is encrypted before it leaves your PC.
- **Updates, and going back.** The installed app downloads a new version in the background and installs it when you say so. If it does
  not work for you, Settings takes you back to an earlier one.

## Privacy: Seyf collects nothing

There is no account, no server, no statistics and no crash reports. The author cannot see who you are, what you back up, your
passphrase or your keys. Seyf only connects to:

| Where | Why |
|---|---|
| Your database and file storage | To read them. During a restore, to write to the new place you name |
| Your cloud copy, if you set one up | Only encrypted files go there |
| GitHub | To ask for new versions and download them. GitHub sees your IP address, as every website does. You can turn this off |

### How your data is protected on your PC

1. Seyf reads the database and encrypts the data in memory, **before anything is written to the disk**.
2. The encrypted files go to the folder you chose. The real file names are encrypted too.
3. Making a backup only needs the key that locks. The key that opens is locked with your passphrase, which is not stored anywhere.
4. Database passwords and storage keys are kept in Windows Credential Manager, never in a file.
5. An opened backup is locked again after 10 minutes, or when you leave the page.

| Encrypted | Readable on your PC |
|---|---|
| Rows, users, files, file names, the structure of the database | Settings, names of tables and buckets, numbers of rows and files, dates, sizes, the uploader's internal number (Supabase), the log |

Readable data is written to the disk only when you ask for it: when you take data out, or restore into a database or folder on
the PC. [All the details](docs/ENCRYPTION.md).

## Who is responsible for what

**You do the encrypting, so you hold the responsibility.** The keys are made on your PC, you choose the passphrase, and you keep the
recovery key. The author has no copy and no way in. Seyf is free, its source code is open to everyone, and it comes without a
warranty. Using it, and what follows from that, is up to you, as far as the law allows.

**The only official copy is on [this page](https://github.com/srxnvseid/seyf).** Anyone may change and share the code. The author does
not control such copies and is not responsible for them.

| What can happen | What it means |
|---|---|
| Passphrase and recovery key are both lost | Nobody can open the backups, including the author |
| Someone else has the recovery key | They can read every backup they get hold of. Start a new backup place and change the database password |
| The PC is stolen, or the disk fails | A backup kept only there is gone. Keep a second copy |
| Malware, or someone else using your Windows account | They can reach the saved keys. Encryption does not protect against that |
| The PC was off, the disk full or a password changed | There may be no new backup. Look from time to time |
| A test restore or an unencrypted copy was forgotten | It holds data of real people. Delete it |
| One of your users wants their data deleted | It stays in older backups until they expire, and comes back if you restore one |
| Data leaked, or was not yours to copy | Telling the right people and having permission are your duties by law |
| Your provider charges for reading and storage | Those costs are yours |
| A bug in Seyf, or the project ends | No support is promised. Your backups still open without Seyf |

Seyf shows the full text when it starts for the first time, and in Settings:
**[Terms of use and privacy](src/seyf/terms/en.md)** · [Azərbaycanca](src/seyf/terms/az.md)

## Install

Download `Seyf-Setup` from [Releases](https://github.com/srxnvseid/seyf/releases) and run it. It needs 64-bit
Windows 10 or 11 and nothing else: Python and the PostgreSQL tools are inside. It installs only for you, without an
administrator password.

**Windows may say "Windows protected your PC".** The installer is not signed yet, so Windows does not know who made
it. If you downloaded it from this page and the SHA-256 matches the one in the release, choose **More info**, then
**Run anyway**. If you would rather not, [run it from source](#run-it-from-source).
[What we are doing about it](docs/BUILD.md#the-windows-warning).

## Use it

1. Open Seyf, read and accept the [terms](src/seyf/terms/en.md), choose your kind of database and follow the five steps. You can fill in the keys from a `.env` file.
2. Store the recovery key away from the PC. Without the passphrase and the recovery key, nobody can open
   your backups, including us.
3. Try **Restore** once with an empty database. It is the only way to know that your backup works.

## Run it from source

You need [Python 3.11 or newer](https://www.python.org/downloads/).

```powershell
git clone https://github.com/srxnvseid/seyf
cd seyf
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\seyf demo
```

The demo uses made-up data and does not connect to anything. You can restore it too. For PostgreSQL and Supabase, also
install the [PostgreSQL command line tools](https://www.postgresql.org/download/windows/), the same version as your
database or newer. To make the installer yourself, see [docs/BUILD.md](docs/BUILD.md).

| Command | What it does |
|---|---|
| `seyf` | Opens the app |
| `seyf run` | Makes a backup now |
| `seyf status` | Shows how each database is doing |
| `seyf demo` | Opens the app with made-up data |

## What is not in a backup

- **Database users and their passwords.** They belong to the server, not to the database.
- **Supabase:** Edge Functions and their secrets, Vault secrets, dashboard settings, and sign-in sessions. After a restore
  your users keep their passwords but have to sign in again.
- **MySQL:** tables that are not InnoDB are copied, but not at exactly the same moment as the rest. Seyf notes which.
- **Timed jobs** are saved but not switched on after a restore, so nothing runs before you are ready.

## Learn more

[Connect a database and its files](docs/GUIDE.md) ·
[How it is encrypted, and what that does not protect you from](docs/ENCRYPTION.md) ·
[How it works](docs/DESIGN.md) · [What comes next](docs/ROADMAP.md) · [Report a security problem](SECURITY.md)

## Licence

[MIT](LICENSE). Seyf uses PySide6 (Qt) and psycopg, which are LGPL ([full list](docs/THIRD-PARTY.md)). Seyf is not made by
or connected to any of the databases and services named here.
