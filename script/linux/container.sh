#!/bin/bash
# Runs inside the build container started by build.sh; the project is at /src.
set -euo pipefail
name=TI-Nspire-Python-Link
scripts=/src/script/linux
work=/src/build/linux
mkdir -p "$work" /src/dist
# The container runs as root: give the results back to the user.
trap 'chown -R "$HOST_UID:$HOST_GID" /src/build /src/dist' EXIT

# Debian 11 has reached its end of life: its packages now live in the archive.
rm -f /etc/apt/sources.list.d/*
cat > /etc/apt/sources.list <<'EOF'
deb http://archive.debian.org/debian bullseye main
deb http://archive.debian.org/debian-security bullseye-security main
EOF
apt-get update -qq -o Acquire::Check-Valid-Until=false
apt-get install -y -qq --no-install-recommends libusb-1.0-0 libxcursor1 \
    libpulse-dev libasound2-dev patchelf squashfs-tools >/dev/null
bash "$scripts/ffmpeg.sh" "$work/ffmpeg"
python -m venv /opt/venv
/opt/venv/bin/pip install -q --disable-pip-version-check --only-binary=:all: \
    --require-hashes -r "$scripts/requirements.txt"
/opt/venv/bin/pyinstaller --noconfirm --clean --log-level WARN \
    --distpath "$work/dist" --workpath "$work/work" /src/script/linux.spec

app="$work/dist/$name"
# Bundled libraries must find their dependencies in the bundle, not in the
# build system's folders (libpulse looks in /usr/lib/<arch>/pulseaudio).
find "$app/_internal" -name '*.so*' -type f | while read -r lib; do
    if patchelf --print-rpath "$lib" 2>/dev/null | grep -q '^/'; then
        patchelf --set-rpath '$ORIGIN' "$lib"
    fi
done
cp "$scripts/69-ti-nspire-python-link.rules" "$scripts/README.txt" "$app"
cp "$work/ffmpeg/LICENSE" "$app/ffmpeg-LICENSE.txt"
echo "${APP_VERSION:-unknown}" > "$app/VERSION"
arch="$(uname -m)"
archive_dir=/src/dist/linux-archive
appimage_dir=/src/dist/linux-appimage
rm -rf "$archive_dir" "$appimage_dir"
mkdir -p "$archive_dir" "$appimage_dir"
mv "$app" "$archive_dir/"
tar -czf "$archive_dir/$name-linux-$arch.tar.gz" -C "$archive_dir" "$name"
bash "$scripts/appimage.sh" "$archive_dir/$name" "$appimage_dir/$name-linux-$arch.AppImage"
echo "dist/linux-archive/$name-linux-$arch.tar.gz"
echo "dist/linux-appimage/$name-linux-$arch.AppImage"
