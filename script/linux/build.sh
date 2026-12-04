#!/bin/bash
# Build the standalone Linux application (run from the root of the project).
# The build runs in a Docker container based on Debian 11, so the result also
# works on distributions older than the build machine (glibc 2.31 or newer).
set -euo pipefail
image="python:3.11-bullseye@sha256:df0bd610af061603b29d63eb82027b64d5a3f15506e39270422b10b2a55079fc"

if ! command -v docker >/dev/null; then
    echo "Install Docker to build the Linux application." >&2
    exit 1
fi
version="$("${PYTHON:-python3}" -I -c 'import sys; sys.path.insert(0, "script/macos")
from bundle_version import bundle_versions
print(bundle_versions()["CFBundleShortVersionString"])' 2>/dev/null || echo unknown)"

docker run --rm \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" -e APP_VERSION="$version" \
    -v "$PWD:/src" -w /src "$image" bash script/linux/container.sh
