# GAS-Relay-Kit

Offline-ready, dashboard-managed toolkit built on top of [MasterHttpRelayVPN](https://github.com/masterking32/MasterHttpRelayVPN) (MIT License) for routing traffic through your own Google Apps Script relay.

- **Persian Full Step-by-Step Guide:** [GUIDE_FA.md](GUIDE_FA.md)
- **Safety Notes (Persian):** [SAFETY_GUIDE_FA.md](SAFETY_GUIDE_FA.md)

## What's Added
- **100% Offline Local Web Dashboard** (`dashboard.py` — pure Python stdlib, zero external CDN/fonts)
  - Start / Stop proxy from the browser
  - Quota usage bar (local estimate + zero-cost remote sync from Apps Script `action: "status"`)
  - Exact countdown to Google's daily quota reset (`America/Los_Angeles` midnight → Tehran local time)
  - One-click profile switching
  - Full user-controlled settings editor (multi-account `script_ids`, `daily_cap`, `youtube_via_relay`, `h2_connections`, `block_ads`, `direct_hosts`, `lan_sharing`, etc.)
  - Live log viewer & quick actions (`--scan`, `--install-cert`)
- **3 Ready-Made Profiles (`profiles.json`):**
  - `low_risk` (**ریسک کم**): 8,000/day soft cap, YouTube off, ads/telemetry blocked, 1 H2 connection.
  - `recommended` (**پیشنهادی**): 16,000/day soft cap (under Google's 20k limit), **YouTube enabled**, 2 H2 connections, ads blocked, `.ir` direct.
  - `max_power` (**حداکثر قدرت**): 20,000/day cap, **YouTube enabled**, 4 H2 connections, fastest batch windows.
- **Personalized Apps Script Generator (`script_generator.py`):**
  - Generates `apps_script/Code.generated.gs` tailored to your random `AUTH_KEY`, `daily_cap`, `max_batch_size`, and active profile.
- **One-Click Installers & Offline Launchers:**
  - **Linux/macOS:** `install_linux.sh`, `start_dashboard.sh`, `start_offline.sh`
  - **Windows:** `install_windows.bat`, `start_dashboard.bat`, `start_offline.bat`

## Quick Start

### Linux / macOS
```bash
git clone https://github.com/RMNO21/GAS-Relay-Kit.git
cd GAS-Relay-Kit
chmod +x *.sh
./install_linux.sh
./start_dashboard.sh
```

### Windows
1. Run `install_windows.bat` (requires Python 3.10+ in `PATH`).
2. Run `start_dashboard.bat` (opens `http://127.0.0.1:8088`).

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
