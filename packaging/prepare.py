"""Collects what the build needs in build/: the icon, the version details and the PostgreSQL tools."""
from __future__ import annotations

import shutil
import struct
import sys
from pathlib import Path

import pefile
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QIcon

from seyf import __version__
from seyf.files import remove_folder

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "build"
TOOLS = ("pg_dump.exe", "pg_restore.exe", "psql.exe")
# The C++ runtime is not part of Windows, so a clean PC may not have it. Python comes with a copy.
RUNTIME = "vcruntime140.dll"
WINDOWS = {"advapi32.dll", "crypt32.dll", "kernel32.dll", "secur32.dll", "shell32.dll", "user32.dll", "wldap32.dll", "ws2_32.dll"}
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def icon() -> None:
    app = QGuiApplication([])  # noqa: F841  needed to draw
    drawing, images = QIcon(str(ROOT / "src/seyf/ui/qml/icons/app.svg")), []
    for size in SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        picture = drawing.pixmap(size, size).toImage().scaled(size, size, mode=Qt.TransformationMode.SmoothTransformation)
        picture.setDevicePixelRatio(1)
        picture.save(buffer, "PNG")
        images.append(bytes(buffer.data()))
    offset, table = 6 + 16 * len(SIZES), b""
    for size, png in zip(SIZES, images):
        table += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    (BUILD / "seyf.ico").write_bytes(struct.pack("<HHH", 0, 1, len(SIZES)) + table + b"".join(images))


def version() -> None:
    numbers = tuple(int(n) for n in __version__.split(".")) + (0,)
    texts = {"CompanyName": "Said Sarukhanov", "FileDescription": "Seyf", "FileVersion": __version__,
             "InternalName": "Seyf", "LegalCopyright": "Copyright (c) 2026 Said Sarukhanov. MIT licence.",
             "OriginalFilename": "Seyf.exe", "ProductName": "Seyf", "ProductVersion": __version__}
    strings = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in texts.items())
    (BUILD / "version.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
        f"StringFileInfo([StringTable('040904B0', [{strings}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])",
        encoding="utf-8")


def postgres(source: Path) -> None:
    """Copy the three tools and only the libraries they load."""
    target = BUILD / "pgsql" / "bin"
    target.mkdir(parents=True, exist_ok=True)
    for old in target.iterdir():
        old.unlink()
    todo, done = list(TOOLS), set()
    while todo:
        name = todo.pop()
        if name.lower() in done or name.lower() in WINDOWS or name.lower().startswith("api-ms-win-"):
            continue
        if name.lower() == RUNTIME:
            done.add(RUNTIME)
            shutil.copy2(Path(sys.base_prefix) / RUNTIME, target / RUNTIME)
            continue
        if not (source / name).exists():
            sys.exit(f"{name} is needed by the PostgreSQL tools but is not in {source}")
        done.add(name.lower())
        shutil.copy2(source / name, target / name)
        with pefile.PE(str(source / name), fast_load=True) as pe:
            pe.parse_data_directories(pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"])
            todo += [entry.dll.decode() for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
    print("PostgreSQL files:", ", ".join(sorted(done)))


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True)
    if (ROOT / "dist" / "Seyf").exists():
        remove_folder(ROOT / "dist" / "Seyf")  # PyInstaller fails if Windows marked an old folder read-only
    icon()
    version()
    postgres(Path(sys.argv[1]))
