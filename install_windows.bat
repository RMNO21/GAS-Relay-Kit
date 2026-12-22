@echo off
cd /d "%~dp0"
echo [*] Installing GAS-Relay-Kit on Windows ...

where python >nul 2>nul
if errorlevel 1 (
    echo [X] Python 3.10+ not found. Please install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment ...
    python -m venv .venv
)

echo [*] Installing dependencies ...
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo [!] PyPI failed, retrying via runflare mirror ...
    .venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt -i https://mirror-pypi.runflare.com/simple/ --trusted-host mirror-pypi.runflare.com
)

echo [*] Generating default recommended profile and personalized Apps Script ...
.venv\Scripts\python.exe script_generator.py --profile recommended

echo.
echo [OK] Installation complete!
echo Run start_dashboard.bat and open http://127.0.0.1:8088
pause
