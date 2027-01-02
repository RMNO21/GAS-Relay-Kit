# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building the standalone native GAS-Relay desktop app."""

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

hiddenimports = [
    "app_paths",
    "cleanup_proxy",
    "relay_core",
    "script_generator",
    "gas_engine",
    "cryptography",
    "cryptography.hazmat.primitives.asymmetric.rsa",
    "cryptography.hazmat.primitives.serialization",
    "cryptography.x509.oid",
    "certifi",
]

icon_file = str(ROOT_DIR / "assets" / "icon.ico") if os.name == "nt" else None

a = Analysis(
    [str(ROOT_DIR / "desktop_app.py")],
    pathex=[str(ROOT_DIR)],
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
