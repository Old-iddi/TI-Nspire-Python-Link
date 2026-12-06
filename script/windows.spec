from pathlib import Path

root = Path(SPECPATH).parent
name = "TI-Nspire-Python-Link"
# Built by script/windows/native.sh
native = root / "build/windows"

analysis = Analysis(
    [str(root / "main.py")],
    binaries=[
        # PyUSB loads libusb with ctypes, so PyInstaller does not find it by itself.
        (str(native / "libusb/libusb-1.0.dll"), "."),
        (str(native / "ffmpeg/ffmpeg.exe"), "."),
    ],
    datas=[(str(root / "LICENSE"), ".")],
    # The translations are imported by name at run time.
    hiddenimports=["link.languages." + path.stem
                   for path in (root / "link/languages").glob("strings_*.py")],
    pathex=[str(root)],
    runtime_hooks=[str(root / "script/windows/runtime_hook.py")],
)

# These features are optional for source installs but required in the app.
collected = {entry[0] for entry in analysis.binaries + analysis.datas}
for pattern in ("ffmpeg.exe", "libusb-1.0.dll", "tkinterdnd2/tkdnd/win-x64/libtkdnd*.dll",
                "copykitten/_copykitten*.pyd", "PIL/_imaging*.pyd"):
    if not any(Path(path).match(pattern) for path in collected):
        raise SystemExit(f"Missing bundle dependency matching {pattern}")

exe = EXE(
    PYZ(analysis.pure), analysis.scripts, [],
    exclude_binaries=True, name=name, console=False,
    # PyInstaller converts the PNG to an .ico with Pillow.
    icon=str(root / "assets/icon.png"),
)
COLLECT(exe, analysis.binaries, analysis.datas, name=name)
