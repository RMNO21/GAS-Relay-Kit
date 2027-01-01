# GAS-Relay-Kit

Offline-ready, dashboard-managed toolkit built on top of [MasterHttpRelayVPN](https://github.com/masterking32/MasterHttpRelayVPN) (MIT License) for routing traffic through your own Google Apps Script relay.

- **Persian Full Step-by-Step Guide:** [GUIDE_FA.md](GUIDE_FA.md)
- **Safety Notes (Persian):** [SAFETY_GUIDE_FA.md](SAFETY_GUIDE_FA.md)

## What's Added
- **Real Native Desktop App (`desktop_app.py` — PySide6 / Qt6, Persian RTL, Dark Mode, System Tray):**
  - Clean **Home** tab with a single giant **ON / OFF** button (starts the relay, waits until port `8085` is ready, and automatically routes the OS system proxy — restores cleanly on Stop/Quit!).
  - **Simple Settings** tab with a guided 3-step Google Apps Script wizard, multi-account Deployment ID / `/exec` URL box, YouTube / Adblock / `.ir` direct toggles, and one-click CA cert + Google IP scanner helpers.
  - **Advanced Settings** tab tucked away for power users (with live logs viewer and `Code.generated.gs` export).
- **Standard Windows Next-Next-Finish Installer (`GAS-Relay-Kit-Setup-x64.exe`):**
  - Built automatically via PyInstaller + Inno Setup (`installer/windows/GAS-Relay-Kit.iss`) on GitHub Actions (`windows-latest`), complete with Desktop & Start Menu shortcuts, optional launch on finish, and clean Windows proxy cleanup on uninstall.
- **Fallback Offline Local Web Dashboard** (`dashboard.py` — pure Python stdlib for headless/Termux users).
- **3 Ready-Made Profiles (`profiles.json`):**
  - `low_risk` (**ریسک کم**): 8,000/day soft cap, YouTube off, ads/telemetry blocked, 1 H2 connection.
  - `recommended` (**پیشنهادی**): 16,000/day soft cap (under Google's 20k limit), **YouTube enabled**, 2 H2 connections, ads blocked, `.ir` direct.
  - `max_power` (**حداکثر قدرت**): 20,000/day cap, **YouTube enabled**, 4 H2 connections, fastest batch windows.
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

## Troubleshooting
- **`NET::ERR_CERT_AUTHORITY_INVALID` in browser:** The proxy is working, but your browser doesn't trust `ca/ca.crt` yet.
  - **Chrome/Chromium (no `sudo`):** Open `chrome://certificate-manager/localcerts/usercerts` (or *Settings → Privacy and security → Security → Manage certificates → Authorities*), click **Import**, select `ca/ca.crt`, and check *Trust this certificate for identifying websites*.
  - **System-wide (Linux):** Run `sudo .venv/bin/python main.py --install-cert`, then restart your browser.
- **`HTTP 403 Forbidden` / `Access Denied — Drive` even with `Anyone`:** Common Google multi-account (`/u/1/`, `/u/2/`) bug. Run `doGet` once in the editor to finalize authorization, create a **New deployment**, and verify the `/exec` URL opens `Service Active` in an **Incognito** window (or deploy from an Incognito window signed into only that account).
- **`CONN_REFUSED` on `127.0.0.1:1080` / `8085`:** Make sure the proxy is started in the dashboard and wait ~10–20s for warmup. If using Hiddify/v2rayN, add it as a **SOCKS5/HTTP proxy outbound** (not a subscription URL).
- **Dashboard `Start Proxy` vs `Start & Connect Proxy`:** *Start Proxy* only opens `127.0.0.1:8085`/`1080` (great for FoxyProxy/SwitchyOmega). *Start & Connect Proxy* also sets the OS system proxy automatically and restores it on *Stop*.

Full Persian troubleshooting guide: [GUIDE_FA.md](GUIDE_FA.md#رفع-مشکلات-رایج-troubleshooting)

## Security Notice
- **Never commit** `config.json`, `apps_script/Code.generated.gs`, `apps_script/Code.safe.gs`, or `ca/`. They are already excluded in `.gitignore`.
- Always deploy Google Apps Script on a **secondary Google account**, never your primary account.
- Credit: Core relay engine by [@masterking32](https://github.com/masterking32/MasterHttpRelayVPN) (MIT License).

---

## Author, Dossier & Citation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25700020.svg)](https://doi.org/10.5281/zenodo.25700020)


- **Author:** [Raman Tondro (رامان تندرو / RMNO21)](https://rmno21.github.io/) — Computer Engineering @ Shiraz University
- **Official Project Dossier:** [GAS-Relay-Kit Technical Dossier](https://rmno21.github.io/projects/gas-relay-kit.html)
- **Verified Identities:** [ORCID](https://orcid.org/0009-0008-3052-1874) · [Wikidata (Q141601053)](https://www.wikidata.org/wiki/Q141601053) · [Google Scholar](https://scholar.google.com/citations?user=Imj4YjEAAAAJ) · [OpenAlex](https://openalex.org/A5168784691) · [YouTube (@RMNT21)](https://www.youtube.com/@RMNT21)

If you use or reference this project, please cite it using the repository's [`CITATION.cff`](CITATION.cff) file (GitHub's **Cite this repository** button).
