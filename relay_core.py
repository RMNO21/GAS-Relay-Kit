#!/usr/bin/env python3
"""Shared relay engine, OS proxy helper, CA helper, and quota tracker for GAS-Relay-Kit."""

from __future__ import annotations

import collections
import datetime
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import app_paths
import script_generator as sg

ROOT = app_paths.DATA_DIR
STATE_PATH = app_paths.STATE_PATH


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
    if app_paths.is_frozen():
        return sys.executable
    candidates = [
        app_paths.BUNDLE_DIR / ".venv" / "bin" / "python",
        app_paths.BUNDLE_DIR / ".venv" / "Scripts" / "python.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return sys.executable


def _build_proxy_cmd(extra_args: list[str] | None = None, *, include_config: bool = True) -> list[str]:
    """Build subprocess command for both source checkouts and frozen PyInstaller binaries."""
    args = list(extra_args or [])
    if app_paths.is_frozen():
        cmd = [sys.executable, "--run-proxy"]
    else:
        cmd = [_find_python(), str(app_paths.BUNDLE_DIR / "main.py")]
    if include_config:
        cmd.extend(["-c", str(app_paths.CONFIG_PATH)])
    cmd.extend(args)
    return cmd


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GAS_RELAY_DATA_DIR"] = str(app_paths.DATA_DIR)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _creation_flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _ensure_src_on_path() -> None:
    src_dir = str(app_paths.BUNDLE_DIR / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)


def is_ca_installed() -> bool:
    """Return True if the local MITM CA cert is already trusted by the OS."""
    os.environ.setdefault("GAS_RELAY_DATA_DIR", str(app_paths.DATA_DIR))
    _ensure_src_on_path()
    cert_path = app_paths.CA_CERT_FILE
    if not cert_path.exists():
        # Check system copy on Linux if cert hasn't been generated in DATA_DIR yet
        if sys.platform.startswith("linux"):
            return pathlib.Path("/usr/local/share/ca-certificates/MasterHttpRelayVPN.crt").exists()
        return False
    try:
        from core.cert_installer import is_ca_trusted

        if is_ca_trusted(str(cert_path)):
            return True
    except Exception:
        pass
    if sys.platform.startswith("linux"):
        return pathlib.Path("/usr/local/share/ca-certificates/MasterHttpRelayVPN.crt").exists()
    return False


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


def parse_script_ids(raw: str) -> list[str]:
    """Parse one or more Deployment IDs or /exec URLs separated by commas, spaces, or newlines."""
    tokens = re.split(r"[\s,;]+", raw.strip())
    result: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        if not tok:
            continue
        m = re.search(r"/macros/s/([A-Za-z0-9_-]+)/", tok)
        sid = m.group(1) if m else tok.strip()
        if sid and sid not in seen:
            seen.add(sid)
            result.append(sid)
    return result


class RelayManager:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[str] | None = None
        self.logs: collections.deque[str] = collections.deque(maxlen=300)
        self.started_at: str | None = None
        self.system_proxy_on: bool = False
        self.local_state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        today = _today_pt()
        default = {
            "day": today,
            "used_local": 0,
            "used_remote": None,
            "limit_remote": None,
            "accounts": [],
            "last_sync": None,
            "last_sync_error": None,
        }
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
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STATE_PATH.write_text(json.dumps(self.local_state, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _ensure_day(self) -> None:
        today = _today_pt()
        if self.local_state.get("day") != today:
            self.local_state = {
                "day": today,
                "used_local": 0,
                "used_remote": None,
                "limit_remote": None,
                "accounts": [],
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
            if any(tok in clean for tok in ("-> 200", "-> 204", "-> 301", "-> 302", "-> 304", "-> 403", "-> 404", "batch(")):
                self.local_state["used_local"] = int(self.local_state.get("used_local", 0)) + 1
                if self.local_state["used_local"] % 10 == 0:
                    self._save_state()

    def clear_logs(self) -> None:
        with self.lock:
            self.logs.clear()

    def _reader_thread(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            self.append_log(line)
        rc = proc.wait()
        self.append_log(f"[App] Proxy exited with code {rc}")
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
        script_ids = [s for s in (cfg.get("script_ids") or []) if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]
        if (not script_id or "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" in script_id) and not script_ids:
            return False, "ابتدا Deployment ID را در بخش تنظیمات ساده وارد و ذخیره کنید."

        already_running = self.is_running()
        if not already_running:
            with self.lock:
                cmd = _build_proxy_cmd(["--no-cert-check"], include_config=True)
                try:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(app_paths.DATA_DIR),
                        env=_subprocess_env(),
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                        creationflags=_creation_flags(),
                    )
                except Exception as exc:
                    return False, f"خطا در اجرای پراکسی: {exc}"

                self.proc = proc
                self.started_at = datetime.datetime.now(IR_TZ).strftime("%H:%M:%S")
                self.logs.append(f"[{self.started_at}] [App] Starting: {' '.join(cmd)}")
                t = threading.Thread(target=self._reader_thread, args=(proc,), daemon=True)
                t.start()

        if connect_system_proxy:
            http_port = int(cfg.get("http_port", 8085))
            socks_port = int(cfg.get("socks5_port", 1080))
            ready = False
            deadline = datetime.datetime.now().timestamp() + 28.0
            while datetime.datetime.now().timestamp() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", http_port), timeout=0.5):
                        ready = True
                        break
                except OSError:
                    if not self.is_running():
                        break
                    threading.Event().wait(0.3)
            if not ready:
                return False, "پراکسی نتوانست روی پورت محلی بالا بیاید؛ بخش لاگ‌ها را بررسی کنید."
            p_ok, p_msg = _set_system_proxy(True, host="127.0.0.1", http_port=http_port, socks_port=socks_port)
            with self.lock:
                self.system_proxy_on = p_ok
            self.append_log(f"[App] {p_msg}")
            if already_running:
                return p_ok, p_msg
            return True, f"اتصال برقرار شد! {p_msg}"

        if already_running:
            return False, "پراکسی هم‌اکنون در حال اجرا است."
        return True, "سرویس محلی پراکسی شروع شد (تنظیمات پروکسی سیستم دست‌نخورده ماند)."

    def stop(self) -> tuple[bool, str]:
        proxy_msg = ""
        if self.system_proxy_on:
            _p_ok, p_msg = _set_system_proxy(False)
            with self.lock:
                self.system_proxy_on = False
            proxy_msg = f" {p_msg}"
            self.append_log(f"[App] {p_msg}")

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
        self.append_log("[App] Proxy stopped by user.")
        return True, f"اتصال قطع و پراکسی متوقف شد.{proxy_msg}"

    def run_cli_action(self, flag: str, label: str) -> tuple[bool, str]:
        cmd = _build_proxy_cmd([flag], include_config=False)
        self.append_log(f"[App] Running {label}...")
        try:
            res = subprocess.run(
                cmd,
                cwd=str(app_paths.DATA_DIR),
                env=_subprocess_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=_creation_flags(),
            )
            out = (res.stdout or "") + (res.stderr or "")
            for line in out.splitlines()[-30:]:
                self.append_log(line)
            if res.returncode == 0:
                return True, f"{label} با موفقیت انجام شد."
            return False, f"{label} با خطا پایان یافت (کد {res.returncode}). لاگ‌ها را ببینید."
        except Exception as exc:
            self.append_log(f"[App] {label} error: {exc}")
            return False, f"خطا در {label}: {exc}"

    def install_ca_interactive(self) -> tuple[bool, str]:
        """Install the local MITM CA certificate cleanly on Windows, macOS, or Linux."""
        if is_ca_installed():
            return True, "گواهی امنیتی (CA) از قبل نصب و فعال است."

        cmd = _build_proxy_cmd(["--install-cert"], include_config=False)
        if sys.platform.startswith("linux") and shutil.which("pkexec"):
            cmd = ["pkexec", *cmd]

        self.append_log("[App] Installing MITM CA certificate...")
        try:
            res = subprocess.run(
                cmd,
                cwd=str(app_paths.DATA_DIR),
                env=_subprocess_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=_creation_flags(),
            )
            out = (res.stdout or "") + (res.stderr or "")
            for line in out.splitlines()[-25:]:
                self.append_log(line)
            if res.returncode == 0 or is_ca_installed():
                return True, "گواهی امنیتی با موفقیت نصب شد! یک‌بار مرورگر را ببندید و دوباره باز کنید."
            return False, "نصب خودکار گواهی انجام نشد. در لینوکس می‌توانید از ترمینال دستور sudo را اجرا کنید یا فایل ca/ca.crt را در مرورگر ایمپورت کنید."
        except Exception as exc:
            self.append_log(f"[App] CA install error: {exc}")
            return False, f"خطا در نصب گواهی: {exc}"

    def run_ip_scan(self, apply_best: bool = True) -> tuple[bool, str]:
        """Scan Google front IPs and optionally save the fastest reachable IP."""
        cmd = _build_proxy_cmd(["--scan"], include_config=True)
        self.append_log("[App] Scanning Google IPs...")
        try:
            res = subprocess.run(
                cmd,
                cwd=str(app_paths.DATA_DIR),
                env=_subprocess_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=_creation_flags(),
            )
            out = (res.stdout or "") + (res.stderr or "")
            for line in out.splitlines()[-30:]:
                self.append_log(line)
            # Extract best IP if printed by scanner (e.g. "google_ip": "142.250..." or "Best: 142.250...")
            best_ip = None
            m = re.search(r'(?:best|recommended|fastest|google_ip)[^0-9]*((?:\d{1,3}\.){3}\d{1,3})', out, re.IGNORECASE)
            if m:
                best_ip = m.group(1)
            if apply_best and best_ip:
                cfg = sg.load_or_init_config()
                cfg["google_ip"] = best_ip
                sg.save_config(cfg)
                return True, f"سریع‌ترین IP گوگل پیدا و ذخیره شد: {best_ip}"
            if res.returncode == 0:
                return True, "اسکن IP انجام شد؛ نتیجه در بخش لاگ‌ها قابل مشاهده است."
            return False, f"اسکن IP با خطا پایان یافت (کد {res.returncode})."
        except Exception as exc:
            self.append_log(f"[App] IP scan error: {exc}")
            return False, f"خطا در اسکن IP: {exc}"

    @staticmethod
    def _extract_gas_json(raw: str) -> dict[str, Any]:
        stripped = raw.strip()
        if stripped.startswith("{"):
            return json.loads(stripped)
        m_hex = re.search(r'\\x22userHtml\\x22:\\x22(.*?)\\x22,\\x22ncc\\x22', raw, re.DOTALL)
        if m_hex:
            outer = bytes(m_hex.group(1), "utf-8").decode("unicode_escape")
            inner = json.loads(f'"{outer}"') if outer.startswith('\\"') or '\\"' in outer else outer
            return json.loads(inner)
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
            return True, f"همه {ok_count} اکانت متصل و همگام شدند: {total_used:,} از {total_limit:,} مصرف شده."
        if ok_count > 0:
            return True, f"{ok_count} از {len(sids)} اکانت متصل ({total_used:,}/{total_limit:,}). خطا: {'; '.join(errors)}"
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
                "ca_trusted": is_ca_installed(),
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
