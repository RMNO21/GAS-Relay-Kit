#!/usr/bin/env bash
set -euo pipefail
APP_DIR="/home/kali/Documents/GAS-Relay-Kit"
DASH_URL="http://127.0.0.1:8088"
cd "$APP_DIR"

# Start dashboard in background if not already running
if ! curl -fsS --max-time 1 "$DASH_URL/api/status" >/dev/null 2>&1; then
    nohup "$APP_DIR/.venv/bin/python" "$APP_DIR/dashboard.py" > "$APP_DIR/dashboard.log" 2>&1 &
    for _ in $(seq 1 20); do
        if curl -fsS --max-time 1 "$DASH_URL/api/status" >/dev/null 2>&1; then
            break
        fi
        sleep 0.25
    done
fi

# Open simple dashboard UI immediately
if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$DASH_URL" >/dev/null 2>&1 &
fi

# If proxy is NOT already running, auto-start & connect system proxy
RUNNING=$(curl -fsS --max-time 2 "$DASH_URL/api/status" 2>/dev/null | "$APP_DIR/.venv/bin/python" -c 'import json,sys; print("1" if json.load(sys.stdin).get("running") else "0")' 2>/dev/null || echo "0")
if [ "$RUNNING" = "0" ]; then
    command -v notify-send >/dev/null 2>&1 && notify-send "GAS-Relay" "در حال روشن کردن و اتصال کل سیستم..." || true
    RESP=$(curl -fsS --max-time 35 -X POST "$DASH_URL/api/start-connect" 2>/dev/null || echo '{"ok":false,"message":"خطا در اتصال"}')
    MSG=$(echo "$RESP" | "$APP_DIR/.venv/bin/python" -c 'import json,sys; print(json.load(sys.stdin).get("message",""))' 2>/dev/null || echo "وضعیت نامشخص")
    command -v notify-send >/dev/null 2>&1 && notify-send "GAS-Relay" "$MSG" || true
fi
