#!/usr/bin/env python3
"""Native Qt6 Desktop Application for GAS-Relay-Kit (English default, Persian toggle)."""

from __future__ import annotations

import atexit
import os
import secrets
import signal
import sys
import traceback
from typing import Any, Callable
from urllib.parse import quote

# ── Single-executable worker dispatch (PyInstaller frozen binary) ─────────────
if len(sys.argv) > 1 and sys.argv[1] == "--cleanup-proxy":
    import cleanup_proxy as _cp

    _cp.cleanup_stale_proxy()
    sys.exit(0)

if len(sys.argv) > 1 and sys.argv[1] == "--run-proxy":
    import app_paths as _ap

    os.environ.setdefault("GAS_RELAY_DATA_DIR", str(_ap.DATA_DIR))
    sys.argv = [sys.argv[0]] + sys.argv[2:]
    import gas_engine as _proxy_engine

    _proxy_engine.main()
    sys.exit(0)

import app_paths
import relay_core
import script_generator as sg

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStatusBar,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

SINGLE_INSTANCE_NAME = "GASRelayKitSingleInstance"
APP_TITLE = "GAS-Relay"
APP_VERSION = "1.2"

# Restrained monochrome dark theme (Tailscale / Linear inspired — zero neon)
APP_QSS = """
QMainWindow, QWidget#RootPage, QWidget#ScrollContent {
    background-color: #0d0f12;
    color: #e6e8ec;
}
QLabel, QCheckBox {
    background: transparent;
    color: #e6e8ec;
}
QLabel#Muted {
    color: #8b929e;
    font-size: 12px;
}
QLabel#SectionLabel {
    color: #8b929e;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
}
QLabel#AppTitle {
    color: #f4f5f7;
    font-size: 16px;
    font-weight: 700;
}
QLabel#VersionPill {
    background-color: #191c22;
    color: #8b929e;
    border: 1px solid #262b33;
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 11px;
}
QLabel#BigNum {
    font-size: 20px;
    font-weight: 700;
    color: #f4f5f7;
}
QLabel#StepBadge {
    background-color: #232830;
    color: #e6e8ec;
    border: 1px solid #343b46;
    border-radius: 11px;
    font-weight: 600;
    font-size: 11px;
    min-width: 22px;
    max-width: 22px;
    min-height: 22px;
    max-height: 22px;
}
QLabel#StatusDotOff {
    color: #8b929e;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    background-color: #181b21;
    border: 1px solid #2a303a;
    border-radius: 6px;
}
QLabel#StatusDotBusy {
    color: #d2a346;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    background-color: #1f1b13;
    border: 1px solid #4a3b1a;
    border-radius: 6px;
}
QLabel#StatusDotOn {
    color: #46c26e;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    background-color: #122017;
    border: 1px solid #214d2e;
    border-radius: 6px;
}
QFrame#Card {
    background-color: #14171c;
    border: 1px solid #242933;
    border-radius: 10px;
}
QFrame#AlertBanner {
    background-color: #1c1811;
    border: 1px solid #4a3b1a;
    border-radius: 8px;
}
QFrame#AlertBannerDanger {
    background-color: #201415;
    border: 1px solid #592629;
    border-radius: 8px;
}
QGroupBox {
    background-color: #14171c;
    border: 1px solid #242933;
    border-radius: 10px;
    margin-top: 12px;
    padding: 16px 14px 14px 14px;
    font-weight: 600;
    color: #d0d5dd;
    font-size: 12px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    left: 12px;
    background-color: #0d0f12;
}
QTabWidget::pane {
    border: 1px solid #242933;
    border-radius: 10px;
    background-color: #0d0f12;
    top: -1px;
}
QTabBar::tab {
    background-color: transparent;
    color: #8b929e;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 16px;
    margin-right: 4px;
    font-weight: 600;
    font-size: 12px;
    min-height: 20px;
}
QTabBar::tab:hover {
    color: #d0d5dd;
}
QTabBar::tab:selected {
    color: #f4f5f7;
    border-bottom: 2px solid #f4f5f7;
}
QPushButton {
    background-color: #1d2129;
    color: #e6e8ec;
    border: 1px solid #2f3642;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 500;
    font-size: 12px;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #252b35;
    border-color: #3d4554;
}
QPushButton:disabled {
    color: #5c6370;
    background-color: #14171c;
    border-color: #1f242c;
}
QPushButton#PowerOff {
    background-color: #f4f5f7;
    border: 1px solid #f4f5f7;
    border-radius: 8px;
    color: #0d0f12;
    font-size: 14px;
    font-weight: 700;
    padding: 12px 28px;
}
QPushButton#PowerOff:hover {
    background-color: #dfe3e8;
}
QPushButton#PowerOn {
    background-color: #21262e;
    border: 1px solid #592629;
    border-radius: 8px;
    color: #f08b8b;
    font-size: 14px;
    font-weight: 700;
    padding: 12px 28px;
}
QPushButton#PowerOn:hover {
    background-color: #2c1819;
    border-color: #8f3a3e;
}
QPushButton#PowerBusy {
    background-color: #1d2129;
    border: 1px solid #3a404d;
    border-radius: 8px;
    color: #a9b0bc;
    font-size: 13px;
    font-weight: 600;
    padding: 12px 28px;
}
QPushButton#Primary {
    background-color: #e6e8ec;
    border: 1px solid #e6e8ec;
    color: #0d0f12;
    font-weight: 600;
}
QPushButton#Primary:hover {
    background-color: #cfd4dc;
}
QPushButton#ProfileBtn {
    background-color: #181b21;
    border: 1px solid #262b33;
    border-radius: 8px;
    padding: 10px 8px;
    color: #9aa1ad;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#ProfileBtn:hover {
    border-color: #3a414e;
    color: #e6e8ec;
}
QPushButton#ProfileBtn:checked {
    background-color: #222731;
    border: 1px solid #cfd4dc;
    color: #f4f5f7;
}
QPushButton#Ghost {
    background-color: transparent;
    border: 1px solid #2a303a;
    color: #a9b0bc;
    padding: 5px 11px;
    font-size: 12px;
}
QPushButton#Ghost:hover {
    background-color: #1b1f27;
    color: #e6e8ec;
}
QProgressBar {
    background-color: #0d0f12;
    border: 1px solid #242933;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
}
QProgressBar::chunk {
    background-color: #3ea85f;
    border-radius: 3px;
}
QLineEdit, QSpinBox, QPlainTextEdit, QComboBox {
    background-color: #0d0f12;
    color: #e6e8ec;
    border: 1px solid #2a303a;
    border-radius: 6px;
    padding: 6px 9px;
    selection-background-color: #384152;
    min-height: 20px;
}
QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus, QComboBox:focus {
    border-color: #6b7688;
}
QComboBox QAbstractItemView {
    background-color: #14171c;
    color: #e6e8ec;
    border: 1px solid #2f3642;
    selection-background-color: #252b35;
}
QPlainTextEdit#LogView {
    font-family: "JetBrains Mono", "Consolas", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: #9aa1ad;
}
QCheckBox {
    spacing: 8px;
    font-size: 12px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: #2b313c;
    min-height: 28px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #3f4756;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QStatusBar {
    background-color: #0d0f12;
    color: #7c8492;
    border-top: 1px solid #1d2129;
    font-size: 11px;
}
"""

I18N: dict[str, dict[str, str]] = {
    "en": {
        "window_title": "GAS-Relay",
        "subtitle": "Offline-ready Google Apps Script relay",
        "doctor_btn": "Diagnostics",
        "tab_home": "Home",
        "tab_settings": "Settings",
        "tab_advanced": "Advanced",
        "ready": "Ready",
        "status_off": "Disconnected",
        "status_busy": "Working…",
        "status_on": "Connected",
        "status_local": "Local proxy active",
        "btn_connect": "Connect",
        "btn_disconnect": "Disconnect",
        "btn_cancel_connect": "Cancel",
        "btn_wait": "Please wait…",
        "busy_cancelling": "Cancelling…",
        "hero_sub_off": "Routes browser and system traffic through your Apps Script relay.",
        "hero_sub_on": "Session {dur}  ·  System proxy active",
        "hero_sub_local": "Session {dur}  ·  Local ports ready (system proxy unchanged)",
        "hero_sub_busy": "Checking relay route and preparing connection…",
        "profile_title": "USAGE PROFILE",
        "prof_low": "Low Risk\n8,000 / day",
        "prof_rec": "Recommended\n16,000 / day",
        "prof_max": "Max Power\n20,000 / day",
        "prof_desc_low": "Conservative daily cap. YouTube and ads blocked to stretch quota.",
        "prof_desc_rec": "Balanced defaults. YouTube enabled, ads blocked, cap below Google's 20k limit.",
        "prof_desc_max": "Full 20,000/day ceiling with YouTube enabled and fastest tuning.",
        "quota_title": "DAILY QUOTA",
        "refresh_btn": "Refresh",
        "quota_meta": "Remaining: {rem:,}  ·  Source: {src}  ·  Resets {time} Tehran ({cd})",
        "src_google": "Google ({ts})",
        "src_local": "Local estimate",
        "acc_ok": "Account {n}: OK ({used:,})",
        "acc_err": "Account {n}: Error",
        "acc_none": "No accounts configured yet.",
        "acc_count": "{n} account(s) configured. Click Refresh to sync usage.",
        "ca_ok": "Local HTTPS certificate is installed and trusted.",
        "ca_missing": "HTTPS certificate not installed yet.",
        "ca_install_btn": "Install certificate",
        "ca_installed_btn": "Certificate installed",
        "alert_no_id": "No Google Apps Script account configured. Complete the 3-step setup in Settings.",
        "alert_setup_btn": "Open Settings",
        "alert_fix_btn": "Diagnostics",
        "alert_ca": "Install the local HTTPS certificate once so sites like Telegram and YouTube open without warnings.",
        "alert_quota": "Daily quota reached {pct}%. Resets at {time} Tehran.",
        "alert_low_btn": "Switch to Low Risk",
        "grp_lang": "Language",
        "lang_label": "Interface language:",
        "grp_setup": "Google Apps Script Setup (One-time)",
        "step1": "Generate your personalized Apps Script code and copy it to the clipboard:",
        "btn_gen_copy": "Generate and copy script",
        "step2": "Open script.google.com on a secondary Google account, create a project, paste the code, and deploy as Web app (Execute as: Me, Who has access: Anyone).",
        "btn_open_gas": "Open script.google.com",
        "step3": "Paste Deployment ID(s) or full /exec URLs (one per line for multiple accounts):",
        "btn_save_test": "Save and test accounts",
        "grp_prefs": "Preferences",
        "chk_yt": "Route YouTube through relay",
        "chk_ads": "Block ads and trackers (saves quota)",
        "chk_ir": "Direct connection for local (.ir) domains",
        "btn_save_prefs": "Save preferences",
        "grp_tools": "Utilities",
        "btn_scan": "Find fastest Google IP",
        "grp_hiddify": "Hiddify / External Client (TUN Mode)",
        "hf_info": "To route apps that ignore system proxy: start GAS-Relay first, click Add to Hiddify (or copy the SOCKS5 link and use + → Add from Clipboard), enable TUN mode in Hiddify, and connect.",
        "btn_hf_add": "Add to Hiddify",
        "btn_copy_socks": "Copy SOCKS5",
        "btn_copy_http": "Copy HTTP",
        "adv_notice": "Standard users do not need to change settings on this tab.",
        "grp_local": "Local-Only Mode (No System Proxy Change)",
        "btn_local_start": "Start local only",
        "btn_local_stop": "Stop service",
        "grp_tech": "Technical Parameters",
        "lbl_daily_cap": "Daily cap per account:",
        "lbl_h2": "HTTP/2 connections:",
        "lbl_parallel": "parallel_relay:",
        "lbl_google_ip": "Google front IP:",
        "lbl_front_domain": "Front domain:",
        "lbl_http_port": "HTTP port:",
        "lbl_socks_port": "SOCKS5 port:",
        "lbl_auth_key": "Auth key:",
        "lbl_direct_hosts": "Direct hosts (comma-separated):",
        "btn_show": "Show",
        "btn_hide": "Hide",
        "chk_enforce": "Enforce soft cap in Apps Script",
        "chk_batch": "Enable batching",
        "chk_sub_batch": "Enable sub-batch",
        "chk_lan": "LAN sharing",
        "btn_save_adv": "Save advanced",
        "btn_new_key": "Regenerate key",
        "btn_export": "Export .gs…",
        "grp_logs": "Logs",
        "btn_copy_log": "Copy",
        "btn_clear_log": "Clear",
        "tray_show": "Show window",
        "tray_quit": "Quit",
        "msg_setup_title": "Setup required",
        "msg_setup_body": "Complete steps 1–3 in Settings to configure at least one Google Apps Script account.",
        "msg_dev_title": "Invalid URL (/dev)",
        "msg_dev_body": "Test (/dev) URLs do not work. Paste the deployed /exec URL or Deployment ID.",
        "msg_empty_title": "Empty input",
        "msg_empty_body": "Enter at least one Deployment ID or /exec URL.",
        "msg_key_title": "Regenerate auth key",
        "msg_key_body": "Changing AUTH_KEY requires re-deploying the updated Code.generated.gs to all Google accounts. Continue?",
        "msg_code_title": "Script generated",
        "msg_code_body": "Personalized code copied to clipboard and saved to:\n{path}",
        "msg_diag_title": "Diagnostics",
        "msg_test_title": "Account test",
        "msg_ca_ask_title": "Install HTTPS certificate",
        "msg_ca_ask_body": "Install the local HTTPS certificate now so sites like Telegram and YouTube open without browser warnings?",
        "msg_hf_title": "Hiddify",
        "msg_hf_body": "Copied to clipboard:\n{uri}\n\n{hint}\nMake sure GAS-Relay is running before connecting in Hiddify.",
        "msg_hf_opened": "Opened Hiddify import link. If not added automatically, use + → Add from Clipboard.",
        "msg_hf_manual": "In Hiddify, select + → Add from Clipboard.",
        "msg_tray_bg": "Running in the background. Use Quit from the tray menu to stop completely.",
        "saved": "Settings saved.",
        "copied": "Copied {label}: {uri}",
        "busy_connect": "Connecting and verifying tunnel…",
        "busy_disconnect": "Disconnecting…",
        "busy_sync": "Syncing quota…",
        "busy_doctor": "Running diagnostics…",
        "busy_ca": "Installing certificate…",
        "busy_scan": "Scanning Google IPs…",
    },
    "fa": {
        "window_title": "GAS-Relay",
        "subtitle": "رله آفلاین Google Apps Script",
        "doctor_btn": "تست و رفع مشکل",
        "tab_home": "خانه",
        "tab_settings": "تنظیمات",
        "tab_advanced": "پیشرفته",
        "ready": "آماده",
        "status_off": "قطع",
        "status_busy": "در حال انجام…",
        "status_on": "متصل",
        "status_local": "پروکسی محلی فعال",
        "btn_connect": "اتصال",
        "btn_disconnect": "قطع اتصال",
        "btn_cancel_connect": "لغو اتصال",
        "btn_wait": "لطفاً صبر کنید…",
        "busy_cancelling": "در حال لغو اتصال…",
        "hero_sub_off": "ترافیک مرورگر و سیستم را از طریق رله گوگل اسکریپت عبور می‌دهد.",
        "hero_sub_on": "مدت اتصال: {dur}  ·  پروکسی سیستم فعال",
        "hero_sub_local": "مدت اجرا: {dur}  ·  پورت محلی آماده (پروکسی سیستم خاموش)",
        "hero_sub_busy": "در حال بررسی مسیر و برقراری اتصال…",
        "profile_title": "حالت مصرف",
        "prof_low": "مصرف کم\n۸٬۰۰۰ / روز",
        "prof_rec": "پیشنهادی\n۱۶٬۰۰۰ / روز",
        "prof_max": "حداکثر قدرت\n۲۰٬۰۰۰ / روز",
        "prof_desc_low": "سقف محتاطانه روزانه؛ یوتیوب و تبلیغات برای صرفه‌جویی بسته است.",
        "prof_desc_rec": "حالت متعادل؛ یوتیوب باز، تبلیغات بسته و زیر سقف ۲۰ هزارتایی گوگل.",
        "prof_desc_max": "تمام سقف ۲۰٬۰۰۰ در روز با یوتیوب باز و کمترین تأخیر.",
        "quota_title": "سهمیه امروز",
        "refresh_btn": "به‌روزرسانی",
        "quota_meta": "باقیمانده: {rem:,}  ·  منبع: {src}  ·  ریست {time} تهران ({cd})",
        "src_google": "گوگل ({ts})",
        "src_local": "تخمین محلی",
        "acc_ok": "اکانت {n}: سالم ({used:,})",
        "acc_err": "اکانت {n}: خطا",
        "acc_none": "هنوز اکانتی ثبت نشده است.",
        "acc_count": "{n} اکانت ثبت شده. برای همگام‌سازی «به‌روزرسانی» را بزنید.",
        "ca_ok": "گواهی امنیتی HTTPS نصب و معتبر است.",
        "ca_missing": "گواهی امنیتی HTTPS هنوز نصب نشده است.",
        "ca_install_btn": "نصب گواهی",
        "ca_installed_btn": "گواهی نصب است",
        "alert_no_id": "هنوز اکانت گوگل تنظیم نشده است. مراحل ۳ گانه را در تنظیمات کامل کنید.",
        "alert_setup_btn": "رفتن به تنظیمات",
        "alert_fix_btn": "تست و رفع مشکل",
        "alert_ca": "برای باز شدن سایت‌های امن (تلگرام/یوتیوب) بدون خطا، یک‌بار گواهی امنیتی را نصب کنید.",
        "alert_quota": "سهمیه امروز به {pct}% رسیده است. ریست بعدی: {time} تهران.",
        "alert_low_btn": "رفتن به مصرف کم",
        "grp_lang": "زبان برنامه",
        "lang_label": "زبان رابط کاربری:",
        "grp_setup": "راه‌اندازی گوگل اسکریپت (فقط یک‌بار)",
        "step1": "کد شخصی گوگل اسکریپت را بسازید و در کلیپ‌بورد کپی کنید:",
        "btn_gen_copy": "ساخت و کپی کد شخصی",
        "step2": "با یک اکانت فرعی وارد script.google.com شوید، پروژه بسازید، کد را جایگذاری کنید و با گزینه Execute as: Me و Who has access: Anyone دیپلوی کنید.",
        "btn_open_gas": "باز کردن script.google.com",
        "step3": "شناسه Deployment ID یا لینک کامل /exec را وارد کنید (چند اکانت: هر کدام در یک خط):",
        "btn_save_test": "ذخیره و تست اکانت‌ها",
        "grp_prefs": "تنظیمات روزمره",
        "chk_yt": "عبور یوتیوب از طریق رله",
        "chk_ads": "مسدودسازی تبلیغات و ردیاب‌ها",
        "chk_ir": "عبور مستقیم سایت‌های ایرانی (.ir)",
        "btn_save_prefs": "ذخیره تنظیمات",
        "grp_tools": "ابزارهای کمکی",
        "btn_scan": "یافتن سریع‌ترین IP گوگل",
        "grp_hiddify": "اتصال به Hiddify (حالت TUN)",
        "hf_info": "برای برنامه‌هایی که پروکسی سیستم را نمی‌خوانند: اول سرویس را در GAS-Relay روشن کنید، سپس روی افزودن به Hiddify بزنید (یا لینک SOCKS5 را با + → Add from Clipboard وارد کنید).",
        "btn_hf_add": "افزودن به Hiddify",
        "btn_copy_socks": "کپی SOCKS5",
        "btn_copy_http": "کپی HTTP",
        "adv_notice": "کاربران عادی نیازی به تغییر تنظیمات این بخش ندارند.",
        "grp_local": "حالت دستی (بدون تغییر پروکسی سیستم)",
        "btn_local_start": "شروع فقط سرویس محلی",
        "btn_local_stop": "توقف سرویس",
        "grp_tech": "پارامترهای فنی",
        "lbl_daily_cap": "سقف روزانه هر اکانت:",
        "lbl_h2": "اتصالات HTTP/2:",
        "lbl_parallel": "parallel_relay:",
        "lbl_google_ip": "آی‌پی فرانت گوگل:",
        "lbl_front_domain": "دامنه Front:",
        "lbl_http_port": "پورت HTTP:",
        "lbl_socks_port": "پورت SOCKS5:",
        "lbl_auth_key": "کلید امنیتی:",
        "lbl_direct_hosts": "دامنه‌های مستقیم (با کاما):",
        "btn_show": "نمایش",
        "btn_hide": "مخفی",
        "chk_enforce": "اعمال سقف نرم داخل اسکریپت گوگل",
        "chk_batch": "فعال بودن Batching",
        "chk_sub_batch": "فعال بودن Sub-Batch",
        "chk_lan": "اشتراک در شبکه محلی (LAN)",
        "btn_save_adv": "ذخیره پیشرفته",
        "btn_new_key": "ساخت کلید جدید",
        "btn_export": "خروجی .gs…",
        "grp_logs": "لاگ‌ها",
        "btn_copy_log": "کپی",
        "btn_clear_log": "پاک کردن",
        "tray_show": "نمایش پنجره",
        "tray_quit": "خروج کامل",
        "msg_setup_title": "نیاز به راه‌اندازی",
        "msg_setup_body": "ابتدا مراحل ۱ تا ۳ را در تب «تنظیمات» انجام دهید.",
        "msg_dev_title": "لینک اشتباه (/dev)",
        "msg_dev_body": "لینک تست (/dev) کار نمی‌کند. لینک نهایی /exec یا Deployment ID را وارد کنید.",
        "msg_empty_title": "ورودی خالی",
        "msg_empty_body": "حداقل یک Deployment ID یا لینک /exec وارد کنید.",
        "msg_key_title": "ساخت کلید جدید",
        "msg_key_body": "با تغییر AUTH_KEY باید فایل Code.generated.gs جدید را دوباره روی همه اکانت‌های گوگل Deploy کنید. ادامه می‌دهید؟",
        "msg_code_title": "کد آماده شد",
        "msg_code_body": "کد شخصی در کلیپ‌بورد کپی و در مسیر زیر ذخیره شد:\n{path}",
        "msg_diag_title": "نتیجه تست و رفع مشکل",
        "msg_test_title": "تست اکانت‌ها",
        "msg_ca_ask_title": "نصب گواهی امنیتی",
        "msg_ca_ask_body": "برای باز شدن سایت‌های امن (تلگرام/یوتیوب) بدون خطا، گواهی امنیتی همین الان نصب شود؟",
        "msg_hf_title": "Hiddify",
        "msg_hf_body": "در کلیپ‌بورد کپی شد:\n{uri}\n\n{hint}\nقبل از اتصال در Hiddify مطمئن شوید GAS-Relay روشن است.",
        "msg_hf_opened": "درخواست افزودن به Hiddify ارسال شد. اگر خودکار اضافه نشد از + → Add from Clipboard استفاده کنید.",
        "msg_hf_manual": "در Hiddify گزینه + → Add from Clipboard را بزنید.",
        "msg_tray_bg": "برنامه در پس‌زمینه فعال ماند. برای خروج کامل از منوی آیکون «خروج کامل» را بزنید.",
        "saved": "تنظیمات ذخیره شد.",
        "copied": "لینک {label} کپی شد: {uri}",
        "busy_connect": "در حال برقراری و تست اتصال…",
        "busy_disconnect": "در حال قطع اتصال…",
        "busy_sync": "در حال به‌روزرسانی سهمیه…",
        "busy_doctor": "در حال بررسی مشکلات…",
        "busy_ca": "در حال نصب گواهی…",
        "busy_scan": "در حال اسکن IP گوگل…",
    },
}


def _fmt_duration(secs: int) -> str:
    h, rem = divmod(max(0, secs), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


class WorkerThread(QThread):
    done = Signal(bool, str, object)

    def __init__(self, fn: Callable[[], Any], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            res = self._fn()
            if isinstance(res, tuple) and len(res) == 2 and isinstance(res[0], bool):
                self.done.emit(res[0], str(res[1]), None)
            else:
                self.done.emit(True, "OK", res)
        except Exception as exc:
            self.done.emit(False, str(exc), traceback.format_exc())


class MainWindow(QMainWindow):
    def __init__(self, manager: relay_core.RelayManager | None = None, *, auto_connect: bool = False) -> None:
        super().__init__()
        self.manager = manager or relay_core.MANAGER
        self._workers: list[WorkerThread] = []
        self._busy = False
        self._connecting = False
        self._quitting = False
        self._last_log_count = -1
        self._alert_action: Callable[[], None] | None = None

        cfg = sg.load_or_init_config()
        self.lang: str = str(cfg.get("language", "en"))
        if self.lang not in I18N:
            self.lang = "en"

        self.setMinimumSize(660, 700)
        self.resize(700, 750)
        if app_paths.ICON_PNG_PATH.exists():
            self.setWindowIcon(QIcon(str(app_paths.ICON_PNG_PATH)))

        stale_notice = relay_core.cleanup_stale_system_proxy()

        self._apply_direction()
        self._build_ui()
        self._build_tray()
        self._load_config_into_ui()
        self._refresh_ui()

        if stale_notice:
            self.status_bar.showMessage(stale_notice, 9000)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh_ui)
        self._timer.start()

        QTimer.singleShot(450, self._sync_quota)
        if auto_connect:
            QTimer.singleShot(700, lambda: self._toggle_power(connect_system=True))

    def tr_s(self, key: str, **kwargs: Any) -> str:
        text = I18N.get(self.lang, I18N["en"]).get(key, I18N["en"].get(key, key))
        return text.format(**kwargs) if kwargs else text

    def _apply_direction(self) -> None:
        direction = Qt.LayoutDirection.RightToLeft if self.lang == "fa" else Qt.LayoutDirection.LeftToRight
        app = QApplication.instance()
        if app is not None:
            app.setLayoutDirection(direction)
        self.setLayoutDirection(direction)
        self.setWindowTitle(self.tr_s("window_title"))

    def _switch_language(self, idx: int) -> None:
        new_lang = "fa" if idx == 1 else "en"
        if new_lang == self.lang:
            return
        self.lang = new_lang
        cfg = sg.load_or_init_config()
        cfg["language"] = new_lang
        sg.save_config(cfg)

        current_tab = self.tabs.currentIndex() if hasattr(self, "tabs") else 1
        self._last_log_count = -1
        self._apply_direction()
        self._build_ui()
        self.tabs.setCurrentIndex(current_tab)
        self._rebuild_tray_menu()
        self._load_config_into_ui()
        self._refresh_ui()

    # ── UI Construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("RootPage")
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 10)
        root.setSpacing(10)

        # Clean minimal header
        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        if app_paths.ICON_PNG_PATH.exists():
            icon_lbl = QLabel()
            pix = QPixmap(str(app_paths.ICON_PNG_PATH)).scaled(
                QSize(28, 28),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
            hdr.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        t_row = QHBoxLayout()
        t_row.setSpacing(8)
        title = QLabel(APP_TITLE)
        title.setObjectName("AppTitle")
        ver = QLabel(f"v{APP_VERSION}")
        ver.setObjectName("VersionPill")
        t_row.addWidget(title)
        t_row.addWidget(ver)
        t_row.addStretch(1)
        sub = QLabel(self.tr_s("subtitle"))
        sub.setObjectName("Muted")
        title_col.addLayout(t_row)
        title_col.addWidget(sub)
        hdr.addLayout(title_col)
        hdr.addStretch(1)

        self.doctor_btn = QPushButton(self.tr_s("doctor_btn"))
        self.doctor_btn.setObjectName("Ghost")
        self.doctor_btn.setMinimumHeight(30)
        self.doctor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.doctor_btn.clicked.connect(self._run_doctor)
        hdr.addWidget(self.doctor_btn)

        root.addLayout(hdr)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_home_tab(), self.tr_s("tab_home"))
        self.tabs.addTab(self._build_settings_tab(), self.tr_s("tab_settings"))
        self.tabs.addTab(self._build_advanced_tab(), self.tr_s("tab_advanced"))
        root.addWidget(self.tabs, 1)

        self.setCentralWidget(central)
        if not hasattr(self, "status_bar"):
            self.status_bar = QStatusBar()
            self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(self.tr_s("ready"))

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        content.setObjectName("ScrollContent")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _build_home_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        # Conditional alert banner
        self.alert_banner = QFrame()
        self.alert_banner.setObjectName("AlertBanner")
        al = QHBoxLayout(self.alert_banner)
        al.setContentsMargins(14, 10, 14, 10)
        al.setSpacing(10)
        self.alert_lbl = QLabel("")
        self.alert_lbl.setWordWrap(True)
        self.alert_lbl.setStyleSheet("color: #d9b87a; font-size: 12px;")
        self.alert_btn = QPushButton("")
        self.alert_btn.setMinimumHeight(30)
        self.alert_btn.clicked.connect(self._on_alert_clicked)
        al.addWidget(self.alert_lbl, 1)
        al.addWidget(self.alert_btn)
        self.alert_banner.setVisible(False)
        lay.addWidget(self.alert_banner)

        # Hero connection card
        hero = QFrame()
        hero.setObjectName("Card")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(24, 24, 24, 22)
        hl.setSpacing(14)

        pill_row = QHBoxLayout()
        pill_row.addStretch(1)
        self.status_pill = QLabel(self.tr_s("status_off"))
        self.status_pill.setObjectName("StatusDotOff")
        self.status_pill.setMinimumHeight(28)
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pill_row.addWidget(self.status_pill)
        pill_row.addStretch(1)
        hl.addLayout(pill_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.power_btn = QPushButton(self.tr_s("btn_connect"))
        self.power_btn.setObjectName("PowerOff")
        self.power_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.power_btn.setMinimumSize(240, 48)
        self.power_btn.clicked.connect(lambda: self._toggle_power(connect_system=True))
        btn_row.addWidget(self.power_btn)
        btn_row.addStretch(1)
        hl.addLayout(btn_row)

        self.hero_sub_lbl = QLabel(self.tr_s("hero_sub_off"))
        self.hero_sub_lbl.setObjectName("Muted")
        self.hero_sub_lbl.setWordWrap(True)
        self.hero_sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self.hero_sub_lbl)

        lay.addWidget(hero)

        # Usage profile selector
        pcard = QFrame()
        pcard.setObjectName("Card")
        pl = QVBoxLayout(pcard)
        pl.setContentsMargins(18, 14, 18, 14)
        pl.setSpacing(10)

        ptitle = QLabel(self.tr_s("profile_title"))
        ptitle.setObjectName("SectionLabel")
        pl.addWidget(ptitle)

        prow = QHBoxLayout()
        prow.setSpacing(8)
        self.profile_btns: dict[str, QPushButton] = {}
        for key, label_key in [("low_risk", "prof_low"), ("recommended", "prof_rec"), ("max_power", "prof_max")]:
            btn = QPushButton(self.tr_s(label_key))
            btn.setObjectName("ProfileBtn")
            btn.setCheckable(True)
            btn.setMinimumHeight(56)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, k=key: self._select_profile(k))
            self.profile_btns[key] = btn
            prow.addWidget(btn)
        pl.addLayout(prow)

        self.profile_desc_lbl = QLabel("")
        self.profile_desc_lbl.setObjectName("Muted")
        self.profile_desc_lbl.setWordWrap(True)
        pl.addWidget(self.profile_desc_lbl)

        lay.addWidget(pcard)

        # Quota card
        qcard = QFrame()
        qcard.setObjectName("Card")
        ql = QVBoxLayout(qcard)
        ql.setContentsMargins(18, 14, 18, 14)
        ql.setSpacing(8)

        qtop = QHBoxLayout()
        qtitle = QLabel(self.tr_s("quota_title"))
        qtitle.setObjectName("SectionLabel")
        self.sync_btn = QPushButton(self.tr_s("refresh_btn"))
        self.sync_btn.setObjectName("Ghost")
        self.sync_btn.setMinimumHeight(28)
        self.sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_btn.clicked.connect(self._sync_quota)
        qtop.addWidget(qtitle)
        qtop.addStretch(1)
        qtop.addWidget(self.sync_btn)
        ql.addLayout(qtop)

        self.quota_num_lbl = QLabel("0 / 16,000")
        self.quota_num_lbl.setObjectName("BigNum")
        self.quota_num_lbl.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        ql.addWidget(self.quota_num_lbl)

        self.quota_bar = QProgressBar()
        self.quota_bar.setRange(0, 100)
        self.quota_bar.setValue(0)
        self.quota_bar.setTextVisible(False)
        ql.addWidget(self.quota_bar)

        self.quota_meta_lbl = QLabel("")
        self.quota_meta_lbl.setObjectName("Muted")
        self.quota_meta_lbl.setWordWrap(True)
        ql.addWidget(self.quota_meta_lbl)

        self.accounts_lbl = QLabel("")
        self.accounts_lbl.setWordWrap(True)
        self.accounts_lbl.setStyleSheet("font-size: 12px; color: #b6bdc9;")
        ql.addWidget(self.accounts_lbl)

        lay.addWidget(qcard)

        # CA trust status row
        cacard = QFrame()
        cacard.setObjectName("Card")
        cal = QHBoxLayout(cacard)
        cal.setContentsMargins(16, 11, 16, 11)
        self.ca_status_lbl = QLabel("")
        self.ca_status_lbl.setObjectName("Muted")
        self.ca_home_btn = QPushButton(self.tr_s("ca_install_btn"))
        self.ca_home_btn.setMinimumHeight(30)
        self.ca_home_btn.clicked.connect(self._install_ca)
        cal.addWidget(self.ca_status_lbl, 1)
        cal.addWidget(self.ca_home_btn)
        lay.addWidget(cacard)

        lay.addStretch(1)
        return self._wrap_scroll(page)

    def _step_row(self, num: str, text: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        badge = QLabel(num)
        badge.setObjectName("StepBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(lbl, 1)
        return row

    def _build_settings_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        # Language selector
        g_lang = QGroupBox(self.tr_s("grp_lang"))
        lang_l = QHBoxLayout(g_lang)
        lang_lbl = QLabel(self.tr_s("lang_label"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["English", "فارسی"])
        self.lang_combo.setCurrentIndex(1 if self.lang == "fa" else 0)
        self.lang_combo.currentIndexChanged.connect(self._switch_language)
        self.lang_combo.setMinimumWidth(140)
        lang_l.addWidget(lang_lbl)
        lang_l.addStretch(1)
        lang_l.addWidget(self.lang_combo)
        lay.addWidget(g_lang)

        # 3-step setup
        g_setup = QGroupBox(self.tr_s("grp_setup"))
        sl = QVBoxLayout(g_setup)
        sl.setSpacing(10)

        sl.addLayout(self._step_row("1", self.tr_s("step1")))
        s1_btn = QPushButton(self.tr_s("btn_gen_copy"))
        s1_btn.setObjectName("Primary")
        s1_btn.setMinimumHeight(34)
        s1_btn.clicked.connect(self._generate_and_copy_script)
        sl.addWidget(s1_btn)

        sl.addLayout(self._step_row("2", self.tr_s("step2")))
        s2_btn = QPushButton(self.tr_s("btn_open_gas"))
        s2_btn.setMinimumHeight(34)
        s2_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://script.google.com/")))
        sl.addWidget(s2_btn)

        sl.addLayout(self._step_row("3", self.tr_s("step3")))
        self.simple_ids_edit = QPlainTextEdit()
        self.simple_ids_edit.setPlaceholderText("AKfycb...\nhttps://script.google.com/macros/s/AKfycb.../exec")
        self.simple_ids_edit.setMinimumHeight(88)
        self.simple_ids_edit.setMaximumHeight(112)
        self.simple_ids_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        sl.addWidget(self.simple_ids_edit)

        self.simple_save_btn = QPushButton(self.tr_s("btn_save_test"))
        self.simple_save_btn.setObjectName("Primary")
        self.simple_save_btn.setMinimumHeight(36)
        self.simple_save_btn.clicked.connect(self._save_simple_and_test)
        sl.addWidget(self.simple_save_btn)
        lay.addWidget(g_setup)

        # Preferences
        g_pref = QGroupBox(self.tr_s("grp_prefs"))
        pl = QVBoxLayout(g_pref)
        pl.setSpacing(10)
        self.simple_yt_chk = QCheckBox(self.tr_s("chk_yt"))
        self.simple_ad_chk = QCheckBox(self.tr_s("chk_ads"))
        self.simple_ir_chk = QCheckBox(self.tr_s("chk_ir"))
        pl.addWidget(self.simple_yt_chk)
        pl.addWidget(self.simple_ad_chk)
        pl.addWidget(self.simple_ir_chk)
        save_pref_btn = QPushButton(self.tr_s("btn_save_prefs"))
        save_pref_btn.setMinimumHeight(34)
        save_pref_btn.clicked.connect(self._save_simple_prefs)
        pl.addWidget(save_pref_btn)
        lay.addWidget(g_pref)

        # Utilities
        g_help = QGroupBox(self.tr_s("grp_tools"))
        hl = QHBoxLayout(g_help)
        hl.setSpacing(8)
        self.simple_ca_btn = QPushButton(self.tr_s("ca_install_btn"))
        self.simple_ca_btn.setMinimumHeight(34)
        self.simple_ca_btn.clicked.connect(self._install_ca)
        scan_btn = QPushButton(self.tr_s("btn_scan"))
        scan_btn.setMinimumHeight(34)
        scan_btn.clicked.connect(self._run_scan)
        hl.addWidget(self.simple_ca_btn)
        hl.addWidget(scan_btn)
        lay.addWidget(g_help)

        # Hiddify / external client
        g_hiddify = QGroupBox(self.tr_s("grp_hiddify"))
        hfl = QVBoxLayout(g_hiddify)
        hfl.setSpacing(8)
        hf_info = QLabel(self.tr_s("hf_info"))
        hf_info.setWordWrap(True)
        hf_info.setObjectName("Muted")
        hfl.addWidget(hf_info)

        self.hiddify_addr_lbl = QLabel("HTTP: 127.0.0.1:8085  |  SOCKS5: 127.0.0.1:1080")
        self.hiddify_addr_lbl.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.hiddify_addr_lbl.setStyleSheet("font-family: monospace; color: #cbd5e1; font-size: 12px;")
        hfl.addWidget(self.hiddify_addr_lbl)

        hf_row = QHBoxLayout()
        hf_row.setSpacing(8)
        btn_hf_auto = QPushButton(self.tr_s("btn_hf_add"))
        btn_hf_auto.setObjectName("Primary")
        btn_hf_auto.setMinimumHeight(34)
        btn_hf_auto.clicked.connect(self._add_to_hiddify)
        btn_hf_socks = QPushButton(self.tr_s("btn_copy_socks"))
        btn_hf_socks.setMinimumHeight(34)
        btn_hf_socks.clicked.connect(lambda: self._copy_proxy_uri("socks"))
        btn_hf_http = QPushButton(self.tr_s("btn_copy_http"))
        btn_hf_http.setMinimumHeight(34)
        btn_hf_http.clicked.connect(lambda: self._copy_proxy_uri("http"))
        hf_row.addWidget(btn_hf_auto)
        hf_row.addWidget(btn_hf_socks)
        hf_row.addWidget(btn_hf_http)
        hfl.addLayout(hf_row)
        lay.addWidget(g_hiddify)

        lay.addStretch(1)
        return self._wrap_scroll(page)

    def _build_advanced_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        banner = QFrame()
        banner.setObjectName("AlertBanner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(12, 9, 12, 9)
        b_lbl = QLabel(self.tr_s("adv_notice"))
        b_lbl.setStyleSheet("color: #c8ad7a; font-size: 12px;")
        bl.addWidget(b_lbl)
        lay.addWidget(banner)

        # Local-only control with copyable Hiddify/proxy links
        g_local = QGroupBox(self.tr_s("grp_local"))
        loc_v = QVBoxLayout(g_local)
        loc_v.setSpacing(8)

        loc_top = QHBoxLayout()
        self.adv_ports_lbl = QLabel("HTTP: 127.0.0.1:8085  |  SOCKS5: 127.0.0.1:1080")
        self.adv_ports_lbl.setObjectName("Muted")
        self.adv_ports_lbl.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.local_only_btn = QPushButton(self.tr_s("btn_local_start"))
        self.local_only_btn.setMinimumHeight(32)
        self.local_only_btn.clicked.connect(lambda: self._toggle_power(connect_system=False))
        loc_top.addWidget(self.adv_ports_lbl, 1)
        loc_top.addWidget(self.local_only_btn)
        loc_v.addLayout(loc_top)

        socks_row = QHBoxLayout()
        socks_row.setSpacing(6)
        self.local_socks_edit = QLineEdit("socks://127.0.0.1:1080#GAS-Relay-SOCKS5")
        self.local_socks_edit.setReadOnly(True)
        self.local_socks_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        btn_copy_socks = QPushButton(self.tr_s("btn_copy_socks"))
        btn_copy_socks.setObjectName("Ghost")
        btn_copy_socks.setMinimumHeight(32)
        btn_copy_socks.clicked.connect(lambda: self._copy_proxy_uri("socks"))
        btn_adv_hf = QPushButton(self.tr_s("btn_hf_add"))
        btn_adv_hf.setObjectName("Primary")
        btn_adv_hf.setMinimumHeight(32)
        btn_adv_hf.clicked.connect(self._add_to_hiddify)
        socks_row.addWidget(self.local_socks_edit, 1)
        socks_row.addWidget(btn_copy_socks)
        socks_row.addWidget(btn_adv_hf)
        loc_v.addLayout(socks_row)

        http_row = QHBoxLayout()
        http_row.setSpacing(6)
        self.local_http_edit = QLineEdit("http://127.0.0.1:8085#GAS-Relay-HTTP")
        self.local_http_edit.setReadOnly(True)
        self.local_http_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        btn_copy_http = QPushButton(self.tr_s("btn_copy_http"))
        btn_copy_http.setObjectName("Ghost")
        btn_copy_http.setMinimumHeight(32)
        btn_copy_http.clicked.connect(lambda: self._copy_proxy_uri("http"))
        http_row.addWidget(self.local_http_edit, 1)
        http_row.addWidget(btn_copy_http)
        loc_v.addLayout(http_row)
        lay.addWidget(g_local)

        g_tech = QGroupBox(self.tr_s("grp_tech"))
        form = QFormLayout(g_tech)
        form.setSpacing(9)

        self.adv_daily_cap = QSpinBox()
        self.adv_daily_cap.setRange(100, 100000)
        self.adv_daily_cap.setSingleStep(1000)
        self.adv_h2 = QSpinBox()
        self.adv_h2.setRange(1, 8)
        self.adv_parallel = QSpinBox()
        self.adv_parallel.setRange(1, 5)
        self.adv_http_port = QSpinBox()
        self.adv_http_port.setRange(1024, 65535)
        self.adv_socks_port = QSpinBox()
        self.adv_socks_port.setRange(1024, 65535)

        self.adv_google_ip = QLineEdit()
        self.adv_google_ip.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.adv_front_domain = QLineEdit()
        self.adv_front_domain.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.adv_direct_hosts = QLineEdit()
        self.adv_direct_hosts.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.adv_auth_key = QLineEdit()
        self.adv_auth_key.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.adv_auth_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.adv_key_toggle = QPushButton(self.tr_s("btn_show"))
        self.adv_key_toggle.setObjectName("Ghost")
        self.adv_key_toggle.setCheckable(True)
        self.adv_key_toggle.setMinimumHeight(32)
        self.adv_key_toggle.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.adv_auth_key, 1)
        key_row.addWidget(self.adv_key_toggle)

        form.addRow(self.tr_s("lbl_daily_cap"), self.adv_daily_cap)
        form.addRow(self.tr_s("lbl_h2"), self.adv_h2)
        form.addRow(self.tr_s("lbl_parallel"), self.adv_parallel)
        form.addRow(self.tr_s("lbl_google_ip"), self.adv_google_ip)
        form.addRow(self.tr_s("lbl_front_domain"), self.adv_front_domain)
        form.addRow(self.tr_s("lbl_http_port"), self.adv_http_port)
        form.addRow(self.tr_s("lbl_socks_port"), self.adv_socks_port)
        form.addRow(self.tr_s("lbl_auth_key"), key_row)
        form.addRow(self.tr_s("lbl_direct_hosts"), self.adv_direct_hosts)

        checks_grid = QGridLayout()
        checks_grid.setVerticalSpacing(8)
        self.adv_enforce_cap = QCheckBox(self.tr_s("chk_enforce"))
        self.adv_batch = QCheckBox(self.tr_s("chk_batch"))
        self.adv_sub_batch = QCheckBox(self.tr_s("chk_sub_batch"))
        self.adv_lan = QCheckBox(self.tr_s("chk_lan"))
        checks_grid.addWidget(self.adv_enforce_cap, 0, 0)
        checks_grid.addWidget(self.adv_batch, 0, 1)
        checks_grid.addWidget(self.adv_sub_batch, 1, 0)
        checks_grid.addWidget(self.adv_lan, 1, 1)
        form.addRow(checks_grid)
        lay.addWidget(g_tech)

        adv_btns = QHBoxLayout()
        adv_btns.setSpacing(8)
        save_adv = QPushButton(self.tr_s("btn_save_adv"))
        save_adv.setObjectName("Primary")
        save_adv.setMinimumHeight(34)
        save_adv.clicked.connect(self._save_advanced)
        new_key_btn = QPushButton(self.tr_s("btn_new_key"))
        new_key_btn.setMinimumHeight(34)
        new_key_btn.clicked.connect(self._generate_new_key)
        export_btn = QPushButton(self.tr_s("btn_export"))
        export_btn.setMinimumHeight(34)
        export_btn.clicked.connect(self._export_script_file)
        adv_btns.addWidget(save_adv)
        adv_btns.addWidget(new_key_btn)
        adv_btns.addWidget(export_btn)
        lay.addLayout(adv_btns)

        g_logs = QGroupBox(self.tr_s("grp_logs"))
        ll = QVBoxLayout(g_logs)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.log_view.setMinimumHeight(170)
        ll.addWidget(self.log_view)

        log_btns = QHBoxLayout()
        copy_log_btn = QPushButton(self.tr_s("btn_copy_log"))
        copy_log_btn.setMinimumHeight(30)
        copy_log_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.log_view.toPlainText()))
        clear_log_btn = QPushButton(self.tr_s("btn_clear_log"))
        clear_log_btn.setMinimumHeight(30)
        clear_log_btn.clicked.connect(self._clear_logs)
        log_btns.addWidget(copy_log_btn)
        log_btns.addWidget(clear_log_btn)
        log_btns.addStretch(1)
        ll.addLayout(log_btns)
        lay.addWidget(g_logs)

        return self._wrap_scroll(page)

    def _build_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self)
        if app_paths.ICON_PNG_PATH.exists():
            tray.setIcon(QIcon(str(app_paths.ICON_PNG_PATH)))
        tray.setToolTip(APP_TITLE)
        tray.activated.connect(self._on_tray_activated)
        self.tray = tray
        self._rebuild_tray_menu()
        tray.show()

    def _rebuild_tray_menu(self) -> None:
        if self.tray is None:
            return
        menu = QMenu()
        self.tray_toggle_act = QAction(self.tr_s("btn_connect"), self)
        self.tray_toggle_act.triggered.connect(lambda: self._toggle_power(connect_system=True))
        show_act = QAction(self.tr_s("tray_show"), self)
        show_act.triggered.connect(self._show_and_raise)
        quit_act = QAction(self.tr_s("tray_quit"), self)
        quit_act.triggered.connect(self._quit_completely)
        menu.addAction(self.tray_toggle_act)
        menu.addAction(show_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _toggle_key_visibility(self, checked: bool) -> None:
        self.adv_auth_key.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)
        self.adv_key_toggle.setText(self.tr_s("btn_hide") if checked else self.tr_s("btn_show"))

    def _on_alert_clicked(self) -> None:
        if self._alert_action is not None:
            self._alert_action()

    def _run_async(
        self,
        fn: Callable[[], Any],
        on_done: Callable[[bool, str], None],
        busy_msg: str,
        *,
        cancellable_connect: bool = False,
    ) -> None:
        self._busy = True
        self._connecting = cancellable_connect
        self.power_btn.setEnabled(cancellable_connect)
        self.local_only_btn.setEnabled(False)
        self.sync_btn.setEnabled(False)
        self.doctor_btn.setEnabled(False)
        self.status_bar.showMessage(busy_msg)
        self._refresh_ui()

        w = WorkerThread(fn, self)

        def _finish(ok: bool, msg: str, _extra: Any) -> None:
            self._busy = False
            self._connecting = False
            self.power_btn.setEnabled(True)
            self.local_only_btn.setEnabled(True)
            self.sync_btn.setEnabled(True)
            self.doctor_btn.setEnabled(True)
            if w in self._workers:
                self._workers.remove(w)
            self.status_bar.showMessage(msg.splitlines()[0], 8000)
            on_done(ok, msg)
            self._refresh_ui()

        w.done.connect(_finish)
        self._workers.append(w)
        w.start()

    # ── Config & Refresh ──────────────────────────────────────────────────────

    def _load_config_into_ui(self) -> None:
        cfg = sg.load_or_init_config()
        sids = relay_core.get_valid_script_ids(cfg)
        self.simple_ids_edit.setPlainText("\n".join(sids))
        self.simple_yt_chk.setChecked(bool(cfg.get("youtube_via_relay", True)))
        self.simple_ad_chk.setChecked(bool(cfg.get("block_ads", True)))
        self.simple_ir_chk.setChecked(bool(cfg.get("direct_ir", True)))

        self.adv_daily_cap.setValue(int(cfg.get("daily_cap", 16000)))
        self.adv_h2.setValue(int(cfg.get("h2_connections", 2)))
        self.adv_parallel.setValue(int(cfg.get("parallel_relay", 1)))
        self.adv_http_port.setValue(int(cfg.get("http_port", 8085)))
        self.adv_socks_port.setValue(int(cfg.get("socks5_port", 1080)))
        self.adv_google_ip.setText(str(cfg.get("google_ip", "216.239.38.120")))
        self.adv_front_domain.setText(str(cfg.get("front_domain", "www.google.com")))
        self.adv_auth_key.setText(str(cfg.get("auth_key", "")))
        self.adv_direct_hosts.setText(", ".join(cfg.get("direct_hosts") or []))
        self.adv_enforce_cap.setChecked(bool(cfg.get("enforce_soft_cap", True)))
        self.adv_batch.setChecked(bool(cfg.get("enable_batch", True)))
        self.adv_sub_batch.setChecked(bool(cfg.get("enable_sub_batch", True)))
        self.adv_lan.setChecked(bool(cfg.get("lan_sharing", False)))

    def _update_smart_alert(self, st: dict[str, Any]) -> None:
        has_ids = bool(st.get("has_valid_script_id"))
        ca_ok = bool(st.get("ca_trusted"))
        q = st["quota"]
        accounts = q.get("accounts") or []
        bad_acc = next((a for a in accounts if not a.get("ok")), None)
        last_err = st.get("last_error_fa")

        if not has_ids:
            self.alert_banner.setObjectName("AlertBanner")
            self.alert_lbl.setText(self.tr_s("alert_no_id"))
            self.alert_btn.setText(self.tr_s("alert_setup_btn"))
            self._alert_action = lambda: self.tabs.setCurrentIndex(1)
            self.alert_banner.setVisible(True)
        elif last_err:
            self.alert_banner.setObjectName("AlertBannerDanger")
            self.alert_lbl.setText(str(last_err))
            self.alert_btn.setText(self.tr_s("alert_fix_btn"))
            self._alert_action = self._run_doctor
            self.alert_banner.setVisible(True)
        elif bad_acc:
            self.alert_banner.setObjectName("AlertBannerDanger")
            self.alert_lbl.setText(f"{self.tr_s('acc_err', n=bad_acc['account'])} — {bad_acc.get('error', '')}")
            self.alert_btn.setText(self.tr_s("alert_fix_btn"))
            self._alert_action = self._run_doctor
            self.alert_banner.setVisible(True)
        elif not ca_ok:
            self.alert_banner.setObjectName("AlertBanner")
            self.alert_lbl.setText(self.tr_s("alert_ca"))
            self.alert_btn.setText(self.tr_s("ca_install_btn"))
            self._alert_action = self._install_ca
            self.alert_banner.setVisible(True)
        elif float(q["pct"]) >= 85.0:
            self.alert_banner.setObjectName("AlertBanner")
            self.alert_lbl.setText(self.tr_s("alert_quota", pct=q["pct"], time=q["reset"]["next_reset_tehran_time"]))
            self.alert_btn.setText(self.tr_s("alert_low_btn"))
            self._alert_action = lambda: self._select_profile("low_risk")
            self.alert_banner.setVisible(True)
        else:
            self.alert_banner.setVisible(False)
            self._alert_action = None

        self.alert_banner.style().unpolish(self.alert_banner)
        self.alert_banner.style().polish(self.alert_banner)

    def _refresh_ui(self) -> None:
        st = self.manager.status_payload()
        cfg = st["config"]
        running = bool(st["running"])
        sys_on = bool(st["system_proxy_on"])
        q = st["quota"]
        active_profile = str(cfg.get("profile", "recommended"))
        dur = _fmt_duration(int(st.get("connected_seconds", 0)))

        if self._connecting:
            self.status_pill.setText(self.tr_s("status_busy"))
            self.status_pill.setObjectName("StatusDotBusy")
            self.power_btn.setText(self.tr_s("btn_cancel_connect"))
            self.power_btn.setObjectName("PowerOn")
            self.power_btn.setEnabled(True)
            self.hero_sub_lbl.setText(self.tr_s("hero_sub_busy"))
        elif self._busy:
            self.status_pill.setText(self.tr_s("status_busy"))
            self.status_pill.setObjectName("StatusDotBusy")
            self.power_btn.setText(self.tr_s("btn_wait"))
            self.power_btn.setObjectName("PowerBusy")
            self.hero_sub_lbl.setText(self.tr_s("hero_sub_busy"))
        elif running and sys_on:
            self.status_pill.setText(self.tr_s("status_on"))
            self.status_pill.setObjectName("StatusDotOn")
            self.power_btn.setText(self.tr_s("btn_disconnect"))
            self.power_btn.setObjectName("PowerOn")
            self.hero_sub_lbl.setText(self.tr_s("hero_sub_on", dur=dur))
            self.local_only_btn.setText(self.tr_s("btn_local_stop"))
        elif running:
            self.status_pill.setText(self.tr_s("status_local"))
            self.status_pill.setObjectName("StatusDotBusy")
            self.power_btn.setText(self.tr_s("btn_disconnect"))
            self.power_btn.setObjectName("PowerOn")
            self.hero_sub_lbl.setText(self.tr_s("hero_sub_local", dur=dur))
            self.local_only_btn.setText(self.tr_s("btn_local_stop"))
        else:
            self.status_pill.setText(self.tr_s("status_off"))
            self.status_pill.setObjectName("StatusDotOff")
            self.power_btn.setText(self.tr_s("btn_connect"))
            self.power_btn.setObjectName("PowerOff")
            self.hero_sub_lbl.setText(self.tr_s("hero_sub_off"))
            self.local_only_btn.setText(self.tr_s("btn_local_start"))

        for w in (self.status_pill, self.power_btn):
            w.style().unpolish(w)
            w.style().polish(w)

        if self.tray is not None and hasattr(self, "tray_toggle_act"):
            self.tray_toggle_act.setText(self.tr_s("btn_disconnect") if running else self.tr_s("btn_connect"))

        # Active ports & copyable Hiddify proxy links
        http_port = int(st["active_http_port"])
        socks_port = int(st["active_socks_port"])
        ports_text = f"HTTP: 127.0.0.1:{http_port}  |  SOCKS5: 127.0.0.1:{socks_port}"
        self.adv_ports_lbl.setText(ports_text)
        self.hiddify_addr_lbl.setText(ports_text)
        self.local_socks_edit.setText(f"socks://127.0.0.1:{socks_port}#GAS-Relay-SOCKS5")
        self.local_http_edit.setText(f"http://127.0.0.1:{http_port}#GAS-Relay-HTTP")

        # Quota card
        used = int(q["used"])
        limit = int(q["limit"])
        rem = int(q["remaining"])
        pct = float(q["pct"])
        self.quota_num_lbl.setText(f"{used:,} / {limit:,}")
        self.quota_bar.setValue(int(pct))
        chunk_color = "#c93c37" if pct >= 90 else ("#c79332" if pct >= 75 else "#3ea85f")
        self.quota_bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {chunk_color}; border-radius: 3px; }}")
        reset = q["reset"]
        src_lbl = self.tr_s("src_google", ts=q["last_sync"]) if q["source"] == "google" else self.tr_s("src_local")
        self.quota_meta_lbl.setText(
            self.tr_s("quota_meta", rem=rem, src=src_lbl, time=reset["next_reset_tehran_time"], cd=reset["countdown"])
        )

        accounts = q.get("accounts") or []
        if accounts:
            chips = [
                self.tr_s("acc_ok", n=a["account"], used=a["used"]) if a.get("ok") else self.tr_s("acc_err", n=a["account"])
                for a in accounts
            ]
            self.accounts_lbl.setText("   ·   ".join(chips))
        else:
            n_ids = len(relay_core.get_valid_script_ids(cfg))
            self.accounts_lbl.setText(self.tr_s("acc_count", n=n_ids) if n_ids else self.tr_s("acc_none"))

        for k, btn in self.profile_btns.items():
            btn.setChecked(k == active_profile)
        desc_map = {"low_risk": "prof_desc_low", "recommended": "prof_desc_rec", "max_power": "prof_desc_max"}
        self.profile_desc_lbl.setText(self.tr_s(desc_map.get(active_profile, "prof_desc_rec")))

        ca_ok = bool(st.get("ca_trusted"))
        if ca_ok:
            self.ca_status_lbl.setText(self.tr_s("ca_ok"))
            self.ca_home_btn.setVisible(False)
            self.simple_ca_btn.setText(self.tr_s("ca_installed_btn"))
        else:
            self.ca_status_lbl.setText(self.tr_s("ca_missing"))
            self.ca_home_btn.setVisible(True)
            self.simple_ca_btn.setText(self.tr_s("ca_install_btn"))

        self._update_smart_alert(st)

        logs = st.get("logs") or []
        if len(logs) != self._last_log_count:
            self._last_log_count = len(logs)
            self.log_view.setPlainText("\n".join(logs))
            sb = self.log_view.verticalScrollBar()
            sb.setValue(sb.maximum())

    # ── Actions ───────────────────────────────────────────────────────────────

    def _toggle_power(self, *, connect_system: bool) -> None:
        if self._connecting:
            self.power_btn.setEnabled(False)
            self.status_bar.showMessage(self.tr_s("busy_cancelling"))
            cancel_w = WorkerThread(self.manager.cancel_connect, self)
            cancel_w.done.connect(lambda _ok, _msg, _e: self._workers.remove(cancel_w) if cancel_w in self._workers else None)
            self._workers.append(cancel_w)
            cancel_w.start()
            return
        if self._busy:
            return
        if self.manager.is_running():
            self._run_async(self.manager.stop, self._after_action_toast, self.tr_s("busy_disconnect"))
            return

        if not relay_core.get_valid_script_ids(sg.load_or_init_config()):
            self.tabs.setCurrentIndex(1)
            QMessageBox.information(self, self.tr_s("msg_setup_title"), self.tr_s("msg_setup_body"))
            return

        if connect_system and sys.platform.startswith("linux") and not relay_core.is_ca_installed():
            ans = QMessageBox.question(self, self.tr_s("msg_ca_ask_title"), self.tr_s("msg_ca_ask_body"))
            if ans == QMessageBox.StandardButton.Yes:
                self._run_async(
                    lambda: self._install_ca_then_connect(connect_system),
                    self._after_action_toast,
                    self.tr_s("busy_ca"),
                    cancellable_connect=True,
                )
                return

        self._run_async(
            lambda: self.manager.start(connect_system_proxy=connect_system),
            self._after_action_toast,
            self.tr_s("busy_connect"),
            cancellable_connect=True,
        )

    def _install_ca_then_connect(self, connect_system: bool) -> tuple[bool, str]:
        self.manager.install_ca_interactive()
        return self.manager.start(connect_system_proxy=connect_system)

    def _after_action_toast(self, ok: bool, msg: str) -> None:
        if self.tray is not None:
            icon = QSystemTrayIcon.MessageIcon.Information if ok else QSystemTrayIcon.MessageIcon.Warning
            self.tray.showMessage(APP_TITLE, msg.splitlines()[0], icon, 4000)
        if not ok:
            QMessageBox.warning(self, APP_TITLE, msg)

    def _sync_quota(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.sync_remote_quota, lambda _ok, _msg: None, self.tr_s("busy_sync"))

    def _run_doctor(self) -> None:
        if self._busy:
            return
        self._run_async(
            self.manager.run_doctor,
            lambda ok, msg: QMessageBox.information(self, self.tr_s("msg_diag_title"), msg) if ok else QMessageBox.warning(self, self.tr_s("msg_diag_title"), msg),
            self.tr_s("busy_doctor"),
        )

    def _select_profile(self, key: str) -> None:
        profiles = sg.load_profiles()
        if key not in profiles:
            return
        cfg = sg.load_or_init_config()
        cfg = sg.apply_profile_to_config(cfg, key, profiles[key])
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self._load_config_into_ui()
        if self.manager.is_running():
            self._run_async(self.manager.apply_live_changes, lambda _ok, _msg: None, self.tr_s("busy_connect"))
        else:
            self._refresh_ui()
            self.status_bar.showMessage(self.tr_s("saved"), 4000)

    def _generate_and_copy_script(self) -> None:
        cfg = sg.load_or_init_config()
        rendered = sg.generate_apps_script(cfg)
        QApplication.clipboard().setText(rendered)
        QMessageBox.information(self, self.tr_s("msg_code_title"), self.tr_s("msg_code_body", path=sg.GENERATED_PATH))

    def _copy_proxy_uri(self, kind: str) -> str:
        st = self.manager.status_payload()
        if kind == "http":
            port = int(st["active_http_port"])
            uri = f"http://127.0.0.1:{port}#GAS-Relay-HTTP"
            label = "HTTP"
        else:
            port = int(st["active_socks_port"])
            uri = f"socks://127.0.0.1:{port}#GAS-Relay-SOCKS5"
            label = "SOCKS5"
        QApplication.clipboard().setText(uri)
        self.status_bar.showMessage(self.tr_s("copied", label=label, uri=uri), 5000)
        return uri

    def _add_to_hiddify(self) -> None:
        uri = self._copy_proxy_uri("socks")
        deep_link = f"hiddify://import/{quote(uri, safe='')}"
        opened = QDesktopServices.openUrl(QUrl(deep_link))
        hint = self.tr_s("msg_hf_opened") if opened else self.tr_s("msg_hf_manual")
        QMessageBox.information(self, self.tr_s("msg_hf_title"), self.tr_s("msg_hf_body", uri=uri, hint=hint))

    def _save_simple_and_test(self) -> None:
        raw_text = self.simple_ids_edit.toPlainText().strip()
        if "/dev" in raw_text:
            QMessageBox.warning(self, self.tr_s("msg_dev_title"), self.tr_s("msg_dev_body"))
            return
        ids = relay_core.parse_script_ids(raw_text)
        if not ids:
            QMessageBox.warning(self, self.tr_s("msg_empty_title"), self.tr_s("msg_empty_body"))
            return
        cfg = sg.load_or_init_config()
        cfg["script_id"] = ids[0]
        if len(ids) > 1:
            cfg["script_ids"] = ids
        else:
            cfg.pop("script_ids", None)
        cfg["parallel_relay"] = 1
        sg.save_config(cfg)
        self._load_config_into_ui()
        self._run_async(
            self.manager.sync_remote_quota,
            lambda ok, msg: QMessageBox.information(self, self.tr_s("msg_test_title"), msg) if ok else QMessageBox.warning(self, self.tr_s("msg_test_title"), msg),
            self.tr_s("busy_sync"),
        )

    def _save_simple_prefs(self) -> None:
        cfg = sg.load_or_init_config()
        cfg["youtube_via_relay"] = self.simple_yt_chk.isChecked()
        cfg["block_ads"] = self.simple_ad_chk.isChecked()
        cfg["direct_ir"] = self.simple_ir_chk.isChecked()
        cfg["block_hosts"] = list(sg.DEFAULT_BLOCK_HOSTS) if cfg["block_ads"] else []
        cfg["adblock_lists"] = list(sg.DEFAULT_ADBLOCK_LISTS) if cfg["block_ads"] else []
        cfg["direct_hosts"] = list(sg.DEFAULT_DIRECT_HOSTS) if cfg["direct_ir"] else []
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self._load_config_into_ui()
        if self.manager.is_running():
            self._run_async(self.manager.apply_live_changes, self._after_action_toast, self.tr_s("busy_connect"))
        else:
            self.status_bar.showMessage(self.tr_s("saved"), 4000)

    def _install_ca(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.install_ca_interactive, self._after_action_toast, self.tr_s("busy_ca"))

    def _run_scan(self) -> None:
        if self._busy:
            return
        self._run_async(
            lambda: self.manager.run_ip_scan(apply_best=True),
            lambda ok, msg: (self._load_config_into_ui(), self._after_action_toast(ok, msg)),
            self.tr_s("busy_scan"),
        )

    def _save_advanced(self) -> None:
        cfg = sg.load_or_init_config()
        cfg["daily_cap"] = int(self.adv_daily_cap.value())
        cfg["h2_connections"] = int(self.adv_h2.value())
        cfg["parallel_relay"] = int(self.adv_parallel.value())
        cfg["google_ip"] = self.adv_google_ip.text().strip() or "216.239.38.120"
        cfg["front_domain"] = self.adv_front_domain.text().strip() or "www.google.com"
        cfg["http_port"] = int(self.adv_http_port.value())
        cfg["socks5_port"] = int(self.adv_socks_port.value())
        cfg["auth_key"] = self.adv_auth_key.text().strip()
        cfg["direct_hosts"] = [s.strip() for s in self.adv_direct_hosts.text().split(",") if s.strip()]
        cfg["enforce_soft_cap"] = self.adv_enforce_cap.isChecked()
        cfg["enable_batch"] = self.adv_batch.isChecked()
        cfg["enable_sub_batch"] = self.adv_sub_batch.isChecked()
        cfg["lan_sharing"] = self.adv_lan.isChecked()
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self.status_bar.showMessage(self.tr_s("saved"), 4000)

    def _generate_new_key(self) -> None:
        ans = QMessageBox.question(self, self.tr_s("msg_key_title"), self.tr_s("msg_key_body"))
        if ans != QMessageBox.StandardButton.Yes:
            return
        cfg = sg.load_or_init_config()
        cfg["auth_key"] = secrets.token_urlsafe(32)
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self._load_config_into_ui()
        self.status_bar.showMessage(self.tr_s("saved"), 4000)

    def _export_script_file(self) -> None:
        cfg = sg.load_or_init_config()
        rendered = sg.generate_apps_script(cfg)
        dest, _ = QFileDialog.getSaveFileName(self, "Save Apps Script", "Code.generated.gs", "Apps Script (*.gs);;All Files (*)")
        if dest:
            with open(dest, "w", encoding="utf-8") as f:
                f.write(rendered)
            self.status_bar.showMessage(f"Saved: {dest}", 5000)

    def _clear_logs(self) -> None:
        self.manager.clear_logs()
        self._last_log_count = -1
        self._refresh_ui()

    # ── Window & Tray Lifecycle ───────────────────────────────────────────────

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self._show_and_raise()

    def _show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_completely(self) -> None:
        self._quitting = True
        if self.manager.is_running() or self.manager.system_proxy_on:
            self.manager.stop()
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._quitting = True
        if self.manager.is_running() or self.manager.system_proxy_on:
            self.manager.stop()
        relay_core.cleanup_stale_system_proxy()
        if self.tray is not None:
            self.tray.hide()
        event.accept()
        QApplication.quit()


def _notify_existing_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_NAME)
    if sock.waitForConnected(250):
        sock.write(b"SHOW")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def _cleanup_on_exit() -> None:
    if relay_core.MANAGER.is_running() or relay_core.MANAGER.system_proxy_on:
        relay_core.MANAGER.stop()
    relay_core.cleanup_stale_system_proxy()


def main() -> None:
    auto_connect = "--auto-connect" in sys.argv
    sg.load_or_init_config()
    atexit.register(_cleanup_on_exit)
    for sig_name in ("SIGINT", "SIGTERM", "SIGHUP"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, lambda _s, _f: (_cleanup_on_exit(), sys.exit(0)))
            except Exception:
                pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyleSheet(APP_QSS)
    app.setQuitOnLastWindowClosed(True)
    # Restore OS proxy automatically during OS shutdown / reboot / logout
    app.commitDataRequest.connect(lambda _mgr: _cleanup_on_exit())

    font = QFont()
    font.setPointSize(10)
    app.setFont(font)

    if app_paths.ICON_PNG_PATH.exists():
        app.setWindowIcon(QIcon(str(app_paths.ICON_PNG_PATH)))

    if _notify_existing_instance():
        return

    server = QLocalServer()
    QLocalServer.removeServer(SINGLE_INSTANCE_NAME)
    server.listen(SINGLE_INSTANCE_NAME)

    win = MainWindow(auto_connect=auto_connect)

    def _on_new_conn() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(lambda: win._show_and_raise())
            win._show_and_raise()

    server.newConnection.connect(_on_new_conn)
    win.show()

    rc = app.exec()
    server.close()
    sys.exit(rc)


if __name__ == "__main__":
    main()
