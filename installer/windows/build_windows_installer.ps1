$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

Write-Host "[*] Installing Python build dependencies..." -ForegroundColor Cyan
python -m pip install --upgrade pip
python -m pip install -r requirements-gui.txt pyinstaller

if (-not (Test-Path "assets\icon.ico")) {
    Write-Host "[*] Generating app icons..." -ForegroundColor Cyan
    $env:QT_QPA_PLATFORM = "offscreen"
    python assets\generate_icons.py
}

Write-Host "[*] Running PyInstaller..." -ForegroundColor Cyan
pyinstaller --noconfirm --clean installer\gas_relay.spec

Write-Host "[*] Smoke-testing frozen executable..." -ForegroundColor Cyan
$Exe = Join-Path $Root "dist\GAS-Relay\GAS-Relay.exe"
if (-not (Test-Path $Exe)) {
    throw "Missing built binary: $Exe"
}
& $Exe --run-proxy --version

Write-Host "[*] Compiling Inno Setup installer..." -ForegroundColor Cyan
$Iscc = Get-Command iscc -ErrorAction SilentlyContinue
if (-not $Iscc) {
    $Candidate = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if (Test-Path $Candidate) {
        $Iscc = $Candidate
    } else {
        throw "Inno Setup 6 (iscc.exe) not found. Install Inno Setup 6 and re-run."
    }
}
& $Iscc installer\windows\GAS-Relay-Kit.iss

$SetupExe = Join-Path $Root "installer\windows\output\GAS-Relay-Kit-Setup-x64.exe"
if (-not (Test-Path $SetupExe)) {
    throw "Missing installer output: $SetupExe"
}
$Hash = (Get-FileHash $SetupExe -Algorithm SHA256).Hash.ToLower()
"$Hash  GAS-Relay-Kit-Setup-x64.exe" | Out-File -FilePath "$SetupExe.sha256" -Encoding ascii
Write-Host "[OK] Built installer: $SetupExe" -ForegroundColor Green
Write-Host "[OK] SHA256: $Hash" -ForegroundColor Green
