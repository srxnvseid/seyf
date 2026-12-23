# Roadmap

In order. Nothing here is promised for a date.

## Before 0.2
- A test restore into an empty hosted Supabase project, written down step by step.
- Verify the database server's certificate.
- Azerbaijani and Russian interface.
- Microsoft Store, so that Windows shows no warning. Then a signed installer ([why](BUILD.md#the-windows-warning)).

## Before 1.0
- **Restore drill:** one button that restores the newest backup into an empty test project and compares the counts.
- Restore from the app into a new project, including buckets and files. It refuses a project that is not empty.
- An independent look at the encryption.
- Sign releases with a key that is not kept on GitHub, and let Seyf check it before updating.

## Later
- Compare two backups: which tables and policies changed.
- Bring back a single table or a single file.
- Edge Functions source code in the backup.
- An alert by email or Telegram when no backup was made for some days.
- A yearly reminder to test the passphrase and the recovery key.
- Mac and Linux.
- Sources other than Supabase.

## Not planned
A hosted service, accounts, or tracking.
