# Terms of use and privacy

Version 2 · 25 December 2026

**In short:** Seyf collects nothing about you. Everything happens on your PC, with your keys. That is why the responsibility for the data, the passphrase and the result is yours too. Seyf is free and open source, and comes without any warranty.

## 1. What Seyf is, and which copy is the official one

Seyf makes encrypted backups of a database and the files that belong to it. Its author is Said Sarukhanov (srxnvseid on GitHub).

- The only official copy is on the author's own page: github.com/srxnvseid/seyf
- The source code is open to everyone. Under the MIT licence, anyone may take it, change it and share it.
- The author has no control over a copy that someone else changed or that comes from another place, and is not responsible for it. Such a copy could steal your data.
- Compare the SHA-256 of the file you downloaded with the one on the official page.

## 2. What does Seyf collect? Nothing

There is no account, no server, no statistics, no advertising and no crash reports. The author does not see, and cannot see, who you are, which database you back up, what is in your backups, your passphrase or your keys.

On the internet, Seyf only connects to:

- **Your database and file storage.** To read the data. During a restore, to write to the new place you name.
- **Your cloud copy,** if you set one up. Only encrypted files go there.
- **GitHub.** To ask for a new version, and to download it in the background. It is only installed when you say so. If GitHub cannot be reached, Seyf tries again every 15 minutes. Like every website, GitHub sees your IP address. You can turn off the download, or the check too, in Settings.

These services have their own rules, and Seyf is not responsible for them. GitHub only shows the author the total number of downloads.

## 3. How it works on your PC

1. Seyf reads the database and encrypts the data in memory, **before anything is written to the disk** (the open age format, X25519 and ChaCha20-Poly1305).
2. The encrypted files go to the folder you chose. The real names of files are encrypted too.
3. Making a backup only needs the key that locks. The key that opens is locked with your passphrase, and the passphrase itself is not stored anywhere.
4. Database passwords and storage keys are kept in Windows Credential Manager, protected by your Windows account.
5. When you open a backup, the key is only in memory. It is locked again when you leave the Restore page, or after 10 minutes.

**What stays unencrypted on your PC:** settings (project name, folder, addresses of services, schedule), names of tables and buckets, numbers of rows and files, the internal number of the user who uploaded a file (Supabase), and the log. Someone who gets hold of the backup folder can see dates, counts and sizes, but not the content.

**When is readable data written to the disk?** Only when you ask for it: when you take the data out into a folder, save one person's data, or restore into a new database or folder on the PC.

## 4. You do the encrypting

Seyf is a tool. The pair of keys is made on your PC, you choose the passphrase, and you keep the recovery key. The author has no copy, no hidden way in and no way to reset the passphrase. That protects you. It also means that if you lose the keys, the author cannot help.

## 5. What you are responsible for

- Having the right or the permission to copy the data.
- Keeping the passphrase and the recovery key in a safe place away from the PC.
- Looking whether backups are really made, and trying a restore into an empty database from time to time.
- Keeping a second copy somewhere else.
- Protecting the PC, the Windows account and the backup folder.
- Giving Seyf keys that can only read, wherever possible.
- The laws about your users' personal data. You decide why and how that data is processed. The author has no access to it, and so does not process it on your behalf.

## 6. What can happen

**The passphrase and the recovery key are both lost.** The backups stay locked for good. Nobody can open them.

**Someone else has the recovery key or the passphrase.** If they can also reach the backup folder, they can read everything. Changing the passphrase does not help. Set up a new backup place, delete the old one and change the database password.

**The PC is stolen or the disk fails.** If the only backup was there, it is gone. Without the passphrase the content cannot be read, but someone who gets into your Windows account can use the saved database password.

**The PC has malware.** A harmful program running as you can read the passphrase as you type it and the saved keys, and delete the backups. Encryption does not protect against that.

**Other people use the PC.** Someone who shares your Windows account, or is an administrator, may reach the saved keys of the database.

**A backup was not made.** The PC may be off, the internet down, the disk full or the password changed. Seyf tries to tell you, but you have to look from time to time.

**A backup is incomplete.** Some files may be unreadable, and some things are never part of a backup (the README lists them). Seyf shows what it knows, but it cannot notice every case.

**A restore is not what you expected.** The new database may have another version, other permissions or other extensions. Seyf compares the result, but the last check is yours. Only switch your live app over after you have looked.

**A database restored as a test was left open.** It holds data of real people. Delete it after the test.

**An unencrypted copy was forgotten.** Anyone can read data that was taken out into a folder. Delete it when you are done. Also check whether it went into a synced cloud folder or the recycle bin.

**A user asked you to delete their data.** Even if you delete it from the database, it stays in older backups until they expire. Telling the user and choosing how long to keep backups is up to you. If you restore an old backup, the deleted data comes back and has to be deleted again.

**Old backups were deleted.** Seyf removes them when the time you chose is over. If you need them longer, change it beforehand.

**Data has leaked.** The law says whom to inform and when, and that is your duty.

**The data is not yours.** To copy the database of an employer or a client, you need their permission.

**Costs and limits.** Database and cloud services may charge you for reading, downloading and storing. Cloudflare D1 does not answer other requests while a backup is made. Choose a quiet hour.

**A new version causes a problem.** You can go back to an earlier one, but an old version may not open a backup in a newer format. The release notes say so.

**A bug is found in Seyf.** Every program can have bugs, and Seyf has not had an independent security review yet. Do not rely on one backup or one program.

**The project ends.** The author does not promise support, fixes or new versions. Your backups are not lost: they can be opened without Seyf, with the open age program and your recovery key.

**Someone demands your data from the author.** The author has nothing, so there is nothing to hand over.

**You asked for help on GitHub.** Everyone can see what you write there. Do not post keys, addresses, names or real data.

**Systems that lives or livelihoods depend on.** In health care, finance and similar fields, Seyf must not be your only backup.

## 7. Liability

Seyf is provided "as is". There is no warranty that it works without interruption or errors, or that it suits a certain purpose.

Using Seyf is your decision, and you bear the consequences. As far as the law allows, the author is not liable for lost data, leaked data, downtime, lost income, fines, service charges or claims of third parties.

These terms do not limit liability or rights that the law does not allow to be limited. The rights given by the MIT licence stay as they are.

## 8. Agreement and changes

- By choosing "Accept" you confirm that you have read these terms and agree to them. If you use Seyf for a company, you confirm that you are allowed to do so.
- If you do not agree, do not use Seyf.
- The date of your agreement is only kept on your PC and is not sent anywhere.
- If the terms change in an important way, Seyf shows them again. Automatic backups that you set up earlier do not stop meanwhile, so that your data does not stay unprotected.
- Removing Seyf leaves the backups, settings and keys. To delete them too, delete the backup folder, the folder %LOCALAPPDATA%\Seyf and the entries in Windows Credential Manager with "Seyf/" in their name.
