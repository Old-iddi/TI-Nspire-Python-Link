import glob
from pathlib import Path

root = Path(SPECPATH).parent
name = "TI-Nspire-Python-Link"


def system_library(filename):
    found = sorted(glob.glob("/usr/lib/*-linux-gnu/" + filename)
                   + glob.glob("/lib/*-linux-gnu/" + filename))
    if not found:
        raise SystemExit(f"{filename} is not installed on the build system.")
    return (found[0], ".")


analysis = Analysis(
    [str(root / "main.py")],
    binaries=[
        # PyUSB loads libusb with ctypes, so PyInstaller does not find it by itself.
        system_library("libusb-1.0.so.0"),
        # Built by script/linux/ffmpeg.sh
        (str(root / "build/linux/ffmpeg/ffmpeg"), "."),
        # Needed by PulseAudio (through libwrap), but PyInstaller leaves it out
        # as a system library, and not every distribution installs it.
        system_library("libnsl.so.2"),
    ],
    datas=[(str(root / "LICENSE"), ".")],
    # The translations are imported by name at run time.
    hiddenimports=["link.languages." + path.stem
                   for path in (root / "link/languages").glob("strings_*.py")],
    pathex=[str(root)],
    runtime_hooks=[str(root / "script/linux/runtime_hook.py")],
)

# Use the system's font libraries: they must match its font configuration.
analysis.binaries = [entry for entry in analysis.binaries
                     if not entry[0].startswith(("libfontconfig.so", "libfreetype.so"))]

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
