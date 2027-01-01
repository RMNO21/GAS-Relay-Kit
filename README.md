# GAS-Relay-Kit

100% standalone, offline-ready desktop toolkit and proxy engine (`gas_engine.py`) for routing traffic through your own Google Apps Script Web App relay using TLS domain fronting.

- **Persian Full Step-by-Step Guide (incl. Android):** [GUIDE_FA.md](GUIDE_FA.md)
- **Safety Notes (Persian):** [SAFETY_GUIDE_FA.md](SAFETY_GUIDE_FA.md)

## Features
- **Clean Standalone Engine (`gas_engine.py`):** Zero upstream bloat — pure Python 3.10+ asyncio HTTP/HTTPS MITM/SOCKS5 proxy using only `cryptography` and `certifi`, with TLS domain fronting, Google `script.googleusercontent.com` redirect fronting, multi-account sticky load balancing & automatic failover, offline adblock cache, direct `.ir` routing, Google IP scanner (`--scan`), and cross-platform CA trust management (`--install-cert`).
- **Real Native Desktop App (`desktop_app.py` — PySide6 / Qt6, Persian RTL, Dark Mode, System Tray):**
  - Clean **Home** tab with a single giant **ON / OFF** button (verifies tunnel health before routing OS proxy, auto-falls back if ports are busy, auto-cleans stale proxy on startup/crash).
  - **Simple Settings** tab with a guided 3-step Google Apps Script wizard, multi-account Deployment ID / `/exec` URL box, YouTube / Adblock / `.ir` direct toggles, and one-click CA cert + Google IP scanner helpers.
  - **Advanced Settings** tab tucked away for power users (masked `auth_key`, live logs viewer, `Code.generated.gs` export).
- **Standard Windows Next-Next-Finish Installer (`GAS-Relay-Kit-Setup-x64.exe`):**
  - Built automatically via PyInstaller + Inno Setup (`installer/windows/GAS-Relay-Kit.iss`) on GitHub Actions (`windows-latest`), complete with Desktop & Start Menu shortcuts, optional launch on finish, and clean Windows proxy cleanup on uninstall.
- **Fallback Offline Local Web Dashboard** (`dashboard.py` — pure Python stdlib for headless/Termux users).
- **3 Ready-Made Profiles (`profiles.json`):**
  - `low_risk` (**مصرف کم**): 8,000/day soft cap, YouTube off, ads/telemetry blocked.
  - `recommended` (**پیشنهادی**): 16,000/day soft cap (under Google's 20k limit), **YouTube enabled**, ads blocked, `.ir` direct.
  - `max_power` (**حداکثر قدرت**): 20,000/day cap, **YouTube enabled**, fastest tuning.
- **Personalized Apps Script Generator (`script_generator.py`):**
  - Generates `apps_script/Code.generated.gs` tailored to your random `AUTH_KEY`, `daily_cap`, `max_batch_size`, and active profile.

## Quick Start

### Windows (Standard Next-Next-Finish Installer)
1. Download `GAS-Relay-Kit-Setup-x64.exe` from the latest GitHub Release or GitHub Actions artifact (**Desktop Installers** workflow).
2. Double-click the installer and click **Next → Next → Finish**.
3. Open **GAS-Relay** from your Desktop or Start Menu, paste your Deployment ID in **Simple Settings** (تنظیمات ساده), and click the big green **ON** button on **Home**.

*(Developers can also build it locally on Windows with `powershell -ExecutionPolicy Bypass -File installer\windows\build_windows_installer.ps1`, or run `install_windows.bat` + `start_dashboard.bat` for the lightweight web dashboard.)*

### Linux (Native Desktop App)
```bash
git clone https://github.com/RMNO21/GAS-Relay-Kit.git
cd GAS-Relay-Kit
chmod +x *.sh
./install_linux.sh
```
This installs `PySide6-Essentials`, creates a real **GAS-Relay** shortcut on your **Desktop** and **Applications menu** (no terminal or browser needed). Click the icon and hit the big green **ON** button!

*(For headless/CLI servers without a GUI, `./start_dashboard.sh` and `./start_offline.sh` remain available.)*

### Android (Verified Ready-Made Options)
1. **Native Android APK (Recommended):** [therealaleph/MasterHttpRelayVPN-RUST](https://github.com/therealaleph/MasterHttpRelayVPN-RUST/releases/latest) provides a prebuilt Jetpack Compose Android app using `VpnService` + `tun2proxy` (`mhrv-rs-android-arm64-v8a-v1.9.38.apk`, 19 MB, or `universal`, 45 MB). It works directly with the same Google Apps Script **Deployment ID** and **AUTH_KEY**.
2. **LAN Sharing from Desktop:** Enable **LAN sharing** in GAS-Relay's *Advanced Settings* on your PC/laptop and point your phone's Wi-Fi manual HTTP proxy to `<PC_IP>:8085`.
3. **Termux (CLI):** Install Python 3.10+ and `cryptography`, then run `python gas_engine.py -c config.json`.

## Troubleshooting
- **`NET::ERR_CERT_AUTHORITY_INVALID` in browser:** The proxy is working, but your browser doesn't trust `ca/ca.crt` yet.
  - **Chrome/Chromium (no `sudo`):** Open `chrome://certificate-manager/localcerts/usercerts` (or *Settings → Privacy and security → Security → Manage certificates → Authorities*), click **Import**, select `ca/ca.crt`, and check *Trust this certificate for identifying websites*.
  - **System-wide (Linux):** Click **نصب گواهی** in the app or run `sudo .venv/bin/python gas_engine.py --install-cert`, then restart your browser.
- **`HTTP 403 Forbidden` / `Access Denied — Drive` even with `Anyone`:** Common Google multi-account (`/u/1/`, `/u/2/`) bug. Run `doGet` once in the editor to finalize authorization, create a **New deployment**, and verify the `/exec` URL opens `Service Active` in an **Incognito** window (or deploy from an Incognito window signed into only that account).
- **`CONN_REFUSED` on `127.0.0.1:1080` / `8085`:** Make sure the proxy is running in GAS-Relay. If using Hiddify/v2rayN, add it as a **SOCKS5/HTTP proxy outbound** (not a subscription URL).

Full Persian troubleshooting & Android guide: [GUIDE_FA.md](GUIDE_FA.md)

## Security Notice
- **Never commit** `config.json`, `apps_script/Code.generated.gs`, `apps_script/Code.safe.gs`, or `ca/`. They are already excluded in `.gitignore`.
- Always deploy Google Apps Script on a **secondary Google account**, never your primary account.

---

## Author, Dossier & Citation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25700020.svg)](https://doi.org/10.5281/zenodo.25700020)


- **Author:** [Raman Tondro (رامان تندرو / RMNO21)](https://rmno21.github.io/) — Computer Engineering @ Shiraz University
- **Official Project Dossier:** [GAS-Relay-Kit Technical Dossier](https://rmno21.github.io/projects/gas-relay-kit.html)
- **Verified Identities:** [ORCID](https://orcid.org/0009-0008-3052-1874) · [Wikidata (Q141601053)](https://www.wikidata.org/wiki/Q141601053) · [Google Scholar](https://scholar.google.com/citations?user=Imj4YjEAAAAJ) · [OpenAlex](https://openalex.org/A5168784691) · [YouTube (@RMNT21)](https://www.youtube.com/@RMNT21)

If you use or reference this project, please cite it using the repository's [`CITATION.cff`](CITATION.cff) file (GitHub's **Cite this repository** button).
