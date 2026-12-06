#!/bin/bash
# Build the native parts of the Windows app: libusb (USB access) and a small
# ffmpeg with only what the recorder uses (see link/recorder.py): raw frames
# from a pipe, the microphone through DirectShow, MPEG-4 video and AAC audio
# in MP4/MKV. LGPL build, like the macOS and Linux ones.
# Runs in an MSYS2 UCRT64 shell; the results are kept in $1 for later builds:
#   $1/libusb/libusb-1.0.dll
#   $1/ffmpeg/ffmpeg.exe
set -euo pipefail
dest="$1"
mkdir -p "$dest"
dest="$(cd "$dest" && pwd)"

fetch() {
    local file="$1" url="$2" sha="$3"
    if [[ ! -f "$file" ]]; then
        curl --fail --location --retry 2 "$url" --output "$file.partial"
        mv "$file.partial" "$file"
    fi
    echo "$sha  $file" | sha256sum -c -
}

# Only Windows' own DLLs may be needed: the MinGW runtime is linked in.
check_imports() {
    local binary="$1" dlls
    dlls="$(objdump -p "$binary" | sed -n 's/^\s*DLL Name: //p')"
    if grep -Eiq '^(libgcc|libwinpthread|libstdc)' <<< "$dlls"; then
        echo "$binary needs MinGW runtime DLLs: ${dlls//$'\n'/ }" >&2
        exit 1
    fi
}

libusb_version=1.0.27
if [[ ! -f "$dest/libusb/libusb-1.0.dll" ]]; then
    mkdir -p "$dest/libusb"
    cd "$dest/libusb"
    fetch "libusb-$libusb_version.tar.bz2" \
        "https://github.com/libusb/libusb/releases/download/v$libusb_version/libusb-$libusb_version.tar.bz2" \
        ffaa41d741a8a3bee244ac8e54a72ea05bf2879663c098c82fc5757853441575
    rm -rf "libusb-$libusb_version" build
    tar xf "libusb-$libusb_version.tar.bz2"
    mkdir build
    (
        cd build
        "../libusb-$libusb_version/configure" --disable-static LDFLAGS=-static-libgcc
        make -C libusb -j"$(nproc)"
    )
    cp "build/libusb/.libs/libusb-1.0.dll" .
    cp "libusb-$libusb_version/COPYING" LICENSE
    check_imports libusb-1.0.dll
fi

ffmpeg_version=7.1.3
if [[ ! -f "$dest/ffmpeg/ffmpeg.exe" ]]; then
    mkdir -p "$dest/ffmpeg"
    cd "$dest/ffmpeg"
    fetch "ffmpeg-$ffmpeg_version.tar.xz" "https://ffmpeg.org/releases/ffmpeg-$ffmpeg_version.tar.xz" \
        f0bf043299db9e3caacb435a712fc541fbb07df613c4b893e8b77e67baf3adbe
    rm -rf "ffmpeg-$ffmpeg_version" build
    tar xf "ffmpeg-$ffmpeg_version.tar.xz"
    mkdir build
    (
        cd build
        "../ffmpeg-$ffmpeg_version/configure" --disable-autodetect --disable-x86asm --disable-doc \
            --disable-network --disable-everything --disable-ffplay --disable-ffprobe \
            --enable-ffmpeg --enable-indev=dshow \
            --enable-protocol=file,pipe --enable-demuxer=rawvideo \
            --enable-decoder=rawvideo,wrapped_avframe,pcm_f32le,pcm_s16le,pcm_s32le,pcm_f32be,pcm_s16be,pcm_s32be \
            --enable-encoder=mpeg4,aac --enable-muxer=mp4,matroska \
            --enable-filter=scale,format,aresample,volume,aformat \
            --extra-ldflags=-static
        make -j"$(nproc)" ffmpeg.exe
    )
    cp build/ffmpeg.exe .
    cp "ffmpeg-$ffmpeg_version/COPYING.LGPLv2.1" LICENSE
    check_imports ffmpeg.exe
    if ! grep -Eq '^\s*D\S*\s+dshow\s' <<< "$(./ffmpeg.exe -hide_banner -devices 2>&1)"; then
        echo "ffmpeg.exe was built without the DirectShow input." >&2
        exit 1
    fi
fi
