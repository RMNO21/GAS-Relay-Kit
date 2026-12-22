#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "[!] Virtual environment not found. Running install_linux.sh first ..."
    bash install_linux.sh
fi

echo "[*] Starting GAS-Relay-Kit Dashboard (Offline-ready) ..."
echo "[*] Open: http://127.0.0.1:8088"
exec .venv/bin/python dashboard.py
