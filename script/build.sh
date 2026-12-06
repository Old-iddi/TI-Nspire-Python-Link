#!/bin/bash
# Build the standalone apps (macOS, Linux or Windows). The applications are
# only created, never started. It also always creates the OS-neutral Python
# package dist/TI-Nspire-Python-Link-python.zip (run from source with a venv).
# On Windows, run it in an MSYS2 UCRT64 shell (see script/windows/build.sh).
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ $# -ne 0 ]]; then
    echo "Usage: $0" >&2
    exit 2
fi

os="$(uname -s)"
default_python=python3
[[ "$os" == MINGW* ]] && default_python="py -3.11"
export PYTHON="${PYTHON:-$default_python}"
read -ra python <<< "$PYTHON"

# OS-neutral package to run from source with Python and a venv. Created first,
# so it exists even if the OS-specific build below fails.
"${python[@]}" script/python/package.py

case "$os" in
    Darwin)
        bash script/macos/prepare.sh
        "${python[@]}" script/macos/bundle.py
        app="dist/TI-Nspire Python Link.app"
        ditto -c -k --keepParent "$app" "dist/TI-Nspire Python Link.zip"
        ;;
    Linux)
        bash script/linux/build.sh
        ;;
    MINGW*)
        bash script/windows/build.sh
        ;;
    *)
        echo "Build the application on macOS, Linux or Windows (MSYS2 UCRT64)." >&2
        exit 1
        ;;
esac
