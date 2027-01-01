#!/usr/bin/env python3
"""Personalized Google Apps Script & profile generator for GAS-Relay-Kit."""

from __future__ import annotations

import argparse
import json
import secrets
from typing import Any

import app_paths

ROOT = app_paths.DATA_DIR
CONFIG_PATH = app_paths.CONFIG_PATH
PROFILES_PATH = app_paths.PROFILES_PATH
TEMPLATE_PATH = app_paths.TEMPLATE_SCRIPT_PATH
GENERATED_PATH = app_paths.GENERATED_SCRIPT_PATH

DEFAULT_ADBLOCK_LISTS = [
    "https://raw.githubusercontent.com/MasterKia/PersianBlocker/main/PersianBlockerAds-Hosts.txt",
    "https://raw.githubusercontent.com/MasterKia/PersianBlocker/main/PersianBlockerTrackers-Hosts.txt",
    "https://raw.githubusercontent.com/MasterKia/PersianBlocker/main/PersianBlockerAnnoyances-Domains.txt",
    "https://raw.githubusercontent.com/MasterKia/PersianBlocker/main/PersianBlockerHosts.txt",
]

DEFAULT_BLOCK_HOSTS = [
    ".doubleclick.net",
    ".googlesyndication.com",
    ".googleadservices.com",
    ".google-analytics.com",
    ".googletagmanager.com",
    ".telemetry.mozilla.org",
    ".events.data.microsoft.com",
    ".settings-win.data.microsoft.com",
    ".vortex.data.microsoft.com",
    ".sentry.io",
    ".hotjar.com",
    ".mixpanel.com",
    ".segment.io",
    ".scorecardresearch.com",
]

DEFAULT_DIRECT_HOSTS = [
    ".ir",
    "rubika.ir",
    "soft98.ir",
    "digikala.com",
    "aparat.com",
    "snapp.ir",
    "eitaa.com",
    "bale.ai",
    "varzesh3.com",
    "torob.com",
    "divar.ir",
    "namasha.com",
    "filimo.com",
    "telewebion.com",
]

DEFAULT_BYPASS_HOSTS = [
    "localhost",
    ".local",
    ".lan",
    "127.0.0.1",
]


def load_profiles() -> dict[str, Any]:
    return json.loads(PROFILES_PATH.read_text(encoding="utf-8"))


def load_or_init_config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not cfg.get("auth_key") or cfg["auth_key"] == "CHANGE_ME_TO_A_STRONG_SECRET":
            cfg["auth_key"] = secrets.token_urlsafe(32)
        return cfg

    profiles = load_profiles()
    cfg: dict[str, Any] = {
        "google_ip": "216.239.38.120",
        "front_domain": "www.google.com",
        "front_domains": [
            "www.google.com",
            "mail.google.com",
            "accounts.google.com",
        ],
        "script_id": "YOUR_APPS_SCRIPT_DEPLOYMENT_ID",
        "auth_key": secrets.token_urlsafe(32),
        "listen_host": "127.0.0.1",
        "http_port": 8085,
        "socks5_port": 1080,
        "verify_ssl": True,
        "lan_sharing": False,
        "relay_ip_literals": True,
        "bypass_hosts": list(DEFAULT_BYPASS_HOSTS),
        "hosts": {},
        "exit_node": {
            "enabled": False,
            "provider": "cloudflare",
            "url": "",
            "psk": "",
            "mode": "full",
            "hosts": [".chatgpt.com", ".openai.com"],
        },
        "log_level": "INFO",
        "ping_interval": 0.1,
    }
    cfg = apply_profile_to_config(cfg, "recommended", profiles["recommended"])
    save_config(cfg)
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def apply_profile_to_config(cfg: dict[str, Any], profile_key: str, profile: dict[str, Any]) -> dict[str, Any]:
    cfg["profile"] = profile_key
    cfg["daily_cap"] = int(profile["daily_cap"])
    cfg["soft_warn_pct"] = int(profile["soft_warn_pct"])
    cfg["max_batch_size"] = int(profile["max_batch_size"])
    cfg["youtube_via_relay"] = bool(profile["youtube_via_relay"])
    cfg["h2_connections"] = int(profile["h2_connections"])
    cfg["parallel_relay"] = int(profile["parallel_relay"])
    cfg["enable_batch"] = bool(profile["enable_batch"])
    cfg["enable_sub_batch"] = bool(profile["enable_sub_batch"])
    cfg["batch_window_micro"] = float(profile["batch_window_micro"])
    cfg["batch_window_macro"] = float(profile["batch_window_macro"])
    cfg["relay_timeout"] = int(profile["relay_timeout"])
    cfg["block_ads"] = bool(profile["block_ads"])
    cfg["direct_ir"] = bool(profile["direct_ir"])
    cfg["block_hosts"] = list(DEFAULT_BLOCK_HOSTS) if profile["block_ads"] else []
    cfg["adblock_lists"] = list(DEFAULT_ADBLOCK_LISTS) if profile["block_ads"] else []
    cfg["direct_hosts"] = list(DEFAULT_DIRECT_HOSTS) if profile["direct_ir"] else []
    return cfg


def generate_apps_script(cfg: dict[str, Any]) -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    daily_cap = max(100, min(int(cfg.get("daily_cap", 16000)), 100000))
    warn_pct = max(10, min(int(cfg.get("soft_warn_pct", 85)), 99))
    soft_warn = max(50, int(daily_cap * warn_pct / 100))
    max_batch = max(1, min(int(cfg.get("max_batch_size", 30)), 50))
    enforce_cap = "true" if cfg.get("enforce_soft_cap", True) else "false"
    profile_name = str(cfg.get("profile", "recommended"))
    auth_key = str(cfg.get("auth_key", "")).replace('"', '\\"')

    rendered = (
        template
        .replace("__AUTH_KEY__", auth_key)
        .replace("__MAX_DAILY_FETCHES__", str(daily_cap))
        .replace("__SOFT_WARN_THRESHOLD__", str(soft_warn))
        .replace("__MAX_BATCH_SIZE__", str(max_batch))
        .replace("__ENFORCE_SOFT_CAP__", enforce_cap)
        .replace("__PROFILE_NAME__", profile_name)
    )
    GENERATED_PATH.parent.mkdir(parents=True, exist_ok=True)
    GENERATED_PATH.write_text(rendered, encoding="utf-8")
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply a profile and generate personalized Code.generated.gs")
    parser.add_argument("--profile", choices=["low_risk", "recommended", "max_power"], help="Profile to apply")
    parser.add_argument("--new-key", action="store_true", help="Generate a new random AUTH_KEY")
    parser.add_argument("--daily-cap", type=int, help="Override daily UrlFetch cap")
    args = parser.parse_args()

    cfg = load_or_init_config()
    if args.profile:
        profiles = load_profiles()
        cfg = apply_profile_to_config(cfg, args.profile, profiles[args.profile])
    if args.new_key:
        cfg["auth_key"] = secrets.token_urlsafe(32)
    if args.daily_cap is not None:
        cfg["daily_cap"] = max(100, min(args.daily_cap, 100000))

    save_config(cfg)
    generate_apps_script(cfg)
    print(f"[OK] Profile: {cfg.get('profile')} | Daily cap: {cfg.get('daily_cap')} | YouTube via relay: {cfg.get('youtube_via_relay')}")
    print(f"[OK] Updated: {CONFIG_PATH}")
    print(f"[OK] Generated personalized Apps Script: {GENERATED_PATH}")


if __name__ == "__main__":
    main()
