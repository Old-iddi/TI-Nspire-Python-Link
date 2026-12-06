#!/bin/bash
# Build the standalone apps (macOS or Linux). The applications are only
# created, never started. It also always creates the OS-neutral Python
# package dist/TI-Nspire-Python-Link-python.zip (run from source with a venv).
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ $# -ne 0 ]]; then
    echo "Usage: $0" >&2
    exit 2
fi

# OS-neutral package to run from source with Python and a venv. Created first,
# so it exists even if the OS-specific build below fails.
"${PYTHON:-python3}" script/python/package.py

case "$(uname -s)" in
    Darwin)
        bash script/macos/prepare.sh
        "${PYTHON:-python3}" script/macos/bundle.py
        app="dist/TI-Nspire Python Link.app"
        ditto -c -k --keepParent "$app" "dist/TI-Nspire Python Link.zip"
        ;;
    Linux)
        bash script/linux/build.sh
        ;;
    *)
        echo "Build the application on macOS or Linux." >&2
        exit 1
        ;;
esac
