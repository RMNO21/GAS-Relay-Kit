#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"

echo "[*] Installing GAS-Relay-Kit Desktop App on Linux..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "[X] Python 3.10+ not found. Please install python3 and python3-venv." >&2
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "[*] Creating virtual environment..."
    python3 -m venv .venv
fi

echo "[*] Installing core + desktop GUI dependencies (PySide6-Essentials)..."
if ! .venv/bin/python -m pip install --disable-pip-version-check --only-binary=:all: -q -r requirements-gui.txt; then
    echo "[!] PyPI binary install failed, retrying standard install..."
    if ! .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements-gui.txt; then
        echo "[!] PyPI failed, retrying via runflare mirror..."
        .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements-gui.txt \
            -i https://mirror-pypi.runflare.com/simple/ \
            --trusted-host mirror-pypi.runflare.com
    fi
fi

# Generate icons if missing
if [ ! -f "$APP_DIR/assets/icon.png" ]; then
    QT_QPA_PLATFORM=offscreen .venv/bin/python assets/generate_icons.py
fi

# Initialize config only if missing (never overwrite an existing user config!)
if [ ! -f "$APP_DIR/config.json" ]; then
    echo "[*] Generating default recommended profile and personalized Apps Script..."
    .venv/bin/python script_generator.py --profile recommended
else
    echo "[*] Existing config.json found — preserving your settings."
    .venv/bin/python script_generator.py
fi

chmod +x "$APP_DIR/desktop_launch.sh" "$APP_DIR/start_dashboard.sh" "$APP_DIR/start_offline.sh" "$APP_DIR/install_linux.sh" 2>/dev/null || true

# Create Applications menu entry and Desktop shortcut
APPS_DIR="$HOME/.local/share/applications"
mkdir -p "$APPS_DIR"
DESKTOP_ENTRY="[Desktop Entry]
Type=Application
Version=1.0
Name=GAS-Relay
Name[fa]=GAS-Relay
Comment=Simple offline desktop relay via Google Apps Script
Exec=\"$APP_DIR/desktop_launch.sh\"
Icon=$APP_DIR/assets/icon.png
Terminal=false
Categories=Network;Utility;
StartupNotify=true
StartupWMClass=GAS-Relay
"

APP_FILE="$APPS_DIR/gas-relay-kit.desktop"
printf "%s" "$DESKTOP_ENTRY" > "$APP_FILE"
chmod +x "$APP_FILE"

if [ -d "$HOME/Desktop" ]; then
    DESK_FILE="$HOME/Desktop/GAS-Relay.desktop"
    printf "%s" "$DESKTOP_ENTRY" > "$DESK_FILE"
    chmod +x "$DESK_FILE"
    if command -v gio >/dev/null 2>&1; then
        gio set "$DESK_FILE" metadata::trusted true 2>/dev/null || true
    fi
fi

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" 2>/dev/null || true

# Install instant login-time stale-proxy cleanup (protects against power loss / reboot while connected)
AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"
cat > "$AUTOSTART_DIR/gas-relay-cleanup.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=GAS-Relay Proxy Cleanup
Comment=Clears stale local system proxy if PC was shut down while connected
Exec="$APP_DIR/.venv/bin/python" "$APP_DIR/cleanup_proxy.py"
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
chmod +x "$APP_DIR/cleanup_proxy.py"

echo ""
echo "[OK] Installation complete!"
echo "You can now open GAS-Relay directly from your Desktop icon or Applications menu."
