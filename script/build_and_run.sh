#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
case "${1:-}" in
    ""|--build-only) ;;
    *) echo "Usage: $0 [--build-only]" >&2; exit 2 ;;
esac

case "$(uname -s)" in
    Darwin)
        bash script/macos/prepare.sh
        "${PYTHON:-python3}" script/macos/bundle.py
        app="dist/TI-Nspire Python Link.app"
        ditto -c -k --keepParent "$app" "dist/TI-Nspire Python Link.zip"
        if [[ "${1:-}" != --build-only ]]; then
            open "$app"
        fi
        ;;
    Linux)
        bash script/linux/build.sh
        if [[ "${1:-}" != --build-only ]]; then
            "dist/linux-archive/TI-Nspire-Python-Link/TI-Nspire-Python-Link"
        fi
        ;;
    *)
        echo "Build the application on macOS or Linux." >&2
        exit 1
        ;;
esac
