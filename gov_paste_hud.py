"""
Ultra-Easy Safe Local Paste Queue & Floating Helper Pill for GOV Mode (v1.7.2+).

100% local, zero Discord API calls, zero ban risk:
- Queues [Screenshot -> Text] (or [ENDE-Screenshot -> 'ENDE' -> Updated START-Edit] on shift end).
- Automatically places step 1 (Screenshot PNG) into the Windows clipboard.
- Passively listens for Ctrl+V and after a 300ms safety delay (so Discord finishes
  reading the image) automatically swaps the clipboard to the next item in the queue!
- Displays a sleek floating helper pill showing the current step plus 1-click manual
  copy buttons (Foto / Text / START-Edit) in case the user wants to re-copy any step.
"""

import os
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton
)
from PySide6.QtCore import Qt, QTimer, QMimeData, QUrl, QPoint
from PySide6.QtGui import QImage, QPixmap

from window_animator import WindowAnimator
from font_manager import format_qss_font_family


def copy_image_to_clipboard(image_path):
    """Copies a local PNG/JPG screenshot to the Windows clipboard for instant Discord Ctrl+V."""
    if not image_path or not os.path.isfile(image_path):
        return False
    img = QImage(image_path)
    if img.isNull():
        return False
    mime = QMimeData()
    mime.setImageData(img)
    mime.setUrls([QUrl.fromLocalFile(os.path.abspath(image_path))])
    QApplication.clipboard().setMimeData(mime)
    return True


def copy_text_to_clipboard(text):
    """
    Copies plain Unicode text to the Windows clipboard, retrying briefly if
    Windows Clipboard History or Discord still holds the clipboard open after an image copy.
    """
    import time

    txt = str(text or "")
    cb = QApplication.clipboard()
    for _ in range(10):
        cb.setText(txt)
        QApplication.processEvents()
        if cb.text() == txt:
            return True
        time.sleep(0.03)
    return cb.text() == txt


class GovLocalPasteHUD(QWidget):
    """
    Compact always-on-top floating pill for Safe Local GOV Mode.
    Tracks a paste queue like:
      - START:    [Foto, START-Text]
      - Activity: [Foto, Aktivitäts-Name]
      - ENDE:     [ENDE-Foto, 'ENDE', Aktualisierter START-Text zum Bearbeiten]
    Automatically advances to the next clipboard item 300ms after each Ctrl+V!
    """

    def __init__(self, beep_fn=None):
        super().__init__()
        self._beep_fn = beep_fn
        self._no_activate = True
        self._steps = []       # list of dicts: {"kind": "image"|"text", "label": str, "value": str, "hint": str}
        self._current_idx = 0
        self._active = False
        self._advancing = False
        self._font_family = "Inter"

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.dismiss)

        self._init_ui()

    def _init_ui(self):
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.card = QFrame()
        self.card.setObjectName("govPasteCard")
        outer.addWidget(self.card)

        main_lay = QVBoxLayout(self.card)
        main_lay.setContentsMargins(14, 10, 14, 10)
        main_lay.setSpacing(6)

        # Top row: Dot + Title + Step Counter + Close button
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.dot_lbl = QLabel()
        self.dot_lbl.setFixedSize(10, 10)
        self.dot_lbl.setStyleSheet("background-color: #4bd4a3; border-radius: 5px; border: none;")
        top_row.addWidget(self.dot_lbl)

        self.title_lbl = QLabel("GOV Lokal-Paste bereit")
        self.title_lbl.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; border: none; background: transparent;")
        top_row.addWidget(self.title_lbl, 1)

        self.badge_lbl = QLabel("Schritt 1/2")
        self.badge_lbl.setStyleSheet(
            "background: #10241b; color: #4bd4a3; border: 1px solid #1f4d39; "
            "border-radius: 6px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
        )
        top_row.addWidget(self.badge_lbl)

        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(22, 22)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setStyleSheet(
            "QPushButton { background: #1c1c24; color: #a1a1aa; border: 1px solid #2b2b36; border-radius: 6px; font-size: 11px; font-weight: bold; padding: 0px; }"
            "QPushButton:hover { background: #ef4444; color: #ffffff; border-color: #ef4444; }"
        )
        self.btn_close.clicked.connect(self.dismiss)
        top_row.addWidget(self.btn_close)
        main_lay.addLayout(top_row)

        # Instruction line
        self.hint_lbl = QLabel("In Discord jetzt Strg+V drücken...")
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setStyleSheet("color: #d4d4d8; font-size: 11px; font-weight: 500; border: none; background: transparent;")
        main_lay.addWidget(self.hint_lbl)

        # Quick manual re-copy buttons row
        self.btn_row = QHBoxLayout()
        self.btn_row.setSpacing(6)
        self._step_buttons = []
        main_lay.addLayout(self.btn_row)

        self.apply_font("Inter")

    def apply_font(self, font_family="Inter"):
        self._font_family = str(font_family or "Inter")
        qss_font = format_qss_font_family(self._font_family)
        self.card.setStyleSheet(f"""
            QFrame#govPasteCard {{
                background-color: rgba(16, 16, 20, 245);
                border: 1.5px solid #4bd4a3;
                border-radius: 12px;
                font-family: {qss_font};
            }}
        """)

    def is_queue_active(self):
        return bool(self._active and self._steps and 0 <= self._current_idx < len(self._steps))

    def start_queue(self, header_title, steps, font_family=None):
        """
        Starts a new smart Ctrl+V paste queue.
        Each step dict: {"kind": "image"|"text", "label": str, "value": str, "hint": str}
        """
        valid_steps = [s for s in (steps or []) if s.get("value")]
        if not valid_steps:
            return
        if font_family:
            self.apply_font(font_family)

        self._steps = valid_steps
        self._current_idx = 0
        self._active = True
        self._advancing = False
        self._header_title = str(header_title or "GOV Lokal-Paste")

        # Rebuild step quick-copy buttons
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
        self._auto_hide_timer.start(90000)  # stays helpful up to 90s until completed

        if not self.isVisible() or getattr(self, "_is_animating_close", False):
            WindowAnimator.animate_open(self, target_opacity=0.97, duration=150, slide_distance=-8, no_activate=True)
        else:
            self.setWindowOpacity(0.97)
            self.show()

    def _reposition_top_center(self):
        self.setMinimumWidth(440)
        self.setMaximumWidth(560)
        self.adjustSize()
        scr = QApplication.primaryScreen()
        if scr:
            geo = scr.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + 26
            self._normal_pos = QPoint(x, y)
            self.move(self._normal_pos)

    def _copy_step(self, step):
        if step["kind"] == "image":
            return copy_image_to_clipboard(step["value"])
        return copy_text_to_clipboard(step["value"])

    def _style_step_buttons(self):
        for i, btn in enumerate(self._step_buttons):
            if i == self._current_idx and self._active:
                btn.setStyleSheet(
                    "QPushButton { background: #122a20; color: #4bd4a3; border: 1.5px solid #4bd4a3; "
                    "border-radius: 7px; padding: 4px 10px; font-size: 10px; font-weight: 700; }"
                    "QPushButton:hover { background: #18382b; }"
                )
            elif i < self._current_idx:
                btn.setStyleSheet(
                    "QPushButton { background: #141419; color: #71717a; border: 1px solid #22222b; "
                    "border-radius: 7px; padding: 4px 10px; font-size: 10px; font-weight: 600; }"
                    "QPushButton:hover { background: #1d1d26; color: #ffffff; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #181820; color: #d4d4d8; border: 1px solid #2a2a36; "
                    "border-radius: 7px; padding: 4px 10px; font-size: 10px; font-weight: 600; }"
                    "QPushButton:hover { background: #22222e; color: #ffffff; }"
                )

    def _apply_current_step(self):
        if not (0 <= self._current_idx < len(self._steps)):
            return
        st = self._steps[self._current_idx]
        self._copy_step(st)
        total = len(self._steps)
        self.title_lbl.setText(self._header_title)
        self.badge_lbl.setText(f"Schritt {self._current_idx + 1}/{total} · Strg+V")
        self.badge_lbl.setStyleSheet(
            "background: #10241b; color: #4bd4a3; border: 1px solid #1f4d39; "
            "border-radius: 6px; padding: 2px 7px; font-size: 10px; font-weight: 700;"
        )
        self.dot_lbl.setStyleSheet("background-color: #4bd4a3; border-radius: 5px; border: none;")
        self.hint_lbl.setText(st["hint"])
        self._style_step_buttons()
        self._reposition_top_center()

    def _select_step(self, idx, manual=False):
        if not (0 <= idx < len(self._steps)):
            return
        self._current_idx = idx
        self._active = True
        self._advancing = False
        self._auto_hide_timer.start(90000)
        self._apply_current_step()
        if manual and self._beep_fn:
            try:
                self._beep_fn(1100, 50)
            except Exception:
                pass

    def on_user_ctrl_v(self):
        """Called on the main thread whenever the user presses Ctrl+V."""
        if not self.is_queue_active() or self._advancing:
            return
        self._advancing = True
        # Wait 320ms so Discord finishes reading the current clipboard payload (e.g. PNG image)
        QTimer.singleShot(320, self._advance_after_paste)

    def _advance_after_paste(self):
        self._advancing = False
        if not self.is_queue_active():
            return

        next_idx = self._current_idx + 1
        if next_idx < len(self._steps):
            self._current_idx = next_idx
            self._apply_current_step()
            self._auto_hide_timer.start(90000)
            if self._beep_fn:
                try:
                    self._beep_fn(1350, 60)
                except Exception:
                    pass
        else:
            # All steps pasted!
            self._current_idx = len(self._steps)
            self._active = False
            self.badge_lbl.setText("FERTIG ✓")
            self.badge_lbl.setStyleSheet(
                "background: #10241b; color: #4bd4a3; border: 1px solid #4bd4a3; "
                "border-radius: 6px; padding: 2px 8px; font-size: 10px; font-weight: 800;"
            )
            self.hint_lbl.setText("Alles eingefügt! Nur noch in Discord absenden (Enter).")
            self._style_step_buttons()
            self._reposition_top_center()
            if self._beep_fn:
                try:
                    self._beep_fn(1600, 80)
                except Exception:
                    pass
            self._auto_hide_timer.start(4500)

    def dismiss(self):
        self._active = False
        self._advancing = False
        self._auto_hide_timer.stop()
        if self.isVisible():
            WindowAnimator.animate_close(self, on_finished=self.hide, duration=140, slide_distance=-8)
