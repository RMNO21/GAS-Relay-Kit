#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"

if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
    echo "[!] Virtual environment not found. Running install_linux.sh first..." >&2
    bash "$APP_DIR/install_linux.sh"
fi

# Launch the native Qt6 desktop application (no browser or terminal needed)
exec "$APP_DIR/.venv/bin/python" "$APP_DIR/desktop_app.py" "$@"
