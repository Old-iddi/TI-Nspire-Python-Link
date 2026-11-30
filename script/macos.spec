import platform
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH).parent
name = "TI-Nspire Python Link"
ffmpeg = shutil.which("ffmpeg")
if not ffmpeg:
    raise SystemExit("Install FFmpeg on the build Mac to include recording support.")

analysis = Analysis(
    [str(root / "main.py")],
    binaries=[(ffmpeg, ".")],
    datas=[(str(root / "LICENSE"), ".")],
    hiddenimports=collect_submodules("link.languages"),
    pathex=[str(root)],
)

# These features are optional for source installs but required in the app.
collected = {entry[0] for entry in analysis.binaries + analysis.datas}
for pattern in ("libusb-1.0*.dylib", "tkinterdnd2/tkdnd/*/*.dylib",
                "copykitten/_copykitten*.so", "PIL/_imaging*.so"):
    if not any(Path(path).match(pattern) for path in collected):
        raise SystemExit(f"Missing bundle dependency matching {pattern}")

exe = EXE(
    PYZ(analysis.pure), analysis.scripts, [],
    exclude_binaries=True, name=name, console=False,
)
BUNDLE(
    exe, analysis.binaries, analysis.datas,
    name=name + ".app",
    bundle_identifier="io.github.depaolaluigi123.ti-nspire-python-link",
    info_plist={
        "LSMinimumSystemVersion": ".".join(platform.mac_ver()[0].split(".")[:2]),
        "NSMicrophoneUsageDescription": "Include microphone audio in calculator screen recordings.",
    },
)
