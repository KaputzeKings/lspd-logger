"""
GOVomat — Standalone Grand RP GOV Overlay Tool.

Features:
- Always-on-top, draggable obsidian/emerald HUD anchored Oben Rechts by default
- [1] Waffenschein – Zivilist: Name/ID input -> 4 Pflicht / 2 Mittel / 1 K.O. exam
  with top-right [1] [2] [3] category switch, Richtig/Falsch scoring, ab 5 Punkten bestanden
- [2] Waffenschein – Beamter: Name/ID + Dienstausweis/Reisepass + Organisation selector (ohne Fragen)
- [3] Hausratsversicherung: Name/ID/Datum/Hausnummer with exact Discord template & live preview
- 2-step Smart-Paste HUD (Ctrl+V: Forum-Titel -> Nachricht) without stealing focus
- Built-in Settings, Discord Template Editor, Exam Question Editor, History & System Tray
"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
import winsound
from typing import Any

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontDatabase, QIcon, QKeyEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from govomat_core import (
    BASE_DIR,
    CATEGORY_META,
    CATEGORY_ORDER,
    DataStore,
    ExamSession,
    HistoryStore,
    render_template,
    today_date_str,
)
from paste_hud import SmartPasteHUD, copy_text_to_clipboard
from settings_dialog import HOTKEY_DISPLAY, SettingsDialog

try:
    from pynput import keyboard as pynput_kb
except Exception:
    pynput_kb = None


# ---------------------------------------------------------------------------
# Win32 two-mode focus & click-through helpers (disabled under offscreen Qt)
# ---------------------------------------------------------------------------
_WIN32_ENABLED = (
    sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM", "").lower() != "offscreen"
)

if _WIN32_ENABLED:
    from ctypes import wintypes as _wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _user32.IsWindow.argtypes = [_wintypes.HWND]
    _user32.IsWindow.restype = _wintypes.BOOL
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = _wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = [_wintypes.HWND, ctypes.POINTER(_wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = _wintypes.DWORD
    _user32.AttachThreadInput.argtypes = [_wintypes.DWORD, _wintypes.DWORD, _wintypes.BOOL]
    _user32.AttachThreadInput.restype = _wintypes.BOOL
    _user32.BringWindowToTop.argtypes = [_wintypes.HWND]
    _user32.BringWindowToTop.restype = _wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [_wintypes.HWND]
    _user32.SetForegroundWindow.restype = _wintypes.BOOL
    _user32.ShowWindow.argtypes = [_wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = _wintypes.BOOL
    _user32.SetWindowPos.argtypes = [
        _wintypes.HWND,
        _wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        _wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = _wintypes.BOOL
    _user32.GetWindowLongW.argtypes = [_wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = ctypes.c_long
    _user32.SetWindowLongW.argtypes = [_wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _user32.SetWindowLongW.restype = ctypes.c_long


_GWL_EXSTYLE = -20
_WS_EX_NOACTIVATE = 0x08000000
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOPMOST = 0x00000008
_WS_EX_TOOLWINDOW = 0x00000080
_HWND_TOPMOST = -1
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020
_SW_SHOWNOACTIVATE = 4


def _win32_is_real_window(hwnd: int) -> bool:
    if not _WIN32_ENABLED or not hwnd:
        return False
    try:
        return bool(_user32.IsWindow(int(hwnd)))
    except Exception:
        return False


def _win32_get_foreground() -> int:
    if not _WIN32_ENABLED:
        return 0
    try:
        return int(_user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def _win32_set_clickthrough(hwnd: int, passive: bool) -> None:
    if not _WIN32_is_valid_hwnd(hwnd):
        return
    try:
        style = int(_user32.GetWindowLongW(int(hwnd), _GWL_EXSTYLE))
        if passive:
            new_style = style | _WS_EX_NOACTIVATE | _WS_EX_TRANSPARENT | _WS_EX_TOPMOST | _WS_EX_TOOLWINDOW
            flags = _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_FRAMECHANGED
        else:
            new_style = (style & ~(_WS_EX_NOACTIVATE | _WS_EX_TRANSPARENT)) | _WS_EX_TOPMOST | _WS_EX_TOOLWINDOW
            flags = _SWP_NOMOVE | _SWP_NOSIZE | _SWP_FRAMECHANGED
        _user32.SetWindowLongW(int(hwnd), _GWL_EXSTYLE, new_style)
        _user32.SetWindowPos(int(hwnd), _HWND_TOPMOST, 0, 0, 0, 0, flags)
    except Exception:
        pass


def _WIN32_is_valid_hwnd(hwnd: int) -> bool:
    return _win32_is_real_window(hwnd)


def _win32_show_no_activate(hwnd: int) -> None:
    if not _win32_is_real_window(hwnd):
        return
    try:
        _user32.ShowWindow(int(hwnd), _SW_SHOWNOACTIVATE)
        _user32.SetWindowPos(
            int(hwnd),
            _HWND_TOPMOST,
            0,
            0,
            0,
            0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
        )
    except Exception:
        pass


def _win32_force_foreground(target_hwnd: int) -> None:
    if not _win32_is_real_window(target_hwnd):
        return
    attached_fg = False
    attached_tgt = False
    cur_tid = 0
    fg_tid = 0
    tgt_tid = 0
    try:
        cur_tid = int(_kernel32.GetCurrentThreadId())
        fg_hwnd = int(_user32.GetForegroundWindow() or 0)
        if fg_hwnd:
            fg_tid = int(_user32.GetWindowThreadProcessId(fg_hwnd, None))
        tgt_tid = int(_user32.GetWindowThreadProcessId(int(target_hwnd), None))
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(_user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid and tgt_tid != fg_tid:
            attached_tgt = bool(_user32.AttachThreadInput(cur_tid, tgt_tid, True))
        _user32.BringWindowToTop(int(target_hwnd))
        _user32.SetForegroundWindow(int(target_hwnd))
    except Exception:
        pass
    finally:
        try:
            if attached_tgt:
                _user32.AttachThreadInput(cur_tid, tgt_tid, False)
            if attached_fg:
                _user32.AttachThreadInput(cur_tid, fg_tid, False)
        except Exception:
            pass


HUD_WIDTH = 440

HUD_QSS = """
QWidget#hudRoot {
    background: transparent;
}
QFrame#mainCard {
    background-color: #161616;
    border: 1px solid #262628;
    border-radius: 14px;
    font-family: "Inter", "Segoe UI", sans-serif;
}
QFrame#headerBar {
    background-color: #101012;
    border-top-left-radius: 13px;
    border-top-right-radius: 13px;
    border-bottom: 1px solid #262628;
}
QFrame#innerPanel {
    background-color: #101012;
    border: 1px solid #262628;
    border-radius: 10px;
}
QFrame#previewPanel {
    background-color: #101012;
    border: 1px solid #262628;
    border-left: 3px solid #a87ffb;
    border-radius: 8px;
}
QLabel {
    color: #ffffff;
    background: transparent;
    border: none;
}
QLabel#fieldLabel {
    color: #d4d4d8;
    font-size: 11px;
    font-weight: 600;
}
QLabel#mutedText {
    color: #a1a1aa;
    font-size: 11px;
}
QLabel#sectionTag {
    color: #f97316;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.5px;
}
QLineEdit, QTextEdit {
    background-color: #101012;
    color: #ffffff;
    border: 1px solid #262628;
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 12px;
    selection-background-color: #f97316;
    selection-color: #ffffff;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #f97316;
    background-color: #121214;
}
QCheckBox {
    color: #ffffff;
    font-size: 12px;
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3a3a40;
    background-color: #101012;
}
QCheckBox::indicator:checked {
    background-color: #f97316;
    border-color: #f97316;
}
QPushButton {
    background-color: #18181a;
    color: #ffffff;
    border: 1px solid #262628;
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #222226;
    border-color: #3a3a40;
}
QPushButton:disabled {
    background-color: #121214;
    color: #52525b;
    border-color: #222226;
}
QPushButton#headerIconBtn {
    background-color: transparent;
    color: #a1a1aa;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 3px 7px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#headerIconBtn:hover {
    background-color: #222226;
    color: #ffffff;
    border-color: #3a3a40;
}
QPushButton#menuCardBtn {
    background-color: #18181a;
    border: 1px solid #262628;
    border-radius: 10px;
    padding: 12px 14px;
    text-align: left;
}
QPushButton#menuCardBtn:hover {
    background-color: #222226;
    border-color: #f97316;
}
QPushButton#primaryBtn {
    background-color: #ea580c;
    color: #ffffff;
    border: 1px solid #f97316;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#primaryBtn:hover {
    background-color: #f97316;
}
QPushButton#primaryBtn:disabled {
    background-color: #24160d;
    color: #71717a;
    border-color: #3b2213;
}
QPushButton#correctBtn {
    background-color: #24160d;
    color: #ffffff;
    border: 1.5px solid #f97316;
    border-radius: 9px;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#correctBtn:hover {
    background-color: #362012;
    border-color: #fb923c;
}
QPushButton#wrongBtn {
    background-color: #1c1426;
    color: #ffffff;
    border: 1.5px solid #a87ffb;
    border-radius: 9px;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 700;
}
QPushButton#wrongBtn:hover {
    background-color: #2b1d3d;
    border-color: #c4b5fd;
}
QPushButton#goldBtn {
    background-color: #1c1426;
    color: #a87ffb;
    border: 1px solid #3f2659;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton#goldBtn:hover {
    background-color: #281c38;
    border-color: #a87ffb;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: #101012;
    width: 7px;
    border-radius: 3px;
}
QScrollBar::handle:vertical {
    background: #2e2e34;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def load_bundled_inter_font() -> None:
    font_path = os.path.join(BASE_DIR, "InterVariable.ttf")
    if os.path.isfile(font_path):
        QFontDatabase.addApplicationFont(font_path)


def create_app_icon(size: int = 64) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#101012"))
    p.setPen(QColor("#f97316"))
    pen = p.pen()
    pen.setWidth(max(2, size // 16))
    p.setPen(pen)
    margin = size // 10
    p.drawRoundedRect(margin, margin, size - 2 * margin, size - 2 * margin, size // 4, size // 4)
    p.setPen(QColor("#ffffff"))
    f = QFont("Inter", int(size * 0.48), QFont.Bold)
    p.setFont(f)
    p.drawText(pix.rect(), Qt.AlignCenter, "G")
    p.end()
    return QIcon(pix)


class GlobalHotkeySignals(QObject):
    toggle_requested = Signal()
    ctrl_v_pressed = Signal()
    passive_key_pressed = Signal(str)


class GlobalHotkeyListener:
    """Listens globally in a daemon thread for toggle hotkey, Ctrl+V, and passive HUD keys."""

    def __init__(
        self,
        hotkey_getter,
        paste_active_getter,
        signals: GlobalHotkeySignals,
        passive_active_getter=None,
    ):
        self._hotkey_getter = hotkey_getter
        self._paste_active_getter = paste_active_getter
        self._passive_active_getter = passive_active_getter or (lambda: False)
        self._signals = signals
        self._listener = None
        self._ctrl_held = False
        self._alt_held = False

    def start(self) -> None:
        if pynput_kb is None or self._listener is not None:
            return
        try:
            self._listener = pynput_kb.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _key_name(self, key) -> str:
        if pynput_kb is None:
            return ""
        if key == pynput_kb.Key.end:
            return "end"
        if key == pynput_kb.Key.enter:
            return "enter"
        if key == pynput_kb.Key.esc:
            return "esc"
        if key == pynput_kb.Key.f10:
            return "f10"
        if hasattr(key, "name") and key.name:
            nm = str(key.name).lower()
            if nm == "return":
                return "enter"
            if nm == "escape":
                return "esc"
            return nm
        ch = getattr(key, "char", None)
        if ch:
            return str(ch).lower()
        vk = getattr(key, "vk", None)
        if vk is not None:
            vk_i = int(vk)
            if vk_i == 35:
                return "end"
            if vk_i == 13:
                return "enter"
            if vk_i == 27:
                return "esc"
            if vk_i == 121:
                return "f10"
            if vk_i == 96:  # Numpad 0
                return "0"
            if 103 <= vk_i <= 105:  # Numpad 7-9
                return str(vk_i - 96)
            if vk_i == 48:  # Top-row 0
                return "0"
            if 55 <= vk_i <= 57:  # Top-row 7-9
                return str(vk_i - 48)
            if 65 <= vk_i <= 90:
                return chr(vk_i + 32)
        return ""

    def _on_press(self, key) -> None:
        name = self._key_name(key)
        if name in ("ctrl", "ctrl_l", "ctrl_r"):
            self._ctrl_held = True
            return
        if name in ("alt", "alt_l", "alt_r", "alt_gr"):
            self._alt_held = True
            return

        # Toggle hotkey check
        target = str(self._hotkey_getter() or "end").lower().strip()
        if target.startswith("alt+"):
            base_key = target.split("+", 1)[1].strip()
            if self._alt_held and name == base_key:
                self._signals.toggle_requested.emit()
                return
        elif name == target:
            self._signals.toggle_requested.emit()
            return

        # Ctrl+V detection strictly when SmartPasteHUD queue is active
        if self._ctrl_held and (name == "v" or getattr(key, "char", None) == "\x16"):
            if self._paste_active_getter():
                self._signals.ctrl_v_pressed.emit()
            return

        # Global passive HUD navigation (click-through mode while staying in Grand RP)
        if not self._ctrl_held and not self._alt_held and self._passive_active_getter():
            if name in ("7", "8", "9", "0", "enter", "x", "esc", "f10"):
                self._signals.passive_key_pressed.emit(name)
                return

    def _on_release(self, key) -> None:
        name = self._key_name(key)
        if name in ("ctrl", "ctrl_l", "ctrl_r"):
            self._ctrl_held = False
        elif name in ("alt", "alt_l", "alt_r", "alt_gr"):
            self._alt_held = False


class GovomatHUD(QWidget):
    """Main interactive always-on-top GOVomat overlay window."""

    PAGE_MENU = 0
    PAGE_WEAPON_ROLE = 1
    PAGE_CIV_INPUT = 2
    PAGE_EXAM_CATEGORIES = 3
    PAGE_EXAM_QUESTION = 4
    PAGE_OFFICER_INPUT = 5
    PAGE_INSURANCE_INPUT = 6
    PAGE_RESULT = 7
    PAGE_HISTORY = 8

    PASSIVE_PAGES = {PAGE_MENU, PAGE_WEAPON_ROLE, PAGE_EXAM_CATEGORIES, PAGE_EXAM_QUESTION}
    INTERACTIVE_PAGES = {
        PAGE_CIV_INPUT,
        PAGE_OFFICER_INPUT,
        PAGE_INSURANCE_INPUT,
        PAGE_RESULT,
        PAGE_HISTORY,
    }

    def __init__(
        self,
        data_store: DataStore | None = None,
        history_store: HistoryStore | None = None,
        paste_hud: SmartPasteHUD | None = None,
    ):
        super().__init__()
        self.data_store = data_store or DataStore(BASE_DIR)
        self.history_store = history_store or HistoryStore(BASE_DIR)

        self.config: dict[str, Any] = self.data_store.load_config()
        self.templates: dict[str, dict[str, str]] = self.data_store.load_templates()
        self.questions: dict[str, list[dict[str, str]]] = self.data_store.load_questions()

        self.paste_hud = paste_hud or SmartPasteHUD(beep_fn=None)
        self.paste_hud.queue_finished.connect(self.reset_to_home_hidden)
        self.exam_session: ExamSession | None = None
        self._last_entry_page: int = self.PAGE_MENU
        self._selected_org: str = ""
        self._org_buttons: dict[str, QPushButton] = {}
        self._slot_chips: list[QPushButton] = []
        self._cat_hud_buttons: dict[str, QPushButton] = {}
        self._cat_hud_counts: dict[str, QLabel] = {}
        self._cat_hud_badges: dict[str, QLabel] = {}
        self._answer_visible: bool = True
        self._drag_offset: QPoint | None = None
        self._positioned_once = False
        self._history_return_page = self.PAGE_MENU
        self._last_result_meta: dict[str, str] = {}
        self._is_passive: bool = True
        self._prev_game_hwnd: int = 0
        self._mode_switch_ts: float = 0.0

        self._init_window()
        self._init_ui()
        self._apply_config_visuals(reposition=True)

    def is_passive_mode(self) -> bool:
        return bool(self._is_passive)

    def play_beep(self, freq: int = 1100, duration: int = 55) -> None:
        # Silent by design (all feedback sounds disabled)
        return

    @staticmethod
    def _safe_beep(freq: int, duration: int) -> None:
        return

    def _init_window(self) -> None:
        self.setObjectName("hudRoot")
        self.setWindowTitle("GOVomat")
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(HUD_WIDTH)
        self.setStyleSheet(HUD_QSS)

    def _init_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.main_card = QFrame()
        self.main_card.setObjectName("mainCard")
        outer.addWidget(self.main_card)

        card_lay = QVBoxLayout(self.main_card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # Draggable header bar
        self.header_bar = QFrame()
        self.header_bar.setObjectName("headerBar")
        self.header_bar.setFixedHeight(44)
        hdr = QHBoxLayout(self.header_bar)
        hdr.setContentsMargins(14, 6, 10, 6)
        hdr.setSpacing(8)

        lbl_brand = QLabel("GOVomat")
        lbl_brand.setStyleSheet("font-size: 14px; font-weight: 800; color: #f4f4f5; letter-spacing: -0.2px;")
        hdr.addWidget(lbl_brand)

        lbl_pill = QLabel("GOV")
        lbl_pill.setStyleSheet(
            "background: #24160d; color: #f97316; border: 1px solid #4a2914; "
            "border-radius: 5px; padding: 1px 6px; font-size: 10px; font-weight: 800;"
        )
        hdr.addWidget(lbl_pill)

        self.lbl_mode_pill = QLabel("IN-GAME · TASTEN")
        self.lbl_mode_pill.setStyleSheet(
            "background: #1c1426; color: #a87ffb; border: 1px solid #3f2659; "
            "border-radius: 5px; padding: 1px 6px; font-size: 9px; font-weight: 800;"
        )
        hdr.addWidget(self.lbl_mode_pill)
        hdr.addStretch(1)

        self.btn_history = QPushButton("Verlauf")
        self.btn_history.setObjectName("headerIconBtn")
        self.btn_history.setCursor(Qt.PointingHandCursor)
        self.btn_history.setToolTip("Letzte Discord-Logs anzeigen")
        self.btn_history.clicked.connect(self.open_history)
        hdr.addWidget(self.btn_history)

        self.btn_settings = QPushButton("⚙")
        self.btn_settings.setObjectName("headerIconBtn")
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.setToolTip("Einstellungen, Vorlagen & Prüfungsfragen")
        self.btn_settings.clicked.connect(self.open_settings)
        hdr.addWidget(self.btn_settings)

        self.btn_hide = QPushButton("Ende")
        self.btn_hide.setObjectName("headerIconBtn")
        self.btn_hide.setCursor(Qt.PointingHandCursor)
        self.btn_hide.setToolTip("Overlay ausblenden")
        self.btn_hide.clicked.connect(self.hide_overlay)
        hdr.addWidget(self.btn_hide)

        card_lay.addWidget(self.header_bar)

        # Stacked content area
        body_wrap = QWidget()
        body_lay = QVBoxLayout(body_wrap)
        body_lay.setContentsMargins(14, 12, 14, 12)
        body_lay.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_page_menu())            # 0
        self.stack.addWidget(self._build_page_weapon_role())     # 1
        self.stack.addWidget(self._build_page_civ_input())       # 2
        self.stack.addWidget(self._build_page_exam_categories()) # 3
        self.stack.addWidget(self._build_page_exam_question())   # 4
        self.stack.addWidget(self._build_page_officer_input())   # 5
        self.stack.addWidget(self._build_page_insurance_input()) # 6
        self.stack.addWidget(self._build_page_result())          # 7
        self.stack.addWidget(self._build_page_history())         # 8
        body_lay.addWidget(self.stack)

        card_lay.addWidget(body_wrap)

        # Transient toast label inside bottom of card
        self.toast_lbl = QLabel("")
        self.toast_lbl.setAlignment(Qt.AlignCenter)
        self.toast_lbl.setVisible(False)
        self.toast_lbl.setStyleSheet(
            "background: #1c1426; color: #ffffff; border-top: 1px solid #3f2659; "
            "border-bottom-left-radius: 13px; border-bottom-right-radius: 13px; "
            "padding: 5px 10px; font-size: 11px; font-weight: 700;"
        )
        card_lay.addWidget(self.toast_lbl)
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        self._switch_page(self.PAGE_MENU)

    # ------------------------------------------------------------------
    # Page 0: Menu (Waffenschein / Hausratsversicherung)
    # ------------------------------------------------------------------
    def _build_page_menu(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        intro = QLabel("VORGANG WÄHLEN")
        intro.setObjectName("sectionTag")
        lay.addWidget(intro)

        lay.addWidget(
            self._make_menu_card(
                key="7",
                title="Waffenschein",
                subtitle="Bürger (mit Prüfung) oder Beamter",
                accent="#f97316",
                callback=self.go_weapon_role_menu,
            )
        )
        lay.addWidget(
            self._make_menu_card(
                key="8",
                title="Hausratsversicherung",
                subtitle="Name, ID, Hausnummer & aktuelles Datum",
                accent="#a87ffb",
                callback=self.go_insurance_input,
            )
        )

        self.lbl_menu_footer = QLabel("Tasten [7] [8]  •  [Ende] HUD  •  [F10] Einstellungen")
        self.lbl_menu_footer.setObjectName("mutedText")
        self.lbl_menu_footer.setAlignment(Qt.AlignCenter)
        self.lbl_menu_footer.setContentsMargins(0, 4, 0, 0)
        lay.addWidget(self.lbl_menu_footer)
        return page

    # ------------------------------------------------------------------
    # Page 1: Waffenschein Role Selection (Bürger / Beamter)
    # ------------------------------------------------------------------
    def _build_page_weapon_role(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        tag = QLabel("WAFFENSCHEIN")
        tag.setObjectName("sectionTag")
        lay.addWidget(tag)

        lbl_h = QLabel("Personengruppe wählen")
        lbl_h.setStyleSheet("font-size: 15px; font-weight: 800; color: #f4f4f5;")
        lay.addWidget(lbl_h)

        lay.addWidget(
            self._make_menu_card(
                key="7",
                title="Bürger",
                subtitle="Name, ID & 7 Fragen (4 Pflicht · 2 Mittel · 1 K.O.)",
                accent="#f97316",
                callback=self.go_civ_input,
            )
        )
        lay.addWidget(
            self._make_menu_card(
                key="8",
                title="Beamter",
                subtitle="Name, ID & Organisation – ohne Prüfungsfragen",
                accent="#a87ffb",
                callback=self.go_officer_input,
            )
        )

        btn_back = QPushButton("← Zurück [Esc]")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.setFocusPolicy(Qt.NoFocus)
        btn_back.setAutoDefault(False)
        btn_back.setDefault(False)
        btn_back.clicked.connect(self.go_menu)
        lay.addWidget(btn_back)
        return page

    def _make_menu_card(
        self, key: str, title: str, subtitle: str, accent: str, callback
    ) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("menuCardBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setAutoDefault(False)
        btn.setDefault(False)
        btn.setMinimumHeight(58)
        btn.clicked.connect(callback)

        row = QHBoxLayout(btn)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(12)

        badge = QLabel(key)
        badge.setFixedSize(28, 28)
        badge.setAlignment(Qt.AlignCenter)
        badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        badge.setStyleSheet(
            f"background: #101218; color: {accent}; border: 1.5px solid {accent}; "
            "border-radius: 7px; font-size: 13px; font-weight: 800;"
        )
        row.addWidget(badge)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        t_lbl = QLabel(title)
        t_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        t_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #f4f4f5;")
        s_lbl = QLabel(subtitle)
        s_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        s_lbl.setStyleSheet("font-size: 11px; color: #8b92a5;")
        text_col.addWidget(t_lbl)
        text_col.addWidget(s_lbl)
        row.addLayout(text_col, 1)

        arrow = QLabel("›")
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        arrow.setStyleSheet(f"color: {accent}; font-size: 18px; font-weight: 700;")
        row.addWidget(arrow)
        return btn

    # ------------------------------------------------------------------
    # Page 2: Bürger Eingabe
    # ------------------------------------------------------------------
    def _build_page_civ_input(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        tag = QLabel("WAFFENSCHEIN · BÜRGER")
        tag.setObjectName("sectionTag")
        lay.addWidget(tag)

        lbl_h = QLabel("Antragsteller erfassen")
        lbl_h.setStyleSheet("font-size: 15px; font-weight: 800; color: #f4f4f5;")
        lay.addWidget(lbl_h)

        lay.addWidget(self._field_label("Vor- und Nachname"))
        self.ed_civ_name = QLineEdit()
        self.ed_civ_name.setPlaceholderText("z. B. Max Mustermann")
        self.ed_civ_name.returnPressed.connect(lambda: self.ed_civ_id.setFocus())
        lay.addWidget(self.ed_civ_name)

        row_id_date = QHBoxLayout()
        row_id_date.setSpacing(8)
        col_id = QVBoxLayout()
        col_id.setSpacing(4)
        col_id.addWidget(self._field_label("Reisepass-ID"))
        self.ed_civ_id = QLineEdit()
        self.ed_civ_id.setPlaceholderText("z. B. 12345")
        self.ed_civ_id.returnPressed.connect(self.start_civ_exam)
        col_id.addWidget(self.ed_civ_id)

        col_date = QVBoxLayout()
        col_date.setSpacing(4)
        col_date.addWidget(self._field_label("Datum"))
        self.ed_civ_date = QLineEdit()
        self.ed_civ_date.setPlaceholderText("TT.MM.JJJJ")
        self.ed_civ_date.returnPressed.connect(self.start_civ_exam)
        col_date.addWidget(self.ed_civ_date)

        row_id_date.addLayout(col_id, 3)
        row_id_date.addLayout(col_date, 2)
        lay.addLayout(row_id_date)

        hint = QLabel("Danach öffnet sich die Kategorie-Auswahl: 4 Pflicht-, 2 mittlere und 1 K.O.-Frage (ab 5 Pkt. bestanden).")
        hint.setObjectName("mutedText")
        hint.setWordWrap(True)
        hint.setContentsMargins(0, 2, 0, 4)
        lay.addWidget(hint)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_back = QPushButton("← Zurück")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.setFocusPolicy(Qt.NoFocus)
        btn_back.clicked.connect(self.go_weapon_role_menu)
        btn_row.addWidget(btn_back)

        self.btn_civ_start = QPushButton("Weiter zu den Fragen →")
        self.btn_civ_start.setObjectName("primaryBtn")
        self.btn_civ_start.setCursor(Qt.PointingHandCursor)
        self.btn_civ_start.clicked.connect(self.start_civ_exam)
        btn_row.addWidget(self.btn_civ_start, 1)
        lay.addLayout(btn_row)
        return page

    # ------------------------------------------------------------------
    # Page 3: Kategorie-Auswahl-HUD (vor jeder Frage)
    # ------------------------------------------------------------------
    def _build_page_exam_categories(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        self.lbl_cat_person = QLabel("Max Mustermann | 12345")
        self.lbl_cat_person.setStyleSheet("font-size: 12px; font-weight: 700; color: #e4e4e7;")
        info_row.addWidget(self.lbl_cat_person, 1)

        self.lbl_cat_score = QLabel("0 / 7 Pkt · ab 5 best.")
        self.lbl_cat_score.setStyleSheet(
            "background: #101012; color: #ffffff; border: 1px solid #262628; "
            "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
        )
        info_row.addWidget(self.lbl_cat_score)
        lay.addLayout(info_row)

        tag = QLabel("KATEGORIE WÄHLEN (7 / 8 / 9)")
        tag.setObjectName("sectionTag")
        lay.addWidget(tag)

        self._cat_hud_buttons = {}
        self._cat_hud_counts = {}
        self._cat_hud_badges = {}
        cat_titles = {
            "pflicht": "Pflichtfragen (4 nötig)",
            "mittel": "Mittlere Fragen (2 nötig)",
            "ko": "K.O.-Frage (1 nötig)",
        }
        for cat in CATEGORY_ORDER:
            meta = CATEGORY_META[cat]
            btn = QPushButton()
            btn.setObjectName("menuCardBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setAutoDefault(False)
            btn.setDefault(False)
            btn.setMinimumHeight(54)
            btn.clicked.connect(lambda checked=False, c=cat: self.open_exam_category(c))

            row = QHBoxLayout(btn)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(10)

            badge = QLabel(meta["key"])
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignCenter)
            badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            badge.setStyleSheet(
                f"background: #101218; color: {meta['color']}; border: 1.5px solid {meta['color']}; "
                "border-radius: 7px; font-size: 13px; font-weight: 800;"
            )
            row.addWidget(badge)

            col = QVBoxLayout()
            col.setSpacing(2)
            t_lbl = QLabel(cat_titles[cat])
            t_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            t_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #f4f4f5;")
            c_lbl = QLabel(f"0/{meta['count']} erledigt · 0 richtig")
            c_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            c_lbl.setStyleSheet("font-size: 11px; color: #8b92a5;")
            col.addWidget(t_lbl)
            col.addWidget(c_lbl)
            row.addLayout(col, 1)

            arrow = QLabel("›")
            arrow.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            arrow.setStyleSheet(f"color: {meta['color']}; font-size: 18px; font-weight: 700;")
            row.addWidget(arrow)

            lay.addWidget(btn)
            self._cat_hud_buttons[cat] = btn
            self._cat_hud_counts[cat] = c_lbl
            self._cat_hud_badges[cat] = badge

        # Progress chips for all 7 slots
        self.chips_row = QHBoxLayout()
        self.chips_row.setSpacing(4)
        self._slot_chips = []
        for idx in range(7):
            chip = QPushButton(f"{idx + 1}")
            chip.setCursor(Qt.PointingHandCursor)
            chip.setFocusPolicy(Qt.NoFocus)
            chip.setAutoDefault(False)
            chip.setDefault(False)
            chip.setFixedHeight(26)
            chip.clicked.connect(lambda checked=False, i=idx: self.open_exam_slot(i))
            self.chips_row.addWidget(chip, 1)
            self._slot_chips.append(chip)
        lay.addLayout(self.chips_row)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        btn_abort = QPushButton("Abbrechen")
        btn_abort.setCursor(Qt.PointingHandCursor)
        btn_abort.setFocusPolicy(Qt.NoFocus)
        btn_abort.setAutoDefault(False)
        btn_abort.setDefault(False)
        btn_abort.clicked.connect(self.go_menu)
        bottom.addWidget(btn_abort)

        self.btn_finish_exam = QPushButton("Auswerten & Log erstellen →")
        self.btn_finish_exam.setObjectName("primaryBtn")
        self.btn_finish_exam.setCursor(Qt.PointingHandCursor)
        self.btn_finish_exam.setFocusPolicy(Qt.NoFocus)
        self.btn_finish_exam.setAutoDefault(False)
        self.btn_finish_exam.setDefault(False)
        self.btn_finish_exam.clicked.connect(self.finish_civ_exam)
        bottom.addWidget(self.btn_finish_exam, 1)
        lay.addLayout(bottom)
        return page

    # ------------------------------------------------------------------
    # Page 4: Aktuelle Frage-Ansicht
    # ------------------------------------------------------------------
    def _build_page_exam_question(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # Top info strip: Name | ID + Score pill
        info_row = QHBoxLayout()
        info_row.setSpacing(8)
        self.lbl_exam_person = QLabel("Max Mustermann | 12345")
        self.lbl_exam_person.setStyleSheet("font-size: 12px; font-weight: 700; color: #e4e4e7;")
        info_row.addWidget(self.lbl_exam_person, 1)

        self.lbl_exam_score = QLabel("0 / 7 Pkt · ab 5 best.")
        self.lbl_exam_score.setStyleSheet(
            "background: #101012; color: #ffffff; border: 1px solid #262628; "
            "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
        )
        info_row.addWidget(self.lbl_exam_score)
        lay.addLayout(info_row)

        # Question card
        q_card = QFrame()
        q_card.setObjectName("innerPanel")
        q_lay = QVBoxLayout(q_card)
        q_lay.setContentsMargins(12, 10, 12, 10)
        q_lay.setSpacing(8)

        q_top = QHBoxLayout()
        self.lbl_q_badge = QLabel("Pflichtfrage 1 von 4")
        self.lbl_q_badge.setStyleSheet(
            "background: #24160d; color: #f97316; border: 1px solid #f97316; "
            "border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
        )
        q_top.addWidget(self.lbl_q_badge)
        q_top.addStretch(1)

        self.btn_toggle_answer = QPushButton("Antwort ausbl.")
        self.btn_toggle_answer.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_answer.setFocusPolicy(Qt.NoFocus)
        self.btn_toggle_answer.setAutoDefault(False)
        self.btn_toggle_answer.setDefault(False)
        self.btn_toggle_answer.setStyleSheet("padding: 2px 7px; font-size: 10px;")
        self.btn_toggle_answer.clicked.connect(self._toggle_answer_hint)
        q_top.addWidget(self.btn_toggle_answer)

        self.btn_reroll = QPushButton("↻ Andere Frage [0]")
        self.btn_reroll.setCursor(Qt.PointingHandCursor)
        self.btn_reroll.setFocusPolicy(Qt.NoFocus)
        self.btn_reroll.setAutoDefault(False)
        self.btn_reroll.setDefault(False)
        self.btn_reroll.setStyleSheet("padding: 2px 8px; font-size: 10px;")
        self.btn_reroll.clicked.connect(self.reroll_active_question)
        q_top.addWidget(self.btn_reroll)
        q_lay.addLayout(q_top)

        self.lbl_q_text = QLabel("")
        self.lbl_q_text.setWordWrap(True)
        self.lbl_q_text.setMinimumHeight(60)
        self.lbl_q_text.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #f4f4f5; line-height: 1.35;"
        )
        q_lay.addWidget(self.lbl_q_text)

        self.answer_box = QFrame()
        self.answer_box.setStyleSheet(
            "background: #11131a; border: 1px solid #242838; border-radius: 7px;"
        )
        a_lay = QVBoxLayout(self.answer_box)
        a_lay.setContentsMargins(9, 6, 9, 6)
        a_lay.setSpacing(2)
        a_tag = QLabel("MUSTERANTWORT")
        a_tag.setStyleSheet("color: #71717a; font-size: 9px; font-weight: 700; letter-spacing: 0.5px;")
        a_lay.addWidget(a_tag)
        self.lbl_q_answer = QLabel("")
        self.lbl_q_answer.setWordWrap(True)
        self.lbl_q_answer.setStyleSheet("color: #b4bccd; font-size: 11px;")
        a_lay.addWidget(self.lbl_q_answer)
        q_lay.addWidget(self.answer_box)

        # Richtig [Enter] / Falsch [X] buttons
        rf_row = QHBoxLayout()
        rf_row.setSpacing(8)
        self.btn_mark_correct = QPushButton("✓ Richtig [Enter]")
        self.btn_mark_correct.setObjectName("correctBtn")
        self.btn_mark_correct.setCursor(Qt.PointingHandCursor)
        self.btn_mark_correct.setFocusPolicy(Qt.NoFocus)
        self.btn_mark_correct.setAutoDefault(False)
        self.btn_mark_correct.setDefault(False)
        self.btn_mark_correct.clicked.connect(lambda: self.mark_active_answer(True))
        rf_row.addWidget(self.btn_mark_correct, 1)

        self.btn_mark_wrong = QPushButton("✕ Falsch [X]")
        self.btn_mark_wrong.setObjectName("wrongBtn")
        self.btn_mark_wrong.setCursor(Qt.PointingHandCursor)
        self.btn_mark_wrong.setFocusPolicy(Qt.NoFocus)
        self.btn_mark_wrong.setAutoDefault(False)
        self.btn_mark_wrong.setDefault(False)
        self.btn_mark_wrong.clicked.connect(lambda: self.mark_active_answer(False))
        rf_row.addWidget(self.btn_mark_wrong, 1)
        q_lay.addLayout(rf_row)

        lay.addWidget(q_card)

        btn_back_cat = QPushButton("← Zurück zur Kategorie-Auswahl [Esc]")
        btn_back_cat.setCursor(Qt.PointingHandCursor)
        btn_back_cat.setFocusPolicy(Qt.NoFocus)
        btn_back_cat.setAutoDefault(False)
        btn_back_cat.setDefault(False)
        btn_back_cat.clicked.connect(self.go_exam_categories)
        lay.addWidget(btn_back_cat)
        return page

    # ------------------------------------------------------------------
    # Page 3: Beamter Eingabe
    # ------------------------------------------------------------------
    def _build_page_officer_input(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        tag = QLabel("WAFFENSCHEIN · BEAMTER (OHNE PRÜFUNG)")
        tag.setObjectName("sectionTag")
        tag.setStyleSheet("color: #a87ffb; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;")
        lay.addWidget(tag)

        lbl_h = QLabel("Beamten erfassen")
        lbl_h.setStyleSheet("font-size: 15px; font-weight: 800; color: #f4f4f5;")
        lay.addWidget(lbl_h)

        lay.addWidget(self._field_label("Vor- und Nachname"))
        self.ed_off_name = QLineEdit()
        self.ed_off_name.setPlaceholderText("z. B. Lukas Weber")
        self.ed_off_name.returnPressed.connect(lambda: self.ed_off_id.setFocus())
        lay.addWidget(self.ed_off_name)

        row_id_date = QHBoxLayout()
        row_id_date.setSpacing(8)
        col_id = QVBoxLayout()
        col_id.setSpacing(4)
        col_id.addWidget(self._field_label("Reisepass-ID"))
        self.ed_off_id = QLineEdit()
        self.ed_off_id.setPlaceholderText("z. B. 54321")
        self.ed_off_id.returnPressed.connect(self.submit_officer)
        col_id.addWidget(self.ed_off_id)

        col_date = QVBoxLayout()
        col_date.setSpacing(4)
        col_date.addWidget(self._field_label("Datum"))
        self.ed_off_date = QLineEdit()
        self.ed_off_date.setPlaceholderText("TT.MM.JJJJ")
        self.ed_off_date.returnPressed.connect(self.submit_officer)
        col_date.addWidget(self.ed_off_date)

        row_id_date.addLayout(col_id, 3)
        row_id_date.addLayout(col_date, 2)
        lay.addLayout(row_id_date)

        lay.addWidget(self._field_label("Organisation"))
        self.org_grid_wrap = QWidget()
        self.org_grid = QGridLayout(self.org_grid_wrap)
        self.org_grid.setContentsMargins(0, 0, 0, 0)
        self.org_grid.setSpacing(6)
        lay.addWidget(self.org_grid_wrap)

        self.ed_org_custom = QLineEdit()
        self.ed_org_custom.setPlaceholderText("Sonstige Orga (optional, überschreibt Auswahl)")
        self.ed_org_custom.textChanged.connect(self._on_custom_org_changed)
        self.ed_org_custom.returnPressed.connect(self.submit_officer)
        lay.addWidget(self.ed_org_custom)

        chk_row = QHBoxLayout()
        chk_row.setSpacing(14)
        self.chk_off_badge = QCheckBox("Dienstausweis geprüft")
        self.chk_off_badge.setChecked(True)
        self.chk_off_passport = QCheckBox("Reisepass geprüft")
        self.chk_off_passport.setChecked(True)
        chk_row.addWidget(self.chk_off_badge)
        chk_row.addWidget(self.chk_off_passport)
        chk_row.addStretch(1)
        lay.addLayout(chk_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_back = QPushButton("← Zurück")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.setFocusPolicy(Qt.NoFocus)
        btn_back.clicked.connect(self.go_weapon_role_menu)
        btn_row.addWidget(btn_back)

        self.btn_off_submit = QPushButton("Discord-Log erstellen →")
        self.btn_off_submit.setObjectName("primaryBtn")
        self.btn_off_submit.setCursor(Qt.PointingHandCursor)
        self.btn_off_submit.clicked.connect(self.submit_officer)
        btn_row.addWidget(self.btn_off_submit, 1)
        lay.addLayout(btn_row)

        self._rebuild_org_buttons()
        return page

    def _rebuild_org_buttons(self) -> None:
        while self.org_grid.count():
            item = self.org_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._org_buttons = {}
        orgs = list(self.config.get("organizations", ["LSPD", "SAHP", "FIB", "NG", "USSS", "GOV", "EMS"]))
        if self._selected_org not in orgs and orgs:
            self._selected_org = orgs[0]

        cols = 4
        for idx, org in enumerate(orgs):
            btn = QPushButton(str(org))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda checked=False, o=str(org): self._select_org(o))
            self.org_grid.addWidget(btn, idx // cols, idx % cols)
            self._org_buttons[str(org)] = btn
        self._refresh_org_button_styles()

    def _select_org(self, org_name: str) -> None:
        self._selected_org = org_name
        if self.ed_org_custom.text().strip():
            self.ed_org_custom.blockSignals(True)
            self.ed_org_custom.setText("")
            self.ed_org_custom.blockSignals(False)
        self._refresh_org_button_styles()

    def _on_custom_org_changed(self) -> None:
        self._refresh_org_button_styles()

    def _refresh_org_button_styles(self) -> None:
        has_custom = bool(self.ed_org_custom.text().strip())
        for org, btn in self._org_buttons.items():
            if not has_custom and org == self._selected_org:
                btn.setStyleSheet(
                    "QPushButton { background: #1c1426; color: #ffffff; border: 1.5px solid #a87ffb; "
                    "border-radius: 7px; padding: 6px 6px; font-size: 11px; font-weight: 800; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #18181a; color: #ffffff; border: 1px solid #262628; "
                    "border-radius: 7px; padding: 6px 6px; font-size: 11px; font-weight: 600; }"
                    "QPushButton:hover { background: #222226; border-color: #a87ffb; }"
                )

    # ------------------------------------------------------------------
    # Page 4: Hausratsversicherung Eingabe
    # ------------------------------------------------------------------
    def _build_page_insurance_input(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        tag = QLabel("HAUSRATSVERSICHERUNG")
        tag.setObjectName("sectionTag")
        tag.setStyleSheet("color: #a87ffb; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;")
        lay.addWidget(tag)

        lbl_h = QLabel("Versicherung eintragen")
        lbl_h.setStyleSheet("font-size: 15px; font-weight: 800; color: #f4f4f5;")
        lay.addWidget(lbl_h)

        lay.addWidget(self._field_label("Vor- und Nachname"))
        self.ed_ins_name = QLineEdit()
        self.ed_ins_name.setPlaceholderText("z. B. Max Mustermann")
        self.ed_ins_name.textChanged.connect(self._update_insurance_preview)
        self.ed_ins_name.returnPressed.connect(lambda: self.ed_ins_id.setFocus())
        lay.addWidget(self.ed_ins_name)

        row_id_date = QHBoxLayout()
        row_id_date.setSpacing(8)
        col_id = QVBoxLayout()
        col_id.setSpacing(4)
        col_id.addWidget(self._field_label("ID"))
        self.ed_ins_id = QLineEdit()
        self.ed_ins_id.setPlaceholderText("z. B. 12345")
        self.ed_ins_id.textChanged.connect(self._update_insurance_preview)
        self.ed_ins_id.returnPressed.connect(lambda: self.ed_ins_house.setFocus())
        col_id.addWidget(self.ed_ins_id)

        col_date = QVBoxLayout()
        col_date.setSpacing(4)
        col_date.addWidget(self._field_label("Datum"))
        self.ed_ins_date = QLineEdit()
        self.ed_ins_date.setPlaceholderText("TT.MM.JJJJ")
        self.ed_ins_date.textChanged.connect(self._update_insurance_preview)
        self.ed_ins_date.returnPressed.connect(lambda: self.ed_ins_house.setFocus())
        col_date.addWidget(self.ed_ins_date)

        row_id_date.addLayout(col_id, 1)
        row_id_date.addLayout(col_date, 1)
        lay.addLayout(row_id_date)

        lay.addWidget(self._field_label("Hausnummer"))
        self.ed_ins_house = QLineEdit()
        self.ed_ins_house.setPlaceholderText("z. B. 139")
        self.ed_ins_house.textChanged.connect(self._update_insurance_preview)
        self.ed_ins_house.returnPressed.connect(self.submit_insurance)
        lay.addWidget(self.ed_ins_house)

        prev_frame = QFrame()
        prev_frame.setObjectName("previewPanel")
        prev_lay = QVBoxLayout(prev_frame)
        prev_lay.setContentsMargins(10, 8, 10, 8)
        prev_lay.setSpacing(3)
        p_hdr = QLabel("LIVE-VORSCHAU (DISCORD)")
        p_hdr.setStyleSheet("color: #71717a; font-size: 9px; font-weight: 700; letter-spacing: 0.5px;")
        prev_lay.addWidget(p_hdr)
        self.lbl_ins_preview_title = QLabel("Titel: Name | ID")
        self.lbl_ins_preview_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #f4f4f5;")
        prev_lay.addWidget(self.lbl_ins_preview_title)
        self.lbl_ins_preview_body = QLabel("Datum: -\nHausnummer: -")
        self.lbl_ins_preview_body.setStyleSheet("font-size: 11px; color: #cbd5e1;")
        prev_lay.addWidget(self.lbl_ins_preview_body)
        lay.addWidget(prev_frame)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_back = QPushButton("← Zurück")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.clicked.connect(self.go_menu)
        btn_row.addWidget(btn_back)

        self.btn_ins_submit = QPushButton("Discord-Log erstellen →")
        self.btn_ins_submit.setObjectName("primaryBtn")
        self.btn_ins_submit.setCursor(Qt.PointingHandCursor)
        self.btn_ins_submit.clicked.connect(self.submit_insurance)
        btn_row.addWidget(self.btn_ins_submit, 1)
        lay.addLayout(btn_row)
        return page

    def _update_insurance_preview(self) -> None:
        name = self.ed_ins_name.text().strip() or "Name"
        pid = self.ed_ins_id.text().strip() or "ID"
        datum = self.ed_ins_date.text().strip() or today_date_str()
        house = self.ed_ins_house.text().strip() or "-"
        self.templates = self.data_store.load_templates()
        title, body = render_template(
            self.templates["hausratsversicherung"],
            {
                "name": name,
                "id": pid,
                "datum": datum,
                "hausnummer": house,
                "pruefer": self.config.get("examiner_name", ""),
            },
        )
        self.lbl_ins_preview_title.setText(f"Titel: {title}")
        self.lbl_ins_preview_body.setText(body.replace("**", ""))

    # ------------------------------------------------------------------
    # Page 5: Result & Discord-Log
    # ------------------------------------------------------------------
    def _build_page_result(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.lbl_result_banner = QLabel("ERGEBNIS")
        self.lbl_result_banner.setAlignment(Qt.AlignCenter)
        self.lbl_result_banner.setStyleSheet(
            "background: #24160d; color: #ffffff; border: 1.5px solid #f97316; "
            "border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 800;"
        )
        lay.addWidget(self.lbl_result_banner)

        title_lbl_row = QHBoxLayout()
        title_lbl_row.addWidget(self._field_label("Forum-Titel"))
        title_lbl_row.addStretch(1)
        btn_copy_title = QPushButton("Kopieren")
        btn_copy_title.setCursor(Qt.PointingHandCursor)
        btn_copy_title.setStyleSheet("padding: 2px 8px; font-size: 10px;")
        btn_copy_title.clicked.connect(
            lambda: self._copy_with_toast(self.ed_res_title.text(), "Forum-Titel kopiert!")
        )
        title_lbl_row.addWidget(btn_copy_title)
        lay.addLayout(title_lbl_row)

        self.ed_res_title = QLineEdit()
        lay.addWidget(self.ed_res_title)

        body_lbl_row = QHBoxLayout()
        body_lbl_row.addWidget(self._field_label("Discord-Vorlage"))
        body_lbl_row.addStretch(1)
        btn_copy_body = QPushButton("Kopieren")
        btn_copy_body.setCursor(Qt.PointingHandCursor)
        btn_copy_body.setStyleSheet("padding: 2px 8px; font-size: 10px;")
        btn_copy_body.clicked.connect(
            lambda: self._copy_with_toast(self.ed_res_body.toPlainText(), "Nachricht kopiert!")
        )
        body_lbl_row.addWidget(btn_copy_body)
        lay.addLayout(body_lbl_row)

        self.ed_res_body = QTextEdit()
        self.ed_res_body.setMinimumHeight(112)
        self.ed_res_body.setMaximumHeight(160)
        lay.addWidget(self.ed_res_body)

        self.btn_smart_paste = QPushButton("⚡ Smart-Paste starten (Strg+V: Titel → Text)")
        self.btn_smart_paste.setObjectName("primaryBtn")
        self.btn_smart_paste.setCursor(Qt.PointingHandCursor)
        self.btn_smart_paste.setMinimumHeight(38)
        self.btn_smart_paste.clicked.connect(self.launch_smart_paste)
        lay.addWidget(self.btn_smart_paste)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        btn_edit = QPushButton("← Bearbeiten")
        btn_edit.setCursor(Qt.PointingHandCursor)
        btn_edit.clicked.connect(self._go_back_from_result)
        footer.addWidget(btn_edit)

        btn_new = QPushButton("Neuer Eintrag")
        btn_new.setCursor(Qt.PointingHandCursor)
        btn_new.clicked.connect(self.go_menu)
        footer.addWidget(btn_new, 1)
        lay.addLayout(footer)
        return page

    # ------------------------------------------------------------------
    # Page 6: History
    # ------------------------------------------------------------------
    def _build_page_history(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        hdr = QHBoxLayout()
        tag = QLabel("VERLAUF (LETZTE EINTRÄGE)")
        tag.setObjectName("sectionTag")
        hdr.addWidget(tag)
        hdr.addStretch(1)
        self.btn_hist_clear = QPushButton("Leeren")
        self.btn_hist_clear.setCursor(Qt.PointingHandCursor)
        self.btn_hist_clear.setStyleSheet("padding: 3px 8px; font-size: 10px;")
        self.btn_hist_clear.clicked.connect(self._clear_history)
        hdr.addWidget(self.btn_hist_clear)
        lay.addLayout(hdr)

        self.hist_scroll = QScrollArea()
        self.hist_scroll.setWidgetResizable(True)
        self.hist_scroll.setMinimumHeight(240)
        self.hist_scroll.setMaximumHeight(320)

        self.hist_container = QWidget()
        self.hist_container.setStyleSheet("background: transparent;")
        self.hist_lay = QVBoxLayout(self.hist_container)
        self.hist_lay.setContentsMargins(0, 0, 4, 0)
        self.hist_lay.setSpacing(6)
        self.hist_scroll.setWidget(self.hist_container)
        lay.addWidget(self.hist_scroll)

        btn_back = QPushButton("← Zurück")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.clicked.connect(lambda: self._switch_page(self._history_return_page))
        lay.addWidget(btn_back)
        return page

    def _populate_history(self) -> None:
        while self.hist_lay.count():
            item = self.hist_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        entries = self.history_store.load()
        if not entries:
            empty = QLabel("Noch keine Einträge gespeichert.")
            empty.setObjectName("mutedText")
            empty.setAlignment(Qt.AlignCenter)
            empty.setContentsMargins(0, 36, 0, 36)
            self.hist_lay.addWidget(empty)
            self.hist_lay.addStretch(1)
            return

        for entry in entries[:40]:
            card = QFrame()
            card.setObjectName("innerPanel")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(10, 8, 10, 8)
            c_lay.setSpacing(4)

            top = QHBoxLayout()
            name_lbl = QLabel(f"{entry.get('name', '-')} | {entry.get('id', '-')}")
            name_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #f4f4f5;")
            top.addWidget(name_lbl, 1)

            ts_lbl = QLabel(str(entry.get("timestamp", "")))
            ts_lbl.setStyleSheet("font-size: 10px; color: #71717a;")
            top.addWidget(ts_lbl)
            c_lay.addLayout(top)

            sum_lbl = QLabel(str(entry.get("summary", entry.get("kind", ""))))
            sum_lbl.setStyleSheet("font-size: 11px; color: #f97316; font-weight: 600;")
            c_lay.addWidget(sum_lbl)

            actions = QHBoxLayout()
            actions.setSpacing(6)
            btn_sp = QPushButton("Smart-Paste")
            btn_sp.setCursor(Qt.PointingHandCursor)
            btn_sp.setStyleSheet("padding: 3px 9px; font-size: 10px;")
            btn_sp.clicked.connect(
                lambda checked=False, e=entry: self._smart_paste_entry(e)
            )
            actions.addWidget(btn_sp)

            btn_cp = QPushButton("Text kopieren")
            btn_cp.setCursor(Qt.PointingHandCursor)
            btn_cp.setStyleSheet("padding: 3px 9px; font-size: 10px;")
            btn_cp.clicked.connect(
                lambda checked=False, e=entry: self._copy_with_toast(
                    str(e.get("body", "")), "Text kopiert!"
                )
            )
            actions.addWidget(btn_cp)
            actions.addStretch(1)
            c_lay.addLayout(actions)

            self.hist_lay.addWidget(card)

        self.hist_lay.addStretch(1)

    def _smart_paste_entry(self, entry: dict[str, Any]) -> None:
        self.paste_hud.start_discord_paste(
            str(entry.get("title", "")),
            str(entry.get("body", "")),
            header_title=f"GOVomat · {entry.get('name', 'Smart-Paste')}",
        )
        self.play_beep(1200, 50)
        self.hide()

    def _clear_history(self) -> None:
        res = QMessageBox.question(
            self,
            "Verlauf leeren",
            "Möchtest du wirklich alle gespeicherten Verlaufs-Einträge löschen?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if res == QMessageBox.Yes:
            self.history_store.clear()
            self._populate_history()

    # ------------------------------------------------------------------
    # Navigation & Helpers
    # ------------------------------------------------------------------
    def _field_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("fieldLabel")
        return lbl

    def _restore_game_focus(self) -> None:
        if _win32_is_real_window(self._prev_game_hwnd):
            _win32_force_foreground(self._prev_game_hwnd)

    def _apply_interaction_mode(self, passive: bool, restore_game_focus: bool = False) -> None:
        self._mode_switch_ts = time.monotonic()
        hwnd = int(self.winId()) if self.testAttribute(Qt.WA_WState_Created) else 0

        if not passive:
            # Capture the currently focused game window right before taking focus
            fg = _win32_get_foreground()
            if fg and fg != hwnd:
                self._prev_game_hwnd = fg
            self._is_passive = False
            self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self.setAttribute(Qt.WA_ShowWithoutActivating, False)
            self.lbl_mode_pill.setText("EINGABE")
            self.lbl_mode_pill.setStyleSheet(
                "background: #24160d; color: #f97316; border: 1px solid #4a2914; "
                "border-radius: 5px; padding: 1px 6px; font-size: 9px; font-weight: 800;"
            )
            self.btn_history.setEnabled(True)
            self.btn_settings.setEnabled(True)
            self.btn_hide.setEnabled(True)
            if self.isVisible():
                hwnd = int(self.winId())
                _win32_set_clickthrough(hwnd, passive=False)
                _win32_force_foreground(hwnd)
                self.raise_()
                self.activateWindow()
        else:
            self._is_passive = True
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.lbl_mode_pill.setText("IN-GAME · TASTEN")
            self.lbl_mode_pill.setStyleSheet(
                "background: #1c1426; color: #a87ffb; border: 1px solid #3f2659; "
                "border-radius: 5px; padding: 1px 6px; font-size: 9px; font-weight: 800;"
            )
            if self.isVisible():
                hwnd = int(self.winId())
                _win32_set_clickthrough(hwnd, passive=True)
            if restore_game_focus and _win32_is_real_window(self._prev_game_hwnd):
                QTimer.singleShot(30, self._restore_game_focus)

    def show_passive_safe(self) -> None:
        """Shows the HUD in passive click-through mode without stealing focus from Grand RP."""
        fg = _win32_get_foreground()
        hwnd_existing = int(self.winId()) if self.testAttribute(Qt.WA_WState_Created) else 0
        if fg and fg != hwnd_existing:
            self._prev_game_hwnd = fg
        self._is_passive = True
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.show()
        hwnd = int(self.winId())
        _win32_set_clickthrough(hwnd, passive=True)
        _win32_show_no_activate(hwnd)

    def hide_overlay(self) -> None:
        was_interactive = not self._is_passive
        self.hide()
        if was_interactive and _win32_is_real_window(self._prev_game_hwnd):
            QTimer.singleShot(25, self._restore_game_focus)

    def reset_to_home_hidden(self) -> None:
        """Clears all entered data, resets to first menu page (passive), and hides GOVomat."""
        for ed in (
            self.ed_civ_name,
            self.ed_civ_id,
            self.ed_off_name,
            self.ed_off_id,
            self.ed_org_custom,
            self.ed_ins_name,
            self.ed_ins_id,
            self.ed_ins_house,
            self.ed_res_title,
        ):
            ed.setText("")
        self.ed_res_body.setPlainText("")
        today = today_date_str()
        self.ed_civ_date.setText(today)
        self.ed_off_date.setText(today)
        self.ed_ins_date.setText(today)
        self.chk_off_badge.setChecked(True)
        self.chk_off_passport.setChecked(True)
        self.exam_session = None
        self._last_result_meta = {}
        self._last_entry_page = self.PAGE_MENU
        self._update_insurance_preview()
        self._refresh_org_button_styles()
        self._switch_page(self.PAGE_MENU)
        self.hide()

    def _switch_page(self, page_index: int) -> None:
        was_interactive = not self._is_passive
        target_passive = page_index in self.PASSIVE_PAGES
        self.stack.setCurrentIndex(page_index)
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if w is not None:
                if i == page_index:
                    w.setSizePolicy(w.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Preferred)
                else:
                    w.setSizePolicy(w.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Ignored)
        self.stack.adjustSize()
        self.adjustSize()
        if self._positioned_once:
            self._keep_within_screen()
        self._apply_interaction_mode(
            passive=target_passive,
            restore_game_focus=(was_interactive and target_passive),
        )

    def _apply_config_visuals(self, reposition: bool = False) -> None:
        op = float(self.config.get("opacity", 0.97))
        self.setWindowOpacity(max(0.55, min(1.0, op)))
        hk = str(self.config.get("toggle_hotkey", "end")).lower()
        hk_disp = HOTKEY_DISPLAY.get(hk, hk.upper())
        self.btn_hide.setText(hk_disp)
        self.lbl_menu_footer.setText(
            f"Tasten [7] [8]  •  [{hk_disp}] HUD  •  [F10] Einstellungen"
        )
        self._rebuild_org_buttons()
        if reposition or not self._positioned_once:
            self.reposition_hud()

    def reposition_hud(self) -> None:
        self.adjustSize()
        scr = QApplication.primaryScreen()
        if not scr:
            return
        geo = scr.availableGeometry()
        margin = 20
        pos = str(self.config.get("position", "Oben Rechts"))
        w, h = self.width(), self.height()
        if pos == "Oben Links":
            x, y = geo.x() + margin, geo.y() + margin
        elif pos == "Unten Rechts":
            x, y = geo.right() - w - margin, geo.bottom() - h - margin
        elif pos == "Unten Links":
            x, y = geo.x() + margin, geo.bottom() - h - margin
        elif pos == "Mitte":
            x, y = geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2
        else:  # Oben Rechts
            x, y = geo.right() - w - margin, geo.y() + margin
        self.move(x, y)
        self._positioned_once = True

    def _keep_within_screen(self) -> None:
        scr = QApplication.primaryScreen()
        if not scr:
            return
        geo = scr.availableGeometry()
        x = max(geo.x() + 6, min(self.x(), geo.right() - self.width() - 6))
        y = max(geo.y() + 6, min(self.y(), geo.bottom() - self.height() - 6))
        if x != self.x() or y != self.y():
            self.move(x, y)

    def _show_toast(self, text: str, duration_ms: int = 2000) -> None:
        self.toast_lbl.setText(text)
        self.toast_lbl.setVisible(True)
        self.adjustSize()
        self._toast_timer.start(duration_ms)

    def _hide_toast(self) -> None:
        self.toast_lbl.setVisible(False)
        self.adjustSize()

    def _copy_with_toast(self, text: str, msg: str) -> None:
        copy_text_to_clipboard(text)
        self.play_beep(1250, 45)
        self._show_toast(msg)

    def go_menu(self) -> None:
        self._switch_page(self.PAGE_MENU)
        self.setFocus()

    def go_weapon_role_menu(self) -> None:
        self._switch_page(self.PAGE_WEAPON_ROLE)
        self.setFocus()

    def go_exam_categories(self) -> None:
        if not self.exam_session:
            self.go_menu()
            return
        self._refresh_exam_ui()
        self._switch_page(self.PAGE_EXAM_CATEGORIES)
        self.setFocus()

    def go_civ_input(self) -> None:
        self.ed_civ_name.setText("")
        self.ed_civ_id.setText("")
        self.ed_civ_date.setText(today_date_str())
        self._switch_page(self.PAGE_CIV_INPUT)
        self.ed_civ_name.setFocus()

    def go_officer_input(self) -> None:
        self.ed_off_name.setText("")
        self.ed_off_id.setText("")
        self.ed_off_date.setText(today_date_str())
        self.ed_org_custom.setText("")
        self.chk_off_badge.setChecked(True)
        self.chk_off_passport.setChecked(True)
        self._refresh_org_button_styles()
        self._switch_page(self.PAGE_OFFICER_INPUT)
        self.ed_off_name.setFocus()

    def go_insurance_input(self) -> None:
        self.ed_ins_name.setText("")
        self.ed_ins_id.setText("")
        self.ed_ins_date.setText(today_date_str())
        self.ed_ins_house.setText("")
        self._update_insurance_preview()
        self._switch_page(self.PAGE_INSURANCE_INPUT)
        self.ed_ins_name.setFocus()

    def open_history(self) -> None:
        if self.stack.currentIndex() != self.PAGE_HISTORY:
            self._history_return_page = self.stack.currentIndex()
        self._populate_history()
        self._switch_page(self.PAGE_HISTORY)

    def open_settings(self) -> None:
        self.templates = self.data_store.load_templates()
        self.questions = self.data_store.load_questions()
        was_passive = self._is_passive
        if was_passive:
            self._apply_interaction_mode(passive=False)
        dlg = SettingsDialog(self.config, self.templates, self.questions, parent=self)
        if dlg.exec():
            cfg, tpls, qs = dlg.get_updated_data()
            self.config = cfg
            self.templates = tpls
            self.questions = qs
            self.data_store.save_config(cfg)
            self.data_store.save_templates(tpls)
            self.data_store.save_questions(qs)
            self._apply_config_visuals(reposition=True)
            self._update_insurance_preview()
            if (
                self.stack.currentIndex() in (self.PAGE_EXAM_CATEGORIES, self.PAGE_EXAM_QUESTION)
                and self.exam_session
            ):
                self.exam_session.pass_points = int(self.config.get("pass_points", 5))
                self.exam_session.ko_instant_fail = bool(self.config.get("ko_instant_fail", True))
                self._refresh_exam_ui()
            self._show_toast("Einstellungen gespeichert ✓")
        self._apply_interaction_mode(passive=was_passive, restore_game_focus=was_passive)

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide_overlay()
        elif self._is_passive:
            self.show_passive_safe()
        else:
            fg = _win32_get_foreground()
            hwnd_existing = int(self.winId()) if self.testAttribute(Qt.WA_WState_Created) else 0
            if fg and fg != hwnd_existing:
                self._prev_game_hwnd = fg
            self.show()
            hwnd = int(self.winId())
            _win32_set_clickthrough(hwnd, passive=False)
            _win32_force_foreground(hwnd)
            self.raise_()
            self.activateWindow()

    def handle_passive_key(self, key_name: str, bypass_debounce: bool = False) -> None:
        """Handles global keys when the HUD is visible in click-through In-Game mode."""
        if not self.isVisible() or not self._is_passive:
            return
        if not bypass_debounce and (time.monotonic() - self._mode_switch_ts) < 0.18:
            return

        key = str(key_name or "").lower().strip()
        cur = self.stack.currentIndex()

        if key == "f10":
            self.open_settings()
            return

        if cur == self.PAGE_MENU:
            if key == "7":
                self.go_weapon_role_menu()
            elif key == "8":
                self.go_insurance_input()
            elif key == "esc":
                self.hide_overlay()
        elif cur == self.PAGE_WEAPON_ROLE:
            if key == "7":
                self.go_civ_input()
            elif key == "8":
                self.go_officer_input()
            elif key == "esc":
                self.go_menu()
        elif cur == self.PAGE_EXAM_CATEGORIES:
            if key == "7":
                self.open_exam_category("pflicht")
            elif key == "8":
                self.open_exam_category("mittel")
            elif key == "9":
                self.open_exam_category("ko")
            elif key == "esc":
                self.go_menu()
        elif cur == self.PAGE_EXAM_QUESTION:
            if key == "enter":
                self.mark_active_answer(True)
            elif key == "x":
                self.mark_active_answer(False)
            elif key == "0":
                self.reroll_active_question()
            elif key == "esc":
                self.go_exam_categories()

    # ------------------------------------------------------------------
    # Zivilist Exam Flow
    # ------------------------------------------------------------------
    def start_civ_exam(self) -> None:
        name = self.ed_civ_name.text().strip()
        pid = self.ed_civ_id.text().strip()
        datum = self.ed_civ_date.text().strip() or today_date_str()
        if not name or not pid:
            self._show_toast("Bitte Name und ID eingeben!", 2400)
            self.play_beep(550, 90)
            if not name:
                self.ed_civ_name.setFocus()
            else:
                self.ed_civ_id.setFocus()
            return

        self.exam_session = ExamSession(
            name=name,
            person_id=pid,
            question_pool=self.questions,
            datum=datum,
            pass_points=int(self.config.get("pass_points", 5)),
            ko_instant_fail=bool(self.config.get("ko_instant_fail", True)),
        )
        self._last_entry_page = self.PAGE_EXAM_CATEGORIES
        self._answer_visible = True
        self.answer_box.setVisible(True)
        self._refresh_exam_ui()
        self._switch_page(self.PAGE_EXAM_CATEGORIES)
        self.setFocus()

    def open_exam_category(self, cat_key: str) -> None:
        if not self.exam_session:
            return
        self.exam_session.select_category(cat_key)
        self.play_beep(950, 30)
        self._refresh_exam_ui()
        self._switch_page(self.PAGE_EXAM_QUESTION)
        self.setFocus()

    def open_exam_slot(self, slot_index: int) -> None:
        if not self.exam_session:
            return
        if 0 <= slot_index < len(self.exam_session.slots):
            self.exam_session.active_slot = slot_index
            self.play_beep(950, 30)
            self._refresh_exam_ui()
            self._switch_page(self.PAGE_EXAM_QUESTION)
            self.setFocus()

    def reroll_active_question(self) -> None:
        if not self.exam_session:
            return
        ok = self.exam_session.reroll_current()
        if ok:
            self.play_beep(1050, 35)
            self._refresh_exam_ui()
        else:
            self._show_toast("Keine weitere Frage in dieser Kategorie.", 1800)

    def _toggle_answer_hint(self) -> None:
        self._answer_visible = not self._answer_visible
        self.answer_box.setVisible(self._answer_visible)
        self.btn_toggle_answer.setText("Antwort" if not self._answer_visible else "Antwort ausbl.")
        self.adjustSize()

    def mark_active_answer(self, is_correct: bool) -> None:
        if not self.exam_session:
            return
        idx = self.exam_session.active_slot
        self.exam_session.mark_answer(idx, is_correct)
        self.play_beep(1350 if is_correct else 520, 45)
        if self.exam_session.is_complete():
            self.finish_civ_exam()
            return
        self.exam_session.advance_after_answer(idx)
        self._refresh_exam_ui()
        self._switch_page(self.PAGE_EXAM_CATEGORIES)
        self.setFocus()

    def _refresh_exam_ui(self) -> None:
        sess = self.exam_session
        if not sess:
            return

        person_txt = f"{sess.name} | {sess.person_id}"
        self.lbl_cat_person.setText(person_txt)
        self.lbl_exam_person.setText(person_txt)

        score = sess.score()
        max_p = sess.max_points()
        ko_fail = sess.ko_instant_fail and sess.ko_failed()
        if ko_fail:
            score_txt = f"{score}/{max_p} Pkt · K.O.!"
            score_style = (
                "background: #2a1417; color: #f87171; border: 1px solid #ef4444; "
                "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 800;"
            )
        elif sess.is_passed():
            score_txt = f"{score}/{max_p} Pkt · Bestanden"
            score_style = (
                "background: #24160d; color: #f97316; border: 1px solid #f97316; "
                "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 800;"
            )
        else:
            score_txt = f"{score}/{max_p} Pkt · ab {sess.pass_points} best."
            score_style = (
                "background: #101012; color: #ffffff; border: 1px solid #262628; "
                "border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700;"
            )
        self.lbl_cat_score.setText(score_txt)
        self.lbl_cat_score.setStyleSheet(score_style)
        self.lbl_exam_score.setText(score_txt)
        self.lbl_exam_score.setStyleSheet(score_style)

        # Update Kategorie-Auswahl-HUD cards
        for cat in CATEGORY_ORDER:
            cm = CATEGORY_META[cat]
            answered, correct, total = sess.category_progress(cat)
            c_lbl = self._cat_hud_counts[cat]
            badge = self._cat_hud_badges[cat]
            if answered >= total:
                c_lbl.setText(f"✓ {answered}/{total} erledigt · {correct} richtig")
                c_lbl.setStyleSheet("font-size: 11px; color: #f97316; font-weight: 700;")
                badge.setText("✓")
                badge.setStyleSheet(
                    "background: #24160d; color: #f97316; border: 1.5px solid #f97316; "
                    "border-radius: 7px; font-size: 13px; font-weight: 800;"
                )
            else:
                c_lbl.setText(f"{answered}/{total} erledigt · {correct} richtig")
                c_lbl.setStyleSheet("font-size: 11px; color: #a1a1aa;")
                badge.setText(cm["key"])
                badge.setStyleSheet(
                    f"background: #101012; color: {cm['color']}; border: 1.5px solid {cm['color']}; "
                    "border-radius: 7px; font-size: 13px; font-weight: 800;"
                )

        # Active question card
        active_slot = sess.slots[sess.active_slot]
        active_cat = active_slot["category"]
        meta = CATEGORY_META[active_cat]
        self.lbl_q_badge.setText(
            f"{meta['label']} {active_slot['cat_index']} von {active_slot['cat_total']}"
        )
        badge_bg = "#24160d" if active_cat == "pflicht" else ("#1c1426" if active_cat == "mittel" else "#261316")
        self.lbl_q_badge.setStyleSheet(
            f"background: {badge_bg}; color: {meta['color']}; border: 1px solid {meta['color']}; "
            "border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 800;"
        )
        self.lbl_q_text.setText(active_slot["question"])
        ans = active_slot.get("answer", "").strip()
        self.lbl_q_answer.setText(ans if ans else "Keine Musterantwort hinterlegt.")
        self.btn_toggle_answer.setText("Antwort ausbl." if self._answer_visible else "Antwort")

        # Highlight existing mark on active slot
        res = active_slot["result"]
        if res is True:
            self.btn_mark_correct.setText("✓ Richtig (gewählt) [Enter]")
            self.btn_mark_wrong.setText("✕ Falsch [X]")
        elif res is False:
            self.btn_mark_correct.setText("✓ Richtig [Enter]")
            self.btn_mark_wrong.setText("✕ Falsch (gewählt) [X]")
        else:
            self.btn_mark_correct.setText("✓ Richtig [Enter]")
            self.btn_mark_wrong.setText("✕ Falsch [X]")

        # Progress chips P1..P4, M1..M2, KO
        for i, chip in enumerate(self._slot_chips):
            if i >= len(sess.slots):
                chip.setVisible(False)
                continue
            slot = sess.slots[i]
            chip.setVisible(True)
            chip.setText(slot["chip_label"])
            is_active = i == sess.active_slot
            border_w = "2px" if is_active else "1px"
            if slot["result"] is True:
                bg, fg, bd = "#24160d", "#f97316", "#fb923c" if is_active else "#f97316"
            elif slot["result"] is False:
                bg, fg, bd = "#1c1426", "#a87ffb", "#c4b5fd" if is_active else "#a87ffb"
            else:
                bg, fg, bd = "#18181a", "#ffffff", "#f97316" if is_active else "#262628"
            chip.setStyleSheet(
                f"QPushButton {{ background: {bg}; color: {fg}; border: {border_w} solid {bd}; "
                "border-radius: 6px; padding: 2px; font-size: 10px; font-weight: 700; }"
            )

        if sess.is_complete():
            self.btn_finish_exam.setText("Auswerten & Log erstellen →")
        else:
            open_cnt = sess.max_points() - sess.answered_count()
            self.btn_finish_exam.setText(f"Vorzeitig auswerten ({open_cnt} offen) →")
        self.adjustSize()

    def finish_civ_exam(self) -> None:
        sess = self.exam_session
        if not sess:
            return
        if not sess.is_complete():
            open_cnt = sess.max_points() - sess.answered_count()
            reply = QMessageBox.question(
                self,
                "Prüfung unvollständig",
                f"Es sind noch {open_cnt} Frage(n) offen. Trotzdem jetzt auswerten?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        self.templates = self.data_store.load_templates()
        passed = sess.is_passed()
        tpl_key = "waffenschein_zivilist_bestanden" if passed else "waffenschein_zivilist_nicht_bestanden"
        ctx = sess.build_template_context(self.config.get("examiner_name", ""))
        title, body = render_template(self.templates[tpl_key], ctx)

        if passed:
            banner_text = f"BESTANDEN ({sess.score()}/{sess.max_points()} Pkt)"
            banner_style = (
                "background: #24160d; color: #ffffff; border: 1.5px solid #f97316; "
                "border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 800;"
            )
            summary = f"Waffenschein Zivilist · Bestanden ({sess.score()}/{sess.max_points()})"
        else:
            extra = " · K.O." if (sess.ko_instant_fail and sess.ko_failed()) else ""
            banner_text = f"NICHT BESTANDEN ({sess.score()}/{sess.max_points()} Pkt{extra})"
            banner_style = (
                "background: #261316; color: #ffffff; border: 1.5px solid #ef4444; "
                "border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 800;"
            )
            summary = f"Waffenschein Zivilist · Nicht bestanden ({sess.score()}/{sess.max_points()}{extra})"

        self._show_result(
            kind="waffenschein_zivilist",
            name=sess.name,
            person_id=sess.person_id,
            summary=summary,
            title=title,
            body=body,
            banner_text=banner_text,
            banner_style=banner_style,
            back_page=self.PAGE_EXAM_CATEGORIES,
        )

    # ------------------------------------------------------------------
    # Beamter Flow
    # ------------------------------------------------------------------
    def submit_officer(self) -> None:
        name = self.ed_off_name.text().strip()
        pid = self.ed_off_id.text().strip()
        datum = self.ed_off_date.text().strip() or today_date_str()
        org = self.ed_org_custom.text().strip() or self._selected_org or "Unbekannt"

        if not name or not pid:
            self._show_toast("Bitte Name und ID eingeben!", 2400)
            self.play_beep(550, 90)
            if not name:
                self.ed_off_name.setFocus()
            else:
                self.ed_off_id.setFocus()
            return

        checks = []
        if self.chk_off_badge.isChecked():
            checks.append("Dienstausweis")
        if self.chk_off_passport.isChecked():
            checks.append("Reisepass")
        nachweise = " & ".join(checks) if checks else "-"

        self.templates = self.data_store.load_templates()
        title, body = render_template(
            self.templates["waffenschein_beamter"],
            {
                "name": name,
                "id": pid,
                "datum": datum,
                "organisation": org,
                "nachweise": nachweise,
                "pruefer": self.config.get("examiner_name", ""),
            },
        )
        self._show_result(
            kind="waffenschein_beamter",
            name=name,
            person_id=pid,
            summary=f"Waffenschein Beamter · {org}",
            title=title,
            body=body,
            banner_text=f"BEAMTER · {org}",
            banner_style=(
                "background: #1c1426; color: #ffffff; border: 1.5px solid #a87ffb; "
                "border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 800;"
            ),
            back_page=self.PAGE_OFFICER_INPUT,
        )

    # ------------------------------------------------------------------
    # Hausratsversicherung Flow
    # ------------------------------------------------------------------
    def submit_insurance(self) -> None:
        name = self.ed_ins_name.text().strip()
        pid = self.ed_ins_id.text().strip()
        datum = self.ed_ins_date.text().strip() or today_date_str()
        house = self.ed_ins_house.text().strip()

        if not name or not pid or not house:
            self._show_toast("Bitte Name, ID und Hausnummer eingeben!", 2400)
            self.play_beep(550, 90)
            if not name:
                self.ed_ins_name.setFocus()
            elif not pid:
                self.ed_ins_id.setFocus()
            else:
                self.ed_ins_house.setFocus()
            return

        self.templates = self.data_store.load_templates()
        title, body = render_template(
            self.templates["hausratsversicherung"],
            {
                "name": name,
                "id": pid,
                "datum": datum,
                "hausnummer": house,
                "pruefer": self.config.get("examiner_name", ""),
            },
        )
        self._show_result(
            kind="hausratsversicherung",
            name=name,
            person_id=pid,
            summary=f"Hausratsversicherung · Haus {house}",
            title=title,
            body=body,
            banner_text=f"HAUSRATSVERSICHERUNG · HAUS {house}",
            banner_style=(
                "background: #1c1426; color: #ffffff; border: 1.5px solid #a87ffb; "
                "border-radius: 9px; padding: 8px 10px; font-size: 13px; font-weight: 800;"
            ),
            back_page=self.PAGE_INSURANCE_INPUT,
        )

    # ------------------------------------------------------------------
    # Result & Smart-Paste
    # ------------------------------------------------------------------
    def _show_result(
        self,
        kind: str,
        name: str,
        person_id: str,
        summary: str,
        title: str,
        body: str,
        banner_text: str,
        banner_style: str,
        back_page: int,
    ) -> None:
        self._last_entry_page = back_page
        self._last_result_meta = {
            "kind": kind,
            "name": name,
            "id": person_id,
            "summary": summary,
        }
        self.lbl_result_banner.setText(banner_text)
        self.lbl_result_banner.setStyleSheet(banner_style)
        self.ed_res_title.setText(title)
        self.ed_res_body.setPlainText(body)

        self.history_store.add_entry(
            kind=kind,
            name=name,
            person_id=person_id,
            summary=summary,
            title=title,
            body=body,
        )
        self.play_beep(1400, 60)
        self._switch_page(self.PAGE_RESULT)

    def _go_back_from_result(self) -> None:
        self._switch_page(self._last_entry_page)

    def launch_smart_paste(self) -> None:
        title = self.ed_res_title.text().strip()
        body = self.ed_res_body.toPlainText().strip()
        if not title and not body:
            self._show_toast("Kein Text zum Einfügen vorhanden!")
            return
        label = self._last_result_meta.get("name") or "Discord-Log"
        self.paste_hud.start_discord_paste(
            title=title,
            body=body,
            header_title=f"GOVomat · {label}",
        )
        self.play_beep(1250, 50)
        self.hide()

    # ------------------------------------------------------------------
    # Dragging & Keyboard Events
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and event.position().y() <= self.header_bar.height() + 8:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        focus_w = QApplication.focusWidget()
        in_text_input = isinstance(focus_w, (QLineEdit, QTextEdit))
        key = event.key()
        cur = self.stack.currentIndex()

        if key == Qt.Key_Escape:
            if cur == self.PAGE_MENU:
                self.hide()
            elif cur == self.PAGE_HISTORY:
                self._switch_page(self._history_return_page)
            elif cur == self.PAGE_RESULT:
                self._go_back_from_result()
            elif cur == self.PAGE_EXAM_QUESTION:
                self.go_exam_categories()
            elif cur in (self.PAGE_CIV_INPUT, self.PAGE_OFFICER_INPUT):
                self.go_weapon_role_menu()
            else:
                self.go_menu()
            event.accept()
            return

        if not in_text_input:
            if cur == self.PAGE_MENU:
                if key == Qt.Key_7:
                    self.go_weapon_role_menu()
                    event.accept()
                    return
                if key == Qt.Key_8:
                    self.go_insurance_input()
                    event.accept()
                    return
            elif cur == self.PAGE_WEAPON_ROLE:
                if key == Qt.Key_7:
                    self.go_civ_input()
                    event.accept()
                    return
                if key == Qt.Key_8:
                    self.go_officer_input()
                    event.accept()
                    return
            elif cur == self.PAGE_EXAM_CATEGORIES:
                if key == Qt.Key_7:
                    self.open_exam_category("pflicht")
                    event.accept()
                    return
                if key == Qt.Key_8:
                    self.open_exam_category("mittel")
                    event.accept()
                    return
                if key == Qt.Key_9:
                    self.open_exam_category("ko")
                    event.accept()
                    return
            elif cur == self.PAGE_EXAM_QUESTION:
                if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_R):
                    self.mark_active_answer(True)
                    event.accept()
                    return
                if key in (Qt.Key_X, Qt.Key_F):
                    self.mark_active_answer(False)
                    event.accept()
                    return
                if key == Qt.Key_0:
                    self.reroll_active_question()
                    event.accept()
                    return

        super().keyPressEvent(event)


def build_tray_icon(app: QApplication, hud: GovomatHUD, icon: QIcon) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("GOVomat – Grand RP GOV Tool")

    menu = QMenu()
    act_toggle = QAction("GOVomat öffnen / ausblenden", menu)
    act_toggle.triggered.connect(hud.toggle_visibility)
    menu.addAction(act_toggle)

    act_settings = QAction("Einstellungen & Vorlagen", menu)
    act_settings.triggered.connect(lambda: (hud.show(), hud.raise_(), hud.open_settings()))
    menu.addAction(act_settings)

    menu.addSeparator()

    act_quit = QAction("Beenden", menu)
    act_quit.triggered.connect(app.quit)
    menu.addAction(act_quit)

    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: hud.toggle_visibility() if reason == QSystemTrayIcon.Trigger else None
    )
    tray.show()
    return tray


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    load_bundled_inter_font()

    icon = create_app_icon(64)
    app.setWindowIcon(icon)

    hud = GovomatHUD()
    hud.show_passive_safe()

    signals = GlobalHotkeySignals()
    signals.toggle_requested.connect(hud.toggle_visibility)
    signals.ctrl_v_pressed.connect(hud.paste_hud.on_user_ctrl_v)
    signals.passive_key_pressed.connect(hud.handle_passive_key)

    listener = GlobalHotkeyListener(
        hotkey_getter=lambda: hud.config.get("toggle_hotkey", "end"),
        paste_active_getter=hud.paste_hud.is_queue_active,
        signals=signals,
        passive_active_getter=lambda: hud.isVisible() and hud.is_passive_mode(),
    )
    listener.start()

    tray = build_tray_icon(app, hud, icon)
    # Keep references alive for app lifetime
    app._govomat_refs = (hud, listener, tray, signals)  # type: ignore[attr-defined]

    app.aboutToQuit.connect(listener.stop)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
