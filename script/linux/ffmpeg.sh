#!/bin/bash
# Build a small ffmpeg with only what the recorder uses (see link/recorder.py):
# raw frames from a pipe, the microphone through PulseAudio or ALSA, MPEG-4
# video and AAC audio in MP4/MKV. LGPL build, like the macOS one.
# Runs in the build container; the result is kept in $1 for later builds.
set -euo pipefail
dest="$1"
version=7.1.3
sha=f0bf043299db9e3caacb435a712fc541fbb07df613c4b893e8b77e67baf3adbe
if [[ -x "$dest/ffmpeg" ]]; then exit 0; fi

mkdir -p "$dest"
cd "$dest"
archive="ffmpeg-$version.tar.xz"
if [[ ! -f "$archive" ]]; then
    curl --fail --location --retry 2 "https://ffmpeg.org/releases/$archive" --output "$archive.partial"
    mv "$archive.partial" "$archive"
fi
echo "$sha  $archive" | sha256sum -c -
rm -rf "ffmpeg-$version" build
tar xf "$archive"
mkdir build
cd build
"../ffmpeg-$version/configure" --disable-autodetect --disable-x86asm --disable-doc \
    --disable-network --disable-everything --disable-ffplay --disable-ffprobe \
    --enable-ffmpeg --enable-libpulse --enable-alsa --enable-indev=pulse,alsa \
    --enable-protocol=file,pipe --enable-demuxer=rawvideo \
    --enable-decoder=rawvideo,wrapped_avframe,pcm_f32le,pcm_s16le,pcm_s32le,pcm_f32be,pcm_s16be,pcm_s32be \
    --enable-encoder=mpeg4,aac --enable-muxer=mp4,matroska \
    --enable-filter=scale,format,aresample,volume,aformat
make -j"$(nproc)" ffmpeg
# Find the PulseAudio and ALSA libraries bundled next to it, including the
# libraries they load in turn (DT_RPATH, unlike RUNPATH, applies to those).
patchelf --force-rpath --set-rpath '$ORIGIN' ffmpeg
cp "../ffmpeg-$version/COPYING.LGPLv2.1" ../LICENSE
mv ffmpeg ..
