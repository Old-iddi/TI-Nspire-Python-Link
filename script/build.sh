#!/bin/bash
# Build the standalone apps (macOS or Linux). The applications are only
# created, never started.
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ $# -ne 0 ]]; then
    echo "Usage: $0" >&2
    exit 2
fi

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
