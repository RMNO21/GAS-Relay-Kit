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

## Security Notice
- **Never commit** `config.json`, `apps_script/Code.generated.gs`, `apps_script/Code.safe.gs`, or `ca/`. They are already excluded in `.gitignore`.
- Always deploy Google Apps Script on a **secondary Google account**, never your primary account.
- Credit: Core relay engine by [@masterking32](https://github.com/masterking32/MasterHttpRelayVPN) (MIT License).
