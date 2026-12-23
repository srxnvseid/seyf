# Roadmap

In order. Nothing here is promised for a date.

## Before 0.2
- A restore into an empty hosted Supabase project and into a real Cloudflare D1 database, written down step by step.
- PostgreSQL 19 tools in the installer.
- Verify the database server's certificate without extra settings.
- Azerbaijani and Russian interface.
- Microsoft Store, so that Windows shows no warning. Then a signed installer ([why](BUILD.md#the-windows-warning)).

## Before 1.0
- **Restore drill:** restore the newest backup into an empty test database on a schedule, and report the result.
- More databases: SQL Server, CockroachDB, Oracle. [How a database is added](DESIGN.md#adding-a-database).
- More file storage: Cloudflare Images, Azure Blob, Cloudinary.
- An independent look at the encryption.
- Sign releases with a key that is not kept on GitHub, and let Seyf check it before updating.

## Later
- Compare two backups: which tables and access rules changed.
- Bring back a single table or a single file.
- Copy only what changed in very large tables.
- Supabase Edge Functions source code in the backup.
- An alert by email or Telegram when no backup was made for some days.
- A yearly reminder to test the passphrase and the recovery key.
- Mac and Linux.

## Not planned
A hosted service, accounts, or tracking.
