# How backups are encrypted

A backup holds everything your users trusted you with. Seyf assumes that the backup folder, or the cloud
copy of it, will one day end up in the wrong hands.

## The keys

| Key | What it can do | Where it is |
|---|---|---|
| Public key | Encrypt a backup. It cannot open one. | `seyf.json` and the project settings |
| Secret key | Open every backup | `key.age`, locked with your passphrase |
| Recovery key | The same secret key, written out | Shown once. You store it. |
| Check key | Notice changes to a backup. It cannot open one. | Windows Credential Manager |

- Each vault has its own X25519 key pair in the [age](https://age-encryption.org) format.
- `key.age` is the secret key encrypted with your passphrase (scrypt, at least 12 characters).
- The check key is `HMAC-SHA256(secret key, "seyf/mac/v1")`. The secret key cannot be worked out from it.
- Scheduled backups use the public key and the check key, so your passphrase is never saved.
- The app holds the secret key in memory only while the vault is unlocked. It locks when you leave the
  Restore page, or after 10 minutes.
- Database passwords, tokens and storage keys are in Windows Credential Manager, never in a settings file.

## What is in the folder

```
seyf.json                       format, vault id, public key
key.age                         the secret key, locked with the passphrase
objects/ab/<id>.age             the data, each file encrypted separately
snapshots/<name>/index.json     date, counts, and the size and hash of each object
snapshots/<name>/index.mac      proof that the index was not changed
snapshots/<name>/manifest.age   the real names, encrypted
```

- The database copy and downloads are encrypted as they arrive. Readable data is not written to the disk.
- The id of an object is a keyed hash. Nobody can check whether you have a certain photo by hashing it.
- A file is kept only if its download finished without an error and has the expected size.
- The public key is also saved in the project settings. If someone swaps the one in the folder, Seyf stops.

## What someone with the folder can still see

The number of backups and their dates, how many tables, rows, users and files there are, how many rows name a file and how many of those files are missing, the size of each
object, and which objects two backups share. They cannot see names, contents or the address of your database.

## What is readable on your PC

The settings folder `%LOCALAPPDATA%\Seyf` is not encrypted. It holds the project name, folder and service addresses, the names of tables,
columns and buckets, how many rows and files they have, hashes of files, the internal id of the user who uploaded a file (Supabase),
and the log. It holds no rows, no names of files, no passwords and no keys.

## What this does not protect against

- **Malware running as you.** It can use the same Windows account, read the saved database password, and read
  your passphrase as you type it.
- **A weak passphrase.** Whoever has the folder can guess offline. Use four or five unrelated words.
- **Losing both the passphrase and the recovery key.** There is no reset.
- **Deletion.** Encryption does not stop someone from deleting the folder. Keep a cloud copy, and consider
  turning on object lock or versioning there.
- **An exported copy.** "Take the data out" and "Save unencrypted copy" write normal files. Delete them.
- **An intercepted database connection.** The connection to a server on the internet is encrypted, but Seyf only verifies
  the server's certificate if the address asks for it (`sslmode=verify-full`, or `ssl-mode=VERIFY_IDENTITY` for MySQL). Doing it always is on the
  [roadmap](ROADMAP.md). Servers in your own network may be reached without encryption.
- **A copied D1 token.** Cloudflare only allows exports with a token that can also change the database. Limit it to one account.
- **Short-lived tokens (Supabase).** Sessions and refresh tokens are left out, but `auth.users` can hold pending
  confirmation or password reset tokens. Treat an opened backup as secret.

There is no way to change the secret key of a vault. If it leaks, create a new vault and delete the old one.
Changing the passphrase does not help if someone already copied `key.age`.

## Opening a backup without Seyf

With the standard [age](https://github.com/FiloSottile/age) program and your recovery key in `key.txt`:

```powershell
age -d -i key.txt -o manifest.json snapshots\<name>\manifest.age
age -d -i key.txt -o database.dump objects\<ab>\<id>.age
```

`manifest.json` says which object is which file. For PostgreSQL and Supabase the copy is `database.dump`, for `pg_restore`.
For the others it is `database.sql`, for the `mysql` or `sqlite3` command.
