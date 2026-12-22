@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [!] Virtual environment not found. Running install_windows.bat ...
    call install_windows.bat
)
echo [*] Starting GAS-Relay-Kit Dashboard at http://127.0.0.1:8088 ...
start "" "http://127.0.0.1:8088"
.venv\Scripts\python.exe dashboard.py
pause
