#!/usr/bin/env python3
"""
Instant login/startup stale-proxy cleanup for GAS-Relay.

If the computer was shut down, rebooted, or crashed while GAS-Relay's system
proxy was still enabled, this script detects the dead local proxy on login
and automatically disables it so normal internet works immediately.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys


def _port_is_listening(port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def cleanup_stale_proxy() -> bool:
    """Return True if a stale local proxy was detected and cleared."""
    if sys.platform.startswith("linux") and shutil.which("gsettings"):
        try:
            mode = subprocess.check_output(
                ["gsettings", "get", "org.gnome.system.proxy", "mode"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip().strip("'")
            if mode != "manual":
                return False
            host = subprocess.check_output(
                ["gsettings", "get", "org.gnome.system.proxy.http", "host"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip().strip("'")
            port_s = subprocess.check_output(
                ["gsettings", "get", "org.gnome.system.proxy.http", "port"],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if host not in ("127.0.0.1", "localhost"):
                return False
            port = int(port_s) if port_s.isdigit() else 0
            if port and _port_is_listening(port):
                return False
            subprocess.run(
                ["gsettings", "set", "org.gnome.system.proxy", "mode", "none"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            return False

    if os.name == "nt":
        try:
            import ctypes
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
                if enabled != 1:
                    return False
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
                s_val = str(server)
                if not s_val.startswith(("127.0.0.1:", "localhost:")):
                    return False
                port_s = s_val.split(":", 1)[1].split(";")[0]
                port = int(port_s) if port_s.isdigit() else 0
                if port and _port_is_listening(port):
                    return False
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
            return True
        except Exception:
            return False

    return False


if __name__ == "__main__":
    cleanup_stale_proxy()
