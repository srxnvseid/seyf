# PyInstaller recipe. A folder, not one big exe: a one-file exe unpacks itself on every start,
# which is slow and is what antivirus programs distrust most.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH).parent
sys.path.insert(0, str(root / "src"))
build = root / "build"

a = Analysis(
    [str(root / "packaging" / "launch.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "src/seyf/ui/qml"), "seyf/ui/qml"), (str(root / "src/seyf/terms"), "seyf/terms"), (str(root / "LICENSE"), "."),
           (str(root / "docs/THIRD-PARTY.md"), ".")],
    hiddenimports=["keyring.backends.Windows", "psycopg_binary", *collect_submodules("seyf.sources"), *collect_submodules("seyf.targets")],
    excludes=["tkinter", "unittest", "pytest", "PIL", "numpy", "setuptools", "pip"],
)

# Qt modules and Amazon services that Seyf never uses
QT = ("quick3d", "webengine", "multimedia", "charts", "graphs", "datavis", "pdf", "virtualkeyboard", "sensors", "location",
      "positioning", "designer", "qmltooling", "texttospeech", "scxml", "remoteobjects", "websockets", "webchannel",
      "spatialaudio", "bluetooth", "nfc", "serialport", "sql", "test", "translations", "opengl32sw", "ffmpeg", "avcodec",
      "avformat", "avutil", "swscale", "swresample", "imagine", "material", "universal", "quickcontrols2ios", "quickcontrols2macos",
      "waylandcompositor", "particles", "timeline", "lottie", "vectorimage", "statemachine",
      "qopensslbackend")


def wanted(entry):
    name = entry[0].replace("\\", "/").lower()
    if name.startswith("api-ms-win-") or name == "ucrtbase.dll":
        return False  # part of Windows 10 and 11
    if name.startswith("botocore/data/"):
        rest = name.removeprefix("botocore/data/")
        return "/" not in rest or rest.startswith("s3/")
    if name.startswith("boto3/data/") or name.startswith("boto3/examples/"):
        return name.startswith("boto3/data/s3/")
    if name.startswith("pyside6/"):
        return not any(word in name for word in QT)
    return True


a.binaries = [e for e in a.binaries if wanted(e)]
a.datas = [e for e in a.datas if wanted(e)]

ours = (root, Path(sys.base_prefix))
strangers = [source for _, source, _ in a.binaries if not any(Path(source).resolve().is_relative_to(o) for o in ours)]
if strangers:
    raise SystemExit("Libraries from other programs would be included: " + ", ".join(strangers))

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Seyf", console=False, upx=False,
          icon=str(build / "seyf.ico"), version=str(build / "version.txt"))
COLLECT(exe, a.binaries, a.datas, name="Seyf", upx=False)
