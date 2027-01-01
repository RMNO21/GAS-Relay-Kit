#!/usr/bin/env python3
"""Native Qt6 Desktop Application for GAS-Relay-Kit (Linux & Windows)."""

from __future__ import annotations

import os
import secrets
import sys
import traceback
from typing import Any, Callable

# ── Single-executable worker dispatch (PyInstaller frozen binary) ─────────────
if len(sys.argv) > 1 and sys.argv[1] == "--run-proxy":
    import app_paths as _ap

    os.environ.setdefault("GAS_RELAY_DATA_DIR", str(_ap.DATA_DIR))
    sys.argv = [sys.argv[0]] + sys.argv[2:]
    _src = str(_ap.BUNDLE_DIR / "src")
    if _src not in sys.path:
        sys.path.insert(0, _src)
    import main as _proxy_main

    _proxy_main.main()
    sys.exit(0)

import app_paths
import relay_core
import script_generator as sg

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStatusBar,
    QSystemTrayIcon,
    QMenu,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

SINGLE_INSTANCE_NAME = "GASRelayKitSingleInstance"
APP_TITLE = "GAS-Relay"

APP_QSS = """
QMainWindow, QWidget {
    background-color: #0b1120;
    color: #f1f5f9;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #24324d;
    border-radius: 12px;
    background-color: #0f172a;
    margin-top: 4px;
}
QTabBar::tab {
    background-color: #131c31;
    color: #94a3b8;
    border: 1px solid #24324d;
    padding: 10px 20px;
    margin-left: 6px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1e2d4a;
    color: #38bdf8;
    border-bottom: 2px solid #38bdf8;
}
QFrame#Card {
    background-color: #131c31;
    border: 1px solid #24324d;
    border-radius: 14px;
}
QFrame#WarnBanner {
    background-color: #2a1f10;
    border: 1px solid #b45309;
    border-radius: 10px;
}
QGroupBox {
    background-color: #131c31;
    border: 1px solid #24324d;
    border-radius: 12px;
    margin-top: 12px;
    padding: 14px 12px 12px 12px;
    font-weight: 700;
    color: #38bdf8;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top right;
    padding: 0 8px;
    right: 12px;
}
QLabel#Muted {
    color: #94a3b8;
    font-size: 12px;
}
QLabel#BigNum {
    font-size: 22px;
    font-weight: 700;
    color: #f8fafc;
}
QLabel#StatusPillOff {
    background-color: #2d1418;
    color: #fca5a5;
    border: 1px solid #991b1b;
    border-radius: 16px;
    padding: 6px 16px;
    font-weight: 700;
}
QLabel#StatusPillBusy {
    background-color: #2e2410;
    color: #fde68a;
    border: 1px solid #b45309;
    border-radius: 16px;
    padding: 6px 16px;
    font-weight: 700;
}
QLabel#StatusPillOn {
    background-color: #0e2e1d;
    color: #86efac;
    border: 1px solid #16a34a;
    border-radius: 16px;
    padding: 6px 16px;
    font-weight: 700;
}
QPushButton {
    background-color: #1f2d47;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 9px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #283a5b;
    border-color: #475569;
}
QPushButton:disabled {
    opacity: 0.55;
    color: #64748b;
}
QPushButton#PowerOff {
    background-color: #16a34a;
    border: 2px solid #22c55e;
    border-radius: 16px;
    color: #ffffff;
    font-size: 17px;
    font-weight: 800;
    padding: 16px 26px;
    min-height: 58px;
}
QPushButton#PowerOff:hover {
    background-color: #15803d;
}
QPushButton#PowerOn {
    background-color: #dc2626;
    border: 2px solid #f87171;
    border-radius: 16px;
    color: #ffffff;
    font-size: 17px;
    font-weight: 800;
    padding: 16px 26px;
    min-height: 58px;
}
QPushButton#PowerOn:hover {
    background-color: #b91c1c;
}
QPushButton#Primary {
    background-color: #0284c7;
    border: 1px solid #38bdf8;
    color: #ffffff;
}
QPushButton#Primary:hover {
    background-color: #0369a1;
}
QPushButton#ProfileBtn {
    background-color: #162238;
    border: 1px solid #2a3954;
    border-radius: 11px;
    padding: 12px 10px;
    text-align: center;
    font-size: 13px;
}
QPushButton#ProfileBtn:checked {
    background-color: #0c3554;
    border: 2px solid #38bdf8;
    color: #7dd3fc;
}
QProgressBar {
    background-color: #090f1d;
    border: 1px solid #24324d;
    border-radius: 7px;
    height: 14px;
    text-align: center;
    font-size: 10px;
    color: #f8fafc;
}
QProgressBar::chunk {
    background-color: #22c55e;
    border-radius: 6px;
}
QLineEdit, QSpinBox, QPlainTextEdit {
    background-color: #090f1d;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #0284c7;
}
QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    border-color: #38bdf8;
}
QPlainTextEdit#LogView {
    font-family: "JetBrains Mono", "Consolas", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: #cbd5e1;
}
QCheckBox {
    spacing: 8px;
    color: #f1f5f9;
}
QScrollArea {
    border: none;
    background: transparent;
}
QStatusBar {
    background-color: #090f1d;
    color: #94a3b8;
    border-top: 1px solid #1e293b;
}
"""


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
                self.done.emit(True, "انجام شد.", res)
        except Exception as exc:
            self.done.emit(False, f"خطا: {exc}", traceback.format_exc())


class MainWindow(QMainWindow):
    def __init__(self, manager: relay_core.RelayManager | None = None, *, auto_connect: bool = False) -> None:
        super().__init__()
        self.manager = manager or relay_core.MANAGER
        self._workers: list[WorkerThread] = []
        self._busy = False
        self._quitting = False
        self._last_log_count = -1

        self.setWindowTitle(f"{APP_TITLE} — اتصال ساده به اینترنت")
        self.setMinimumSize(640, 660)
        self.resize(700, 740)
        if app_paths.ICON_PNG_PATH.exists():
            self.setWindowIcon(QIcon(str(app_paths.ICON_PNG_PATH)))

        self._build_ui()
        self._build_tray()
        self._load_config_into_ui()
        self._refresh_ui()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh_ui)
        self._timer.start()

        # Non-blocking initial quota sync on startup
        QTimer.singleShot(400, self._sync_quota)
        if auto_connect:
            QTimer.singleShot(600, lambda: self._toggle_power(connect_system=True))

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title = QLabel("GAS-Relay")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #f8fafc;")
        sub = QLabel("اتصال ساده و آفلاین از طریق Google Apps Script")
        sub.setObjectName("Muted")
        title_col.addWidget(title)
        title_col.addWidget(sub)
        hdr.addLayout(title_col)
        hdr.addStretch(1)
        root.addLayout(hdr)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_home_tab(), "خانه")
        self.tabs.addTab(self._build_simple_tab(), "تنظیمات ساده")
        self.tabs.addTab(self._build_advanced_tab(), "تنظیمات پیشرفته")
        root.addWidget(self.tabs, 1)

        self.setCentralWidget(central)
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("آماده")

    def _build_home_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)

        # Hero ON/OFF Card
        hero = QFrame()
        hero.setObjectName("Card")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(20, 22, 20, 20)
        hl.setSpacing(12)
        hl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.status_pill = QLabel("●  قطع")
        self.status_pill.setObjectName("StatusPillOff")
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignCenter)

        self.power_btn = QPushButton("روشن کردن (اتصال کل سیستم)")
        self.power_btn.setObjectName("PowerOff")
        self.power_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.power_btn.setMinimumWidth(360)
        self.power_btn.clicked.connect(lambda: self._toggle_power(connect_system=True))
        hl.addWidget(self.power_btn, 0, Qt.AlignmentFlag.AlignCenter)

        self.local_only_btn = QPushButton("فقط شروع سرویس محلی (بدون تغییر پروکسی سیستم)")
        self.local_only_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.local_only_btn.clicked.connect(lambda: self._toggle_power(connect_system=False))
        hl.addWidget(self.local_only_btn, 0, Qt.AlignmentFlag.AlignCenter)

        self.proxy_addr_lbl = QLabel("HTTP: 127.0.0.1:8085   |   SOCKS5: 127.0.0.1:1080")
        self.proxy_addr_lbl.setObjectName("Muted")
        self.proxy_addr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.proxy_addr_lbl.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        hl.addWidget(self.proxy_addr_lbl)

        lay.addWidget(hero)

        # Quota Card
        qcard = QFrame()
        qcard.setObjectName("Card")
        ql = QVBoxLayout(qcard)
        ql.setContentsMargins(18, 14, 18, 14)
        ql.setSpacing(8)

        qtop = QHBoxLayout()
        qtitle = QLabel("سهمیه مصرفی امروز")
        qtitle.setStyleSheet("font-weight: 700; color: #38bdf8;")
        self.sync_btn = QPushButton("همگام‌سازی سهمیه")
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
        ql.addWidget(self.quota_bar)

        self.quota_meta_lbl = QLabel("باقیمانده: --  |  ریست بعدی: --:--")
        self.quota_meta_lbl.setObjectName("Muted")
        ql.addWidget(self.quota_meta_lbl)

        self.accounts_lbl = QLabel("اکانت‌ها: در حال بررسی…")
        self.accounts_lbl.setWordWrap(True)
        self.accounts_lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        ql.addWidget(self.accounts_lbl)

        lay.addWidget(qcard)

        # Profile Selector Card
        pcard = QFrame()
        pcard.setObjectName("Card")
        pl = QVBoxLayout(pcard)
        pl.setContentsMargins(18, 14, 18, 14)
        pl.setSpacing(8)

        ptitle = QLabel("حالت مصرف (پروفایل)")
        ptitle.setStyleSheet("font-weight: 700; color: #38bdf8;")
        pl.addWidget(ptitle)

        prow = QHBoxLayout()
        prow.setSpacing(8)
        self.profile_btns: dict[str, QPushButton] = {}
        profile_meta = [
            ("low_risk", "ریسک کم\n(۸٬۰۰۰ / روز)"),
            ("recommended", "پیشنهادی ★\n(۱۶٬۰۰۰ / روز)"),
            ("max_power", "حداکثر قدرت\n(۲۰٬۰۰۰ / روز)"),
        ]
        for key, text in profile_meta:
            btn = QPushButton(text)
            btn.setObjectName("ProfileBtn")
            btn.setCheckable(True)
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

        # CA Status One-liner
        cacard = QFrame()
        cacard.setObjectName("Card")
        cal = QHBoxLayout(cacard)
        cal.setContentsMargins(16, 10, 16, 10)
        self.ca_status_lbl = QLabel("گواهی امنیتی (HTTPS): در حال بررسی…")
        self.ca_home_btn = QPushButton("نصب گواهی")
        self.ca_home_btn.setObjectName("Primary")
        self.ca_home_btn.clicked.connect(self._install_ca)
        cal.addWidget(self.ca_status_lbl)
        cal.addStretch(1)
        cal.addWidget(self.ca_home_btn)
        lay.addWidget(cacard)

        lay.addStretch(1)
        return page

    def _build_simple_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(12)

        # Guided 3-step setup
        g_setup = QGroupBox("راه‌اندازی سریع در ۳ قدم (فقط یک‌بار)")
        sl = QVBoxLayout(g_setup)
        sl.setSpacing(10)

        step1_lbl = QLabel("۱. کد شخصی‌سازی‌شده گوگل اسکریپت خود را بسازید و کپی کنید:")
        step1_lbl.setWordWrap(True)
        sl.addWidget(step1_lbl)
        s1_btn = QPushButton("ساخت و کپی کد شخصی (Code.generated.gs)")
        s1_btn.setObjectName("Primary")
        s1_btn.clicked.connect(self._generate_and_copy_script)
        sl.addWidget(s1_btn)

        step2_lbl = QLabel(
            "۲. با یک اکانت گوگل فرعی وارد script.google.com شوید، New project بزنید، کد را جایگذاری کنید "
            "و از Deploy → New deployment → Web app گزینه Execute as: Me و Who has access: Anyone را بزنید."
        )
        step2_lbl.setWordWrap(True)
        sl.addWidget(step2_lbl)
        s2_btn = QPushButton("باز کردن script.google.com در مرورگر")
        s2_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://script.google.com/")))
        sl.addWidget(s2_btn)

        step3_lbl = QLabel("۳. شناسه (Deployment ID) یا لینک کامل /exec را اینجا وارد کنید (چند اکانت: هر کدام در یک خط):")
        step3_lbl.setWordWrap(True)
        sl.addWidget(step3_lbl)
        self.simple_ids_edit = QPlainTextEdit()
        self.simple_ids_edit.setPlaceholderText("AKfycb...\nhttps://script.google.com/macros/s/AKfycb.../exec")
        self.simple_ids_edit.setMaximumHeight(92)
        self.simple_ids_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        sl.addWidget(self.simple_ids_edit)

        self.simple_save_btn = QPushButton("ذخیره و تست اتصال اکانت‌ها")
        self.simple_save_btn.setObjectName("Primary")
        self.simple_save_btn.clicked.connect(self._save_simple_and_test)
        sl.addWidget(self.simple_save_btn)

        lay.addWidget(g_setup)

        # Simple Preferences
        g_pref = QGroupBox("تنظیمات روزمره")
        pl = QVBoxLayout(g_pref)
        pl.setSpacing(10)

        self.simple_yt_chk = QCheckBox("باز بودن یوتیوب از طریق رله")
        self.simple_ad_chk = QCheckBox("مسدودسازی تبلیغات و ردیاب‌ها (صرفه‌جویی در سهمیه)")
        self.simple_ir_chk = QCheckBox("عبور مستقیم سایت‌های ایرانی (.ir) بدون مصرف سهمیه")
        pl.addWidget(self.simple_yt_chk)
        pl.addWidget(self.simple_ad_chk)
        pl.addWidget(self.simple_ir_chk)

        save_pref_btn = QPushButton("ذخیره تنظیمات روزمره")
        save_pref_btn.clicked.connect(self._save_simple_prefs)
        pl.addWidget(save_pref_btn)

        lay.addWidget(g_pref)

        # One-click Helpers
        g_help = QGroupBox("ابزارهای کمکی سریع")
        hl = QHBoxLayout(g_help)
        ca_btn = QPushButton("نصب خودکار گواهی امنیتی (CA)")
        ca_btn.clicked.connect(self._install_ca)
        scan_btn = QPushButton("پیدا کردن سریع‌ترین IP گوگل")
        scan_btn.clicked.connect(self._run_scan)
        hl.addWidget(ca_btn)
        hl.addWidget(scan_btn)
        lay.addWidget(g_help)

        lay.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _build_advanced_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(12)

        # Notice Banner
        banner = QFrame()
        banner.setObjectName("WarnBanner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(14, 10, 14, 10)
        b_lbl = QLabel("⚠  کاربران عادی نیازی به تغییر تنظیمات این بخش ندارند.")
        b_lbl.setStyleSheet("color: #fde68a; font-weight: 600;")
        bl.addWidget(b_lbl)
        lay.addWidget(banner)

        # Technical settings form
        g_tech = QGroupBox("پارامترهای فنی")
        form = QFormLayout(g_tech)
        form.setSpacing(8)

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
        self.adv_auth_key = QLineEdit()
        self.adv_auth_key.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.adv_direct_hosts = QLineEdit()
        self.adv_direct_hosts.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        form.addRow("سقف روزانه هر اکانت (daily_cap):", self.adv_daily_cap)
        form.addRow("تعداد اتصالات HTTP/2:", self.adv_h2)
        form.addRow("تعداد parallel_relay:", self.adv_parallel)
        form.addRow("آی‌پی فرانت گوگل (google_ip):", self.adv_google_ip)
        form.addRow("دامنه Front:", self.adv_front_domain)
        form.addRow("پورت HTTP:", self.adv_http_port)
        form.addRow("پورت SOCKS5:", self.adv_socks_port)
        form.addRow("کلید احراز هویت (auth_key):", self.adv_auth_key)
        form.addRow("دامنه‌های مستقیم (با کاما):", self.adv_direct_hosts)

        checks_grid = QGridLayout()
        self.adv_enforce_cap = QCheckBox("اعمال سقف نرم داخل اسکریپت گوگل")
        self.adv_batch = QCheckBox("فعال بودن Batching")
        self.adv_sub_batch = QCheckBox("فعال بودن Sub-Batch")
        self.adv_lan = QCheckBox("اشتراک در شبکه محلی (LAN)")
        checks_grid.addWidget(self.adv_enforce_cap, 0, 0)
        checks_grid.addWidget(self.adv_batch, 0, 1)
        checks_grid.addWidget(self.adv_sub_batch, 1, 0)
        checks_grid.addWidget(self.adv_lan, 1, 1)
        form.addRow(checks_grid)

        lay.addWidget(g_tech)

        adv_btns = QHBoxLayout()
        save_adv = QPushButton("ذخیره تنظیمات پیشرفته")
        save_adv.setObjectName("Primary")
        save_adv.clicked.connect(self._save_advanced)
        new_key_btn = QPushButton("ساخت AUTH_KEY جدید")
        new_key_btn.clicked.connect(self._generate_new_key)
        export_btn = QPushButton("ذخیره فایل Code.generated.gs…")
        export_btn.clicked.connect(self._export_script_file)
        adv_btns.addWidget(save_adv)
        adv_btns.addWidget(new_key_btn)
        adv_btns.addWidget(export_btn)
        lay.addLayout(adv_btns)

        # Live Logs
        g_logs = QGroupBox("لاگ‌های زنده")
        ll = QVBoxLayout(g_logs)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.log_view.setMinimumHeight(180)
        ll.addWidget(self.log_view)

        log_btns = QHBoxLayout()
        copy_log_btn = QPushButton("کپی لاگ")
        copy_log_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.log_view.toPlainText()))
        clear_log_btn = QPushButton("پاک کردن")
        clear_log_btn.clicked.connect(self._clear_logs)
        log_btns.addWidget(copy_log_btn)
        log_btns.addWidget(clear_log_btn)
        log_btns.addStretch(1)
        ll.addLayout(log_btns)
        lay.addWidget(g_logs)

        scroll.setWidget(page)
        return scroll

    def _build_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self)
        if app_paths.ICON_PNG_PATH.exists():
            tray.setIcon(QIcon(str(app_paths.ICON_PNG_PATH)))
        tray.setToolTip(APP_TITLE)

        menu = QMenu()
        self.tray_toggle_act = QAction("روشن کردن (اتصال کل سیستم)", self)
        self.tray_toggle_act.triggered.connect(lambda: self._toggle_power(connect_system=True))
        show_act = QAction("نمایش پنجره", self)
        show_act.triggered.connect(self._show_and_raise)
        quit_act = QAction("خروج کامل", self)
        quit_act.triggered.connect(self._quit_completely)

        menu.addAction(self.tray_toggle_act)
        menu.addAction(show_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray = tray

    # ── Async Worker Helper ───────────────────────────────────────────────────

    def _run_async(self, fn: Callable[[], Any], on_done: Callable[[bool, str], None], busy_msg: str) -> None:
        self._busy = True
        self.power_btn.setEnabled(False)
        self.local_only_btn.setEnabled(False)
        self.sync_btn.setEnabled(False)
        self.status_bar.showMessage(busy_msg)
        self._refresh_ui()

        w = WorkerThread(fn, self)

        def _finish(ok: bool, msg: str, _extra: Any) -> None:
            self._busy = False
            self.power_btn.setEnabled(True)
            self.local_only_btn.setEnabled(True)
            self.sync_btn.setEnabled(True)
            if w in self._workers:
                self._workers.remove(w)
            self.status_bar.showMessage(msg, 8000)
            on_done(ok, msg)
            self._refresh_ui()

        w.done.connect(_finish)
        self._workers.append(w)
        w.start()

    # ── Config & Refresh ──────────────────────────────────────────────────────

    def _load_config_into_ui(self) -> None:
        cfg = sg.load_or_init_config()
        sids = cfg.get("script_ids") or ([cfg.get("script_id", "")] if cfg.get("script_id") else [])
        sids = [s for s in sids if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]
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

    def _refresh_ui(self) -> None:
        st = self.manager.status_payload()
        cfg = st["config"]
        running = bool(st["running"])
        sys_on = bool(st["system_proxy_on"])
        q = st["quota"]
        profiles = st["profiles"]
        active_profile = str(cfg.get("profile", "recommended"))

        # Status pill & main power button
        if self._busy:
            self.status_pill.setText("●  در حال انجام عملیات…")
            self.status_pill.setObjectName("StatusPillBusy")
        elif running and sys_on:
            self.status_pill.setText(f"●  متصل — کل سیستم از پروکسی عبور می‌کند (از {st['started_at']})")
            self.status_pill.setObjectName("StatusPillOn")
            self.power_btn.setText("خاموش کردن (قطع اتصال)")
            self.power_btn.setObjectName("PowerOn")
            self.local_only_btn.setText("سرویس محلی فعال است")
        elif running:
            self.status_pill.setText(f"●  سرویس محلی روشن است (از {st['started_at']})")
            self.status_pill.setObjectName("StatusPillBusy")
            self.power_btn.setText("خاموش کردن (توقف سرویس)")
            self.power_btn.setObjectName("PowerOn")
            self.local_only_btn.setText("اتصال پروکسی کل سیستم")
        else:
            self.status_pill.setText("●  قطع")
            self.status_pill.setObjectName("StatusPillOff")
            self.power_btn.setText("روشن کردن (اتصال کل سیستم)")
            self.power_btn.setObjectName("PowerOff")
            self.local_only_btn.setText("فقط شروع سرویس محلی (بدون تغییر پروکسی سیستم)")

        # Re-polish dynamic objectName styles
        for widget in (self.status_pill, self.power_btn):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

        if self.tray is not None:
            self.tray_toggle_act.setText("خاموش کردن (قطع اتصال)" if running else "روشن کردن (اتصال کل سیستم)")

        self.proxy_addr_lbl.setText(
            f"HTTP: 127.0.0.1:{cfg.get('http_port', 8085)}   |   SOCKS5: 127.0.0.1:{cfg.get('socks5_port', 1080)}"
        )

        # Quota card
        used = int(q["used"])
        limit = int(q["limit"])
        rem = int(q["remaining"])
        pct = float(q["pct"])
        self.quota_num_lbl.setText(f"{used:,} / {limit:,}")
        self.quota_bar.setValue(int(pct))
        chunk_color = "#ef4444" if pct >= 90 else ("#f59e0b" if pct >= 75 else "#22c55e")
        self.quota_bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {chunk_color}; border-radius: 6px; }}")
        reset = q["reset"]
        src_lbl = f"گوگل ({q['last_sync']})" if q["source"] == "google" else "تخمین محلی"
        self.quota_meta_lbl.setText(
            f"باقیمانده: {rem:,}   |   منبع: {src_lbl}   |   ریست بعدی: {reset['next_reset_tehran_time']} تهران ({reset['countdown']})"
        )

        accounts = q.get("accounts") or []
        if accounts:
            chips = []
            for a in accounts:
                if a.get("ok"):
                    chips.append(f"اکانت {a['account']} ({a['id_short']}): ✅ {a['used']:,}/{a['limit']:,}")
                else:
                    chips.append(f"اکانت {a['account']} ({a['id_short']}): ❌ خطا")
            self.accounts_lbl.setText("   |   ".join(chips))
        else:
            sids = cfg.get("script_ids") or ([cfg.get("script_id")] if cfg.get("script_id") else [])
            valid = [s for s in sids if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]
            self.accounts_lbl.setText(f"تعداد اکانت تنظیم‌شده: {len(valid)} (برای بررسی وضعیت روی «همگام‌سازی سهمیه» بزنید)")

        # Profiles
        for k, btn in self.profile_btns.items():
            btn.setChecked(k == active_profile)
        if active_profile in profiles:
            self.profile_desc_lbl.setText(profiles[active_profile].get("description", ""))

        # CA trust status
        ca_ok = bool(st.get("ca_trusted"))
        if ca_ok:
            self.ca_status_lbl.setText("گواهی امنیتی (HTTPS): ✅ آماده و نصب‌شده")
            self.ca_home_btn.setVisible(False)
        else:
            self.ca_status_lbl.setText("گواهی امنیتی (HTTPS): ⚠ هنوز نصب نشده")
            self.ca_home_btn.setVisible(True)

        # Logs (update only when length changes)
        logs = st.get("logs") or []
        if len(logs) != self._last_log_count:
            self._last_log_count = len(logs)
            self.log_view.setPlainText("\n".join(logs))
            sb = self.log_view.verticalScrollBar()
            sb.setValue(sb.maximum())

    # ── Actions ───────────────────────────────────────────────────────────────

    def _toggle_power(self, *, connect_system: bool) -> None:
        if self._busy:
            return
        if self.manager.is_running():
            if not connect_system and not self.manager.system_proxy_on:
                self._run_async(
                    lambda: self.manager.start(connect_system_proxy=True),
                    self._after_action_toast,
                    "در حال اتصال پروکسی کل سیستم…",
                )
            else:
                self._run_async(self.manager.stop, self._after_action_toast, "در حال قطع اتصال…")
        else:
            self._run_async(
                lambda: self.manager.start(connect_system_proxy=connect_system),
                self._after_action_toast,
                "در حال روشن کردن و اتصال… (حدود ۱۰ ثانیه)",
            )

    def _after_action_toast(self, ok: bool, msg: str) -> None:
        if self.tray is not None:
            icon = QSystemTrayIcon.MessageIcon.Information if ok else QSystemTrayIcon.MessageIcon.Warning
            self.tray.showMessage(APP_TITLE, msg, icon, 4000)
        if not ok:
            QMessageBox.warning(self, APP_TITLE, msg)

    def _sync_quota(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.sync_remote_quota, lambda _ok, _msg: None, "در حال همگام‌سازی سهمیه اکانت‌ها…")

    def _select_profile(self, key: str) -> None:
        profiles = sg.load_profiles()
        if key not in profiles:
            return
        cfg = sg.load_or_init_config()
        cfg = sg.apply_profile_to_config(cfg, key, profiles[key])
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self._load_config_into_ui()
        self._refresh_ui()
        self.status_bar.showMessage(f"پروفایل «{profiles[key]['label']}» فعال شد.", 6000)

    def _generate_and_copy_script(self) -> None:
        cfg = sg.load_or_init_config()
        rendered = sg.generate_apps_script(cfg)
        QApplication.clipboard().setText(rendered)
        QMessageBox.information(
            self,
            "کد شخصی ساخته شد",
            f"کد شخصی شما در کلیپ‌بورد کپی شد و در این مسیر ذخیره گردید:\n{sg.GENERATED_PATH}\n\n"
            "اکنون آن را داخل Google Apps Script جایگذاری و Deploy کنید.",
        )

    def _save_simple_and_test(self) -> None:
        ids = relay_core.parse_script_ids(self.simple_ids_edit.toPlainText())
        if not ids:
            QMessageBox.warning(self, "ورودی خالی", "لطفاً حداقل یک Deployment ID یا لینک /exec وارد کنید.")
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
        self._run_async(self.manager.sync_remote_quota, self._after_action_toast, "در حال تست اتصال اکانت‌ها…")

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
        self.status_bar.showMessage("تنظیمات روزمره ذخیره شد.", 5000)

    def _install_ca(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.install_ca_interactive, self._after_action_toast, "در حال نصب گواهی امنیتی (CA)…")

    def _run_scan(self) -> None:
        if self._busy:
            return
        self._run_async(
            lambda: self.manager.run_ip_scan(apply_best=True),
            lambda ok, msg: (self._load_config_into_ui(), self._after_action_toast(ok, msg)),
            "در حال پیدا کردن سریع‌ترین IP گوگل…",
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
        self.status_bar.showMessage("تنظیمات پیشرفته ذخیره شد و Code.generated.gs به‌روز گردید.", 6000)

    def _generate_new_key(self) -> None:
        ans = QMessageBox.question(
            self,
            "ساخت کلید جدید",
            "اگر AUTH_KEY را عوض کنید باید فایل Code.generated.gs جدید را دوباره روی همه اکانت‌های گوگل Deploy کنید.\nادامه می‌دهید؟",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        cfg = sg.load_or_init_config()
        cfg["auth_key"] = secrets.token_urlsafe(32)
        sg.save_config(cfg)
        sg.generate_apps_script(cfg)
        self._load_config_into_ui()
        self.status_bar.showMessage("کلید جدید ساخته شد و Code.generated.gs به‌روز گردید.", 6000)

    def _export_script_file(self) -> None:
        cfg = sg.load_or_init_config()
        rendered = sg.generate_apps_script(cfg)
        dest, _ = QFileDialog.getSaveFileName(self, "ذخیره اسکریپت گوگل", "Code.generated.gs", "Apps Script (*.gs);;All Files (*)")
        if dest:
            with open(dest, "w", encoding="utf-8") as f:
                f.write(rendered)
            self.status_bar.showMessage(f"ذخیره شد: {dest}", 5000)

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
        if not self._quitting and self.tray is not None and self.manager.is_running():
            self.hide()
            self.tray.showMessage(
                APP_TITLE,
                "برنامه در پس‌زمینه (System Tray) فعال ماند. برای خروج کامل از منوی آیکون گزینه «خروج کامل» را بزنید.",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
            event.ignore()
            return
        if self.manager.is_running() or self.manager.system_proxy_on:
            self.manager.stop()
        if self.tray is not None:
            self.tray.hide()
        event.accept()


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


def main() -> None:
    auto_connect = "--auto-connect" in sys.argv
    sg.load_or_init_config()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyleSheet(APP_QSS)
    app.setQuitOnLastWindowClosed(False)

    # Prefer Vazirmatn when installed, else clean system sans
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
