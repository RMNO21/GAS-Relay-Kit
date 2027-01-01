@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [X] Offline virtualenv not found. Run install_windows.bat first while online.
    pause
    exit /b 1
)
if not exist "config.json" (
    echo [X] config.json not found. Run start_dashboard.bat first.
    pause
    exit /b 1
)
echo [*] Starting GAS-Relay engine (OFFLINE-READY mode)...
echo [*] HTTP Proxy  : http://127.0.0.1:8085
echo [*] SOCKS5 Proxy: socks5://127.0.0.1:1080
.venv\Scripts\python.exe gas_engine.py %*
pause
