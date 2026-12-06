#!/usr/bin/env python3
"""Create dist/TI-Nspire-Python-Link-python.zip.

The archive holds only what is needed to run the program from source with a
virtual environment (launch.sh / launch-offline-libraries.sh), plus the two
simplified READMEs. It is not tied to an operating system. Standard library
only.
"""
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOP = "TI-Nspire-Python-Link"
OUT = ROOT / "dist" / "TI-Nspire-Python-Link-python.zip"

EXECUTABLE = {"launch.sh", "launch-offline-libraries.sh"}
FILE_MODE = 0o100644 << 16
EXEC_MODE = 0o100755 << 16
DIR_MODE = (0o40755 << 16) | 0x10


def collect():
    """Return (files, dirs): files = {archive path: source}, dirs = set."""
    files = {"main.py": ROOT / "main.py"}
    for src in (ROOT / "link").rglob("*.py"):
        if "__pycache__" in src.parts:
            continue
        files[src.relative_to(ROOT).as_posix()] = src
    for name in ("requirements.txt", "LICENSE", "launch.sh",
                 "launch-offline-libraries.sh"):
        files[name] = ROOT / name
    files["69-ti-nspire-python-link.rules"] = (
        ROOT / "script" / "linux" / "69-ti-nspire-python-link.rules")
    files["README.md"] = ROOT / "script" / "python" / "README.md"
    files["README-it.md"] = ROOT / "script" / "python" / "README-it.md"
    for name in ("README-OFFLINE.md", "README-OFFLINE-it.md"):
        files[f"offline/{name}"] = ROOT / "offline" / name

    missing = [str(p) for p in files.values() if not p.is_file()]
    if missing:
        sys.exit("Error: missing files:\n  " + "\n  ".join(missing))

    dirs = {"offline", "offline/libraries"}
    for rel in files:
        parent = Path(rel).parent
        while parent != Path("."):
            dirs.add(parent.as_posix())
            parent = parent.parent
    return files, dirs


def date_time(path):
    t = time.localtime(path.stat().st_mtime)[:6]
    return t if t[0] >= 1980 else (1980, 1, 1, 0, 0, 0)


def main():
    files, dirs = collect()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()

    entries = [(d + "/", None) for d in dirs] + list(files.items())
    entries.sort(key=lambda e: e[0])
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        zi = zipfile.ZipInfo(TOP + "/", (1980, 1, 1, 0, 0, 0))
        zi.create_system = 3
        zi.external_attr = DIR_MODE
        zf.writestr(zi, b"")
        for rel, src in entries:
            if src is None:
                zi = zipfile.ZipInfo(f"{TOP}/{rel}", (1980, 1, 1, 0, 0, 0))
                zi.external_attr = DIR_MODE
                zi.create_system = 3
                zf.writestr(zi, b"")
                continue
            zi = zipfile.ZipInfo(f"{TOP}/{rel}", date_time(src))
            zi.create_system = 3
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = EXEC_MODE if rel in EXECUTABLE else FILE_MODE
            zf.writestr(zi, src.read_bytes())
    print(OUT)


if __name__ == "__main__":
    main()
