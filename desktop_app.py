#!/usr/bin/env python3
"""Native Qt6 Desktop Application for GAS-Relay-Kit (Simple VPN-style UX for Linux & Windows)."""

from __future__ import annotations

import atexit
import os
import secrets
import signal
import sys
import traceback
from typing import Any, Callable

# ── Single-executable worker dispatch (PyInstaller frozen binary) ─────────────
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

# Notice: background-color is intentionally scoped ONLY to QMainWindow and #RootPage,
# and QLabel / QCheckBox are explicitly transparent so no dark rectangles appear inside cards.
APP_QSS = """
QMainWindow, QWidget#RootPage, QWidget#ScrollContent {
    background-color: #0b1120;
    color: #f1f5f9;
}
QLabel, QCheckBox {
    background: transparent;
    color: #f1f5f9;
}
QLabel#Muted {
    color: #94a3b8;
    font-size: 12px;
}
QLabel#CardTitle {
    color: #38bdf8;
    font-size: 13px;
    font-weight: 700;
}
QLabel#AppTitle {
    color: #f8fafc;
    font-size: 20px;
    font-weight: 800;
}
QLabel#VersionPill {
    background-color: #1e293b;
    color: #94a3b8;
    border: 1px solid #334155;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#BigNum {
    font-size: 23px;
    font-weight: 800;
    color: #f8fafc;
}
QLabel#StepBadge {
    background-color: #0284c7;
    color: #ffffff;
    border-radius: 12px;
    font-weight: 800;
    font-size: 12px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}
QLabel#StatusPillOff {
    background-color: #2d1418;
    color: #fca5a5;
    border: 1px solid #991b1b;
    border-radius: 17px;
    padding: 6px 18px;
    font-weight: 700;
    font-size: 13px;
}
QLabel#StatusPillBusy {
    background-color: #2e2410;
    color: #fde68a;
    border: 1px solid #b45309;
    border-radius: 17px;
    padding: 6px 18px;
    font-weight: 700;
    font-size: 13px;
}
QLabel#StatusPillOn {
    background-color: #0e2e1d;
    color: #86efac;
    border: 1px solid #16a34a;
    border-radius: 17px;
    padding: 6px 18px;
    font-weight: 700;
    font-size: 13px;
}
QFrame#Card {
    background-color: #131c31;
    border: 1px solid #24324d;
    border-radius: 16px;
}
QFrame#AlertBanner {
    background-color: #2d1f0e;
    border: 1px solid #d97706;
    border-radius: 12px;
}
QFrame#AlertBannerDanger {
    background-color: #2f1419;
    border: 1px solid #dc2626;
    border-radius: 12px;
}
QFrame#WarnBanner {
    background-color: #2a1f10;
    border: 1px solid #b45309;
    border-radius: 12px;
}
QGroupBox {
    background-color: #131c31;
    border: 1px solid #24324d;
    border-radius: 14px;
    margin-top: 14px;
    padding: 16px 14px 14px 14px;
    font-weight: 700;
    color: #38bdf8;
    font-size: 13px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top right;
    padding: 0 8px;
    right: 14px;
    background-color: #0b1120;
    border-radius: 4px;
}
QTabWidget::pane {
    border: 1px solid #24324d;
    border-radius: 14px;
    background-color: #0b1120;
    top: -1px;
}
QTabBar::tab {
    background-color: #131c31;
    color: #94a3b8;
    border: 1px solid #24324d;
    padding: 10px 22px;
    margin-left: 6px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    font-weight: 700;
    font-size: 13px;
    min-height: 20px;
}
QTabBar::tab:selected {
    background-color: #1a2944;
    color: #38bdf8;
    border-bottom: 2px solid #38bdf8;
}
QPushButton {
    background-color: #1e2c45;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 8px 16px;
    font-weight: 600;
    font-size: 13px;
    min-height: 22px;
}
QPushButton:hover {
    background-color: #283a5b;
    border-color: #475569;
}
QPushButton:disabled {
    color: #64748b;
    background-color: #141d2e;
    border-color: #1f2937;
}
QPushButton#PowerOff {
    background-color: #16a34a;
    border: 2px solid #4ade80;
    border-radius: 32px;
    color: #ffffff;
    font-size: 18px;
    font-weight: 800;
    padding: 14px 36px;
}
QPushButton#PowerOff:hover {
    background-color: #15803d;
}
QPushButton#PowerOn {
    background-color: #dc2626;
    border: 2px solid #fca5a5;
    border-radius: 32px;
    color: #ffffff;
    font-size: 18px;
    font-weight: 800;
    padding: 14px 36px;
}
QPushButton#PowerOn:hover {
    background-color: #b91c1c;
}
QPushButton#PowerBusy {
    background-color: #b45309;
    border: 2px solid #fde68a;
    border-radius: 32px;
    color: #ffffff;
    font-size: 17px;
    font-weight: 800;
    padding: 14px 36px;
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
    background-color: #17233a;
    border: 1px solid #2b3b59;
    border-radius: 12px;
    padding: 10px 8px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#ProfileBtn:hover {
    border-color: #475569;
    background-color: #1e2e4a;
}
QPushButton#ProfileBtn:checked {
    background-color: #0c3554;
    border: 2px solid #38bdf8;
    color: #e0f2fe;
}
QPushButton#Ghost {
    background-color: #17233a;
    border: 1px solid #334155;
    color: #cbd5e1;
    padding: 6px 12px;
    font-size: 12px;
}
QProgressBar {
    background-color: #090f1d;
    border: 1px solid #24324d;
    border-radius: 7px;
    min-height: 14px;
    max-height: 14px;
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
    border-radius: 9px;
    padding: 8px 10px;
    selection-background-color: #0284c7;
    min-height: 20px;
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
    font-size: 13px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: #334155;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #475569;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QStatusBar {
    background-color: #090f1d;
    color: #94a3b8;
    border-top: 1px solid #1e293b;
    font-size: 12px;
}
"""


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
        self._alert_action: Callable[[], None] | None = None

        self.setWindowTitle(f"{APP_TITLE} — اتصال ساده به اینترنت")
        self.setMinimumSize(680, 740)
        self.resize(740, 810)
        if app_paths.ICON_PNG_PATH.exists():
            self.setWindowIcon(QIcon(str(app_paths.ICON_PNG_PATH)))

        # Auto-clean stale OS proxy left behind by a previous crash
        stale_notice = relay_core.cleanup_stale_system_proxy()

        self._build_ui()
        self._build_tray()
        self._load_config_into_ui()
        self._refresh_ui()

        if stale_notice:
            self.status_bar.showMessage(stale_notice, 10000)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh_ui)
        self._timer.start()

        # Non-blocking initial quota sync on startup
        QTimer.singleShot(450, self._sync_quota)
        if auto_connect:
            QTimer.singleShot(700, lambda: self._toggle_power(connect_system=True))

    # ── UI Construction ───────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("RootPage")
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 10)
        root.setSpacing(12)

        # Clean Header
        hdr = QHBoxLayout()
        hdr.setSpacing(10)

        if app_paths.ICON_PNG_PATH.exists():
            icon_lbl = QLabel()
            pix = QPixmap(str(app_paths.ICON_PNG_PATH)).scaled(
                QSize(38, 38),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
            hdr.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        t_row = QHBoxLayout()
        t_row.setSpacing(8)
        title = QLabel("GAS-Relay")
        title.setObjectName("AppTitle")
        ver = QLabel(f"نسخه {APP_VERSION}")
        ver.setObjectName("VersionPill")
        t_row.addWidget(title)
        t_row.addWidget(ver)
        t_row.addStretch(1)
        sub = QLabel("اتصال ساده و آفلاین — بدون نیاز به تنظیمات پیچیده")
        sub.setObjectName("Muted")
        title_col.addLayout(t_row)
        title_col.addWidget(sub)
        hdr.addLayout(title_col)

        hdr.addStretch(1)

        self.doctor_btn = QPushButton("تست و رفع مشکل")
        self.doctor_btn.setObjectName("Ghost")
        self.doctor_btn.setMinimumHeight(34)
        self.doctor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.doctor_btn.clicked.connect(self._run_doctor)
        hdr.addWidget(self.doctor_btn)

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

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        content.setObjectName("ScrollContent")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _build_home_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)

        # Smart Conditional Alert Banner (hidden when everything is healthy)
        self.alert_banner = QFrame()
        self.alert_banner.setObjectName("AlertBanner")
        al = QHBoxLayout(self.alert_banner)
        al.setContentsMargins(14, 10, 14, 10)
        al.setSpacing(10)
        self.alert_lbl = QLabel("")
        self.alert_lbl.setWordWrap(True)
        self.alert_lbl.setStyleSheet("color: #fde68a; font-size: 12px; font-weight: 600;")
        self.alert_btn = QPushButton("رفع مشکل")
        self.alert_btn.setObjectName("Primary")
        self.alert_btn.setMinimumHeight(32)
        self.alert_btn.clicked.connect(self._on_alert_clicked)
        al.addWidget(self.alert_lbl, 1)
        al.addWidget(self.alert_btn)
        self.alert_banner.setVisible(False)
        lay.addWidget(self.alert_banner)

        # Hero Connection Card (clean vertical stack — zero overlap!)
        hero = QFrame()
        hero.setObjectName("Card")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(20, 18, 20, 18)
        hl.setSpacing(12)

        pill_row = QHBoxLayout()
        pill_row.addStretch(1)
        self.status_pill = QLabel("●  قطع")
        self.status_pill.setObjectName("StatusPillOff")
        self.status_pill.setMinimumHeight(34)
        self.status_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pill_row.addWidget(self.status_pill)
        pill_row.addStretch(1)
        hl.addLayout(pill_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.power_btn = QPushButton("روشن کردن اینترنت")
        self.power_btn.setObjectName("PowerOff")
        self.power_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.power_btn.setMinimumSize(300, 64)
        self.power_btn.clicked.connect(lambda: self._toggle_power(connect_system=True))
        btn_row.addWidget(self.power_btn)
        btn_row.addStretch(1)
        hl.addLayout(btn_row)

        self.hero_sub_lbl = QLabel("با یک کلیک همه مرورگرها و برنامه‌ها به اینترنت آزاد وصل می‌شوند.")
        self.hero_sub_lbl.setObjectName("Muted")
        self.hero_sub_lbl.setWordWrap(True)
        self.hero_sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self.hero_sub_lbl)

        lay.addWidget(hero)

        # Mode / Profile Card
        pcard = QFrame()
        pcard.setObjectName("Card")
        pl = QVBoxLayout(pcard)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.setSpacing(8)

        ptitle = QLabel("حالت مصرف")
        ptitle.setObjectName("CardTitle")
        pl.addWidget(ptitle)

        prow = QHBoxLayout()
        prow.setSpacing(10)
        self.profile_btns: dict[str, QPushButton] = {}
        profile_labels = [
            ("low_risk", "مصرف کم\n۸٬۰۰۰ / روز"),
            ("recommended", "پیشنهادی ★\n۱۶٬۰۰۰ / روز"),
            ("max_power", "حداکثر قدرت\n۲۰٬۰۰۰ / روز"),
        ]
        for key, text in profile_labels:
            btn = QPushButton(text)
            btn.setObjectName("ProfileBtn")
            btn.setCheckable(True)
            btn.setMinimumHeight(64)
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

        # Daily Quota Card
        qcard = QFrame()
        qcard.setObjectName("Card")
        ql = QVBoxLayout(qcard)
        ql.setContentsMargins(16, 12, 16, 12)
        ql.setSpacing(7)

        qtop = QHBoxLayout()
        qtitle = QLabel("سهمیه امروز")
        qtitle.setObjectName("CardTitle")
        self.sync_btn = QPushButton("به‌روزرسانی")
        self.sync_btn.setObjectName("Ghost")
        self.sync_btn.setMinimumHeight(32)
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
        ql.addWidget(self.quota_bar)

        self.quota_meta_lbl = QLabel("باقیمانده: --  |  ریست بعدی: --:--")
        self.quota_meta_lbl.setObjectName("Muted")
        self.quota_meta_lbl.setWordWrap(True)
        ql.addWidget(self.quota_meta_lbl)

        self.accounts_lbl = QLabel("در حال بررسی وضعیت اکانت‌ها…")
        self.accounts_lbl.setWordWrap(True)
        self.accounts_lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        ql.addWidget(self.accounts_lbl)

        lay.addWidget(qcard)

        # Clean Security Status Line
        cacard = QFrame()
        cacard.setObjectName("Card")
        cal = QHBoxLayout(cacard)
        cal.setContentsMargins(16, 12, 16, 12)
        self.ca_status_lbl = QLabel("گواهی امنیتی (HTTPS): در حال بررسی…")
        self.ca_home_btn = QPushButton("نصب خودکار")
        self.ca_home_btn.setObjectName("Primary")
        self.ca_home_btn.setMinimumHeight(32)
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

    def _build_simple_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        g_setup = QGroupBox("راه‌اندازی سریع در ۳ قدم (فقط یک‌بار)")
        sl = QVBoxLayout(g_setup)
        sl.setSpacing(12)

        sl.addLayout(self._step_row("۱", "کد شخصی گوگل اسکریپت خودتان را بسازید و خودکار در کلیپ‌بورد کپی کنید:"))
        s1_btn = QPushButton("ساخت و کپی کد شخصی (Code.generated.gs)")
        s1_btn.setObjectName("Primary")
        s1_btn.setMinimumHeight(38)
        s1_btn.clicked.connect(self._generate_and_copy_script)
        sl.addWidget(s1_btn)

        sl.addLayout(self._step_row(
            "۲",
            "با یک اکانت گوگل فرعی وارد سایت زیر شوید، New project بزنید، کد را جایگذاری کنید "
            "و از Deploy → New deployment → Web app دو گزینه Execute as: Me و Who has access: Anyone را انتخاب کنید.",
        ))
        s2_btn = QPushButton("باز کردن script.google.com در مرورگر")
        s2_btn.setMinimumHeight(36)
        s2_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://script.google.com/")))
        sl.addWidget(s2_btn)

        sl.addLayout(self._step_row(
            "۳",
            "شناسه Deployment ID یا لینک کامل /exec را اینجا بگذارید (اگر چند اکانت دارید، هر کدام در یک خط):",
        ))
        self.simple_ids_edit = QPlainTextEdit()
        self.simple_ids_edit.setPlaceholderText("AKfycb...\nhttps://script.google.com/macros/s/AKfycb.../exec")
        self.simple_ids_edit.setMinimumHeight(94)
        self.simple_ids_edit.setMaximumHeight(120)
        self.simple_ids_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        sl.addWidget(self.simple_ids_edit)

        self.simple_save_btn = QPushButton("ذخیره و تست خودکار اکانت‌ها")
        self.simple_save_btn.setObjectName("Primary")
        self.simple_save_btn.setMinimumHeight(40)
        self.simple_save_btn.clicked.connect(self._save_simple_and_test)
        sl.addWidget(self.simple_save_btn)

        lay.addWidget(g_setup)

        g_pref = QGroupBox("تنظیمات روزمره")
        pl = QVBoxLayout(g_pref)
        pl.setSpacing(12)

        self.simple_yt_chk = QCheckBox("باز بودن یوتیوب از طریق رله")
        self.simple_ad_chk = QCheckBox("مسدودسازی تبلیغات و ردیاب‌ها (صرفه‌جویی در سهمیه)")
        self.simple_ir_chk = QCheckBox("عبور مستقیم سایت‌های ایرانی (.ir) بدون مصرف سهمیه")
        pl.addWidget(self.simple_yt_chk)
        pl.addWidget(self.simple_ad_chk)
        pl.addWidget(self.simple_ir_chk)

        save_pref_btn = QPushButton("ذخیره و اعمال تنظیمات")
        save_pref_btn.setMinimumHeight(38)
        save_pref_btn.clicked.connect(self._save_simple_prefs)
        pl.addWidget(save_pref_btn)

        lay.addWidget(g_pref)

        g_help = QGroupBox("ابزارهای کمکی")
        hl = QHBoxLayout(g_help)
        hl.setSpacing(10)
        self.simple_ca_btn = QPushButton("نصب گواهی امنیتی (HTTPS)")
        self.simple_ca_btn.setMinimumHeight(38)
        self.simple_ca_btn.clicked.connect(self._install_ca)
        scan_btn = QPushButton("یافتن سریع‌ترین IP گوگل")
        scan_btn.setMinimumHeight(38)
        scan_btn.clicked.connect(self._run_scan)
        hl.addWidget(self.simple_ca_btn)
        hl.addWidget(scan_btn)
        lay.addWidget(g_help)

        g_hiddify = QGroupBox("اتصال به Hiddify (حالت VPN کل دستگاه / TUN)")
        hfl = QVBoxLayout(g_hiddify)
        hfl.setSpacing(8)
        hf_info = QLabel(
            "برای اینکه تمام برنامه‌ها و ترمینال (حتی آن‌هایی که پروکسی سیستم را نمی‌خوانند) از GAS-Relay رد شوند:\n"
            "۱. ابتدا داخل همین برنامه دکمه «روشن» (یا شروع فقط سرویس محلی) را بزنید.\n"
            "۲. روی «افزودن خودکار به Hiddify» بزنید (یا لینک SOCKS5 را کپی کرده و داخل Hiddify از + → Add from Clipboard اضافه کنید).\n"
            "۳. در Hiddify حالت Service Mode را روی VPN / TUN بگذارید و متصل شوید.\n"
            "نکته: آدرس زیر فقط پروکسی محلی است؛ آن را به‌عنوان لینک اشتراک (Subscription) وارد نکنید."
        )
        hf_info.setWordWrap(True)
        hf_info.setObjectName("Muted")
        hfl.addWidget(hf_info)

        hf_addr = QLabel("HTTP: 127.0.0.1:8085   |   SOCKS5: 127.0.0.1:1080")
        hf_addr.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        hf_addr.setStyleSheet("font-family: monospace; color: #7dd3fc; padding: 4px 0;")
        self.hiddify_addr_lbl = hf_addr
        hfl.addWidget(hf_addr)

        hf_row = QHBoxLayout()
        hf_row.setSpacing(8)
        btn_hf_auto = QPushButton("افزودن خودکار به Hiddify")
        btn_hf_auto.setObjectName("Primary")
        btn_hf_auto.setMinimumHeight(38)
        btn_hf_auto.clicked.connect(self._add_to_hiddify)
        btn_hf_socks = QPushButton("کپی لینک SOCKS5")
        btn_hf_socks.setMinimumHeight(38)
        btn_hf_socks.clicked.connect(lambda: self._copy_proxy_uri("socks"))
        btn_hf_http = QPushButton("کپی لینک HTTP")
        btn_hf_http.setMinimumHeight(38)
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
        lay.setSpacing(14)

        banner = QFrame()
        banner.setObjectName("WarnBanner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(14, 10, 14, 10)
        b_lbl = QLabel("⚠  کاربران عادی نیازی به تغییر تنظیمات این بخش ندارند.")
        b_lbl.setStyleSheet("color: #fde68a; font-weight: 700; font-size: 12px;")
        bl.addWidget(b_lbl)
        lay.addWidget(banner)

        # Local-only control moved cleanly here (with copyable Hiddify proxy links)
        g_local = QGroupBox("حالت دستی (بدون تغییر پروکسی سیستم)")
        loc_v = QVBoxLayout(g_local)
        loc_v.setSpacing(10)

        loc_top = QHBoxLayout()
        self.adv_ports_lbl = QLabel("HTTP: 127.0.0.1:8085  |  SOCKS5: 127.0.0.1:1080")
        self.adv_ports_lbl.setObjectName("Muted")
        self.adv_ports_lbl.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.local_only_btn = QPushButton("شروع فقط سرویس محلی")
        self.local_only_btn.setMinimumHeight(34)
        self.local_only_btn.clicked.connect(lambda: self._toggle_power(connect_system=False))
        loc_top.addWidget(self.adv_ports_lbl, 1)
        loc_top.addWidget(self.local_only_btn)
        loc_v.addLayout(loc_top)

        socks_row = QHBoxLayout()
        socks_row.setSpacing(6)
        self.local_socks_edit = QLineEdit("socks://127.0.0.1:1080#GAS-Relay-SOCKS5")
        self.local_socks_edit.setReadOnly(True)
        self.local_socks_edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        btn_copy_socks = QPushButton("کپی SOCKS5")
        btn_copy_socks.setObjectName("Ghost")
        btn_copy_socks.setMinimumHeight(34)
        btn_copy_socks.clicked.connect(lambda: self._copy_proxy_uri("socks"))
        btn_adv_hf = QPushButton("افزودن به Hiddify")
        btn_adv_hf.setObjectName("Primary")
        btn_adv_hf.setMinimumHeight(34)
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
        btn_copy_http = QPushButton("کپی HTTP")
        btn_copy_http.setObjectName("Ghost")
        btn_copy_http.setMinimumHeight(34)
        btn_copy_http.clicked.connect(lambda: self._copy_proxy_uri("http"))
        http_row.addWidget(self.local_http_edit, 1)
        http_row.addWidget(btn_copy_http)
        loc_v.addLayout(http_row)

        lay.addWidget(g_local)

        g_tech = QGroupBox("پارامترهای فنی")
        form = QFormLayout(g_tech)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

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

        # Masked auth_key with Show/Hide toggle
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.adv_auth_key = QLineEdit()
        self.adv_auth_key.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.adv_auth_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.adv_key_toggle = QPushButton("نمایش")
        self.adv_key_toggle.setObjectName("Ghost")
        self.adv_key_toggle.setCheckable(True)
        self.adv_key_toggle.setMinimumHeight(34)
        self.adv_key_toggle.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.adv_auth_key, 1)
        key_row.addWidget(self.adv_key_toggle)

        form.addRow("سقف روزانه هر اکانت:", self.adv_daily_cap)
        form.addRow("اتصالات همزمان HTTP/2:", self.adv_h2)
        form.addRow("مقدار parallel_relay:", self.adv_parallel)
        form.addRow("آی‌پی فرانت گوگل:", self.adv_google_ip)
        form.addRow("دامنه Front:", self.adv_front_domain)
        form.addRow("پورت HTTP:", self.adv_http_port)
        form.addRow("پورت SOCKS5:", self.adv_socks_port)
        form.addRow("کلید امنیتی (auth_key):", key_row)
        form.addRow("دامنه‌های مستقیم (با کاما):", self.adv_direct_hosts)

        checks_grid = QGridLayout()
        checks_grid.setVerticalSpacing(8)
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
        adv_btns.setSpacing(8)
        save_adv = QPushButton("ذخیره تنظیمات پیشرفته")
        save_adv.setObjectName("Primary")
        save_adv.setMinimumHeight(38)
        save_adv.clicked.connect(self._save_advanced)
        new_key_btn = QPushButton("ساخت کلید جدید")
        new_key_btn.setMinimumHeight(38)
        new_key_btn.clicked.connect(self._generate_new_key)
        export_btn = QPushButton("ذخیره فایل .gs…")
        export_btn.setMinimumHeight(38)
        export_btn.clicked.connect(self._export_script_file)
        adv_btns.addWidget(save_adv)
        adv_btns.addWidget(new_key_btn)
        adv_btns.addWidget(export_btn)
        lay.addLayout(adv_btns)

        g_logs = QGroupBox("لاگ‌های زنده")
        ll = QVBoxLayout(g_logs)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.log_view.setMinimumHeight(190)
        ll.addWidget(self.log_view)

        log_btns = QHBoxLayout()
        copy_log_btn = QPushButton("کپی لاگ")
        copy_log_btn.setMinimumHeight(32)
        copy_log_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.log_view.toPlainText()))
        clear_log_btn = QPushButton("پاک کردن")
        clear_log_btn.setMinimumHeight(32)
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

        menu = QMenu()
        self.tray_toggle_act = QAction("روشن کردن اینترنت", self)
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

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _toggle_key_visibility(self, checked: bool) -> None:
        self.adv_auth_key.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)
        self.adv_key_toggle.setText("مخفی" if checked else "نمایش")

    def _on_alert_clicked(self) -> None:
        if self._alert_action is not None:
            self._alert_action()

    def _run_async(self, fn: Callable[[], Any], on_done: Callable[[bool, str], None], busy_msg: str) -> None:
        self._busy = True
        self.power_btn.setEnabled(False)
        self.local_only_btn.setEnabled(False)
        self.sync_btn.setEnabled(False)
        self.doctor_btn.setEnabled(False)
        self.status_bar.showMessage(busy_msg)
        self._refresh_ui()

        w = WorkerThread(fn, self)

        def _finish(ok: bool, msg: str, _extra: Any) -> None:
            self._busy = False
            self.power_btn.setEnabled(True)
            self.local_only_btn.setEnabled(True)
            self.sync_btn.setEnabled(True)
            self.doctor_btn.setEnabled(True)
            if w in self._workers:
                self._workers.remove(w)
            self.status_bar.showMessage(msg.splitlines()[0], 9000)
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
            self.alert_lbl.setText("هنوز هیچ اکانت گوگلی تنظیم نشده است. با راه‌اندازی ۳ مرحله‌ای شروع کنید.")
            self.alert_btn.setText("شروع راه‌اندازی")
            self._alert_action = lambda: self.tabs.setCurrentIndex(1)
            self.alert_banner.setVisible(True)
        elif last_err:
            self.alert_banner.setObjectName("AlertBannerDanger")
            self.alert_lbl.setText(str(last_err))
            self.alert_btn.setText("بررسی و رفع مشکل")
            self._alert_action = self._run_doctor
            self.alert_banner.setVisible(True)
        elif bad_acc:
            self.alert_banner.setObjectName("AlertBannerDanger")
            self.alert_lbl.setText(f"اکانت {bad_acc['account']}: {bad_acc.get('error', 'نیاز به بررسی')}")
            self.alert_btn.setText("بررسی و رفع مشکل")
            self._alert_action = self._run_doctor
            self.alert_banner.setVisible(True)
        elif not ca_ok:
            self.alert_banner.setObjectName("AlertBanner")
            self.alert_lbl.setText("برای باز شدن سایت‌های امن (تلگرام/یوتیوب) بدون خطا، گواهی امنیتی را یک‌بار نصب کنید.")
            self.alert_btn.setText("نصب خودکار")
            self._alert_action = self._install_ca
            self.alert_banner.setVisible(True)
        elif float(q["pct"]) >= 85.0:
            self.alert_banner.setObjectName("AlertBanner")
            self.alert_lbl.setText(
                f"سهمیه امروز به {q['pct']}% رسیده است. ریست بعدی: {q['reset']['next_reset_tehran_time']} تهران."
            )
            self.alert_btn.setText("رفتن به مصرف کم")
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
        profiles = st["profiles"]
        active_profile = str(cfg.get("profile", "recommended"))
        dur = _fmt_duration(int(st.get("connected_seconds", 0)))

        # Status pill & giant power button
        if self._busy:
            self.status_pill.setText("●  در حال انجام عملیات…")
            self.status_pill.setObjectName("StatusPillBusy")
            self.power_btn.setText("لطفاً صبر کنید…")
            self.power_btn.setObjectName("PowerBusy")
            self.hero_sub_lbl.setText("در حال بررسی مسیر امن و آماده کردن اتصال…")
        elif running and sys_on:
            self.status_pill.setText("●  متصل و امن")
            self.status_pill.setObjectName("StatusPillOn")
            self.power_btn.setText("خاموش کردن")
            self.power_btn.setObjectName("PowerOn")
            self.hero_sub_lbl.setText(f"مدت اتصال: {dur}  |  همه مرورگرها و برنامه‌ها از مسیر امن عبور می‌کنند.")
            self.local_only_btn.setText("توقف سرویس محلی")
        elif running:
            self.status_pill.setText("●  سرویس محلی روشن")
            self.status_pill.setObjectName("StatusPillBusy")
            self.power_btn.setText("خاموش کردن")
            self.power_btn.setObjectName("PowerOn")
            self.hero_sub_lbl.setText(
                f"مدت اجرا: {dur}  |  پورت محلی آماده است (تنظیمات سیستم تغییر نکرده)."
            )
            self.local_only_btn.setText("توقف سرویس محلی")
        else:
            self.status_pill.setText("●  قطع")
            self.status_pill.setObjectName("StatusPillOff")
            self.power_btn.setText("روشن کردن اینترنت")
            self.power_btn.setObjectName("PowerOff")
            self.hero_sub_lbl.setText("با یک کلیک همه مرورگرها و برنامه‌ها به اینترنت آزاد وصل می‌شوند.")
            self.local_only_btn.setText("شروع فقط سرویس محلی")

        for w in (self.status_pill, self.power_btn):
            w.style().unpolish(w)
            w.style().polish(w)

        if self.tray is not None:
            self.tray_toggle_act.setText("خاموش کردن اینترنت" if running else "روشن کردن اینترنت")

        # Active ports & copyable Hiddify proxy links
        http_port = int(st["active_http_port"])
        socks_port = int(st["active_socks_port"])
        ports_text = f"HTTP: 127.0.0.1:{http_port}  |  SOCKS5: 127.0.0.1:{socks_port}"
        self.adv_ports_lbl.setText(ports_text)
        if hasattr(self, "hiddify_addr_lbl"):
            self.hiddify_addr_lbl.setText(ports_text)
        if hasattr(self, "local_socks_edit"):
            self.local_socks_edit.setText(f"socks://127.0.0.1:{socks_port}#GAS-Relay-SOCKS5")
        if hasattr(self, "local_http_edit"):
            self.local_http_edit.setText(f"http://127.0.0.1:{http_port}#GAS-Relay-HTTP")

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
            f"باقیمانده: {rem:,}  |  منبع: {src_lbl}  |  ریست بعدی: {reset['next_reset_tehran_time']} تهران ({reset['countdown']})"
        )

        accounts = q.get("accounts") or []
        if accounts:
            chips = [
                f"اکانت {a['account']}: ✅ {a['used']:,}" if a.get("ok") else f"اکانت {a['account']}: ❌"
                for a in accounts
            ]
            self.accounts_lbl.setText("   •   ".join(chips))
        else:
            n_ids = len(relay_core.get_valid_script_ids(cfg))
            self.accounts_lbl.setText(
                f"{n_ids} اکانت ثبت شده (برای مشاهده مصرف واقعی روی «به‌روزرسانی» بزنید)."
                if n_ids else "هنوز اکانتی ثبت نشده است."
            )

        # Profiles
        for k, btn in self.profile_btns.items():
            btn.setChecked(k == active_profile)
        if active_profile in profiles:
            self.profile_desc_lbl.setText(profiles[active_profile].get("description", ""))

        # CA trust status
        ca_ok = bool(st.get("ca_trusted"))
        if ca_ok:
            self.ca_status_lbl.setText("گواهی امنیتی (HTTPS): ✅ نصب و آماده")
            self.ca_home_btn.setVisible(False)
            self.simple_ca_btn.setText("گواهی امنیتی نصب است ✅")
        else:
            self.ca_status_lbl.setText("گواهی امنیتی (HTTPS): ⚠ هنوز نصب نشده")
            self.ca_home_btn.setVisible(True)
            self.simple_ca_btn.setText("نصب گواهی امنیتی (HTTPS)")

        self._update_smart_alert(st)

        # Logs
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
            self._run_async(self.manager.stop, self._after_action_toast, "در حال قطع اتصال…")
            return

        # If no account configured yet, guide user directly to Simple Settings
        if not relay_core.get_valid_script_ids(sg.load_or_init_config()):
            self.tabs.setCurrentIndex(1)
            QMessageBox.information(
                self,
                "نیاز به راه‌اندازی اولیه",
                "برای اولین اتصال فقط یک‌بار مراحل ۱ تا ۳ را در همین صفحه «تنظیمات ساده» انجام دهید.",
            )
            return

        # On Linux, if CA cert is missing and user connects system-wide, offer 1-click install first
        if connect_system and sys.platform.startswith("linux") and not relay_core.is_ca_installed():
            ans = QMessageBox.question(
                self,
                "نصب گواهی امنیتی",
                "برای اینکه سایت‌های امن (مثل تلگرام و یوتیوب) بدون خطا باز شوند، بهتر است گواهی امنیتی همین الان نصب شود.\n"
                "آیا می‌خواهید الان به‌صورت خودکار نصب شود؟",
            )
            if ans == QMessageBox.StandardButton.Yes:
                self._run_async(
                    lambda: self._install_ca_then_connect(connect_system),
                    self._after_action_toast,
                    "در حال نصب گواهی امنیتی و اتصال…",
                )
                return

        self._run_async(
            lambda: self.manager.start(connect_system_proxy=connect_system),
            self._after_action_toast,
            "در حال برقراری و تست اتصال امن…",
        )

    def _install_ca_then_connect(self, connect_system: bool) -> tuple[bool, str]:
        self.manager.install_ca_interactive()
        return self.manager.start(connect_system_proxy=connect_system)

    def _after_action_toast(self, ok: bool, msg: str) -> None:
        if self.tray is not None:
            icon = QSystemTrayIcon.MessageIcon.Information if ok else QSystemTrayIcon.MessageIcon.Warning
            self.tray.showMessage(APP_TITLE, msg.splitlines()[0], icon, 4500)
        if not ok:
            QMessageBox.warning(self, APP_TITLE, msg)

    def _sync_quota(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.sync_remote_quota, lambda _ok, _msg: None, "در حال به‌روزرسانی سهمیه…")

    def _run_doctor(self) -> None:
        if self._busy:
            return
        self._run_async(
            self.manager.run_doctor,
            lambda ok, msg: QMessageBox.information(self, "نتیجه تست و رفع مشکل", msg) if ok else QMessageBox.warning(self, "نتیجه تست و رفع مشکل", msg),
            "در حال بررسی و رفع خودکار مشکلات…",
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
            self._run_async(
                self.manager.apply_live_changes,
                lambda _ok, _msg: None,
                f"در حال اعمال حالت «{profiles[key]['label']}»…",
            )
        else:
            self._refresh_ui()
            self.status_bar.showMessage(f"حالت «{profiles[key]['label']}» فعال شد.", 5000)

    def _generate_and_copy_script(self) -> None:
        cfg = sg.load_or_init_config()
        rendered = sg.generate_apps_script(cfg)
        QApplication.clipboard().setText(rendered)
        QMessageBox.information(
            self,
            "کد شخصی آماده شد",
            f"کد شخصی شما در کلیپ‌بورد کپی شد و در مسیر زیر ذخیره گردید:\n{sg.GENERATED_PATH}\n\n"
            "اکنون دکمه «باز کردن script.google.com» را بزنید و کد را جایگذاری و Deploy کنید.",
        )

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
        self.status_bar.showMessage(f"لینک {label} در کلیپ‌بورد کپی شد: {uri}", 5000)
        return uri

    def _add_to_hiddify(self) -> None:
        uri = self._copy_proxy_uri("socks")
        from urllib.parse import quote

        deep_link = f"hiddify://import/{quote(uri, safe='')}"
        opened = QDesktopServices.openUrl(QUrl(deep_link))
        QMessageBox.information(
            self,
            "افزودن به Hiddify",
            (
                f"لینک زیر در کلیپ‌بورد کپی شد:\n{uri}\n\n"
                + (
                    "درخواست باز کردن Hiddify ارسال شد. اگر خودکار اضافه نشد، داخل Hiddify دکمه + → Add from Clipboard را بزنید.\n\n"
                    if opened
                    else "داخل Hiddify دکمه + → Add from Clipboard را بزنید.\n\n"
                )
                + "مهم: قبل از Connect کردن در Hiddify، حتماً داخل GAS-Relay روی «روشن» (یا شروع فقط سرویس محلی) بزنید و در Hiddify حالت VPN / TUN را فعال کنید."
            ),
        )

    def _save_simple_and_test(self) -> None:
        raw_text = self.simple_ids_edit.toPlainText().strip()
        if "/dev" in raw_text:
            QMessageBox.warning(
                self,
                "لینک اشتباه (/dev)",
                "لینک تست (/dev) کار نمی‌کند. لطفاً لینک نهایی Deployment که به /exec ختم می‌شود یا Deployment ID را وارد کنید.",
            )
            return
        ids = relay_core.parse_script_ids(raw_text)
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
        self._run_async(
            self.manager.sync_remote_quota,
            lambda ok, msg: QMessageBox.information(self, "تست اتصال اکانت‌ها", msg) if ok else QMessageBox.warning(self, "تست اتصال اکانت‌ها", msg),
            "در حال تست اتصال اکانت‌ها…",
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
            self._run_async(self.manager.apply_live_changes, self._after_action_toast, "در حال اعمال تنظیمات جدید…")
        else:
            self.status_bar.showMessage("تنظیمات روزمره ذخیره شد.", 5000)

    def _install_ca(self) -> None:
        if self._busy:
            return
        self._run_async(self.manager.install_ca_interactive, self._after_action_toast, "در حال نصب گواهی امنیتی…")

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
        self.status_bar.showMessage("تنظیمات پیشرفته ذخیره و Code.generated.gs به‌روز شد.", 6000)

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


def _cleanup_on_exit() -> None:
    if relay_core.MANAGER.is_running() or relay_core.MANAGER.system_proxy_on:
        relay_core.MANAGER.stop()


def main() -> None:
    auto_connect = "--auto-connect" in sys.argv
    sg.load_or_init_config()
    atexit.register(_cleanup_on_exit)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda _s, _f: (_cleanup_on_exit(), sys.exit(0)))
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    app.setStyleSheet(APP_QSS)
    app.setQuitOnLastWindowClosed(False)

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
