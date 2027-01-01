#!/usr/bin/env python3
"""Centralized path resolution for source checkout and frozen (PyInstaller) builds."""

from __future__ import annotations

import os
import pathlib
import shutil
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> pathlib.Path:
    """Read-only directory holding bundled assets (templates, profiles, icons, seed cache)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return pathlib.Path(getattr(sys, "_MEIPASS")).resolve()
    return pathlib.Path(__file__).resolve().parent


def _default_frozen_data_dir() -> pathlib.Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(pathlib.Path.home() / "AppData" / "Roaming")
        return pathlib.Path(base) / "GAS-Relay-Kit"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "GAS-Relay-Kit"
    xdg = os.environ.get("XDG_DATA_HOME") or str(pathlib.Path.home() / ".local" / "share")
    return pathlib.Path(xdg) / "GAS-Relay-Kit"


def _seed_adblock_cache(data_dir: pathlib.Path, bundle_dir: pathlib.Path) -> None:
    target = data_dir / "adblock_cache"
    source = bundle_dir / "adblock_cache"
    if target.exists() and any(target.glob("*.txt")):
        return
    if not source.exists():
        return
    try:
        target.mkdir(parents=True, exist_ok=True)
        for item in source.glob("*.txt"):
            dest = target / item.name
            if not dest.exists():
                shutil.copy2(item, dest)
    except OSError:
        pass


def get_data_dir() -> pathlib.Path:
    """Writable directory holding config.json, ca/, adblock_cache/, generated script, state."""
    override = os.environ.get("GAS_RELAY_DATA_DIR", "").strip()
    if override:
        data_dir = pathlib.Path(override).expanduser().resolve()
    elif is_frozen():
        data_dir = _default_frozen_data_dir().resolve()
    else:
        data_dir = pathlib.Path(__file__).resolve().parent

    data_dir.mkdir(parents=True, exist_ok=True)
    bundle_dir = get_bundle_dir()
    if data_dir != bundle_dir:
        _seed_adblock_cache(data_dir, bundle_dir)
    return data_dir


BUNDLE_DIR = get_bundle_dir()
DATA_DIR = get_data_dir()

CONFIG_PATH = DATA_DIR / "config.json"
STATE_PATH = DATA_DIR / "dashboard_state.json"
CA_DIR = DATA_DIR / "ca"
CA_CERT_FILE = CA_DIR / "ca.crt"
CA_KEY_FILE = CA_DIR / "ca.key"
ADBLOCK_CACHE_DIR = DATA_DIR / "adblock_cache"
GENERATED_SCRIPT_PATH = DATA_DIR / "apps_script" / "Code.generated.gs"

PROFILES_PATH = BUNDLE_DIR / "profiles.json"
TEMPLATE_SCRIPT_PATH = BUNDLE_DIR / "apps_script" / "Code.template.gs"
ICON_PNG_PATH = BUNDLE_DIR / "assets" / "icon.png"
ICON_ICO_PATH = BUNDLE_DIR / "assets" / "icon.ico"
