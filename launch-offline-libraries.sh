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

install_offline() {
    if [ ! -d "$OFFLINE_DIR" ] || [ -z "$(find "$OFFLINE_DIR" -maxdepth 1 \( -name '*.whl' -o -name '*.tar.gz' \) -print -quit 2>/dev/null)" ]; then
        echo "Errore: $OFFLINE_DIR assente o vuota. Impossibile installare offline." >&2
        echo "Scarica le librerie con: pip download -r requirements.txt -d $OFFLINE_DIR" >&2
        exit 1
    fi
    pip install --no-index --find-links="$OFFLINE_DIR" -r requirements.txt
}

if pip install --no-index --find-links="$OFFLINE_DIR" -r requirements.txt --dry-run --disable-pip-version-check 2>&1 | grep -qE '^Would install'; then
    install_offline
fi

python main.py
