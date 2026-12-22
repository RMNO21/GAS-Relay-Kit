#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "[*] Installing GAS-Relay-Kit on Linux/macOS ..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "[X] Python 3.10+ not found. Please install python3 and python3-venv." >&2
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "[*] Creating virtual environment ..."
    python3 -m venv .venv
fi

echo "[*] Installing dependencies ..."
if ! .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt; then
    echo "[!] PyPI failed, retrying via runflare mirror ..."
    .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt \
        -i https://mirror-pypi.runflare.com/simple/ \
        --trusted-host mirror-pypi.runflare.com
fi

echo "[*] Generating default recommended profile and personalized Apps Script ..."
.venv/bin/python script_generator.py --profile recommended

echo ""
echo "[OK] Installation complete!"
echo "Next steps:"
echo "  1. Run ./start_dashboard.sh"
echo "  2. Open http://127.0.0.1:8088 in your browser"
echo "  3. Deploy apps_script/Code.generated.gs on a SECONDARY Google account"
echo "  4. Paste Deployment ID into the dashboard and click Start"
