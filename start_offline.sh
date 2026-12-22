#!/usr/bin/env bash
# Offline launcher for MasterHttpRelayVPN
# Never contacts PyPI, GitHub, or any mirror on startup.
set -euo pipefail
cd "$(dirname "$0")"

VENV_DIR=".venv"
VPY="$VENV_DIR/bin/python"

if [ ! -x "$VPY" ]; then
    echo "[X] Offline virtualenv not found at $VENV_DIR" >&2
    exit 1
fi

if [ ! -f "config.json" ]; then
    echo "[X] config.json not found." >&2
    exit 1
fi

# Check whether script_id has been configured yet (ignore --scan / --install-cert / --uninstall-cert / --help)
NEED_SCRIPT_ID=1
for arg in "$@"; do
    case "$arg" in
        --scan|--install-cert|--uninstall-cert|--help|-h)
            NEED_SCRIPT_ID=0
            ;;
    esac
done

if [ "$NEED_SCRIPT_ID" -eq 1 ]; then
    if grep -q "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" config.json; then
        echo "[!] config.json still has placeholder script_id." >&2
        echo "    1. Deploy apps_script/Code.safe.gs on a SECONDARY Google account at https://script.google.com" >&2
        echo "    2. Put the Deployment ID into config.json -> \"script_id\"" >&2
        echo "    3. Re-run ./start_offline.sh" >&2
        exit 2
    fi
fi

# Quick local import sanity check (purely offline)
"$VPY" -c "import cryptography, h2, certifi, brotli, zstandard" >/dev/null

echo "[*] Starting MasterHttpRelayVPN (OFFLINE-READY mode) ..."
echo "[*] HTTP Proxy  : http://127.0.0.1:8085"
echo "[*] SOCKS5 Proxy: socks5://127.0.0.1:1080"
exec "$VPY" main.py "$@"
