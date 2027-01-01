#!/usr/bin/env python3
"""Local Offline Web Dashboard for GAS-Relay-Kit (Pure Python stdlib)."""

from __future__ import annotations

import http.server
import json
import os
import secrets
import socketserver
from typing import Any

import relay_core
import script_generator as sg

ROOT = relay_core.ROOT
STATE_PATH = relay_core.STATE_PATH
HOST = os.environ.get("GAS_DASH_HOST", "127.0.0.1")
PORT = int(os.environ.get("GAS_DASH_PORT", "8088"))

_reset_info = relay_core._reset_info
_set_system_proxy = relay_core._set_system_proxy
RelayManager = relay_core.RelayManager
MANAGER = relay_core.MANAGER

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
