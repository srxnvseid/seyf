# Building the Windows app

```powershell
.venv\Scripts\pip install -e .[build]
packaging\build.ps1 -PgBin "C:\Program Files\PostgreSQL\17\bin"
```

You get `dist\Seyf\Seyf.exe`, which runs from its folder, and `dist\Seyf-Setup-<version>.exe`, the installer.

`-PgBin` is any folder with `pg_dump`, `pg_restore` and `psql` for 64-bit Windows. Use the newest PostgreSQL
version you want to support: `pg_dump` refuses a server that is newer than itself. Only the three tools and the
libraries they load are copied.

The script downloads Inno Setup from NuGet and stops if the file is not the expected one. After building, it runs
`Seyf.exe --self-test`, which loads encryption, Credential Manager, the database driver, the cloud client, the
PostgreSQL tools and every screen from the finished folder. The build stops if one of them is missing.

It also stops if a library would come from another program on your PC, such as Git or Java.

## Choices

- **A folder, not one big exe.** A one-file exe unpacks itself on every start. That is slow, and it is what
  antivirus programs distrust most.
- **No compression of the exe** (UPX), for the same reason.
- **Installs for one user,** so no administrator password is needed.
- **Uninstalling keeps** the backups, settings and keys. It removes the program and its Windows task.

## Publishing a version

1. Raise the number in `src/seyf/__init__.py` and run `python -m pytest`.
2. Run `packaging\build.ps1`.
3. Publish. The tag and the file name must have this form, or Seyf does not offer the version:

```powershell
gh release create v0.2.0 dist\Seyf-Setup-0.2.0.exe --title "Seyf 0.2.0" --notes-file notes.md
```

Drafts and pre-releases are not offered to anyone. Do not replace the file of a published release. Publish a new one.
Do not delete old releases, because people go back to them.

## The Windows warning

The installer is not signed yet. When someone downloads it, Windows may say "Windows protected your PC".
That is about who published the file, not about what is in it. Nothing in the build can switch it off.
What does:

| Way | Cost | Result |
|---|---|---|
| Microsoft Store, as an MSIX package | Free for individuals | Microsoft signs it. No warning. |
| [SignPath Foundation](https://signpath.org) | Free for open source projects | A signed installer. The publisher shown is SignPath Foundation. The warning can stay until enough people have installed it. |
| A certificate of your own | About 150 to 300 dollars a year | Signed in your name. The warning can stay until enough people have installed it. |

The plan is the Store first, then SignPath for the installer on GitHub. SignPath needs a public repository and a
build that runs on GitHub, not on someone's PC.

Microsoft's own explanation:
[SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) ·
[Signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)
