"""
Floating Smart-Paste Helper Pill for GOVomat.

Queues [Forum-Titel -> Nachricht]:
- Immediately copies Step 1 (Forum-Titel) to the Windows clipboard.
- When Ctrl+V is pressed (detected globally by GOVomat's listener), waits 300ms so
  Discord finishes reading Step 1, then automatically swaps the clipboard to Step 2.
- If Step 2 ends with a Discord emoji shortcode like `:ja:` or `:nein:` (or `:ja` / `:nein`),
  strips it from the clipboard payload, waits until Ctrl is physically released,
  types `:ja` / `:nein` (no trailing colon!), waits briefly for Discord's emoji menu,
  and presses Tab so Discord converts it into the custom emoji.
- After the final Ctrl+V, emits `queue_finished` and auto-closes cleanly.
- Never steals window focus from Discord / Grand RP.
"""

from __future__ import annotations

import ctypes
import os
import re
import sys
import time
from typing import Callable

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from window_animator import WindowAnimator

_TRAILING_EMOJI_RE = re.compile(r"(?<![<\w])(:[A-Za-z_][A-Za-z0-9_+-]*):?$")
_WIN32_INPUT_ENABLED = (
    sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM", "").lower() != "offscreen"
)


def split_trailing_discord_emoji(text: str) -> tuple[str, str]:
    """
    If `text` ends with a Discord shortcode emoji (e.g. `:ja:`, `:nein:`, `:ja`, or `:nein`),
    strips it from the text and returns `(prefix, ":ja")` (without any trailing colon).
    Full custom emoji IDs (`<:ja:123456>`), times (`12:30`), and plain text are untouched.
    """
    raw = str(text or "")
    trimmed = raw.rstrip()
    m = _TRAILING_EMOJI_RE.search(trimmed)
    if m:
        return trimmed[: m.start()], m.group(1)
    return raw, ""


def _is_ctrl_physically_held() -> bool:
    if not _WIN32_INPUT_ENABLED:
        return False
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x11) & 0x8000)
    except Exception:
        return False


def _default_type_text(text: str) -> None:
    if not _WIN32_INPUT_ENABLED:
        return
    try:
        from pynput.keyboard import Controller

        Controller().type(str(text))
    except Exception:
        pass


def _default_press_tab() -> None:
    if not _WIN32_INPUT_ENABLED:
        return
    try:
        from pynput.keyboard import Controller, Key

        Controller().tap(Key.tab)
    except Exception:
        pass


def copy_text_to_clipboard(text: str) -> bool:
    """Copies plain Unicode text to the Windows clipboard with brief retry loop."""
    txt = str(text or "")
    cb = QApplication.clipboard()
    for _ in range(10):
        cb.setText(txt)
        QApplication.processEvents()
        if cb.text() == txt:
            return True
        time.sleep(0.025)
    return cb.text() == txt


class SmartPasteHUD(QWidget):
    """
    Always-on-top, non-focus-stealing top-center floating pill for 2-step Discord paste:
      1. Forum-Titel
      2. Nachricht (with automatic `:ja`/`:nein` + Tab for trailing Discord emojis)
    """

    queue_finished = Signal()

    def __init__(
        self,
        beep_fn: Callable[[int, int], None] | None = None,
        type_text_fn: Callable[[str], None] | None = None,
        press_tab_fn: Callable[[], None] | None = None,
        ctrl_held_fn: Callable[[], bool] | None = None,
        emoji_tab_delay_ms: int = 260,
    ):
        super().__init__()
        self._beep_fn = beep_fn
        self._type_text_fn = type_text_fn or _default_type_text
        self._press_tab_fn = press_tab_fn or _default_press_tab
        self._ctrl_held_fn = ctrl_held_fn or _is_ctrl_physically_held
        self._emoji_tab_delay_ms = int(emoji_tab_delay_ms)
        self._no_activate = True
        self._steps: list[dict[str, object]] = []
        self._current_idx = 0
        self._active = False
        self._advancing = False
        self._colon_wait_ticks = 0
        self._header_title = "GOVomat Smart-Paste"

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.dismiss)

        self._init_ui()

    def _init_ui(self) -> None:
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint
            | Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.card = QFrame()
        self.card.setObjectName("smartPasteCard")
        self.card.setStyleSheet(
            """
            QFrame#smartPasteCard {
                background-color: rgba(16, 16, 18, 248);
                border: 1.5px solid #f97316;
                border-radius: 12px;
            }
            """
        )
        outer.addWidget(self.card)

        main_lay = QVBoxLayout(self.card)
        main_lay.setContentsMargins(14, 10, 14, 10)
        main_lay.setSpacing(7)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.dot_lbl = QLabel()
        self.dot_lbl.setFixedSize(9, 9)
        self.dot_lbl.setStyleSheet("background-color: #f97316; border-radius: 4px; border: none;")
        top_row.addWidget(self.dot_lbl)

        self.title_lbl = QLabel("GOVomat Smart-Paste")
        self.title_lbl.setStyleSheet(
            "color: #ffffff; font-size: 12px; font-weight: 700; border: none; background: transparent;"
        )
        top_row.addWidget(self.title_lbl, 1)

        self.badge_lbl = QLabel("Schritt 1/2")
        self.badge_lbl.setStyleSheet(
            "background: #1c1426; color: #a87ffb; border: 1px solid #4a2d73; "
            "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 700;"
        )
        top_row.addWidget(self.badge_lbl)

        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setStyleSheet(
            "QPushButton { background: #18181a; color: #a1a1aa; border: 1px solid #262628; "
            "border-radius: 6px; font-size: 11px; font-weight: bold; padding: 0px; }"
            "QPushButton:hover { background: #2a2a30; color: #ffffff; border-color: #f97316; }"
        )
        self.btn_close.clicked.connect(self.dismiss)
        top_row.addWidget(self.btn_close)
        main_lay.addLayout(top_row)

        self.hint_lbl = QLabel("Jetzt in Discord Strg+V drücken...")
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setStyleSheet(
            "color: #ffffff; font-size: 11px; font-weight: 500; border: none; background: transparent;"
        )
        main_lay.addWidget(self.hint_lbl)

        self.btn_row = QHBoxLayout()
        self.btn_row.setSpacing(6)
        self._step_buttons: list[QPushButton] = []
        main_lay.addLayout(self.btn_row)

    def is_queue_active(self) -> bool:
        return bool(self._active and self._steps and 0 <= self._current_idx < len(self._steps))

    def start_discord_paste(self, title: str, body: str, header_title: str = "GOVomat Smart-Paste") -> None:
        steps: list[dict[str, object]] = []
        if str(title or "").strip():
            steps.append(
                {
                    "label": "Forum-Titel",
                    "value": str(title),
                    "hint": "1. Forum-Titel ist kopiert → Jetzt in Discord Strg+V drücken.",
                    "auto_emoji_trigger": "",
                }
            )
        if str(body or "").strip():
            paste_body, emoji_trigger = split_trailing_discord_emoji(str(body))
            hint = (
                f"2. Nachricht ist kopiert → Strg+V drücken ({emoji_trigger} + Tab wird automatisch getippt)."
                if emoji_trigger
                else "2. Nachricht ist kopiert → Jetzt in das Textfeld Strg+V drücken."
            )
            steps.append(
                {
                    "label": "Nachricht",
                    "value": paste_body,
                    "hint": hint,
                    "auto_emoji_trigger": emoji_trigger,
                }
            )
        self.start_queue(header_title, steps)

    def start_queue(self, header_title: str, steps: list[dict[str, object]]) -> None:
        valid_steps = [s for s in (steps or []) if str(s.get("value", "")).strip()]
        if not valid_steps:
            return

        self._steps = valid_steps
        self._current_idx = 0
        self._active = True
        self._advancing = False
        self._colon_wait_ticks = 0
        self._header_title = str(header_title or "GOVomat Smart-Paste")

        for b in self._step_buttons:
            b.hide()
            b.setParent(None)
            b.deleteLater()
        self._step_buttons = []

        for i, st in enumerate(self._steps):
            btn = QPushButton(f"{i + 1}. {st['label']}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, idx=i: self._select_step(idx, manual=True))
            self.btn_row.addWidget(btn)
            self._step_buttons.append(btn)

        self._apply_current_step()
        self._reposition_top_center()

        self._auto_hide_timer.stop()
        self._auto_hide_timer.start(90000)

        if not self.isVisible() or getattr(self, "_is_animating_close", False):
            WindowAnimator.animate_open(
                self, target_opacity=0.97, duration=150, slide_distance=-8, no_activate=True
            )
        else:
            self.setWindowOpacity(0.97)
            self.show()

    def _reposition_top_center(self) -> None:
        self.setMinimumWidth(420)
        self.setMaximumWidth(560)
        self.adjustSize()
        scr = QApplication.primaryScreen()
        if scr:
            geo = scr.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + 24
            self._normal_pos = QPoint(x, y)
            self.move(self._normal_pos)

    def _style_step_buttons(self) -> None:
        for i, btn in enumerate(self._step_buttons):
            if i == self._current_idx and self._active:
                btn.setStyleSheet(
                    "QPushButton { background: #24160d; color: #ffffff; border: 1.5px solid #f97316; "
                    "border-radius: 7px; padding: 5px 12px; font-size: 11px; font-weight: 700; }"
                    "QPushButton:hover { background: #331e11; }"
                )
            elif i < self._current_idx:
                btn.setStyleSheet(
                    "QPushButton { background: #101012; color: #71717a; border: 1px solid #262628; "
                    "border-radius: 7px; padding: 5px 12px; font-size: 11px; font-weight: 600; }"
                    "QPushButton:hover { background: #18181a; color: #ffffff; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #18181a; color: #ffffff; border: 1px solid #262628; "
                    "border-radius: 7px; padding: 5px 12px; font-size: 11px; font-weight: 600; }"
                    "QPushButton:hover { background: #222226; border-color: #a87ffb; }"
                )

    def _apply_current_step(self) -> None:
        if not (0 <= self._current_idx < len(self._steps)):
            return
        st = self._steps[self._current_idx]
        copy_text_to_clipboard(str(st["value"]))
        total = len(self._steps)
        self.title_lbl.setText(self._header_title)
        self.badge_lbl.setText(f"Schritt {self._current_idx + 1}/{total} · Strg+V")
        self.badge_lbl.setStyleSheet(
            "background: #1c1426; color: #a87ffb; border: 1px solid #4a2d73; "
            "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 700;"
        )
        self.dot_lbl.setStyleSheet("background-color: #f97316; border-radius: 4px; border: none;")
        self.hint_lbl.setText(str(st["hint"]))
        self._style_step_buttons()
        self._reposition_top_center()

    def _select_step(self, idx: int, manual: bool = False) -> None:
        if not (0 <= idx < len(self._steps)):
            return
        self._current_idx = idx
        self._active = True
        self._advancing = False
        self._colon_wait_ticks = 0
        self._auto_hide_timer.start(90000)
        self._apply_current_step()

    def on_user_ctrl_v(self) -> None:
        """Called on the Qt main thread when Ctrl+V is pressed globally."""
        if not self.is_queue_active() or self._advancing:
            return
        self._advancing = True
        QTimer.singleShot(300, self._advance_after_paste)

    def _advance_after_paste(self) -> None:
        if not self.is_queue_active():
            self._advancing = False
            return

        step = self._steps[self._current_idx]
        emoji_trigger = str(step.get("auto_emoji_trigger", "") or "")
        if emoji_trigger:
            self._complete_emoji_then_finish(emoji_trigger, retries=0)
            return

        self._advancing = False
        self._finish_step_advance()

    def _complete_emoji_then_finish(self, emoji_trigger: str, retries: int = 0) -> None:
        if not self.is_queue_active():
            self._advancing = False
            return
        if self._ctrl_held_fn() and retries < 40:
            self._colon_wait_ticks = retries + 1
            QTimer.singleShot(
                25, lambda: self._complete_emoji_then_finish(emoji_trigger, retries + 1)
            )
            return
        if retries < 40:
            try:
                self._type_text_fn(emoji_trigger)
            except Exception:
                pass
            if self._emoji_tab_delay_ms > 0:
                QTimer.singleShot(self._emoji_tab_delay_ms, self._press_tab_and_finish)
                return
            self._press_tab_and_finish()
            return
        self._advancing = False
        self._colon_wait_ticks = 0
        self._finish_step_advance()

    def _press_tab_and_finish(self) -> None:
        if not self.is_queue_active():
            self._advancing = False
            return
        try:
            self._press_tab_fn()
        except Exception:
            pass
        self._advancing = False
        self._colon_wait_ticks = 0
        self._finish_step_advance()

    def _finish_step_advance(self) -> None:
        next_idx = self._current_idx + 1
        if next_idx < len(self._steps):
            self._current_idx = next_idx
            self._apply_current_step()
            self._auto_hide_timer.start(90000)
        else:
            self._current_idx = len(self._steps)
            self._active = False
            self.badge_lbl.setText("FERTIG ✓")
            self.badge_lbl.setStyleSheet(
                "background: #24160d; color: #f97316; border: 1px solid #f97316; "
                "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 800;"
            )
            self.hint_lbl.setText("Alles eingefügt! Fenster schließt automatisch...")
            self._style_step_buttons()
            self._reposition_top_center()
            self.queue_finished.emit()
            self._auto_hide_timer.start(700)

    def dismiss(self) -> None:
        self._active = False
        self._advancing = False
        self._colon_wait_ticks = 0
        self._auto_hide_timer.stop()
        if self.isVisible():
            WindowAnimator.animate_close(self, on_finished=self.hide, duration=140, slide_distance=-8)
