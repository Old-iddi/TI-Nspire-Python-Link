#!/bin/bash
# Build the standalone Windows application (run from the root of the project,
# in an MSYS2 UCRT64 shell). libusb and ffmpeg are compiled with MinGW; the
# application itself is packed by PyInstaller with a Windows Python 3.11.
# PYTHON names that Python (default: "py -3.11", the Python launcher).
set -euo pipefail
name=TI-Nspire-Python-Link
scripts="$PWD/script/windows"
work="$PWD/build/windows"
out_dir="$PWD/dist/windows"
read -ra python <<< "${PYTHON:-py -3.11}"

if [[ "${MSYSTEM:-}" != UCRT64 ]]; then
    echo "Run this script in an MSYS2 UCRT64 shell." >&2
    exit 1
fi

bash "$scripts/native.sh" "$work"

version="$("${python[@]}" -I -c 'import sys; sys.path.insert(0, "script/macos")
from bundle_version import bundle_versions
print(bundle_versions()["CFBundleShortVersionString"])' 2>/dev/null || echo unknown)"

rm -rf "$work/venv"
"${python[@]}" -m venv "$work/venv"
venv_python="$work/venv/Scripts/python.exe"
"$venv_python" -m pip install -q --disable-pip-version-check --only-binary=:all: \
    --require-hashes -r "$scripts/requirements.txt"
"$venv_python" -m PyInstaller --noconfirm --clean --log-level WARN \
    --distpath "$work/dist" --workpath "$work/work" script/windows.spec

app="$work/dist/$name"
cp "$scripts/README.txt" "$app"
cp "$work/ffmpeg/LICENSE" "$app/ffmpeg-LICENSE.txt"
cp "$work/libusb/LICENSE" "$app/libusb-LICENSE.txt"
echo "$version" > "$app/VERSION"

# Only the archive goes in dist/: the unpacked application stays in build/.
rm -rf "$out_dir"
mkdir -p "$out_dir"
archive="$out_dir/$name-windows-x86_64.zip"
"$venv_python" -m zipfile -c "$archive" "$app"
echo "dist/windows/$name-windows-x86_64.zip"
