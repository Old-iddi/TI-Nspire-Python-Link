#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

VENV=".venv"
OFFLINE_DIR="offline/libraries"

if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
fi

# shellcheck source=/dev/null
source "$VENV/bin/activate"

has_offline_libraries() {
    [ -d "$OFFLINE_DIR" ] && [ -n "$(find "$OFFLINE_DIR" -maxdepth 1 \( -name '*.whl' -o -name '*.tar.gz' \) -print -quit 2>/dev/null)" ]
}

if has_offline_libraries; then
    # Installs only what is missing or does not satisfy requirements.txt
    # (nothing when the environment is already up to date); never uses PyPI.
    pip install --no-index --find-links="$OFFLINE_DIR" -r requirements.txt --disable-pip-version-check
elif ! python -c "import usb, tkinterdnd2" >/dev/null 2>&1; then
    echo "Errore: $OFFLINE_DIR assente o vuota. Impossibile installare offline." >&2
    echo "Scarica le librerie con: pip download -r requirements.txt -d $OFFLINE_DIR" >&2
    exit 1
fi

python main.py
