#!/usr/bin/env bash
# Offline launcher for GAS-Relay standalone engine (no PyPI or network calls)
set -euo pipefail
cd "$(dirname "$0")"

VPY=".venv/bin/python"
if [ ! -x "$VPY" ]; then
    echo "[X] Offline virtualenv not found at .venv" >&2
    exit 1
fi
if [ ! -f "config.json" ]; then
    echo "[X] config.json not found." >&2
    exit 1
fi

echo "[*] Starting GAS-Relay engine (OFFLINE-READY mode)..."
echo "[*] HTTP Proxy  : http://127.0.0.1:8085"
echo "[*] SOCKS5 Proxy: socks5://127.0.0.1:1080"
exec "$VPY" gas_engine.py "$@"
