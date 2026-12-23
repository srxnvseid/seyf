# Connect a database and its files

Many projects keep their text in one service and their photos in another: rows in Supabase, images in Cloudflare R2. The
two do not know about each other. A backup of only one is half a backup: the listing comes back, its photos do not.

Seyf copies both in one run, checks that they belong together, and puts both back.

## How the two are connected

You give Seyf the database and the storage. It works out the connection by itself, from what your rows contain:

| A row holds | A file in the bucket | Matched |
|---|---|---|
| `https://media.example.com/listings/42.webp` | `listings/42.webp` | Yes, the web address is taken off |
| `listings/42.webp` | `listings/42.webp` | Yes |
| `42.webp` | `listings/42.webp` | Yes, when the files share the same start |
| `["a.webp", "b.webp"]` in a JSON column | `a.webp`, `b.webp` | Yes, each one |
| Only an id, such as `42` | `listings/42.webp` | No. The file is copied, but Seyf cannot say when it is missing |

After a backup, the home screen says how many files your rows name, and how many of those were already gone. If it shows
nothing although your rows name files, the wrong bucket is probably connected.

The database is copied first, the files right after it. A photo uploaded in between is an extra file, which does no harm. A
photo deleted in between is reported as missing.

## Which case is yours

| Your project | In setup, choose Database | And under Photos and documents |
|---|---|---|
| Supabase for everything | Supabase | In Supabase Storage |
| **Supabase, images in R2 or S3** | Supabase | Also in other storage buckets |
| Neon, Railway or your own PostgreSQL, images in S3 | PostgreSQL | In storage buckets |
| Cloudflare D1, images in R2 | Cloudflare D1 | In storage buckets |
| MySQL or MariaDB on your own server, uploads in a folder | MySQL or MariaDB | In a folder on this PC |
| SQLite and a folder of uploads | SQLite | In a folder on this PC |
| Files inside the database | Any | There are none, or they are in the database |

Several buckets are fine: write their names with commas between them. All of them must belong to the same storage account.
If you have buckets and a folder, choose one in setup and add the other in **Settings, What is backed up**.

## Example: Supabase for data, Cloudflare R2 for images

### Back up

1. **Database address.** In Supabase, press **Connect** and copy the **Session pooler** address. Put your database password in
   place of `[YOUR-PASSWORD]`.
2. **Secret key.** In Supabase: Project Settings, API Keys. Seyf uses it to read Supabase Storage.
3. **R2 keys.** In Cloudflare: R2, Manage API tokens, create a token with **Object Read** for only the buckets your app uses.
   Copy the Access Key ID and the Secret Access Key.
4. **Seyf.** Choose Supabase and fill in the three fields. Under **Photos and documents** choose **Also in other storage
   buckets**. The address is `https://<account id>.r2.cloudflarestorage.com`. Name every bucket, also private ones.
5. Press **Test connection**. It must name the database and the number of buckets.
6. Finish the setup. When the first backup is done, look at **Files named in rows** on the home screen.

### Restore both together

1. **Make the new places.** A new Supabase project, and one new, empty R2 bucket for each old one. Create an R2 token with
   **Object Read & Write** for the new buckets.
2. In Seyf: **Restore**, unlock, choose the backup, open **Restore into a new database**.
3. Fill in the new project's address, key and database address.
4. Under **Put the files into** choose **New storage buckets**. Seyf shows the old bucket names. Name the new ones in the same
   order: the first new bucket gets the files of the first old one.
5. Press **Restore**. Users, rows and Supabase Storage go to the new project, the other files to the new buckets.
6. Read the result. **Links between rows and files** says whether every photo that a row names is there.

### Point your app to the new places

The data is back, but your app still talks to the old addresses.

- **Images on your own domain** (`https://media.example.com/...`): connect that domain to the new bucket. The addresses in the
  rows stay right, and nothing in the database has to change. This is the best reason to use your own domain for images.
- **Images on an address of the provider** (`https://pub-....r2.dev/...` or `https://<ref>.supabase.co/storage/...`): the new
  bucket has a new address. Seyf names the columns with full addresses after the restore. Change them in the new database:

  ```sql
  update photos
  set url = replace(url, 'https://old-address/', 'https://new-address/')
  where url like 'https://old-address/%';
  ```

- **Rows that hold only a path** need no change. Change the address in the settings of your app.
- **Keys and bindings** in your app: the database address, the API keys, and the bucket names or bindings of your Workers.
- **What is not in a backup**: Supabase Edge Functions and their secrets, sign-in providers and other dashboard settings.
  Public access, domains and access rules of buckets also have to be set again.
- **Timed jobs** are not switched on. Turn them on when the app works.

## Example: Cloudflare D1 and R2

The same, with an API token instead of a database address. Backing up needs a token with the permission **Account, D1, Edit**,
because Cloudflare does not allow exports with less. The keys for R2 are separate. To restore, create an empty D1 database and
empty buckets. Afterwards change the database id and the bucket names in the configuration of your Worker.

D1 does not answer other requests while it is exported. Choose a quiet hour for the schedule.

## Try it before you need it

Restore once into test places, open a few records with photos, then delete the test places. They hold the real data of your users,
so do not leave them open to anyone. If the result is not what you expected, [open an issue](https://github.com/srxnvseid/seyf/issues)
without names, addresses or keys.

Restoring Supabase and separate buckets together was tested with stand-ins for both services, not with the hosted ones yet.
