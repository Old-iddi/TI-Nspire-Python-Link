#!/bin/bash
# Run from the root of the project.
set -euo pipefail
scripts="$PWD/script/macos"
python="${PYTHON:-python3}"
python="$(command -v "$python")"
if [[ "$python" != /* ]]; then python="$PWD/$python"; fi
mkdir -p build/universal
cd build/universal

fetch() {
    local file="$1" url="$2" sha="$3"
    if [[ ! -f "$file" ]]; then
        curl --fail --location --retry 2 "$url" --output "$file.partial"
        mv "$file.partial" "$file"
    fi
    echo "$sha  $file" | shasum -a 256 -c -
}
fetch python.pkg https://www.python.org/ftp/python/3.11.9/python-3.11.9-macos11.pkg b6cfdee2571ca56ee895043ca1e7110fb78a878cee3eb0c21accb2de34d24b55
fetch ffmpeg.tar.xz https://ffmpeg.org/releases/ffmpeg-7.1.3.tar.xz f0bf043299db9e3caacb435a712fc541fbb07df613c4b893e8b77e67baf3adbe
fetch libusb.tar.bz2 https://github.com/libusb/libusb/releases/download/v1.0.27/libusb-1.0.27.tar.bz2 ffaa41d741a8a3bee244ac8e54a72ea05bf2879663c098c82fc5757853441575
fetch tkdnd.tar.gz https://codeload.github.com/petasis/tkdnd/tar.gz/refs/tags/tkdnd-release-test-v2.9.4 cc6d3f0b7daca9564869e29e5db0996caa5f0c03d21c9b7032bad43f0a58121c

if [[ ! -d python-pkg ]]; then
    temp=$(mktemp -d)
    pkgutil --expand-full python.pkg "$temp/python-pkg"
    mv "$temp/python-pkg" .
    rmdir "$temp"
fi
for archive in ffmpeg.tar.xz libusb.tar.bz2 tkdnd.tar.gz; do tar xf "$archive"; done

if [[ -z "${TK86_INCLUDE:-}" ]]; then
    for folder in /opt/homebrew/opt/tcl-tk@8/include /usr/local/opt/tcl-tk@8/include /usr/local/opt/tcl-tk/include; do
        if [[ -f "$folder/tkMacOSXInt.h" ]] && grep -Eq 'TK_VERSION[[:space:]]+"8\.6"' "$folder/tk.h"; then
            export TK86_INCLUDE="$folder"
            break
        fi
    done
fi
: "${TK86_INCLUDE:?Set TK86_INCLUDE to the folder containing the Tcl/Tk 8.6 development headers}"
for archname in x86_64 arm64; do
    target=10.14
    if [[ "$archname" = arm64 ]]; then target=11.0; fi
    tag="macosx_${target/./_}_$archname"
    mkdir -p "$tag"
    args=(--only-binary=:all: --require-hashes --platform "$tag" --implementation cp
          --python-version 311 --abi cp311 --dest "$tag" -r "$scripts/requirements.txt")
    "$python" -m pip download --no-index --find-links "$tag" "${args[@]}" ||
        "$python" -m pip download "${args[@]}"
    bash "$scripts/native.sh" "$archname" "$target"
done
