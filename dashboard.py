#!/usr/bin/env python3
"""Local Offline Web Dashboard for GAS-Relay-Kit (Pure Python stdlib)."""

from __future__ import annotations

import collections
import datetime
import http.server
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import script_generator as sg

ROOT = pathlib.Path(__file__).resolve().parent
STATE_PATH = ROOT / "dashboard_state.json"
HOST = os.environ.get("GAS_DASH_HOST", "127.0.0.1")
PORT = int(os.environ.get("GAS_DASH_PORT", "8088"))


def _get_tz(name: str, fallback_hours: int) -> datetime.tzinfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return datetime.timezone(datetime.timedelta(hours=fallback_hours))


PT_TZ = _get_tz("America/Los_Angeles", -8)
IR_TZ = _get_tz("Asia/Tehran", 3)


def _today_pt() -> str:
    return datetime.datetime.now(PT_TZ).strftime("%Y-%m-%d")


def _reset_info() -> dict[str, Any]:
    now_pt = datetime.datetime.now(PT_TZ)
    tomorrow = (now_pt + datetime.timedelta(days=1)).date()
    next_reset_pt = datetime.datetime(tomorrow.year, tomorrow.month, tomorrow.day, 0, 0, 0, tzinfo=PT_TZ)
    next_reset_ir = next_reset_pt.astimezone(IR_TZ)
    delta = next_reset_pt - now_pt
    secs = max(0, int(delta.total_seconds()))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return {
        "pt_day": now_pt.strftime("%Y-%m-%d"),
        "next_reset_tehran": next_reset_ir.strftime("%Y-%m-%d %H:%M"),
        "next_reset_tehran_time": next_reset_ir.strftime("%H:%M"),
        "countdown": f"{h:02d}:{m:02d}:{s:02d}",
        "seconds_left": secs,
    }


def _find_python() -> str:
    candidates = [
        ROOT / ".venv" / "bin" / "python",
        ROOT / ".venv" / "Scripts" / "python.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return sys.executable


def _set_system_proxy(enable: bool, host: str = "127.0.0.1", http_port: int = 8085, socks_port: int = 1080) -> tuple[bool, str]:
    """Enable or disable the OS system proxy cleanly (Linux GNOME / Windows / macOS)."""
    if sys.platform.startswith("linux"):
        if not shutil.which("gsettings"):
            return False, "ابزار gsettings روی این محیط لینوکس پیدا نشد؛ پروکسی را دستی یا با افزونه مرورگر ست کنید."
        try:
            if enable:
                cmds = [
                    ["gsettings", "set", "org.gnome.system.proxy", "mode", "manual"],
                    ["gsettings", "set", "org.gnome.system.proxy.http", "host", host],
                    ["gsettings", "set", "org.gnome.system.proxy.http", "port", str(http_port)],
                    ["gsettings", "set", "org.gnome.system.proxy.https", "host", host],
                    ["gsettings", "set", "org.gnome.system.proxy.https", "port", str(http_port)],
                    ["gsettings", "set", "org.gnome.system.proxy.socks", "host", host],
                    ["gsettings", "set", "org.gnome.system.proxy.socks", "port", str(socks_port)],
                    ["gsettings", "set", "org.gnome.system.proxy", "ignore-hosts", "['localhost', '127.0.0.0/8', '::1', '192.168.0.0/16', '10.0.0.0/8']"],
                ]
                for c in cmds:
                    subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True, f"پروکسی سیستم روی {host}:{http_port} (و SOCKS5:{socks_port}) فعال شد."
            else:
                subprocess.run(
                    ["gsettings", "set", "org.gnome.system.proxy", "mode", "none"],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return True, "پروکسی سیستم غیرفعال شد."
        except Exception as exc:
            return False, f"خطا در تنظیم پروکسی GNOME: {exc}"

    if os.name == "nt":
        try:
            import ctypes
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enable:
                    winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
                    winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, f"{host}:{http_port}")
                    winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, "localhost;127.*;10.*;192.168.*;<local>")
                else:
                    winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
            return True, (f"پروکسی ویندوز روی {host}:{http_port} فعال شد." if enable else "پروکسی ویندوز غیرفعال شد.")
        except Exception as exc:
            return False, f"خطا در تنظیم پروکسی ویندوز: {exc}"

    if sys.platform == "darwin" and shutil.which("networksetup"):
        try:
            services = subprocess.check_output(["networksetup", "-listallnetworkservices"], text=True).splitlines()
            targets = [s.strip() for s in services if s.strip() in ("Wi-Fi", "Ethernet")]
            for svc in targets:
                if enable:
                    subprocess.run(["networksetup", "-setwebproxy", svc, host, str(http_port)], check=False)
                    subprocess.run(["networksetup", "-setsecurewebproxy", svc, host, str(http_port)], check=False)
                    subprocess.run(["networksetup", "-setsocksfirewallproxy", svc, host, str(socks_port)], check=False)
                else:
                    subprocess.run(["networksetup", "-setwebproxystate", svc, "off"], check=False)
                    subprocess.run(["networksetup", "-setsecurewebproxystate", svc, "off"], check=False)
                    subprocess.run(["networksetup", "-setsocksfirewallproxystate", svc, "off"], check=False)
            return True, (f"پروکسی macOS روی {host}:{http_port} فعال شد." if enable else "پروکسی macOS غیرفعال شد.")
        except Exception as exc:
            return False, f"خطا در تنظیم پروکسی macOS: {exc}"

    return False, "سیستم‌عامل فعلی برای تنظیم خودکار پروکسی پشتیبانی نشد."


class RelayManager:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[str] | None = None
        self.logs: collections.deque[str] = collections.deque(maxlen=250)
        self.started_at: str | None = None
        self.system_proxy_on: bool = False
        self.local_state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        today = _today_pt()
        default = {"day": today, "used_local": 0, "used_remote": None, "last_sync": None, "last_sync_error": None}
        if STATE_PATH.exists():
            try:
                data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                if data.get("day") == today:
                    return {**default, **data}
            except Exception:
                pass
        return default

    def _save_state(self) -> None:
        try:
            STATE_PATH.write_text(json.dumps(self.local_state, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _ensure_day(self) -> None:
        today = _today_pt()
        if self.local_state.get("day") != today:
            self.local_state = {
                "day": today,
                "used_local": 0,
                "used_remote": None,
                "last_sync": None,
                "last_sync_error": None,
            }
            self._save_state()

    def append_log(self, line: str) -> None:
        clean = line.rstrip("\r\n")
        if not clean:
            return
        ts = datetime.datetime.now(IR_TZ).strftime("%H:%M:%S")
        with self.lock:
            self.logs.append(f"[{ts}] {clean}")
            self._ensure_day()
            # Heuristic local request counter from proxy logs
            if any(tok in clean for tok in ("-> 200", "-> 204", "-> 301", "-> 302", "-> 304", "-> 403", "-> 404", "batch(")):
                self.local_state["used_local"] = int(self.local_state.get("used_local", 0)) + 1
                if self.local_state["used_local"] % 10 == 0:
                    self._save_state()

    def _reader_thread(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            self.append_log(line)
        rc = proc.wait()
        self.append_log(f"[Dashboard] Proxy exited with code {rc}")
        with self.lock:
            if self.proc is proc:
                self.proc = None
                self.started_at = None
            self._save_state()

    def is_running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def start(self, connect_system_proxy: bool = False) -> tuple[bool, str]:
        cfg = sg.load_or_init_config()
        script_id = str(cfg.get("script_id", "")).strip()
        script_ids = cfg.get("script_ids") or []
        if (not script_id or "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" in script_id) and not script_ids:
            return False, "ابتدا Deployment ID را در بخش تنظیمات وارد و ذخیره کنید."

        already_running = self.is_running()
        if not already_running:
            with self.lock:
                py = _find_python()
                cmd = [py, str(ROOT / "main.py"), "--no-cert-check"]
                try:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(ROOT),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )
                except Exception as exc:
                    return False, f"خطا در اجرای پراکسی: {exc}"

                self.proc = proc
                self.started_at = datetime.datetime.now(IR_TZ).strftime("%H:%M:%S")
                self.logs.append(f"[{self.started_at}] [Dashboard] Starting: {' '.join(cmd)}")
                t = threading.Thread(target=self._reader_thread, args=(proc,), daemon=True)
                t.start()

        if connect_system_proxy:
            http_port = int(cfg.get("http_port", 8085))
            socks_port = int(cfg.get("socks5_port", 1080))
            # Wait for the local proxy listener to actually open before flipping OS proxy
            ready = False
            deadline = datetime.datetime.now().timestamp() + 25.0
            while datetime.datetime.now().timestamp() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", http_port), timeout=0.5):
                        ready = True
                        break
                except OSError:
                    if not self.is_running():
                        break
                    threading.Event().wait(0.35)
            if not ready:
                return False, "پراکسی نتوانست روی پورت محلی بالا بیاید؛ لاگ‌ها را بررسی کنید."
            p_ok, p_msg = _set_system_proxy(True, host="127.0.0.1", http_port=http_port, socks_port=socks_port)
            with self.lock:
                self.system_proxy_on = p_ok
            self.append_log(f"[Dashboard] {p_msg}")
            if already_running:
                return p_ok, p_msg
            return True, f"پراکسی کامل متصل شد. {p_msg}"

        if already_running:
            return False, "پراکسی هم‌اکنون در حال اجرا است."
        return True, "پراکسی شروع شد (تنظیمات پروکسی سیستم دست‌نخورده ماند)."

    def stop(self) -> tuple[bool, str]:
        proxy_msg = ""
        if self.system_proxy_on:
            p_ok, p_msg = _set_system_proxy(False)
            with self.lock:
                self.system_proxy_on = False
            proxy_msg = f" {p_msg}"
            self.append_log(f"[Dashboard] {p_msg}")

        with self.lock:
            proc = self.proc
            if proc is None or proc.poll() is not None:
                self.proc = None
                self.started_at = None
                if proxy_msg:
                    return True, f"پروکسی سیستم خاموش شد.{proxy_msg}"
                return False, "پراکسی در حال اجرا نیست."
            try:
                if os.name == "nt":
                    proc.terminate()
                else:
                    proc.send_signal(signal.SIGTERM)
            except Exception as exc:
                return False, f"خطا در متوقف کردن پراکسی: {exc}"
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        with self.lock:
            self.proc = None
            self.started_at = None
            self._save_state()
        self.append_log("[Dashboard] Proxy stopped by user.")
        return True, f"اتصال قطع و پراکسی متوقف شد.{proxy_msg}"

    def run_cli_action(self, flag: str, label: str) -> tuple[bool, str]:
        py = _find_python()
        cmd = [py, str(ROOT / "main.py"), flag]
        self.append_log(f"[Dashboard] Running {label}...")
        try:
            res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            out = (res.stdout or "") + (res.stderr or "")
            for line in out.splitlines()[-25:]:
                self.append_log(line)
            if res.returncode == 0:
                return True, f"{label} با موفقیت انجام شد."
            return False, f"{label} با خطا پایان یافت (کد {res.returncode}). لاگ را ببینید."
        except Exception as exc:
            self.append_log(f"[Dashboard] {label} error: {exc}")
            return False, f"خطا در {label}: {exc}"

    @staticmethod
    def _extract_gas_json(raw: str) -> dict[str, Any]:
        # Case 1: raw JSON
        stripped = raw.strip()
        if stripped.startswith("{"):
            return json.loads(stripped)
        # Case 2: HtmlService wrapper with hex-escaped userHtml (\x22, \x7b, \x7d, etc.)
        m_hex = re.search(r'\\x22userHtml\\x22:\\x22(.*?)\\x22,\\x22ncc\\x22', raw, re.DOTALL)
        if m_hex:
            # Decode \xNN escapes once for the outer JS string, then unescape inner JSON string
            outer = bytes(m_hex.group(1), "utf-8").decode("unicode_escape")
            inner = json.loads(f'"{outer}"') if outer.startswith('\\"') or '\\"' in outer else outer
            return json.loads(inner)
        # Case 3: standard quoted userHtml
        m_uh = re.search(r'"userHtml"\s*:\s*"((?:\\.|[^"\\])*)"', raw)
        if m_uh:
            inner = json.loads('"' + m_uh.group(1) + '"')
            return json.loads(inner)
        raise ValueError("پاسخ معتبر JSON از گوگل اسکریپت دریافت نشد.")

    def sync_remote_quota(self) -> tuple[bool, str]:
        cfg = sg.load_or_init_config()
        sids = cfg.get("script_ids") or ([cfg.get("script_id", "")] if cfg.get("script_id") else [])
        sids = [str(s).strip() for s in sids if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]
        if not sids:
            return False, "Deployment ID تنظیم نشده است."

        total_used = 0
        total_limit = 0
        ok_count = 0
        details = []
        errors = []
        payload = json.dumps({"k": cfg.get("auth_key", ""), "action": "status"}).encode("utf-8")

        for idx, sid in enumerate(sids, 1):
            url = f"https://script.google.com/macros/s/{sid}/exec"
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                data = self._extract_gas_json(raw)
                if data.get("e"):
                    raise ValueError(str(data["e"]))
                u = int(data.get("used", 0))
                lim = int(data.get("limit", cfg.get("daily_cap", 16000)))
                total_used += u
                total_limit += lim
                ok_count += 1
                details.append({"account": idx, "id_short": sid[:10] + "…", "used": u, "limit": lim, "ok": True})
            except Exception as exc:
                errors.append(f"اکانت {idx}: {exc}")
                details.append({"account": idx, "id_short": sid[:10] + "…", "error": str(exc), "ok": False})

        with self.lock:
            self._ensure_day()
            if ok_count > 0:
                self.local_state["used_remote"] = total_used
                self.local_state["limit_remote"] = total_limit
                self.local_state["accounts"] = details
                self.local_state["last_sync"] = datetime.datetime.now(IR_TZ).strftime("%H:%M:%S")
                self.local_state["last_sync_error"] = "; ".join(errors) if errors else None
            else:
                self.local_state["accounts"] = details
                self.local_state["last_sync_error"] = "; ".join(errors)
            self._save_state()

        if ok_count == len(sids):
            return True, f"همه {ok_count} اکانت همگام شدند: {total_used} از {total_limit} مصرف شده."
        if ok_count > 0:
            return True, f"{ok_count}/{len(sids)} اکانت متصل ({total_used}/{total_limit}). خطا: {'; '.join(errors)}"
        return False, f"خطا در همگام‌سازی: {'; '.join(errors)}"

    def status_payload(self) -> dict[str, Any]:
        cfg = sg.load_or_init_config()
        profiles = sg.load_profiles()
        reset = _reset_info()
        with self.lock:
            self._ensure_day()
            used_remote = self.local_state.get("used_remote")
            limit_remote = self.local_state.get("limit_remote")
            used_local = int(self.local_state.get("used_local", 0))
            used = int(used_remote) if used_remote is not None else used_local
            sids = cfg.get("script_ids") or ([cfg.get("script_id")] if cfg.get("script_id") else [])
            n_accounts = max(1, len([s for s in sids if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]))
            cap = int(limit_remote) if limit_remote is not None else int(cfg.get("daily_cap", 16000)) * n_accounts
            remaining = max(0, cap - used)
            pct = min(100.0, round((used / cap) * 100.0, 1)) if cap > 0 else 0.0
            running = self.proc is not None and self.proc.poll() is None
            return {
                "running": running,
                "system_proxy_on": self.system_proxy_on,
                "started_at": self.started_at,
                "config": cfg,
                "profiles": profiles,
                "quota": {
                    "used": used,
                    "used_local": used_local,
                    "used_remote": used_remote,
                    "limit": cap,
                    "remaining": remaining,
                    "pct": pct,
                    "accounts": self.local_state.get("accounts", []),
                    "source": "google" if used_remote is not None else "local",
                    "last_sync": self.local_state.get("last_sync"),
                    "last_sync_error": self.local_state.get("last_sync_error"),
                    "reset": reset,
                },
                "generated_script_exists": sg.GENERATED_PATH.exists(),
                "logs": list(self.logs),
            }


MANAGER = RelayManager()

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GAS-Relay</title>
<style>
  :root {
    --bg: #0b1120; --card: #131c31; --muted: #94a3b8; --text: #f8fafc;
    --border: #26324d; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; --danger: #ef4444;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Vazirmatn", "Segoe UI", sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; }
  .wrap { max-width: 720px; margin: 0 auto; padding: 24px 16px; }
  .hero { background: var(--card); border: 1px solid var(--border); border-radius: 20px; padding: 28px 20px; text-align: center; margin-bottom: 16px; }
  .state-badge { display: inline-flex; align-items: center; gap: 8px; padding: 6px 14px; border-radius: 999px; font-size: 0.9rem; font-weight: 600; background: #1e293b; border: 1px solid var(--border); margin-bottom: 16px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--danger); }
  .dot.on { background: var(--ok); box-shadow: 0 0 12px var(--ok); }
  .power-btn {
    display: inline-flex; align-items: center; justify-content: center;
    width: 100%; max-width: 360px; padding: 18px 24px; border-radius: 16px;
    font-size: 1.15rem; font-weight: 700; cursor: pointer; border: 2px solid transparent;
    color: #fff; background: linear-gradient(135deg, #16a34a, #15803d); font-family: inherit;
    box-shadow: 0 10px 25px rgba(22, 163, 74, 0.25); transition: 0.15s;
  }
  .power-btn.on { background: linear-gradient(135deg, #dc2626, #991b1b); box-shadow: 0 10px 25px rgba(220, 38, 38, 0.25); }
  .power-btn:disabled { opacity: 0.65; cursor: wait; }
  .sub-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 14px; }
  .meta { color: var(--muted); font-size: 0.85rem; margin-top: 10px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 18px; margin-bottom: 14px; }
  .bar { height: 10px; background: #090f1d; border-radius: 999px; overflow: hidden; margin: 10px 0 6px; border: 1px solid var(--border); }
  .bar > div { height: 100%; background: linear-gradient(90deg, var(--ok), var(--accent)); transition: width 0.3s; }
  .bar > div.warn { background: var(--warn); }
  .bar > div.danger { background: var(--danger); }
  .profiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 10px; }
  .pbtn { background: #1a2640; border: 1px solid var(--border); color: var(--text); padding: 10px 8px; border-radius: 12px; cursor: pointer; font-family: inherit; font-weight: 600; font-size: 0.88rem; }
  .pbtn.active { border-color: var(--accent); background: #0f304a; color: #7dd3fc; }
  button { cursor: pointer; border: 1px solid var(--border); border-radius: 10px; padding: 8px 13px; font-size: 0.86rem; font-weight: 600; color: var(--text); background: #1f2d47; font-family: inherit; }
  button:hover { filter: brightness(1.12); }
  button.primary { background: #0284c7; border-color: #38bdf8; }
  button.ok { background: #15803d; border-color: #22c55e; }
  details { background: var(--card); border: 1px solid var(--border); border-radius: 16px; margin-bottom: 14px; overflow: hidden; }
  summary { cursor: pointer; padding: 15px 18px; font-weight: 700; color: var(--accent); list-style: none; }
  summary::-webkit-details-marker { display: none; }
  .dbody { padding: 0 18px 18px; border-top: 1px solid var(--border); }
  .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin-top: 10px; }
  label { display: block; font-size: 0.82rem; color: var(--muted); margin: 8px 0 4px; }
  input[type=text], input[type=number] {
    width: 100%; background: #090f1d; border: 1px solid var(--border); color: var(--text);
    border-radius: 8px; padding: 8px 10px; font-family: ui-monospace, monospace; font-size: 0.85rem;
  }
  .checks { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 12px; }
  .checks label { display: inline-flex; align-items: center; gap: 6px; color: var(--text); margin: 0; cursor: pointer; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  pre { background: #090f1d; border: 1px solid var(--border); border-radius: 10px; padding: 10px; max-height: 200px; overflow: auto; direction: ltr; text-align: left; font-size: 0.78rem; color: #cbd5e1; margin-top: 10px; }
  .toast { position: fixed; bottom: 18px; left: 18px; background: #0f172a; border: 1px solid var(--accent); padding: 10px 16px; border-radius: 10px; font-size: 0.88rem; display: none; z-index: 99; max-width: 90vw; }
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div class="state-badge"><span id="dot" class="dot"></span><span id="statusText">در حال بررسی...</span></div><br>
    <button id="powerBtn" class="power-btn" onclick="togglePower()">روشن کردن و اتصال کل سیستم</button>
    <div class="meta">پروکسی سیستم: <strong id="sysProxyLbl">خاموش</strong> | آدرس محلی: <code>127.0.0.1:<span id="httpPortLbl">8085</span></code></div>
    <div class="sub-actions">
      <button onclick="apiAction('/api/start')">فقط روشن کردن پراکسی (بدون تغییر سیستم)</button>
      <button onclick="apiAction('/api/quota/sync')">بررسی و همگام‌سازی سهمیه</button>
    </div>
  </div>

  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">
      <strong>سهمیه امروز: <span id="usedNum">0</span> / <span id="limitNum">48000</span></strong>
      <span style="color:var(--muted);font-size:0.84rem">باقیمانده: <strong id="remNum" style="color:var(--text)">48000</strong> | ریست: <strong id="resetTime">--:--</strong> (<code id="countdown">--:--:--</code>)</span>
    </div>
    <div class="bar"><div id="quotaBar" style="width:0%"></div></div>
    <div class="profiles" id="profilesBox"></div>
  </div>

  <details>
    <summary>⚙️ تنظیمات (اختیاری — از پیش روی پیشنهادی ست شده)</summary>
    <div class="dbody">
      <div class="form-grid">
        <div><label>سقف مصرف روزانه هر اکانت</label><input type="number" id="daily_cap" min="100" max="100000"></div>
        <div><label>اتصالات همزمان HTTP/2</label><input type="number" id="h2_connections" min="1" max="8"></div>
        <div><label>آی‌پی فرانت گوگل</label><input type="text" id="google_ip"></div>
        <div><label>دامنه Front</label><input type="text" id="front_domain"></div>
        <div><label>پورت HTTP</label><input type="number" id="http_port"></div>
        <div><label>پورت SOCKS5</label><input type="number" id="socks5_port"></div>
      </div>
      <label>Deployment ID ها (با کاما جدا شوند)</label>
      <input type="text" id="script_ids" placeholder="ID1, ID2, ID3">
      <label>دامنه‌های مستقیم / بدون فیلتر (با کاما جدا شوند)</label>
      <input type="text" id="direct_hosts">
      <label>کلید احراز هویت (auth_key — فقط در صورت تغییر اسکریپت گوگل عوض کنید)</label>
      <input type="text" id="auth_key">
      <div class="checks">
        <label><input type="checkbox" id="youtube_via_relay"> باز بودن یوتیوب</label>
        <label><input type="checkbox" id="enforce_soft_cap"> سقف نرم داخل اسکریپت گوگل</label>
        <label><input type="checkbox" id="enable_batch"> Batching</label>
        <label><input type="checkbox" id="enable_sub_batch"> Sub-Batch</label>
        <label><input type="checkbox" id="block_ads"> مسدودسازی تبلیغات</label>
        <label><input type="checkbox" id="lan_sharing"> اشتراک LAN</label>
      </div>
      <div class="row">
        <button class="primary" onclick="saveConfig()">ذخیره تنظیمات</button>
        <button class="ok" onclick="apiAction('/api/generate-script')">تولید Code.generated.gs</button>
        <button onclick="window.location.href='/api/download-script'">دانلود اسکریپت</button>
        <button onclick="confirmGenKey()">ساخت کلید جدید (نیاز به دیپلوی مجدد)</button>
      </div>
    </div>
  </details>

  <details>
    <summary>🛠️ ابزارها و لاگ‌های زنده</summary>
    <div class="dbody">
      <div class="row">
        <button onclick="apiAction('/api/scan')">اسکن IP سریع گوگل</button>
        <button onclick="apiAction('/api/install-cert')">نصب گواهی CA</button>
      </div>
      <pre id="logsBox">در انتظار لاگ...</pre>
    </div>
  </details>
</div>
<div class="toast" id="toast"></div>

<script>
let isRunning = false;
function showToast(msg, ok=true) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.borderColor = ok ? '#22c55e' : '#ef4444';
  el.style.display = 'block';
  clearTimeout(window._t);
  window._t = setTimeout(() => el.style.display = 'none', 4500);
}
async function apiAction(url, body=null) {
  const opts = { method: 'POST', headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch(url, opts);
  const data = await r.json();
  showToast(data.message || 'انجام شد', data.ok !== false);
  await refresh(true);
}
async function togglePower() {
  const btn = document.getElementById('powerBtn');
  btn.disabled = true;
  try {
    if (isRunning) {
      await apiAction('/api/stop');
    } else {
      btn.textContent = 'در حال اتصال و آماده‌سازی...';
      await apiAction('/api/start-connect');
    }
  } finally {
    btn.disabled = false;
    await refresh(false);
  }
}
function confirmGenKey() {
  if (confirm('اگر کلید جدید بسازید باید آن را دوباره روی هر ۳ اکانت گوگل دیپلوی کنید. مطمئن هستید؟')) {
    apiAction('/api/new-key');
  }
}
function fillForm(cfg) {
  ['daily_cap','h2_connections','google_ip','http_port','socks5_port','front_domain','auth_key'].forEach(k => {
    const el = document.getElementById(k);
    if (el && document.activeElement !== el) el.value = cfg[k] ?? '';
  });
  const sids = document.getElementById('script_ids');
  if (document.activeElement !== sids) sids.value = (cfg.script_ids || (cfg.script_id ? [cfg.script_id] : [])).join(', ');
  const dh = document.getElementById('direct_hosts');
  if (document.activeElement !== dh) dh.value = (cfg.direct_hosts || []).join(', ');
  ['youtube_via_relay','enforce_soft_cap','enable_batch','enable_sub_batch','block_ads','lan_sharing'].forEach(k => {
    const el = document.getElementById(k);
    if (el) el.checked = (k === 'enforce_soft_cap') ? (cfg[k] !== false) : !!cfg[k];
  });
}
async function saveConfig() {
  const sids = document.getElementById('script_ids').value.split(',').map(s=>s.trim()).filter(Boolean);
  const body = {
    script_id: sids[0] || '',
    script_ids: sids,
    daily_cap: parseInt(document.getElementById('daily_cap').value || '16000', 10),
    h2_connections: parseInt(document.getElementById('h2_connections').value || '2', 10),
    google_ip: document.getElementById('google_ip').value.trim(),
    http_port: parseInt(document.getElementById('http_port').value || '8085', 10),
    socks5_port: parseInt(document.getElementById('socks5_port').value || '1080', 10),
    front_domain: document.getElementById('front_domain').value.trim(),
    auth_key: document.getElementById('auth_key').value.trim(),
    direct_hosts: document.getElementById('direct_hosts').value.split(',').map(s=>s.trim()).filter(Boolean),
    youtube_via_relay: document.getElementById('youtube_via_relay').checked,
    enforce_soft_cap: document.getElementById('enforce_soft_cap').checked,
    enable_batch: document.getElementById('enable_batch').checked,
    enable_sub_batch: document.getElementById('enable_sub_batch').checked,
    block_ads: document.getElementById('block_ads').checked,
    lan_sharing: document.getElementById('lan_sharing').checked,
  };
  await apiAction('/api/config', body);
}
function renderProfiles(profiles, activeKey) {
  const box = document.getElementById('profilesBox');
  box.innerHTML = '';
  const shortLabels = { low_risk: 'ریسک کم', recommended: 'پیشنهادی', max_power: 'حداکثر قدرت' };
  Object.entries(profiles).forEach(([k, p]) => {
    const b = document.createElement('button');
    b.className = 'pbtn' + (k === activeKey ? ' active' : '');
    b.textContent = shortLabels[k] || p.label;
    b.title = p.description;
    b.onclick = () => apiAction('/api/profile', { profile: k });
    box.appendChild(b);
  });
}
async function refresh(forceForm=false) {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    isRunning = !!d.running;
    document.getElementById('dot').className = 'dot' + (isRunning ? ' on' : '');
    document.getElementById('statusText').textContent = isRunning ? `متصل (از ${d.started_at})` : 'قطع';
    document.getElementById('sysProxyLbl').textContent = d.system_proxy_on ? 'روشن (کل سیستم)' : 'خاموش';
    const pbtn = document.getElementById('powerBtn');
    if (!pbtn.disabled) {
      pbtn.className = 'power-btn' + (isRunning ? ' on' : '');
      pbtn.textContent = isRunning ? 'خاموش کردن و قطع اتصال' : 'روشن کردن و اتصال کل سیستم';
    }
    document.getElementById('httpPortLbl').textContent = d.config.http_port;
    document.getElementById('usedNum').textContent = d.quota.used;
    document.getElementById('limitNum').textContent = d.quota.limit;
    document.getElementById('remNum').textContent = d.quota.remaining;
    document.getElementById('resetTime').textContent = d.quota.reset.next_reset_tehran_time;
    document.getElementById('countdown').textContent = d.quota.reset.countdown;
    const bar = document.getElementById('quotaBar');
    bar.style.width = d.quota.pct + '%';
    bar.className = d.quota.pct >= 90 ? 'danger' : (d.quota.pct >= 75 ? 'warn' : '');
    renderProfiles(d.profiles, d.config.profile);
    if (forceForm || !window._loadedOnce) { fillForm(d.config); window._loadedOnce = true; }
    document.getElementById('logsBox').textContent = d.logs.length ? d.logs.join('\n') : 'هنوز لاگی ثبت نشده است.';
  } catch (e) {}
}
refresh(true);
setInterval(() => refresh(false), 3000);
</script>
</body>
</html>
"""


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, obj: dict[str, Any], status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/api/status":
            self._send_json(MANAGER.status_payload())
            return

        if self.path == "/api/download-script":
            cfg = sg.load_or_init_config()
            rendered = sg.generate_apps_script(cfg).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="Code.generated.gs"')
            self.send_header("Content-Length", str(len(rendered)))
            self.end_headers()
            self.wfile.write(rendered)
            return

        self._send_json({"ok": False, "message": "not found"}, 404)

    def do_POST(self) -> None:
        if self.path == "/api/start":
            ok, msg = MANAGER.start(connect_system_proxy=False)
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/start-connect":
            ok, msg = MANAGER.start(connect_system_proxy=True)
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/stop":
            ok, msg = MANAGER.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/scan":
            ok, msg = MANAGER.run_cli_action("--scan", "اسکن IP گوگل")
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/install-cert":
            ok, msg = MANAGER.run_cli_action("--install-cert", "نصب گواهی CA")
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/quota/sync":
            ok, msg = MANAGER.sync_remote_quota()
            self._send_json({"ok": ok, "message": msg})
            return

        if self.path == "/api/new-key":
            cfg = sg.load_or_init_config()
            cfg["auth_key"] = secrets.token_urlsafe(32)
            sg.save_config(cfg)
            sg.generate_apps_script(cfg)
            self._send_json({"ok": True, "message": "کلید جدید ساخته شد و Code.generated.gs به‌روز شد."})
            return

        if self.path == "/api/generate-script":
            cfg = sg.load_or_init_config()
            sg.generate_apps_script(cfg)
            self._send_json({"ok": True, "message": "فایل apps_script/Code.generated.gs با تنظیمات شما ساخته شد."})
            return

        if self.path == "/api/profile":
            body = self._read_json()
            pkey = str(body.get("profile", "recommended"))
            profiles = sg.load_profiles()
            if pkey not in profiles:
                self._send_json({"ok": False, "message": "پروفایل نامعتبر است."}, 400)
                return
            cfg = sg.load_or_init_config()
            cfg = sg.apply_profile_to_config(cfg, pkey, profiles[pkey])
            sg.save_config(cfg)
            sg.generate_apps_script(cfg)
            self._send_json({"ok": True, "message": f"پروفایل «{profiles[pkey]['label']}» فعال و اسکریپت گوگل به‌روز شد."})
            return

        if self.path == "/api/config":
            body = self._read_json()
            cfg = sg.load_or_init_config()
            for k in (
                "script_id", "google_ip", "front_domain", "auth_key",
                "daily_cap", "h2_connections", "http_port", "socks5_port",
                "youtube_via_relay", "enforce_soft_cap", "enable_batch",
                "enable_sub_batch", "block_ads", "lan_sharing",
            ):
                if k in body:
                    cfg[k] = body[k]
            if "script_ids" in body:
                sids = body["script_ids"]
                if sids:
                    cfg["script_ids"] = sids
                else:
                    cfg.pop("script_ids", None)
            if "direct_hosts" in body:
                cfg["direct_hosts"] = body["direct_hosts"]
            if "block_ads" in body:
                cfg["block_hosts"] = list(sg.DEFAULT_BLOCK_HOSTS) if body["block_ads"] else []
                cfg["adblock_lists"] = list(sg.DEFAULT_ADBLOCK_LISTS) if body["block_ads"] else []
            sg.save_config(cfg)
            sg.generate_apps_script(cfg)
            self._send_json({"ok": True, "message": "تنظیمات ذخیره شد و Code.generated.gs به‌روز گردید."})
            return

        self._send_json({"ok": False, "message": "not found"}, 404)


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    sg.load_or_init_config()
    url = f"http://{HOST}:{PORT}"
    print(f"[*] GAS-Relay-Kit Dashboard running at {url}")
    print("[*] Press Ctrl+C to stop.")
    server = ThreadedHTTPServer((HOST, PORT), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Shutting down dashboard...")
        MANAGER.stop()
        server.server_close()


if __name__ == "__main__":
    main()
