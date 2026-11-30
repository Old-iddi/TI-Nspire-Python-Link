#!/bin/bash
# Working directory contains the extracted, versioned upstream source archives.
set -euo pipefail
archname="$1"
export MACOSX_DEPLOYMENT_TARGET="$2"
export CC="clang -arch $archname"
runtime="$PWD/python-pkg/Python_Framework.pkg/Payload/Versions/3.11"
mkdir -p "usb-$archname" "ff-$archname"
(
    cd "usb-$archname"
    lt_cv_sys_max_cmd_len=262144 ../libusb-1.0.27/configure --host="$archname-apple-darwin" --disable-static
    make -C libusb -j4
)
(
    cd "ff-$archname"
    ../ffmpeg-7.1.3/configure --cc="$CC" --arch="$archname" --target-os=darwin \
        --enable-cross-compile --disable-autodetect --disable-x86asm --disable-doc \
        --disable-network --disable-everything --disable-ffplay --disable-ffprobe \
        --enable-ffmpeg --enable-avfoundation --enable-indev=avfoundation \
        --enable-protocol=file,pipe --enable-demuxer=rawvideo \
        --enable-decoder=rawvideo,wrapped_avframe,pcm_f32le,pcm_s16le,pcm_s32le,pcm_f32be,pcm_s16be,pcm_s32be \
        --enable-encoder=mpeg4,aac --enable-muxer=mp4,matroska \
        --enable-filter=scale,format,aresample,volume,aformat
    make -j6 ffmpeg
)
# The wheel's arm64 TkDND requires macOS 14. Compile against the Tcl/Tk 8.6
# stub libraries shipped with Python to support Big Sur.
if [[ "$archname" = arm64 ]]; then
    src=tkdnd-tkdnd-release-test-v2.9.4
    clang -arch arm64 -mmacosx-version-min=11.0 -dynamiclib -fobjc-arc \
        -DMAC_OSX_TK -DMAC_TK_COCOA -DUSE_TCL_STUBS -DUSE_TK_STUBS \
        -DPACKAGE_NAME='"tkdnd"' -DPACKAGE_VERSION='"2.9.4"' \
        -I"${TK86_INCLUDE:?Set TK86_INCLUDE to the Tcl/Tk 8.6 development headers}" \
        -I"$src/generic" -x objective-c "$src/macosx/macdnd.m" "$src/generic/TkDND_Cursors.c" \
        -x none "$runtime/lib/libtclstub8.6.a" "$runtime/lib/libtkstub8.6.a" \
        -framework Cocoa -o libtkdnd2.9.4.dylib
fi
