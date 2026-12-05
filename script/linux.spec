import glob
import os
from pathlib import Path

root = Path(SPECPATH).parent
name = "TI-Nspire-Python-Link"
profile = os.environ.get("BUILD_PROFILE", "standard")


def find_system_library(filename):
    found = sorted(glob.glob("/usr/lib/*-linux-gnu/" + filename)
                   + glob.glob("/lib/*-linux-gnu/" + filename)
                   + glob.glob("/usr/lib64/" + filename)
                   + glob.glob("/lib64/" + filename))
    return found[0] if found else None


def system_library(filename):
    path = find_system_library(filename)
    if path is None:
        raise SystemExit(f"{filename} is not installed on the build system.")
    return (path, ".")


binaries = [
    # PyUSB loads libusb with ctypes, so PyInstaller does not find it by itself.
    system_library("libusb-1.0.so.0"),
    # Built by script/linux/ffmpeg.sh
    (str(root / f"build/linux-{profile}/ffmpeg/ffmpeg"), "."),
]
# Needed by PulseAudio (through libwrap), but PyInstaller leaves it out as a
# system library, and not every distribution installs it.  Debian 11 has
# libnsl.so.2, while older systems may only have libnsl.so.1: bundle whichever
# one the build system has.
nsl = find_system_library("libnsl.so.2") or find_system_library("libnsl.so.1")
if nsl:
    binaries.append((nsl, "."))


analysis = Analysis(
    [str(root / "main.py")],
    binaries=binaries,
    datas=[(str(root / "LICENSE"), ".")],
    # The translations are imported by name at run time.
    hiddenimports=["link.languages." + path.stem
                   for path in (root / "link/languages").glob("strings_*.py")],
    pathex=[str(root)],
    runtime_hooks=[str(root / "script/linux/runtime_hook.py")],
)

# Use the system's font and zlib libraries: they must match its configuration.
# In particular, CentOS 7 ships zlib 1.2.7, while a newer system libpng needs
# 1.2.9 or later, so bundling the old libz breaks Tk on modern systems.
analysis.binaries = [entry for entry in analysis.binaries
                     if not entry[0].startswith(("libfontconfig.so", "libfreetype.so", "libz.so"))]

# These features are optional for source installs but required in the app.
collected = {entry[0] for entry in analysis.binaries + analysis.datas}
for pattern in ("ffmpeg", "libpulse.so*", "libasound.so*", "libnsl.so*", "libusb-1.0.so*",
                "tkinterdnd2/tkdnd/linux-*/libtkdnd*.so",
                "copykitten/_copykitten*.so", "PIL/_imaging*.so"):
    if not any(Path(path).match(pattern) for path in collected):
        raise SystemExit(f"Missing bundle dependency matching {pattern}")

exe = EXE(
    PYZ(analysis.pure), analysis.scripts, [],
    exclude_binaries=True, name=name, console=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name=name)
