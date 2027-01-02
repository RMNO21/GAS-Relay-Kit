#!/usr/bin/env python3
"""Shared relay engine, OS proxy helper, self-healing, CA helper, and quota tracker."""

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
import time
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
    args = list(extra_args or [])
    if app_paths.is_frozen():
        cmd = [sys.executable, "--run-proxy"]
    else:
        cmd = [_find_python(), str(app_paths.BUNDLE_DIR / "gas_engine.py")]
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


def find_free_port(preferred: int, span: int = 25, exclude: set[int] | None = None) -> int:
    """Return preferred port if bindable on 127.0.0.1, else next free port in range."""
    skip = exclude or set()
    candidates = [preferred] + [preferred + i for i in range(1, span + 1) if preferred + i <= 65535]
    for port in candidates:
        if port in skip or port < 1024:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def classify_error_fa(err: str) -> tuple[str, str]:
    """Translate raw technical errors into plain-Persian actionable guidance."""
    low = (err or "").lower()
    if "unauthorized" in low:
        return (
            "auth_mismatch",
            "کلید امنیتی با اسکریپت گوگل یکسان نیست؛ در تنظیمات ساده کد جدید را کپی و دوباره روی گوگل Deploy کنید.",
        )
    if "403" in low or "access denied" in low or "forbidden" in low:
        return (
            "forbidden_403",
            "دسترسی اکانت روی Anyone نیست یا باگ چنداکانتی گوگل دارد؛ در پنجره ناشناس (Incognito) دوباره Deploy کنید.",
        )
    if "daily cap" in low or "too many times" in low or "quota" in low:
        return (
            "quota_full",
            "سهمیه روزانه این اکانت پر شده است و در زمان ریست بعدی خودکار باز می‌شود.",
        )
    if any(k in low for k in ("timed out", "timeout", "connection refused", "name or service", "unreachable", "reset by peer", "urlopen error")):
        return (
            "network",
            "مسیر ارتباط با گوگل پاسخ نداد؛ اتصال اینترنت پایه یا اسکن IP گوگل را بررسی کنید.",
        )
    return ("unknown", f"خطا: {err}")


def is_ca_installed() -> bool:
    """Return True if the local MITM CA cert is already trusted by the OS."""
    os.environ.setdefault("GAS_RELAY_DATA_DIR", str(app_paths.DATA_DIR))
    cert_path = app_paths.CA_CERT_FILE
    if not cert_path.exists():
        if sys.platform.startswith("linux"):
            return (
                pathlib.Path("/usr/local/share/ca-certificates/GAS-Relay.crt").exists()
                or pathlib.Path("/usr/local/share/ca-certificates/MasterHttpRelayVPN.crt").exists()
            )
        return False
    try:
        import gas_engine

        if gas_engine.is_ca_trusted(cert_path):
            return True
    except Exception:
        pass
    if sys.platform.startswith("linux"):
        return (
            pathlib.Path("/usr/local/share/ca-certificates/GAS-Relay.crt").exists()
            or pathlib.Path("/usr/local/share/ca-certificates/MasterHttpRelayVPN.crt").exists()
        )
    return False


def _set_system_proxy(enable: bool, host: str = "127.0.0.1", http_port: int = 8085, socks_port: int = 1080) -> tuple[bool, str]:
    """Enable or disable the OS system proxy cleanly (Linux GNOME / Windows / macOS)."""
    if sys.platform.startswith("linux"):
        if not shutil.which("gsettings"):
            return False, "ابزار gsettings روی این محیط پیدا نشد؛ پروکسی را دستی یا با افزونه مرورگر تنظیم کنید."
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
                    [
                        "gsettings",
                        "set",
                        "org.gnome.system.proxy",
                        "ignore-hosts",
                        "['localhost', '127.0.0.0/8', '::1', '192.168.0.0/16', '10.0.0.0/8']",
                    ],
                ]
                for c in cmds:
                    subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True, f"پروکسی سیستم روی {host}:{http_port} فعال شد."
            subprocess.run(
                ["gsettings", "set", "org.gnome.system.proxy", "mode", "none"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, "پروکسی سیستم خاموش شد."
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
            return True, (f"پروکسی ویندوز روی {host}:{http_port} فعال شد." if enable else "پروکسی ویندوز خاموش شد.")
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
            return True, (f"پروکسی macOS روی {host}:{http_port} فعال شد." if enable else "پروکسی macOS خاموش شد.")
        except Exception as exc:
            return False, f"خطا در تنظیم پروکسی macOS: {exc}"

    return False, "سیستم‌عامل فعلی برای تنظیم خودکار پروکسی پشتیبانی نشد."


def _is_local_proxy_set_in_os() -> tuple[bool, int | None]:
    """Check if the OS proxy is currently pointing at 127.0.0.1 / localhost."""
    if sys.platform.startswith("linux") and shutil.which("gsettings"):
        try:
            mode = subprocess.check_output(["gsettings", "get", "org.gnome.system.proxy", "mode"], text=True).strip().strip("'")
            if mode == "manual":
                host = subprocess.check_output(["gsettings", "get", "org.gnome.system.proxy.http", "host"], text=True).strip().strip("'")
                port_str = subprocess.check_output(["gsettings", "get", "org.gnome.system.proxy.http", "port"], text=True).strip()
                if host in ("127.0.0.1", "localhost"):
                    return True, int(port_str) if port_str.isdigit() else None
        except Exception:
            pass
    elif os.name == "nt":
        try:
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as key:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
                if enabled == 1:
                    server, _ = winreg.QueryValueEx(key, "ProxyServer")
                    if str(server).startswith(("127.0.0.1:", "localhost:")):
                        port_part = str(server).split(":", 1)[1].split(";")[0]
                        return True, int(port_part) if port_part.isdigit() else None
        except Exception:
            pass
    return False, None


def cleanup_stale_system_proxy() -> str | None:
    """If a previous crash left the OS proxy pointing at a dead local port, clean it up."""
    is_set, port = _is_local_proxy_set_in_os()
    if not is_set:
        return None
    if port:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return None  # Something is genuinely listening; do not interfere.
        except OSError:
            pass
    ok, _msg = _set_system_proxy(False)
    if ok:
        return "پروکسی باقی‌مانده از اجرای قبلی شناسایی و خودکار پاک‌سازی شد تا اینترنت عادی شما وصل بماند."
    return None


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


def get_valid_script_ids(cfg: dict[str, Any]) -> list[str]:
    raw = cfg.get("script_ids") or ([cfg.get("script_id", "")] if cfg.get("script_id") else [])
    return [str(s).strip() for s in raw if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]


class RelayManager:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[str] | None = None
        self.logs: collections.deque[str] = collections.deque(maxlen=350)
        self.started_at: str | None = None
        self.started_ts: float | None = None
        self.system_proxy_on: bool = False
        self.active_http_port: int | None = None
        self.active_socks_port: int | None = None
        self.last_error_fa: str | None = None
        self._stopping_intentionally: bool = False
        self._cancel_event = threading.Event()
        self._crash_restarts: int = 0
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

        need_recover = False
        was_sys_proxy = False
        with self.lock:
            is_current = self.proc is proc
            intentional = self._stopping_intentionally
            if is_current:
                was_sys_proxy = self.system_proxy_on
                self.proc = None
                self.started_at = None
                self.started_ts = None
            self._save_state()
            if is_current and not intentional:
                if self._crash_restarts < 1:
                    self._crash_restarts += 1
                    need_recover = True
                else:
                    self.system_proxy_on = False
                    self.last_error_fa = "سرویس پراکسی به‌طور ناگهانی متوقف شد؛ برای جلوگیری از قطع اینترنت عادی، پروکسی سیستم خودکار خاموش شد."

        if need_recover:
            self.append_log("[App] Unexpected exit detected — attempting automatic restart...")
            threading.Thread(target=self._auto_recover, args=(was_sys_proxy,), daemon=True).start()
        elif is_current and not intentional and was_sys_proxy:
            _set_system_proxy(False)
            self.append_log("[App] OS system proxy automatically disabled after unexpected crash.")

    def _auto_recover(self, restore_sys_proxy: bool) -> None:
        time.sleep(1.0)
        ok, msg = self.start(connect_system_proxy=restore_sys_proxy, _from_recovery=True)
        if not ok:
            with self.lock:
                self.last_error_fa = f"تلاش برای بازیابی خودکار ناموفق بود: {msg}"
            if restore_sys_proxy:
                _set_system_proxy(False)
                with self.lock:
                    self.system_proxy_on = False

    def is_running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def verify_tunnel(self, timeout: int = 12) -> tuple[bool, str]:
        """Send a tiny test HTTP request through the local proxy to verify real connectivity."""
        port = self.active_http_port or int(sg.load_or_init_config().get("http_port", 8085))
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}"}))
        last_err = ""
        for test_url in ("http://connectivitycheck.gstatic.com/generate_204", "http://example.com/"):
            try:
                req = urllib.request.Request(test_url, headers={"User-Agent": "GAS-Relay-HealthCheck"})
                with opener.open(req, timeout=timeout) as resp:
                    if 200 <= resp.status < 400:
                        return True, "اتصال واقعی تونل با موفقیت تایید شد."
            except Exception as exc:
                last_err = str(exc)
        _code, friendly = classify_error_fa(last_err)
        return False, friendly

    def cancel_connect(self) -> tuple[bool, str]:
        """Cancel an in-progress connection attempt and ensure proxy stays off."""
        self._cancel_event.set()
        self.append_log("[App] Connection cancelled by user.")
        self.stop()
        with self.lock:
            self.last_error_fa = None
        return True, "Connection cancelled."

    def start(self, connect_system_proxy: bool = False, *, _from_recovery: bool = False) -> tuple[bool, str]:
        self._cancel_event.clear()
        cfg = sg.load_or_init_config()
        if not get_valid_script_ids(cfg):
            msg = "هنوز هیچ اکانت گوگلی تنظیم نشده است. ابتدا در تب «تنظیمات ساده» راه‌اندازی را انجام دهید."
            with self.lock:
                self.last_error_fa = msg
            return False, msg

        # On Windows, auto-install per-user CA silently if missing (no UAC admin required!)
        if os.name == "nt" and not is_ca_installed() and not _from_recovery:
            self.append_log("[App] Auto-installing Windows user CA certificate...")
            self.install_ca_interactive()

        already_running = self.is_running()
        preferred_http = int(cfg.get("http_port", 8085))
        preferred_socks = int(cfg.get("socks5_port", 1080))
        port_notice = ""

        if not already_running:
            http_port = find_free_port(preferred_http)
            socks_port = find_free_port(preferred_socks, exclude={http_port})
            if http_port != preferred_http or socks_port != preferred_socks:
                port_notice = f" (پورت پیش‌فرض اشغال بود؛ خودکار روی {http_port}/{socks_port} اجرا شد)"
                self.append_log(f"[App] Port fallback active: HTTP={http_port}, SOCKS5={socks_port}")

            with self.lock:
                self._stopping_intentionally = False
                self.last_error_fa = None
                self.active_http_port = http_port
                self.active_socks_port = socks_port
                cmd = _build_proxy_cmd(
                    ["--no-cert-check", "-p", str(http_port), "--socks5-port", str(socks_port)],
                    include_config=True,
                )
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
                    self.last_error_fa = f"خطا در اجرای سرویس پراکسی: {exc}"
                    return False, self.last_error_fa

                self.proc = proc
                self.started_at = datetime.datetime.now(IR_TZ).strftime("%H:%M:%S")
                self.started_ts = time.time()
                self.logs.append(f"[{self.started_at}] [App] Starting: {' '.join(cmd)}")
                t = threading.Thread(target=self._reader_thread, args=(proc,), daemon=True)
                t.start()
        else:
            http_port = self.active_http_port or preferred_http
            socks_port = self.active_socks_port or preferred_socks

        # Wait until local HTTP listener opens (or cancelled)
        ready = False
        deadline = time.time() + 28.0
        while time.time() < deadline:
            if self._cancel_event.is_set():
                self.stop()
                return True, "Connection cancelled."
            try:
                with socket.create_connection(("127.0.0.1", http_port), timeout=0.4):
                    ready = True
                    break
            except OSError:
                if not self.is_running():
                    break
                time.sleep(0.2)

        if self._cancel_event.is_set():
            self.stop()
            return True, "Connection cancelled."

        if not ready:
            err = "سرویس نتوانست راه‌اندازی شود؛ اینترنت پایه یا تب لاگ‌ها را بررسی کنید."
            with self.lock:
                self.last_error_fa = err
            return False, err

        if connect_system_proxy:
            # Verify tunnel before routing the entire OS through it
            v_ok, v_msg = self.verify_tunnel(timeout=12)
            if self._cancel_event.is_set():
                self.stop()
                return True, "Connection cancelled."
            if not v_ok and not _from_recovery:
                self.append_log(f"[App] Tunnel check failed ({v_msg}) — attempting auto IP scan...")
                s_ok, _s_msg = self.run_ip_scan(apply_best=True)
                if self._cancel_event.is_set():
                    self.stop()
                    return True, "Connection cancelled."
                if s_ok:
                    self.stop()
                    return self.start(connect_system_proxy=True, _from_recovery=True)
                self.stop()
                with self.lock:
                    self.last_error_fa = v_msg
                return False, f"اتصال به اینترنت آزاد تایید نشد (پروکسی سیستم فعال نشد تا اینترنت عادی‌تان قطع نشود). {v_msg}"

            if self._cancel_event.is_set():
                self.stop()
                return True, "Connection cancelled."
            p_ok, p_msg = _set_system_proxy(True, host="127.0.0.1", http_port=http_port, socks_port=socks_port)
            with self.lock:
                self.system_proxy_on = p_ok
                if not _from_recovery:
                    self._crash_restarts = 0
                self.last_error_fa = None if p_ok else p_msg
            self.append_log(f"[App] {p_msg}")
            if not p_ok:
                return False, p_msg
            return True, f"اتصال برقرار و تایید شد!{port_notice}"

        if already_running:
            return False, "سرویس محلی هم‌اکنون در حال اجرا است."
        with self.lock:
            self._crash_restarts = 0
            self.last_error_fa = None
        return True, f"سرویس محلی شروع شد{port_notice}."

    def stop(self) -> tuple[bool, str]:
        with self.lock:
            self._stopping_intentionally = True
            self._crash_restarts = 0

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
                self.started_ts = None
                self.active_http_port = None
                self.active_socks_port = None
                if proxy_msg:
                    return True, f"خاموش شد.{proxy_msg}"
                return False, "سرویس در حال اجرا نیست."
            try:
                if os.name == "nt":
                    proc.terminate()
                else:
                    proc.send_signal(signal.SIGTERM)
            except Exception as exc:
                return False, f"خطا در متوقف کردن سرویس: {exc}"
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        with self.lock:
            self.proc = None
            self.started_at = None
            self.started_ts = None
            self.active_http_port = None
            self.active_socks_port = None
            self._save_state()
        self.append_log("[App] Proxy stopped by user.")
        return True, f"اتصال قطع شد.{proxy_msg}"

    def apply_live_changes(self) -> tuple[bool, str]:
        """Hot-restart proxy if running so new profile/settings take effect immediately."""
        if not self.is_running():
            return True, "تنظیمات ذخیره شد."
        was_sys = self.system_proxy_on
        self.stop()
        ok, msg = self.start(connect_system_proxy=was_sys)
        return ok, (f"تنظیمات اعمال شد. {msg}" if ok else f"ذخیره شد، اما راه‌اندازی مجدد ناموفق بود: {msg}")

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
        if is_ca_installed():
            return True, "گواهی امنیتی (HTTPS) از قبل نصب و فعال است."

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
            return False, "نصب خودکار انجام نشد. می‌توانید فایل ca/ca.crt را دستی در مرورگر ایمپورت کنید."
        except Exception as exc:
            self.append_log(f"[App] CA install error: {exc}")
            return False, f"خطا در نصب گواهی: {exc}"

    def run_ip_scan(self, apply_best: bool = True) -> tuple[bool, str]:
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
        sids = get_valid_script_ids(cfg)
        if not sids:
            return False, "هنوز Deployment ID تنظیم نشده است."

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
                code, hint = classify_error_fa(str(exc))
                errors.append(f"اکانت {idx}: {hint}")
                details.append({"account": idx, "id_short": sid[:10] + "…", "error": hint, "code": code, "ok": False})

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
            return True, f"همه {ok_count} اکانت سالم و متصل هستند ({total_used:,} از {total_limit:,})."
        if ok_count > 0:
            return True, f"{ok_count} از {len(sids)} اکانت متصل ({total_used:,}/{total_limit:,}). {errors[0]}"
        return False, errors[0]

    def run_doctor(self) -> tuple[bool, str]:
        """Run automatic diagnostics & auto-fixes, returning a clear Persian summary."""
        cfg = sg.load_or_init_config()
        report: list[str] = []
        all_ok = True

        # 1. Stale OS proxy check
        if not self.is_running():
            stale = cleanup_stale_system_proxy()
            report.append(f"• پاک‌سازی پروکسی باقی‌مانده: {'انجام شد ✅' if stale else 'تمیز است ✅'}")
        else:
            report.append("• سرویس پراکسی: هم‌اکنون در حال اجرا ✅")

        # 2. Deployment IDs configured
        sids = get_valid_script_ids(cfg)
        if not sids:
            all_ok = False
            report.append("• اکانت گوگل: تنظیم نشده ❌ (به «تنظیمات ساده» بروید)")
        else:
            report.append(f"• اکانت گوگل: {len(sids)} اکانت ثبت شده ✅")

        # 3. Ports check
        pref_http = int(cfg.get("http_port", 8085))
        free_http = find_free_port(pref_http)
        if self.is_running():
            report.append(f"• پورت محلی: فعال روی {self.active_http_port or pref_http} ✅")
        elif free_http == pref_http:
            report.append(f"• پورت محلی ({pref_http}): آزاد و آماده ✅")
        else:
            report.append(f"• پورت {pref_http} اشغال است؛ برنامه خودکار از {free_http} استفاده می‌کند ✅")

        # 4. CA Certificate
        if is_ca_installed():
            report.append("• گواهی امنیتی (HTTPS): نصب و معتبر ✅")
        elif os.name == "nt":
            ca_ok, ca_msg = self.install_ca_interactive()
            all_ok = all_ok and ca_ok
            report.append(f"• گواهی امنیتی (HTTPS): {ca_msg}")
        else:
            all_ok = False
            report.append("• گواهی امنیتی (HTTPS): هنوز نصب نشده ⚠ (دکمه نصب گواهی را بزنید)")

        # 5. Live account check
        if sids:
            sync_ok, sync_msg = self.sync_remote_quota()
            if not sync_ok:
                all_ok = False
            report.append(f"• بررسی اکانت‌ها: {sync_msg}")

        header = "همه چیز سالم و آماده اتصال است! 🎉" if all_ok else "چند مورد نیاز به بررسی دارد:"
        return all_ok, header + "\n\n" + "\n".join(report)

    def status_payload(self) -> dict[str, Any]:
        cfg = sg.load_or_init_config()
        profiles = sg.load_profiles()
        reset = _reset_info()
        valid_ids = get_valid_script_ids(cfg)
        with self.lock:
            self._ensure_day()
            used_remote = self.local_state.get("used_remote")
            limit_remote = self.local_state.get("limit_remote")
            used_local = int(self.local_state.get("used_local", 0))
            used = int(used_remote) if used_remote is not None else used_local
            n_accounts = max(1, len(valid_ids))
            cap = int(limit_remote) if limit_remote is not None else int(cfg.get("daily_cap", 16000)) * n_accounts
            remaining = max(0, cap - used)
            pct = min(100.0, round((used / cap) * 100.0, 1)) if cap > 0 else 0.0
            running = self.proc is not None and self.proc.poll() is None
            conn_secs = int(max(0, time.time() - self.started_ts)) if (running and self.started_ts) else 0
            return {
                "running": running,
                "system_proxy_on": self.system_proxy_on,
                "started_at": self.started_at,
                "connected_seconds": conn_secs,
                "active_http_port": self.active_http_port or int(cfg.get("http_port", 8085)),
                "active_socks_port": self.active_socks_port or int(cfg.get("socks5_port", 1080)),
                "has_valid_script_id": bool(valid_ids),
                "last_error_fa": self.last_error_fa,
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
