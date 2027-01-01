# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building the native GAS-Relay desktop app."""

import os
import pathlib

SPEC_DIR = pathlib.Path(SPECPATH).resolve()
ROOT_DIR = SPEC_DIR.parent

datas = [
    (str(ROOT_DIR / "profiles.json"), "."),
    (str(ROOT_DIR / "apps_script" / "Code.template.gs"), "apps_script"),
    (str(ROOT_DIR / "assets" / "icon.png"), "assets"),
    (str(ROOT_DIR / "assets" / "icon.ico"), "assets"),
]

adblock_dir = ROOT_DIR / "adblock_cache"
if adblock_dir.exists():
    for f in adblock_dir.glob("*.txt"):
        datas.append((str(f), "adblock_cache"))

# Bundle project Python modules under src/ as data/path
src_dir = ROOT_DIR / "src"

hiddenimports = [
    "app_paths",
    "relay_core",
    "script_generator",
    "main",
    "cryptography",
    "cryptography.hazmat.primitives.asymmetric.rsa",
    "cryptography.hazmat.primitives.serialization",
    "cryptography.x509.oid",
    "h2",
    "h2.connection",
    "h2.config",
    "h2.events",
    "hpack",
    "hyperframe",
    "brotli",
    "zstandard",
    "certifi",
    "core.adblock",
    "core.cert_installer",
    "core.codec",
    "core.constants",
    "core.google_ip_scanner",
    "core.lan_utils",
    "core.logging_utils",
    "proxy.mitm",
    "proxy.proxy_server",
    "proxy.proxy_support",
    "proxy.socks5",
    "relay.domain_fronter",
    "relay.fronting_support",
    "relay.h2_transport",
    "relay.http_reader",
    "relay.relay_response",
]

icon_file = str(ROOT_DIR / "assets" / "icon.ico") if os.name == "nt" else None

a = Analysis(
    [str(ROOT_DIR / "desktop_app.py")],
    pathex=[str(ROOT_DIR), str(src_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GAS-Relay",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="GAS-Relay",
)
