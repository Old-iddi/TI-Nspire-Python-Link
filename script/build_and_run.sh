#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != Darwin ]]; then
    echo "Build the macOS application on a Mac." >&2
    exit 1
fi
case "${1:-}" in
    ""|--build-only) ;;
    *) echo "Usage: $0 [--build-only]" >&2; exit 2 ;;
esac

bash script/macos/prepare.sh
"${PYTHON:-python3}" script/macos/bundle.py
app="dist/TI-Nspire Python Link.app"
ditto -c -k --keepParent "$app" "dist/TI-Nspire Python Link.zip"
if [[ "${1:-}" != --build-only ]]; then
    open "$app"
fi
