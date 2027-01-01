import os
import ctypes
import subprocess
import threading

from PySide6.QtWidgets import (
    QApplication, QWidget, QDialog, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QFrame, QGridLayout, QLineEdit, QScrollArea, QMessageBox, QComboBox, QSizePolicy,
    QInputDialog, QCheckBox, QTextEdit, QFileDialog
)
from PySide6.QtCore import Qt, QTimer, Signal, QPoint, QSize
from PySide6.QtGui import QPixmap, QColor, QPainter, QIcon, QImage, QKeyEvent

from window_animator import WindowAnimator
from bodycam_manager import (
    BODYCAM_ACTIONS, BODYCAM_ACTION_ORDER, BODYCAM_247_INFO,
    VK_TO_KEYNAME, MODIFIER_VKS, MODIFIER_ORDER,
    normalize_hotkey_str, format_hotkey_display, format_duration_hms
)
from bodycam_requests import (
    check_recorder_process, detect_active_recording_status, get_cached_recording_status,
    is_gta_game_running, parse_german_datetime_from_text,
    analyze_bodycam_request, open_video_at_offset, cut_video_clip_ffmpeg,
    find_ffmpeg, build_proof_message_text, send_bodycam_proof_to_discord,
    extract_discord_channel_id
)


_DOT_ICON_CACHE = {}
_THUMBNAIL_CACHE = {}
_THUMBNAIL_CACHE_MAX = 120


def _create_dot_icon(hex_color, size=9):
    key = (str(hex_color), int(size))
    cached = _DOT_ICON_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(hex_color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    icon = QIcon(pix)
    _DOT_ICON_CACHE[key] = icon
    return icon


def _get_cached_thumbnail(filepath, width=280, height=134):
    if not filepath or not os.path.isfile(filepath):
        return None
    try:
        mtime = os.path.getmtime(filepath)
    except Exception:
        mtime = 0
    key = (filepath, mtime, width, height)
    cached = _THUMBNAIL_CACHE.get(key)
    if cached is not None:
        return cached
    pix = QPixmap(filepath)
    if pix.isNull():
        return None
    scaled = pix.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if len(_THUMBNAIL_CACHE) >= _THUMBNAIL_CACHE_MAX:
        try:
            _THUMBNAIL_CACHE.pop(next(iter(_THUMBNAIL_CACHE)))
        except Exception:
            _THUMBNAIL_CACHE.clear()
    _THUMBNAIL_CACHE[key] = scaled
    return scaled


def _copy_image_file_to_clipboard(filepath):
    if not filepath or not os.path.isfile(filepath):
        return False
    img = QImage(filepath)
    if img.isNull():
        return False
    QApplication.clipboard().setImage(img)
    return True


def _reveal_in_explorer(filepath):
    if not filepath:
        return
    try:
        if os.path.isfile(filepath):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(filepath)])
        elif os.path.isdir(filepath):
            os.startfile(filepath)
    except Exception:
        pass


# =============================================================================
# 1. INGAME TOAST HUD (FIVEM/RAGEMP NO-ALTTAB & CLICK-THROUGH)
# =============================================================================

class BodycamToastHUD(QWidget):
    """
    Dezente Status-Meldung am oberen Bildschirmrand bei Bodycam-Makros.
    Nutzt native Win32 WS_EX_NOACTIVATE + WS_EX_TRANSPARENT Flags:
    Kein Fokusverlust, kein Audio-Abbruch, Klicks gehen direkt durchs Spiel.
    """

    def __init__(self):
        super().__init__()
        self._no_activate = True
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._animate_hide)
        self._init_ui()

    def _init_ui(self):
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            old_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE,
                old_style | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
            )
        except Exception:
            pass

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.pill = QFrame()
        self.pill.setObjectName("toastPill")
        self.pill.setStyleSheet("""
            QFrame#toastPill {
                background-color: rgba(16, 16, 20, 238);
                border: 1px solid #2a2a35;
                border-radius: 12px;
            }
        """)
        lay = QHBoxLayout(self.pill)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(10)

        self.dot_lbl = QLabel()
        self.dot_lbl.setFixedSize(10, 10)
        lay.addWidget(self.dot_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.title_lbl = QLabel("Bodycam")
        self.title_lbl.setStyleSheet("color: #f4f4f5; font-size: 12px; font-weight: 700; background: transparent;")
        self.sub_lbl = QLabel("")
        self.sub_lbl.setStyleSheet("color: #a1a1aa; font-size: 11px; font-weight: 500; background: transparent;")
        text_col.addWidget(self.title_lbl)
        text_col.addWidget(self.sub_lbl)
        lay.addLayout(text_col)

        outer.addWidget(self.pill)

    def show_toast(self, title, subtitle, accent_color="#4bd4a3", duration_ms=3600):
        self.dot_lbl.setStyleSheet(
            f"background-color: {accent_color}; border-radius: 5px; border: none;"
        )
        self.pill.setStyleSheet(f"""
            QFrame#toastPill {{
                background-color: rgba(14, 14, 18, 240);
                border: 1px solid {accent_color};
                border-radius: 12px;
            }}
        """)
        self.title_lbl.setText(str(title))
        self.sub_lbl.setText(str(subtitle))
        self.adjustSize()

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + 24
            self._normal_pos = QPoint(x, y)
            self.move(self._normal_pos)

        self._hide_timer.stop()
        if not self.isVisible() or getattr(self, "_is_animating_close", False):
            WindowAnimator.animate_open(
                self, target_opacity=0.96, duration=150, slide_distance=-8, no_activate=True
            )
            try:
                hwnd = int(self.winId())
                HWND_TOPMOST = -1
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_NOACTIVATE = 0x0010
                SWP_SHOWWINDOW = 0x0040
                ctypes.windll.user32.SetWindowPos(
                    hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
                )
            except Exception:
                pass
        else:
            self.setWindowOpacity(0.96)

        self._hide_timer.start(duration_ms)

    def _animate_hide(self):
        if self.isVisible():
            WindowAnimator.animate_close(self, on_finished=self.hide, duration=140, slide_distance=-6)


# =============================================================================
# 1b. LIVE "● REC" MINI-HUD (DAUERHAFT DEZENT IM SPIEL, 100% NO-ALTTAB)
# =============================================================================

class BodycamRecHUD(QWidget):
    """
    Kompakter Live-Bodycam-Indikator (● REC 01:24:10) für die gesamte Schicht.
    100% No-AltTab & Click-Through (WS_EX_NOACTIVATE | WS_EX_TRANSPARENT).
    Beendet die Bodycam-Schicht automatisch, sobald GrandRP / GTA V geschlossen wird.
    """
    sessionAutoEnded = Signal()
    positionSaved = Signal(int, int)

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._no_activate = True
        self._blink_on = True
        self._warn_until = 0.0
        self._last_rec_probe_t = 0.0
        self._last_rec_probe_info = {"state": "unknown", "program_label": "Aufnahme", "captured_app": "", "detail": ""}
        self._last_gta_check_t = 0.0
        self._gta_running = False
        self._gta_closed_since = 0.0
        self._bg_probe_running = False
        self._drag_mode = False
        self._drag_offset = None
        self._init_ui()

        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self.refresh_state)
        self._tick_timer.start(1000)
        self.refresh_state()

    def _init_ui(self):
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            old_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE,
                old_style | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
            )
        except Exception:
            pass

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)

        self.pill = QFrame()
        self.pill.setObjectName("recPill")
        lay = QHBoxLayout(self.pill)
        lay.setContentsMargins(10, 6, 12, 6)
        lay.setSpacing(7)

        self.dot_lbl = QLabel()
        self.dot_lbl.setFixedSize(9, 9)
        lay.addWidget(self.dot_lbl)

        self.main_lbl = QLabel("BODYCAM AUS")
        lay.addWidget(self.main_lbl)

        self.timer_lbl = QLabel("")
        lay.addWidget(self.timer_lbl)

        self.extra_lbl = QLabel("")
        lay.addWidget(self.extra_lbl)

        self.btn_lock_pos = QPushButton("✓ Fixieren")
        self.btn_lock_pos.setCursor(Qt.PointingHandCursor)
        self.btn_lock_pos.setStyleSheet("""
            QPushButton {
                background-color: #4bd4a3;
                color: #0c0c0e;
                border: none;
                border-radius: 6px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: 800;
            }
            QPushButton:hover { background-color: #34d399; }
        """)
        self.btn_lock_pos.setVisible(False)
        self.btn_lock_pos.clicked.connect(lambda: self.set_drag_mode(False))
        lay.addWidget(self.btn_lock_pos)

        outer.addWidget(self.pill)

    def is_drag_mode(self):
        return bool(self._drag_mode)

    def _set_win32_clickthrough(self, clickthrough):
        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            HWND_TOPMOST = -1
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            SWP_FRAMECHANGED = 0x0020
            old_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if clickthrough:
                new_style = old_style | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
                flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED
            else:
                new_style = (old_style & ~(WS_EX_NOACTIVATE | WS_EX_TRANSPARENT)) | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
                flags = SWP_NOMOVE | SWP_NOSIZE | SWP_FRAMECHANGED
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
        except Exception:
            pass

    def set_drag_mode(self, enabled):
        enabled = bool(enabled)
        if enabled == self._drag_mode:
            if enabled:
                self.show()
                self.raise_()
                self.activateWindow()
            return

        self._drag_mode = enabled
        self._drag_offset = None

        if enabled:
            self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self.setAttribute(Qt.WA_ShowWithoutActivating, False)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setCursor(Qt.OpenHandCursor)

            self.dot_lbl.setStyleSheet("background-color: #4bd4a3; border-radius: 4px; border: none;")
            self.pill.setStyleSheet("""
                QFrame#recPill {
                    background-color: rgba(14, 22, 20, 245);
                    border: 1.5px dashed #4bd4a3;
                    border-radius: 10px;
                }
            """)
            self.main_lbl.setText("REC-SYMBOL VERSCHIEBEN")
            self.main_lbl.setStyleSheet("color: #4bd4a3; font-size: 11px; font-weight: 800; background: transparent; border: none;")
            self.timer_lbl.setText("· Mit Maus ziehen")
            self.timer_lbl.setStyleSheet("color: #d4d4d8; font-size: 10px; font-weight: 600; background: transparent; border: none;")
            self.timer_lbl.setVisible(True)
            self.extra_lbl.setVisible(False)
            self.btn_lock_pos.setVisible(True)
            self.adjustSize()

            # Falls noch nie positioniert oder außerhalb, sauber auf aktuelle Position setzen
            bcfg = self.controller.get_bodycam_cfg()
            self._reposition(bcfg.get("rec_hud_position", "Oben Links"), force=True)
            self.show()
            self._set_win32_clickthrough(False)
            self.raise_()
            self.activateWindow()
        else:
            saved_x, saved_y = int(self.x()), int(self.y())
            self.btn_lock_pos.setVisible(False)
            self.setCursor(Qt.ArrowCursor)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setFocusPolicy(Qt.NoFocus)
            self._set_win32_clickthrough(True)
            self.positionSaved.emit(saved_x, saved_y)
            self.refresh_state()
            self.adjustSize()

    def mousePressEvent(self, event):
        if not self._drag_mode:
            super().mousePressEvent(event)
            return
        if event.button() == Qt.RightButton:
            self.set_drag_mode(False)
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_mode and self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_mode and event.button() == Qt.LeftButton:
            self._drag_offset = None
            self.setCursor(Qt.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if self._drag_mode and event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.set_drag_mode(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def flash_inactive_warning(self, duration_sec=7.0):
        import time as _t
        self._warn_until = _t.time() + float(duration_sec)
        self.refresh_state()

    def _reposition(self, pos_name, force=False):
        if self._drag_mode and not force:
            return
        screen = QApplication.primaryScreen()
        if not screen:
            return
        bcfg = self.controller.get_bodycam_cfg()
        cx = bcfg.get("rec_hud_custom_x")
        cy = bcfg.get("rec_hud_custom_y")
        if pos_name == "Benutzerdefiniert" and cx is not None and cy is not None:
            try:
                vgeo = screen.virtualGeometry()
                nx = max(vgeo.x(), min(int(cx), vgeo.right() - max(40, self.width())))
                ny = max(vgeo.y(), min(int(cy), vgeo.bottom() - max(24, self.height())))
                self.move(nx, ny)
                return
            except Exception:
                pass
        geo = screen.availableGeometry()
        m_x, m_y = 18, 18
        w, h = self.width(), self.height()
        if pos_name == "Oben Rechts":
            x, y = geo.x() + geo.width() - w - m_x, geo.y() + m_y
        elif pos_name == "Oben Mitte":
            x, y = geo.x() + (geo.width() - w) // 2, geo.y() + m_y
        elif pos_name == "Unten Links":
            x, y = geo.x() + m_x, geo.y() + geo.height() - h - m_y
        elif pos_name == "Unten Rechts":
            x, y = geo.x() + geo.width() - w - m_x, geo.y() + geo.height() - h - m_y
        else:  # Oben Links (Standard)
            x, y = geo.x() + m_x, geo.y() + m_y
        self.move(x, y)

    def _ensure_topmost_noactivate(self):
        try:
            hwnd = int(self.winId())
            HWND_TOPMOST = -1
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            SWP_SHOWWINDOW = 0x0040
            ctypes.windll.user32.SetWindowPos(
                hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
            )
        except Exception:
            pass

    def _schedule_bg_probe(self, bcfg, check_rec=True):
        if self._bg_probe_running:
            return
        self._bg_probe_running = True
        proc_spec = bcfg.get("recorder_process", "")
        preset = bcfg.get("recorder_preset", "")
        vdir = bcfg.get("video_dir", "")
        only_gta = bool(bcfg.get("only_when_gta_running", True))

        def _worker():
            try:
                gta_on = is_gta_game_running(max_age=0.9)
                self._gta_running = gta_on
                if check_rec and (not only_gta or gta_on):
                    info = detect_active_recording_status(proc_spec, preset, video_dir=vdir, max_age=0.9)
                    self._last_rec_probe_info = info
            except Exception:
                pass
            finally:
                self._bg_probe_running = False

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_state(self, force_probe=False):
        if self._drag_mode:
            return
        import time as _t
        now_t = _t.time()
        bcfg = self.controller.get_bodycam_cfg()
        mode = bcfg.get("rec_hud_mode", "always")
        pos_name = bcfg.get("rec_hud_position", "Oben Links")
        st = self.controller.store.get_shift_state()
        active = bool(st.get("active", False))

        # Hintergrund-Thread für GTA- & Recorder-Check -> blockiert NIEMALS den Qt-UI-Thread (F12 bleibt 0ms flüssig!)
        need_probe = force_probe or (now_t - self._last_gta_check_t >= 1.0)
        if need_probe:
            self._last_gta_check_t = now_t
            self._last_rec_probe_t = now_t
            self._schedule_bg_probe(bcfg, check_rec=bool(bcfg.get("check_recorder_running", True)))

        # AUTO-STOPP: Wenn GrandRP / GTA V geschlossen wurde, Bodycam-Schicht automatisch beenden!
        # Verhindert 22-Stunden-Geisteraufnahmen nach Spielende oder PC-Neustart.
        if self._gta_running:
            self._gta_closed_since = 0.0
        else:
            if active:
                if self._gta_closed_since <= 0.0:
                    self._gta_closed_since = now_t
                elapsed_sec = int(st.get("elapsed_sec", 0) or 0)
                if (now_t - self._gta_closed_since >= 8.0) or (elapsed_sec > 10 * 3600):
                    self.controller.log("[Bodycam Auto-Stop] GrandRP / GTA V geschlossen -> Bodycam-Schicht automatisch beendet.")
                    self.controller.reset_manual_rec_state()
                    self.controller.store.end_shift_session()
                    self._gta_closed_since = 0.0
                    active = False
                    st = self.controller.store.get_shift_state()
                    self.sessionAutoEnded.emit()
            elif getattr(self.controller, "manual_rec_active", False):
                if self._gta_closed_since <= 0.0:
                    self._gta_closed_since = now_t
                if now_t - self._gta_closed_since >= 8.0:
                    self.controller.reset_manual_rec_state()
                    self._gta_closed_since = 0.0

        warning = (not active) and (now_t < self._warn_until)

        if mode == "off" and not warning:
            if self.isVisible():
                self.hide()
            return

        # Nur anzeigen, wenn GrandRP / GTA V tatsächlich läuft (sofern aktiviert – Standard AN!)
        only_gta = bool(bcfg.get("only_when_gta_running", True))
        if only_gta and not self._gta_running:
            if self.isVisible():
                self.hide()
            return

        p_state = self._last_rec_probe_info.get("state", "unknown")
        p_prog = self._last_rec_probe_info.get("program_label", "Aufnahme")
        p_app = self._last_rec_probe_info.get("captured_app", "")
        manual_rec_on = bool(getattr(self.controller, "manual_rec_active", False))
        is_ext_recording = (p_state == "recording") or manual_rec_on

        if mode == "active_only" and not active and not is_ext_recording and not warning:
            if self.isVisible():
                self.hide()
            return

        self._blink_on = not self._blink_on

        if active:
            rec_broken = bcfg.get("check_recorder_running", True) and p_state in ("idle", "stopped", "wrong_app")

            if rec_broken:
                dot_col = "#f7bd2e" if self._blink_on else "#854d0e"
                self.dot_lbl.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px; border: none;")
                self.pill.setStyleSheet("""
                    QFrame#recPill {
                        background-color: rgba(24, 18, 8, 236);
                        border: 1px solid #f7bd2e;
                        border-radius: 10px;
                    }
                """)
                if p_state == "wrong_app" and p_app:
                    short_app = p_app[:18] + ("…" if len(p_app) > 18 else "")
                    self.main_lbl.setText("NICHT GTA!")
                    self.extra_lbl.setText(f"· {p_prog}: {short_app}")
                elif p_state == "stopped":
                    self.main_lbl.setText(f"{p_prog.upper()} AUS!")
                    self.extra_lbl.setText("· Nimmt nicht auf")
                else:
                    self.main_lbl.setText("KEINE AUFNAHME!")
                    self.extra_lbl.setText(f"· {p_prog} pausiert")

                self.main_lbl.setStyleSheet("color: #f7bd2e; font-size: 11px; font-weight: 800; letter-spacing: 0.4px; background: transparent; border: none;")
                self.timer_lbl.setText(st.get("elapsed_str", "00:00:00"))
                self.timer_lbl.setStyleSheet("color: #fef08a; font-size: 11px; font-weight: 700; font-family: Consolas, monospace; background: transparent; border: none;")
                self.timer_lbl.setVisible(True)
                self.extra_lbl.setStyleSheet("color: #f7bd2e; font-size: 10px; font-weight: 700; background: transparent; border: none;")
                self.extra_lbl.setVisible(True)
            else:
                dot_col = "#ef4444" if self._blink_on else "#7f1d1d"
                self.dot_lbl.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px; border: none;")
                self.pill.setStyleSheet("""
                    QFrame#recPill {
                        background-color: rgba(12, 12, 16, 224);
                        border: 1px solid rgba(239, 68, 68, 0.55);
                        border-radius: 10px;
                    }
                """)
                self.main_lbl.setText("REC")
                self.main_lbl.setStyleSheet("color: #f87171; font-size: 11px; font-weight: 800; letter-spacing: 0.6px; background: transparent; border: none;")
                self.timer_lbl.setText(st.get("elapsed_str", "00:00:00"))
                self.timer_lbl.setStyleSheet("color: #f4f4f5; font-size: 11px; font-weight: 700; font-family: Consolas, monospace; background: transparent; border: none;")
                self.timer_lbl.setVisible(True)

                sit_cnt = int(st.get("situations_count", 0))
                mk_cnt = int(st.get("markers_count", 0))
                parts = []
                if sit_cnt > 0:
                    parts.append(f"{sit_cnt} Sit.")
                if mk_cnt > 0:
                    parts.append(f"{mk_cnt} Logs")
                if parts:
                    self.extra_lbl.setText("· " + " / ".join(parts))
                    self.extra_lbl.setStyleSheet("color: #a1a1aa; font-size: 10px; font-weight: 600; background: transparent; border: none;")
                    self.extra_lbl.setVisible(True)
                else:
                    self.extra_lbl.setVisible(False)
        elif is_ext_recording and not warning:
            # Aufnahme (Medal/OBS) läuft bereits live! Direkt grün anzeigen + dezenter Hinweis für Makros
            hk_start = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
            dot_col = "#4bd4a3" if self._blink_on else "#166534"
            self.dot_lbl.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px; border: none;")
            self.pill.setStyleSheet("""
                QFrame#recPill {
                    background-color: rgba(12, 16, 15, 224);
                    border: 1px solid rgba(75, 212, 163, 0.52);
                    border-radius: 10px;
                }
            """)
            self.main_lbl.setText(f"{p_prog.upper()} REC")
            self.main_lbl.setStyleSheet("color: #4bd4a3; font-size: 11px; font-weight: 800; letter-spacing: 0.4px; background: transparent; border: none;")
            if manual_rec_on and getattr(self.controller, "manual_rec_started_epoch", 0.0) > 0:
                m_dur = format_duration_hms(int(now_t - self.controller.manual_rec_started_epoch))
                self.timer_lbl.setText(f"{m_dur} · Makros: {hk_start}")
            else:
                self.timer_lbl.setText(f"· Makros: {hk_start}")
            self.timer_lbl.setStyleSheet("color: #a1a1aa; font-size: 10px; font-weight: 600; background: transparent; border: none;")
            self.timer_lbl.setVisible(True)
            self.extra_lbl.setVisible(False)
        elif warning:
            dot_col = "#f7bd2e" if self._blink_on else "#854d0e"
            hk_start = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
            self.dot_lbl.setStyleSheet(f"background-color: {dot_col}; border-radius: 4px; border: none;")
            self.pill.setStyleSheet("""
                QFrame#recPill {
                    background-color: rgba(24, 18, 8, 235);
                    border: 1px solid #f7bd2e;
                    border-radius: 10px;
                }
            """)
            if is_ext_recording:
                self.main_lbl.setText(f"{p_prog.upper()} REC · MAKROS?")
                self.timer_lbl.setText(f"Dienstbeginn: {hk_start}")
            else:
                self.main_lbl.setText("BODYCAM AUS!")
                self.timer_lbl.setText(f"Start: {hk_start}")
            self.main_lbl.setStyleSheet("color: #f7bd2e; font-size: 11px; font-weight: 800; background: transparent; border: none;")
            self.timer_lbl.setStyleSheet("color: #fef08a; font-size: 10px; font-weight: 700; background: transparent; border: none;")
            self.timer_lbl.setVisible(True)
            self.extra_lbl.setVisible(False)
        else:
            hk_start = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
            self.dot_lbl.setStyleSheet("background-color: #52525b; border-radius: 4px; border: none;")
            self.pill.setStyleSheet("""
                QFrame#recPill {
                    background-color: rgba(12, 12, 16, 178);
                    border: 1px solid rgba(63, 63, 70, 0.55);
                    border-radius: 10px;
                }
            """)
            if p_state == "wrong_app" and p_app:
                self.main_lbl.setText(f"{p_prog.upper()}: {p_app[:14]}")
                self.timer_lbl.setText(f"· {hk_start}")
            else:
                self.main_lbl.setText("BODYCAM AUS")
                self.timer_lbl.setText(f"· {hk_start}")
            self.main_lbl.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 700; background: transparent; border: none;")
            self.timer_lbl.setStyleSheet("color: #52525b; font-size: 10px; font-weight: 600; background: transparent; border: none;")
            self.timer_lbl.setVisible(True)
            self.extra_lbl.setVisible(False)

        self.adjustSize()
        self._reposition(pos_name)
        if not self.isVisible():
            self.show()
            self._ensure_topmost_noactivate()


# =============================================================================
# 2. HOTKEY RECORDER BUTTON (FÜR EINSTELLUNGEN)
# =============================================================================

class HotkeyRecorderButton(QPushButton):
    hotkeyChanged = Signal(str)

    def __init__(self, initial_hotkey="", parent=None):
        super().__init__(parent)
        self._hotkey = normalize_hotkey_str(initial_hotkey)
        self._recording = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(155)
        self.clicked.connect(self._start_recording)
        self._refresh_label()

    def hotkey(self):
        return self._hotkey

    def setHotkey(self, hk):
        self._hotkey = normalize_hotkey_str(hk)
        self._recording = False
        self._refresh_label()

    def _start_recording(self):
        self._recording = True
        self.setText("Taste drücken... (ESC = Abbruch)")
        self.setStyleSheet("""
            QPushButton {
                background-color: #1e293b;
                color: #38bdf8;
                border: 1px solid #38bdf8;
                border-radius: 8px;
                padding: 7px 12px;
                font-size: 11px;
                font-weight: 700;
            }
        """)
        self.setFocus(Qt.OtherFocusReason)

    def _refresh_label(self):
        disp = format_hotkey_display(self._hotkey)
        self.setText(disp)
        if self._hotkey:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #16161c;
                    color: #f4f4f5;
                    border: 1px solid #2e2e3a;
                    border-radius: 8px;
                    padding: 7px 12px;
                    font-size: 11px;
                    font-weight: 700;
                }
                QPushButton:hover {
                    background-color: #21212a;
                    border-color: #4bd4a3;
                    color: #ffffff;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #121216;
                    color: #71717a;
                    border: 1px dashed #2a2a35;
                    border-radius: 8px;
                    padding: 7px 12px;
                    font-size: 11px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    border-color: #52525b;
                    color: #d4d4d8;
                }
            """)

    def keyPressEvent(self, event: QKeyEvent):
        if not self._recording:
            super().keyPressEvent(event)
            return

        event.accept()
        qt_key = event.key()

        if qt_key == Qt.Key_Escape:
            self._recording = False
            self._refresh_label()
            return

        if qt_key in (Qt.Key_Backspace, Qt.Key_Delete) and not (event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier)):
            self._hotkey = ""
            self._recording = False
            self._refresh_label()
            self.hotkeyChanged.emit("")
            return

        vk = int(event.nativeVirtualKey())
        if vk in MODIFIER_VKS or qt_key in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr):
            # Warte auf die eigentliche Haupttaste
            return

        kname = VK_TO_KEYNAME.get(vk)
        if not kname:
            # Fallback über Qt-Key
            if Qt.Key_F1 <= qt_key <= Qt.Key_F12:
                kname = f"f{qt_key - Qt.Key_F1 + 1}"
            elif Qt.Key_A <= qt_key <= Qt.Key_Z:
                kname = chr(ord("a") + (qt_key - Qt.Key_A))
            elif Qt.Key_0 <= qt_key <= Qt.Key_9:
                kname = str(qt_key - Qt.Key_0)

        if not kname:
            return

        mods = set()
        qmods = event.modifiers()
        if qmods & Qt.ControlModifier:
            mods.add("ctrl")
        if qmods & Qt.AltModifier:
            mods.add("alt")
        if qmods & Qt.ShiftModifier:
            mods.add("shift")

        ordered_mods = [m for m in MODIFIER_ORDER if m in mods]
        combo = "+".join(ordered_mods + [kname])
        self._hotkey = normalize_hotkey_str(combo)
        self._recording = False
        self._refresh_label()
        self.hotkeyChanged.emit(self._hotkey)

    def focusOutEvent(self, event):
        if self._recording:
            self._recording = False
            self._refresh_label()
        super().focusOutEvent(event)


# =============================================================================
# 3. LIGHTBOX / VOLLBILD-VORSCHAU FÜR GALERIE-SCREENSHOTS
# =============================================================================

class ScreenshotPreviewDialog(QDialog):
    entryChanged = Signal()

    def __init__(self, store, entries, start_index=0, theme_data=None, parent=None):
        super().__init__(parent)
        self.store = store
        self.entries = list(entries)
        self.index = max(0, min(start_index, len(self.entries) - 1)) if self.entries else 0
        self.t = theme_data or {
            "bg": "#0c0c0e", "surface": "#121216", "card_bg": "#16161b",
            "border": "#23232b", "border_subtle": "#27272f",
            "text": "#f4f4f5", "text_muted": "#a1a1aa", "accent": "#4bd4a3"
        }
        self._full_pixmap = None

        self.setWindowTitle("Bodycam-Nachweis · Vollbildvorschau")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.resize(1020, 720)
        self.setMinimumSize(680, 480)
        self._init_ui()
        self._load_current()

    def _init_ui(self):
        t = self.t
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {t['bg']};
                color: {t['text']};
            }}
            QLabel {{
                color: {t['text']};
                background: transparent;
            }}
            QLineEdit, QComboBox {{
                background-color: {t['surface']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
                padding: 7px 10px;
                font-size: 12px;
            }}
            QLineEdit:focus, QComboBox:focus {{
                border: 1px solid {t['accent']};
            }}
            QPushButton {{
                background-color: {t['card_bg']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #21212a;
                border-color: {t['accent']};
            }}
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        self.badge_lbl = QLabel()
        hdr.addWidget(self.badge_lbl)

        self.time_lbl = QLabel()
        self.time_lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 12px; font-weight: 600;")
        hdr.addWidget(self.time_lbl)

        self.counter_lbl = QLabel()
        self.counter_lbl.setStyleSheet("color: #71717a; font-size: 11px;")
        hdr.addWidget(self.counter_lbl)

        hdr.addStretch()

        self.btn_prev = QPushButton("← Vorheriges")
        self.btn_prev.clicked.connect(self._go_prev)
        hdr.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Nächstes →")
        self.btn_next.clicked.connect(self._go_next)
        hdr.addWidget(self.btn_next)

        lay.addLayout(hdr)

        # Image Canvas
        self.img_frame = QFrame()
        self.img_frame.setStyleSheet(f"""
            QFrame {{
                background-color: #08080a;
                border: 1px solid {t['border']};
                border-radius: 10px;
            }}
        """)
        img_lay = QVBoxLayout(self.img_frame)
        img_lay.setContentsMargins(6, 6, 6, 6)

        self.img_lbl = QLabel()
        self.img_lbl.setAlignment(Qt.AlignCenter)
        self.img_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.img_lbl.setMinimumHeight(320)
        img_lay.addWidget(self.img_lbl)
        lay.addWidget(self.img_frame, 1)

        # Macro info box
        self.macro_lbl = QLabel()
        self.macro_lbl.setWordWrap(True)
        self.macro_lbl.setStyleSheet(f"""
            background-color: {t['surface']};
            border: 1px solid {t['border_subtle']};
            border-radius: 8px;
            padding: 8px 12px;
            color: #d4d4d8;
            font-size: 11px;
            font-family: Consolas, monospace;
        """)
        lay.addWidget(self.macro_lbl)

        # Edit Bezeichnung / Kategorie Row
        edit_row = QHBoxLayout()
        edit_row.setSpacing(8)

        lbl_cat = QLabel("Kategorie:")
        lbl_cat.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: 600;")
        edit_row.addWidget(lbl_cat)

        self.cat_combo = QComboBox()
        self.cat_combo.setFixedWidth(185)
        for ak in BODYCAM_ACTION_ORDER:
            meta = BODYCAM_ACTIONS[ak]
            self.cat_combo.addItem(_create_dot_icon(meta["color"]), meta["short_label"], ak)
        self.cat_combo.currentIndexChanged.connect(self._on_category_changed)
        edit_row.addWidget(self.cat_combo)

        lbl_note = QLabel("Bezeichnung / Notiz:")
        lbl_note.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: 600;")
        edit_row.addWidget(lbl_note)

        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("z. B. Streife Vinewood, TV #12345, Dienstbeginn Schicht 1...")
        self.note_input.returnPressed.connect(self._save_note)
        edit_row.addWidget(self.note_input, 1)

        self.btn_save_note = QPushButton("Notiz speichern")
        self.btn_save_note.setStyleSheet("""
            QPushButton {
                background-color: #4bd4a3;
                color: #0c0c0e;
                border: none;
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #34d399; }
        """)
        self.btn_save_note.clicked.connect(self._save_note)
        edit_row.addWidget(self.btn_save_note)

        lay.addLayout(edit_row)

        # Bottom Actions Row
        act_row = QHBoxLayout()
        act_row.setSpacing(8)

        self.btn_copy = QPushButton("Bild in Zwischenablage kopieren")
        self.btn_copy.setStyleSheet("""
            QPushButton {
                background-color: rgba(75, 212, 163, 0.14);
                color: #4bd4a3;
                border: 1px solid rgba(75, 212, 163, 0.4);
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(75, 212, 163, 0.25);
            }
        """)
        self.btn_copy.clicked.connect(self._copy_image)
        act_row.addWidget(self.btn_copy)

        self.btn_folder = QPushButton("Im Explorer anzeigen")
        self.btn_folder.clicked.connect(self._open_explorer)
        act_row.addWidget(self.btn_folder)

        act_row.addStretch()

        self.btn_delete = QPushButton("Screenshot löschen")
        self.btn_delete.setStyleSheet("""
            QPushButton {
                background-color: rgba(239, 68, 68, 0.12);
                color: #f87171;
                border: 1px solid rgba(239, 68, 68, 0.35);
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: rgba(239, 68, 68, 0.24);
            }
        """)
        self.btn_delete.clicked.connect(self._delete_current)
        act_row.addWidget(self.btn_delete)

        self.btn_close = QPushButton("Schließen")
        self.btn_close.clicked.connect(self.accept)
        act_row.addWidget(self.btn_close)

        lay.addLayout(act_row)

    def _current_entry(self):
        if not self.entries or not (0 <= self.index < len(self.entries)):
            return None
        return self.entries[self.index]

    def _load_current(self):
        entry = self._current_entry()
        if not entry:
            self.accept()
            return

        ak = entry.get("action_key", "situation")
        meta = BODYCAM_ACTIONS.get(ak, BODYCAM_ACTIONS["situation"])
        color = entry.get("color") or meta["color"]

        self.badge_lbl.setText(f"● {entry.get('short_label', meta['short_label']).upper()}")
        self.badge_lbl.setStyleSheet(f"""
            background-color: rgba(255, 255, 255, 0.05);
            color: {color};
            border: 1px solid {color};
            border-radius: 6px;
            padding: 4px 10px;
            font-size: 11px;
            font-weight: 800;
        """)
        vts = entry.get("video_timestamp", "")
        vts_part = f"   ·   Video @ {vts}" if vts else ""
        self.time_lbl.setText(f"{entry.get('display_time', '')}{vts_part}   ·   {entry.get('filename', '')}")
        self.counter_lbl.setText(f"({self.index + 1} / {len(self.entries)})")

        self.btn_prev.setEnabled(self.index > 0)
        self.btn_next.setEnabled(self.index < len(self.entries) - 1)

        self.cat_combo.blockSignals(True)
        for i in range(self.cat_combo.count()):
            if self.cat_combo.itemData(i) == ak:
                self.cat_combo.setCurrentIndex(i)
                break
        self.cat_combo.blockSignals(False)

        self.note_input.setText(entry.get("note", ""))

        macros = entry.get("macros") or meta["default_macros"]
        self.macro_lbl.setText("\n".join(macros))

        fpath = self.store.get_filepath(entry)
        self._full_pixmap = QPixmap(fpath) if os.path.isfile(fpath) else QPixmap()
        self._render_pixmap()

    def _render_pixmap(self):
        if self._full_pixmap and not self._full_pixmap.isNull():
            target_size = self.img_lbl.size()
            if target_size.width() < 100 or target_size.height() < 100:
                target_size = QSize(940, 440)
            scaled = self._full_pixmap.scaled(
                target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.img_lbl.setPixmap(scaled)
        else:
            self.img_lbl.setText("Bilddatei nicht gefunden.")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_pixmap()

    def keyPressEvent(self, event: QKeyEvent):
        if not self.note_input.hasFocus():
            if event.key() == Qt.Key_Left:
                self._go_prev()
                return
            if event.key() == Qt.Key_Right:
                self._go_next()
                return
        super().keyPressEvent(event)

    def _go_prev(self):
        if self.index > 0:
            self.index -= 1
            self._load_current()

    def _go_next(self):
        if self.index < len(self.entries) - 1:
            self.index += 1
            self._load_current()

    def _on_category_changed(self):
        entry = self._current_entry()
        if not entry:
            return
        new_ak = self.cat_combo.currentData()
        updated = self.store.update_action(entry["id"], new_ak)
        if updated:
            self.entries[self.index] = updated
            self._load_current()
            self.entryChanged.emit()

    def _save_note(self):
        entry = self._current_entry()
        if not entry:
            return
        updated = self.store.update_note(entry["id"], self.note_input.text())
        if updated:
            self.entries[self.index] = updated
            self.btn_save_note.setText("Gespeichert ✓")
            QTimer.singleShot(1400, lambda: self.btn_save_note.setText("Notiz speichern"))
            self.entryChanged.emit()

    def _copy_image(self):
        entry = self._current_entry()
        if not entry:
            return
        if _copy_image_file_to_clipboard(self.store.get_filepath(entry)):
            self.btn_copy.setText("Kopiert ✓ (Ctrl+V in Discord)")
            QTimer.singleShot(1800, lambda: self.btn_copy.setText("Bild in Zwischenablage kopieren"))

    def _open_explorer(self):
        entry = self._current_entry()
        if entry:
            _reveal_in_explorer(self.store.get_filepath(entry))

    def _delete_current(self):
        entry = self._current_entry()
        if not entry:
            return
        ans = QMessageBox.question(
            self,
            "Screenshot löschen?",
            f"Soll der Bodycam-Nachweis\n\n{entry.get('short_label')} ({entry.get('display_time')})\n\nwirklich endgültig gelöscht werden?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            if self.store.delete_entry(entry["id"]):
                self.entries.pop(self.index)
                self.entryChanged.emit()
                if not self.entries:
                    self.accept()
                else:
                    self.index = min(self.index, len(self.entries) - 1)
                    self._load_current()


# =============================================================================
# 4. GALERIE-KARTE FÜR EINZELNEN SCREENSHOT
# =============================================================================

class BodycamScreenshotCard(QFrame):
    openRequested = Signal(str)
    copyRequested = Signal(str)
    noteRequested = Signal(str)
    deleteRequested = Signal(str)

    def __init__(self, entry, filepath, theme_data, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.entry_id = entry["id"]
        self.filepath = filepath
        self.t = theme_data

        self.setObjectName("bcCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._init_ui()

    def _init_ui(self):
        t = self.t
        ak = self.entry.get("action_key", "situation")
        meta = BODYCAM_ACTIONS.get(ak, BODYCAM_ACTIONS["situation"])
        color = self.entry.get("color") or meta["color"]

        self.setStyleSheet(f"""
            QFrame#bcCard {{
                background-color: {t['card_bg']};
                border: 1px solid {t['border_subtle']};
                border-radius: 10px;
            }}
            QFrame#bcCard:hover {{
                border: 1px solid {color};
                background-color: #1a1a22;
            }}
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(7)

        # Thumbnail
        self.thumb = QLabel()
        self.thumb.setFixedHeight(138)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setStyleSheet("""
            background-color: #09090c;
            border: 1px solid #1f1f27;
            border-radius: 7px;
            color: #52525b;
            font-size: 11px;
        """)
        if os.path.isfile(self.filepath):
            thumb_pix = _get_cached_thumbnail(self.filepath, 280, 134)
            if thumb_pix is not None and not thumb_pix.isNull():
                self.thumb.setPixmap(thumb_pix)
            else:
                self.thumb.setText("Vorschau nicht verfügbar")
        else:
            self.thumb.setText("Datei fehlt")
        lay.addWidget(self.thumb)

        # Badge + Timestamp row
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)

        badge = QLabel(f"● {self.entry.get('short_label', meta['short_label'])}")
        badge.setStyleSheet(f"""
            color: {color};
            background-color: rgba(255, 255, 255, 0.04);
            border: 1px solid {color};
            border-radius: 5px;
            padding: 2px 7px;
            font-size: 10px;
            font-weight: 700;
        """)
        meta_row.addWidget(badge)

        vts = (self.entry.get("video_timestamp") or "").strip()
        if vts:
            v_badge = QLabel(f"Video {vts}")
            v_badge.setToolTip("Exakte Stelle in deiner Dienst-Aufnahme seit Dienstbeginn")
            v_badge.setStyleSheet("""
                color: #f7bd2e;
                background-color: rgba(247, 189, 46, 0.10);
                border: 1px solid rgba(247, 189, 46, 0.35);
                border-radius: 5px;
                padding: 2px 6px;
                font-size: 10px;
                font-weight: 700;
                font-family: Consolas, monospace;
            """)
            meta_row.addWidget(v_badge)

        meta_row.addStretch()

        ts_lbl = QLabel(self.entry.get("display_time", ""))
        ts_lbl.setStyleSheet("color: #71717a; font-size: 10px; font-weight: 600; background: transparent;")
        meta_row.addWidget(ts_lbl)
        lay.addLayout(meta_row)

        # Designation / Note
        note_text = (self.entry.get("note") or "").strip()
        if note_text:
            title_lbl = QLabel(note_text)
            title_lbl.setStyleSheet(f"color: {t['text']}; font-size: 12px; font-weight: 700; background: transparent;")
        else:
            title_lbl = QLabel(self.entry.get("title", meta["title"]))
            title_lbl.setStyleSheet(f"color: {t['text_muted']}; font-size: 11px; font-weight: 600; background: transparent;")
        title_lbl.setWordWrap(False)
        title_lbl.setToolTip(note_text or self.entry.get("title", ""))
        lay.addWidget(title_lbl)

        # Action Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(5)

        mini_btn_css = f"""
            QPushButton {{
                background-color: {t['surface']};
                color: {t['text_muted']};
                border: 1px solid {t['border_subtle']};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 10px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #23232e;
                color: #ffffff;
                border-color: {color};
            }}
        """

        btn_view = QPushButton("Ansehen")
        btn_view.setStyleSheet(mini_btn_css)
        btn_view.clicked.connect(lambda: self.openRequested.emit(self.entry_id))
        btn_row.addWidget(btn_view, 1)

        self.btn_copy = QPushButton("Kopieren")
        self.btn_copy.setStyleSheet(mini_btn_css)
        self.btn_copy.clicked.connect(self._on_copy)
        btn_row.addWidget(self.btn_copy, 1)

        btn_note = QPushButton("Notiz")
        btn_note.setStyleSheet(mini_btn_css)
        btn_note.clicked.connect(lambda: self.noteRequested.emit(self.entry_id))
        btn_row.addWidget(btn_note)

        btn_del = QPushButton("X")
        btn_del.setFixedWidth(28)
        btn_del.setToolTip("Screenshot löschen")
        btn_del.setStyleSheet(f"""
            QPushButton {{
                background-color: {t['surface']};
                color: #71717a;
                border: 1px solid {t['border_subtle']};
                border-radius: 6px;
                padding: 4px;
                font-size: 10px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: rgba(239, 68, 68, 0.22);
                color: #f87171;
                border-color: #ef4444;
            }}
        """)
        btn_del.clicked.connect(lambda: self.deleteRequested.emit(self.entry_id))
        btn_row.addWidget(btn_del)

        lay.addLayout(btn_row)

    def _on_copy(self):
        self.copyRequested.emit(self.entry_id)
        self.btn_copy.setText("Kopiert ✓")
        QTimer.singleShot(1400, lambda: self.btn_copy.setText("Kopieren"))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.openRequested.emit(self.entry_id)
        super().mousePressEvent(event)


# =============================================================================
# 5. HAUPT-TAB: BODYCAM-STEUERUNG & SCREENSHOT-GALERIE (FÜR F12 + ALT+G + TRAY)
# =============================================================================

class BodycamTabWidget(QWidget):
    """
    4. Tab im F12-Fenster (und direkt per Alt+G / Tray erreichbar):
    - Live Bodycam-Status (Aktiv / Inaktiv) & Aufnahmeprogramm-Status
    - 4 Schnellaktions-Karten (Dienstbeginn, Nach Situation, Dienstende, Uniformwechsel)
    - Bodycam-Anforderung prüfen (Zeitcode ±3 Min., Video-Skip/Clip, Makros in Discord senden)
    - 24/7-Shop Bodycam-Hinweis (Westen M/W)
    - Vollständige, filter- & durchsuchbare Screenshot-Galerie mit Bezeichnungen
    """
    triggerMacroRequested = Signal(str)
    openSettingsRequested = Signal()
    openRequestDialogRequested = Signal()
    toggleMacroHotkeysRequested = Signal()
    toggleRecHudDragRequested = Signal()
    _recStatusReady = Signal(object)

    def __init__(self, controller, theme_data, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.store = controller.store
        self.t = theme_data
        self.current_filter = "alle"
        self.current_cols = 3
        self._filter_buttons = {}
        self._action_hotkey_labels = {}
        self._action_macro_labels = {}
        self._action_cards = {}
        self._filtered_entries = []
        self._last_layout_bucket = None
        self._last_gallery_sig = None
        self._status_probe_running = False
        self._recStatusReady.connect(self._apply_status_ui)

        self._init_ui()
        self.refresh_all(use_cache=True)

        # Live-Status-Timer (aktualisiert REC-Laufzeit & Medal/OBS-Aufnahmestatus jede Sekunde non-blocking wenn sichtbar)
        self._live_timer = QTimer(self)
        self._live_timer.timeout.connect(self._on_live_status_tick)
        self._live_timer.start(1000)

    def _on_live_status_tick(self):
        if self.isVisible():
            self.refresh_status_async()

    def _init_ui(self):
        t = self.t
        self.setStyleSheet("background: transparent; border: none;")

        root = QVBoxLayout(self)
        root.setContentsMargins(2, 8, 2, 2)
        root.setSpacing(10)

        # --- TOP STATUS & TOOLBAR BAR ---
        self.top_bar_frame = QFrame()
        self.top_bar_frame.setObjectName("topBarFrame")
        top_lay = QHBoxLayout(self.top_bar_frame)
        top_lay.setContentsMargins(12, 9, 12, 9)
        top_lay.setSpacing(8)

        self.status_pill = QLabel("● BODYCAM INAKTIV")
        top_lay.addWidget(self.status_pill)

        self.recorder_pill = QLabel("")
        top_lay.addWidget(self.recorder_pill)

        self.status_sub = QLabel("")
        self.status_sub.setStyleSheet("color: #71717a; font-size: 11px; background: transparent; border: none;")
        top_lay.addWidget(self.status_sub)

        top_lay.addStretch()

        self.btn_request_check = QPushButton("Bodycam-Anforderung")
        self.btn_request_check.setCursor(Qt.PointingHandCursor)
        self.btn_request_check.setToolTip("Prüft Uhrzeit -> berechnet exakten Video-Zeitcode (±3 Min.), skippt/schneidet Video & sendet Makro-Screenshots in Discord")
        self.btn_request_check.clicked.connect(self.openRequestDialogRequested.emit)
        top_lay.addWidget(self.btn_request_check)

        self.btn_copy_timeline = QPushButton("Schicht-Timeline")
        self.btn_copy_timeline.setCursor(Qt.PointingHandCursor)
        self.btn_copy_timeline.setToolTip("Kopiert alle Video-Zeitstempel (Bodycam & Einsatz-Logs) der aktuellen/letzten Schicht")
        self.btn_copy_timeline.clicked.connect(self._copy_shift_timeline)
        top_lay.addWidget(self.btn_copy_timeline)

        self.btn_manual_ss = QPushButton("Manueller Screenshot")
        self.btn_manual_ss.setCursor(Qt.PointingHandCursor)
        self.btn_manual_ss.setToolTip("Erstellt sofort einen Screenshot für die Galerie (ohne Chat-Makros)")
        self.btn_manual_ss.clicked.connect(self._take_manual_screenshot)
        top_lay.addWidget(self.btn_manual_ss)

        self.btn_open_folder = QPushButton("Ordner öffnen")
        self.btn_open_folder.setCursor(Qt.PointingHandCursor)
        self.btn_open_folder.clicked.connect(lambda: _reveal_in_explorer(self.store.screenshots_dir))
        top_lay.addWidget(self.btn_open_folder)

        self.btn_toggle_hotkeys = QPushButton("Hotkeys: AN")
        self.btn_toggle_hotkeys.setCursor(Qt.PointingHandCursor)
        self.btn_toggle_hotkeys.setToolTip("Schaltet alle Bodycam-Makro-Hotkeys (z. B. ALT+1 bis ALT+4) global an oder aus")
        self.btn_toggle_hotkeys.clicked.connect(self.toggleMacroHotkeysRequested.emit)
        top_lay.addWidget(self.btn_toggle_hotkeys)

        self.btn_move_rec_hud = QPushButton("REC verschieben")
        self.btn_move_rec_hud.setCursor(Qt.PointingHandCursor)
        self.btn_move_rec_hud.setToolTip("REC-Aufnahme-Symbol mit der Maus frei auf dem Bildschirm verschieben")
        self.btn_move_rec_hud.clicked.connect(self.toggleRecHudDragRequested.emit)
        top_lay.addWidget(self.btn_move_rec_hud)

        self.btn_open_settings = QPushButton("Hotkeys && Makros")
        self.btn_open_settings.setCursor(Qt.PointingHandCursor)
        self.btn_open_settings.clicked.connect(self.openSettingsRequested.emit)
        top_lay.addWidget(self.btn_open_settings)

        root.addWidget(self.top_bar_frame)

        # --- 4 BODYCAM MAKRO-KARTEN ---
        self.actions_grid = QGridLayout()
        self.actions_grid.setSpacing(8)
        for idx, ak in enumerate(BODYCAM_ACTION_ORDER):
            meta = BODYCAM_ACTIONS[ak]
            card = self._build_action_card(meta)
            self._action_cards[ak] = card
            self.actions_grid.addWidget(card, 0, idx)
        root.addLayout(self.actions_grid)

        # --- 24/7-SHOP HINWEIS-BANNER ---
        self.info_247_frame = QFrame()
        self.info_247_frame.setObjectName("info247Frame")
        info_lay = QHBoxLayout(self.info_247_frame)
        info_lay.setContentsMargins(12, 8, 12, 8)
        info_lay.setSpacing(10)

        male_str = ", ".join(BODYCAM_247_INFO["male_vests"])
        female_str = ", ".join(BODYCAM_247_INFO["female_vests"])
        self.info_247_lbl = QLabel(
            f"<b style='color:#f7bd2e;'>24/7-Shop Bodycam (Selbstzahler):</b> "
            f"<span style='color:#a1a1aa;'>Nicht von der Orga gestellt. Westen die nicht verdecken:</span> "
            f"<b style='color:#e4e4e7;'>Männlich:</b> <span style='color:#4bd4a3; font-weight:700;'>{male_str}</span> "
            f"<span style='color:#52525b;'>|</span> "
            f"<b style='color:#e4e4e7;'>Weiblich:</b> <span style='color:#ec5ba3; font-weight:700;'>{female_str}</span>"
        )
        self.info_247_lbl.setStyleSheet("background: transparent; border: none; font-size: 11px;")
        self.info_247_lbl.setWordWrap(True)
        info_lay.addWidget(self.info_247_lbl)
        root.addWidget(self.info_247_frame)

        # --- GALERIE FILTER & SUCHZEILE ---
        gal_toolbar = QHBoxLayout()
        gal_toolbar.setSpacing(6)

        filter_defs = [
            ("alle", "Alle", "#d4d4d8"),
            ("dienstbeginn", "Dienstbeginn", BODYCAM_ACTIONS["dienstbeginn"]["color"]),
            ("situation", "Situation gesichert", BODYCAM_ACTIONS["situation"]["color"]),
            ("dienstende", "Dienstende", BODYCAM_ACTIONS["dienstende"]["color"]),
            ("uniformwechsel", "Uniformwechsel", BODYCAM_ACTIONS["uniformwechsel"]["color"]),
        ]
        for fkey, flabel, fcol in filter_defs:
            btn = QPushButton(f" {flabel}")
            btn.setIcon(_create_dot_icon(fcol, 8))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, k=fkey: self.set_filter(k))
            self._filter_buttons[fkey] = (btn, flabel, fcol)
            gal_toolbar.addWidget(btn)

        gal_toolbar.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Galerie durchsuchen (Bezeichnung, Datum, Notiz)...")
        self.search_input.setFixedWidth(250)
        self.search_input.textChanged.connect(self.refresh_gallery)
        gal_toolbar.addWidget(self.search_input)

        root.addLayout(gal_toolbar)

        # --- SCROLLBARE SCREENSHOT-GALERIE ---
        self.gallery_scroll = QScrollArea()
        self.gallery_scroll.setWidgetResizable(True)
        self.gallery_scroll.setFrameShape(QFrame.NoFrame)

        self.gallery_container = QWidget()
        self.gallery_grid = QGridLayout(self.gallery_container)
        self.gallery_grid.setContentsMargins(2, 4, 6, 8)
        self.gallery_grid.setSpacing(10)
        self.gallery_grid.setAlignment(Qt.AlignTop)

        self.gallery_scroll.setWidget(self.gallery_container)
        root.addWidget(self.gallery_scroll, 1)

        self.update_theme(t)

    def _build_action_card(self, meta):
        ak = meta["key"]
        color = meta["color"]

        card = QFrame()
        card.setObjectName(f"actionCard_{ak}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(11, 10, 11, 10)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)

        title = QLabel(f"<span style='color:{color};'>●</span> <b>{meta['short_label']}</b>")
        title.setStyleSheet("font-size: 12px; color: #f4f4f5; background: transparent;")
        top.addWidget(title)
        top.addStretch()

        hk_lbl = QLabel("")
        hk_lbl.setStyleSheet(f"""
            background-color: rgba(255, 255, 255, 0.06);
            color: {color};
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 5px;
            padding: 2px 6px;
            font-size: 10px;
            font-weight: 700;
        """)
        self._action_hotkey_labels[ak] = hk_lbl
        top.addWidget(hk_lbl)
        lay.addLayout(top)

        macro_lbl = QLabel("")
        macro_lbl.setWordWrap(True)
        macro_lbl.setStyleSheet("color: #71717a; font-size: 10px; background: transparent;")
        macro_lbl.setFixedHeight(32)
        self._action_macro_labels[ak] = macro_lbl
        lay.addWidget(macro_lbl)

        btn = QPushButton("Ausführen + Screenshot")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(255, 255, 255, 0.04);
                color: {color};
                border: 1px solid {color};
                border-radius: 7px;
                padding: 5px 10px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background-color: {color};
                color: #0c0c0e;
            }}
        """)
        btn.clicked.connect(lambda checked=False, k=ak: self.triggerMacroRequested.emit(k))
        lay.addWidget(btn)

        return card

    def update_theme(self, theme_data):
        self.t = theme_data
        t = self.t

        self.top_bar_frame.setStyleSheet(f"""
            QFrame#topBarFrame {{
                background-color: {t['surface']};
                border: 1px solid {t['border_subtle']};
                border-radius: 10px;
            }}
        """)
        self.info_247_frame.setStyleSheet(f"""
            QFrame#info247Frame {{
                background-color: {t['surface']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
            }}
        """)
        toolbar_btn_css = f"""
            QPushButton {{
                background-color: {t['card_bg']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 7px;
                padding: 5px 11px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #21212b;
                border-color: {t['accent']};
                color: #ffffff;
            }}
        """
        self.btn_request_check.setStyleSheet("""
            QPushButton {
                background-color: rgba(247, 189, 46, 0.14);
                color: #f7bd2e;
                border: 1px solid rgba(247, 189, 46, 0.45);
                border-radius: 7px;
                padding: 5px 11px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #f7bd2e;
                color: #0c0c0e;
            }
        """)
        self.btn_copy_timeline.setStyleSheet(toolbar_btn_css)
        self.btn_manual_ss.setStyleSheet(toolbar_btn_css)
        self.btn_open_folder.setStyleSheet(toolbar_btn_css)
        self.btn_move_rec_hud.setStyleSheet(toolbar_btn_css)
        self.btn_open_settings.setStyleSheet(toolbar_btn_css)
        self._update_hotkeys_toggle_button()

        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {t['surface']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 11px;
            }}
            QLineEdit:focus {{
                border: 1px solid {t['accent']};
            }}
        """)

        for ak, card in self._action_cards.items():
            color = BODYCAM_ACTIONS[ak]["color"]
            card.setStyleSheet(f"""
                QFrame#actionCard_{ak} {{
                    background-color: {t['card_bg']};
                    border: 1px solid {t['border_subtle']};
                    border-radius: 10px;
                }}
                QFrame#actionCard_{ak}:hover {{
                    border: 1px solid {color};
                }}
            """)

        self.gallery_scroll.setStyleSheet(f"background-color: {t['bg']}; border: none;")
        self.gallery_scroll.viewport().setStyleSheet(f"background-color: {t['bg']}; border: none;")
        self.gallery_container.setStyleSheet(f"background-color: {t['bg']}; border: none;")

        self._refresh_filter_styles()
        self.refresh_gallery(force=True)

    def update_layout_for_width(self, width):
        # Responsive Aktionskarten + Galerie-Spalten passend zu 25%-100% F12-Skalierung
        if width < 620:
            action_cols = 1
            gal_cols = 1
            search_w = 140
        elif width < 920:
            action_cols = 2
            gal_cols = 2
            search_w = 190
        elif width < 980:
            action_cols = 2
            gal_cols = 2
            search_w = 250
        else:
            action_cols = 4
            gal_cols = 3
            search_w = 250

        bucket = (action_cols, gal_cols, search_w)
        if bucket == self._last_layout_bucket:
            return
        self._last_layout_bucket = bucket

        # Re-layout action cards
        for idx, ak in enumerate(BODYCAM_ACTION_ORDER):
            card = self._action_cards[ak]
            self.actions_grid.removeWidget(card)
            self.actions_grid.addWidget(card, idx // action_cols, idx % action_cols)

        self.search_input.setFixedWidth(search_w)

        if gal_cols != self.current_cols:
            self.current_cols = gal_cols
            self.refresh_gallery(force=True)

    def set_filter(self, filter_key):
        self.current_filter = filter_key
        self._refresh_filter_styles()
        self.refresh_gallery()

    def _refresh_filter_styles(self):
        t = self.t
        counts = self.store.get_counts()
        for fkey, (btn, flabel, fcol) in self._filter_buttons.items():
            cnt = counts.get(fkey, 0)
            btn.setText(f" {flabel} ({cnt})")
            is_active = (fkey == self.current_filter)
            if is_active:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: #21212b;
                        color: #ffffff;
                        border: 1px solid {fcol};
                        border-radius: 8px;
                        padding: 6px 11px;
                        font-size: 11px;
                        font-weight: 700;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {t['card_bg']};
                        color: {t['text_muted']};
                        border: 1px solid {t['border_subtle']};
                        border-radius: 8px;
                        padding: 6px 11px;
                        font-size: 11px;
                        font-weight: 600;
                    }}
                    QPushButton:hover {{
                        background-color: #1c1c24;
                        color: #ffffff;
                        border-color: {fcol};
                    }}
                """)

    def _update_hotkeys_toggle_button(self):
        if not hasattr(self, "btn_toggle_hotkeys"):
            return
        bcfg = self.controller.get_bodycam_cfg()
        on = bool(bcfg.get("enabled", True))
        if on:
            self.btn_toggle_hotkeys.setText("Makro-Hotkeys: AN")
            self.btn_toggle_hotkeys.setStyleSheet("""
                QPushButton {
                    background-color: rgba(75, 212, 163, 0.14);
                    color: #4bd4a3;
                    border: 1px solid rgba(75, 212, 163, 0.45);
                    border-radius: 7px;
                    padding: 5px 10px;
                    font-size: 11px;
                    font-weight: 700;
                }
                QPushButton:hover { background-color: rgba(75, 212, 163, 0.25); color: #ffffff; }
            """)
        else:
            self.btn_toggle_hotkeys.setText("Makro-Hotkeys: AUS")
            self.btn_toggle_hotkeys.setStyleSheet("""
                QPushButton {
                    background-color: rgba(239, 68, 68, 0.14);
                    color: #f87171;
                    border: 1px solid rgba(239, 68, 68, 0.45);
                    border-radius: 7px;
                    padding: 5px 10px;
                    font-size: 11px;
                    font-weight: 700;
                }
                QPushButton:hover { background-color: rgba(239, 68, 68, 0.25); color: #ffffff; }
            """)

    def refresh_action_metadata(self):
        self._update_hotkeys_toggle_button()
        bcfg = self.controller.get_bodycam_cfg()
        hotkeys = bcfg.get("hotkeys", {})
        macros_map = bcfg.get("macros", {})

        for ak in BODYCAM_ACTION_ORDER:
            hk_str = hotkeys.get(ak, BODYCAM_ACTIONS[ak]["default_hotkey"])
            self._action_hotkey_labels[ak].setText(format_hotkey_display(hk_str))

            lines = macros_map.get(ak) or BODYCAM_ACTIONS[ak]["default_macros"]
            preview = lines[0] if lines else ""
            if len(preview) > 64:
                preview = preview[:61] + "..."
            if len(lines) > 1:
                preview += f" (+{len(lines) - 1} weitere)"
            self._action_macro_labels[ak].setText(preview)
            self._action_macro_labels[ak].setToolTip("\n".join(lines))

    def refresh_status_async(self):
        if self._status_probe_running:
            return
        bcfg = self.controller.get_bodycam_cfg()
        if not bcfg.get("check_recorder_running", True):
            self._apply_status_ui({"state": "disabled"})
            return
        self._status_probe_running = True
        proc_spec = bcfg.get("recorder_process", "")
        preset = bcfg.get("recorder_preset", "")
        vdir = bcfg.get("video_dir", "")

        def _worker():
            try:
                rec_info = detect_active_recording_status(proc_spec, preset, video_dir=vdir, max_age=0.9)
            except Exception:
                rec_info = {"state": "unknown", "program_label": "Aufnahme", "captured_app": "", "detail": ""}
            finally:
                self._status_probe_running = False
            try:
                self._recStatusReady.emit(rec_info)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_status(self, use_cache=True):
        bcfg = self.controller.get_bodycam_cfg()
        if bcfg.get("check_recorder_running", True):
            if use_cache:
                rec_info = get_cached_recording_status(
                    bcfg.get("recorder_process", ""),
                    bcfg.get("recorder_preset", ""),
                    video_dir=bcfg.get("video_dir", "")
                )
            else:
                rec_info = detect_active_recording_status(
                    bcfg.get("recorder_process", ""),
                    bcfg.get("recorder_preset", ""),
                    video_dir=bcfg.get("video_dir", "")
                )
        else:
            rec_info = {"state": "disabled"}
        self._apply_status_ui(rec_info)

    def _apply_status_ui(self, rec_info):
        rec_info = rec_info or {"state": "disabled"}
        bcfg = self.controller.get_bodycam_cfg()
        st = self.store.get_shift_state()
        active = bool(st.get("active", False))
        if active:
            self.status_pill.setText(f"● REC  {st.get('elapsed_str', '00:00:00')}")
            self.status_pill.setStyleSheet("""
                background-color: rgba(239, 68, 68, 0.14);
                color: #f87171;
                border: 1px solid rgba(239, 68, 68, 0.48);
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 800;
                font-family: Consolas, monospace;
            """)
            ts = st.get("started_display", "")
            mk = int(st.get("markers_count", 0))
            extra = f" · {mk} Einsatz-Marker" if mk > 0 else ""
            self.status_sub.setText(f"Dienst-Aufnahme läuft seit {ts}{extra}" if ts else "Aufnahme läuft")
        else:
            _, ts = self.store.get_bodycam_status()
            if rec_info.get("state") == "recording" or getattr(self.controller, "manual_rec_active", False):
                self.status_pill.setText("● AUFNAHME LÄUFT")
                self.status_pill.setStyleSheet("""
                    background-color: rgba(75, 212, 163, 0.14);
                    color: #4bd4a3;
                    border: 1px solid rgba(75, 212, 163, 0.45);
                    border-radius: 7px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 800;
                """)
                hk_s = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
                det = "Aufnahme über Aufnahme-Taste gestartet" if getattr(self.controller, "manual_rec_active", False) else rec_info.get('detail', 'Aufnahme aktiv')
                self.status_sub.setText(f"{det} · Dienstbeginn-Makros: {hk_s}")
            else:
                self.status_pill.setText("● BODYCAM INAKTIV")
                self.status_pill.setStyleSheet("""
                    background-color: rgba(113, 113, 122, 0.14);
                    color: #a1a1aa;
                    border: 1px solid #2e2e38;
                    border-radius: 7px;
                    padding: 4px 10px;
                    font-size: 11px;
                    font-weight: 700;
                """)
                dur = st.get("elapsed_str", "")
                if ts and dur and dur != "00:00:00":
                    self.status_sub.setText(f"Letzte Schicht beendet: {ts} (Dauer: {dur})")
                else:
                    self.status_sub.setText(f"Zuletzt beendet: {ts}" if ts else "Noch nicht gestartet")

        # Echter 3-Stufen-Aufnahmestatus anzeigen (einmal abgefragt, kein Doppel-Scan!)
        if bcfg.get("check_recorder_running", True):
            st_code = rec_info.get("state")
            prog = rec_info.get("program_label", "Aufnahme")
            self.recorder_pill.setToolTip(rec_info.get("detail", ""))
            if st_code == "disabled":
                self.recorder_pill.setVisible(False)
            elif st_code == "recording":
                cap_app = rec_info.get("captured_app", "")
                cap_suffix = f" ({cap_app[:18]})" if cap_app else ""
                self.recorder_pill.setText(f"● {prog} NIMMT AUF{cap_suffix}")
                self.recorder_pill.setStyleSheet("""
                    background-color: rgba(75, 212, 163, 0.14);
                    color: #4bd4a3;
                    border: 1px solid rgba(75, 212, 163, 0.45);
                    border-radius: 7px;
                    padding: 4px 8px;
                    font-size: 10px;
                    font-weight: 800;
                """)
                self.recorder_pill.setVisible(True)
            elif st_code == "standby":
                cap_app = rec_info.get("captured_app", "")
                cap_suffix = f" ({cap_app[:16]})" if cap_app else ""
                self.recorder_pill.setText(f"● {prog} BEREIT{cap_suffix}")
                self.recorder_pill.setStyleSheet("""
                    background-color: rgba(94, 162, 239, 0.12);
                    color: #93c5fd;
                    border: 1px solid rgba(94, 162, 239, 0.4);
                    border-radius: 7px;
                    padding: 4px 8px;
                    font-size: 10px;
                    font-weight: 700;
                """)
                self.recorder_pill.setVisible(True)
            elif st_code == "wrong_app":
                cap_app = rec_info.get("captured_app", "anderes Fenster")
                self.recorder_pill.setText(f"● {prog}: {cap_app[:18]} (nicht GTA!)")
                self.recorder_pill.setStyleSheet("""
                    background-color: rgba(247, 189, 46, 0.16);
                    color: #f7bd2e;
                    border: 1px solid rgba(247, 189, 46, 0.55);
                    border-radius: 7px;
                    padding: 4px 8px;
                    font-size: 10px;
                    font-weight: 800;
                """)
                self.recorder_pill.setVisible(True)
            elif st_code == "idle":
                self.recorder_pill.setText(f"● {prog} BEREIT (nimmt nicht auf)")
                self.recorder_pill.setStyleSheet("""
                    background-color: rgba(247, 189, 46, 0.14);
                    color: #f7bd2e;
                    border: 1px solid rgba(247, 189, 46, 0.5);
                    border-radius: 7px;
                    padding: 4px 8px;
                    font-size: 10px;
                    font-weight: 800;
                """)
                self.recorder_pill.setVisible(True)
            else:
                self.recorder_pill.setText(f"● {prog} AUS!")
                self.recorder_pill.setStyleSheet("""
                    background-color: rgba(239, 68, 68, 0.16);
                    color: #f87171;
                    border: 1px solid rgba(239, 68, 68, 0.5);
                    border-radius: 7px;
                    padding: 4px 8px;
                    font-size: 10px;
                    font-weight: 800;
                """)
                self.recorder_pill.setVisible(True)
        else:
            self.recorder_pill.setVisible(False)

    def set_pending_requests_count(self, count):
        if count > 0:
            self.btn_request_check.setText(f"Anforderungen ({count} NEU)")
        else:
            self.btn_request_check.setText("Bodycam-Anforderung")

    def _copy_shift_timeline(self):
        txt = self.store.export_shift_timeline_text()
        QApplication.clipboard().setText(txt)
        self.btn_copy_timeline.setText("Timeline kopiert ✓")
        QTimer.singleShot(1800, lambda: self.btn_copy_timeline.setText("Schicht-Timeline"))

    def refresh_all(self, use_cache=True):
        self.refresh_action_metadata()
        self.refresh_status(use_cache=use_cache)
        self._refresh_filter_styles()
        self.refresh_gallery()

    def refresh_gallery(self, force=False):
        query = self.search_input.text().strip() if hasattr(self, "search_input") else ""
        entries = self.store.list_entries(action_filter=self.current_filter, search_query=query)
        sig = (
            self.current_filter,
            query,
            self.current_cols,
            id(self.t),
            tuple(
                (e.get("id"), e.get("action_key"), e.get("note"), e.get("display_time"), e.get("video_timestamp"))
                for e in entries
            )
        )
        if not force and sig == self._last_gallery_sig:
            self._filtered_entries = entries
            return
        self._last_gallery_sig = sig
        self._filtered_entries = entries

        self.gallery_container.setUpdatesEnabled(False)
        try:
            while self.gallery_grid.count():
                item = self.gallery_grid.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()

            if not entries:
                bcfg = self.controller.get_bodycam_cfg()
                hk_start = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
                hk_save = format_hotkey_display(bcfg.get("hotkeys", {}).get("situation", "alt+2"))
                empty = QLabel(
                    f"<div style='text-align:center; padding: 36px 20px;'>"
                    f"<div style='font-size: 14px; font-weight: 700; color: #d4d4d8; margin-bottom: 8px;'>Keine Bodycam-Screenshots vorhanden</div>"
                    f"<div style='font-size: 12px; color: #71717a;'>"
                    f"Drücke ingame <b style='color:#4bd4a3;'>{hk_start}</b> bei Dienstbeginn oder "
                    f"<b style='color:#5ea2ef;'>{hk_save}</b> nach einer Situation.<br>"
                    f"Makros werden automatisch in den Chat gesendet und der Nachweis-Screenshot landet direkt hier."
                    f"</div></div>"
                )
                empty.setAlignment(Qt.AlignCenter)
                self.gallery_grid.addWidget(empty, 0, 0, 1, max(1, self.current_cols))
                return

            cols = max(1, self.current_cols)
            for idx, entry in enumerate(entries):
                fpath = self.store.get_filepath(entry)
                card = BodycamScreenshotCard(entry, fpath, self.t)
                card.openRequested.connect(self._open_preview_by_id)
                card.copyRequested.connect(self._copy_entry_by_id)
                card.noteRequested.connect(self._edit_note_by_id)
                card.deleteRequested.connect(self._delete_entry_by_id)
                self.gallery_grid.addWidget(card, idx // cols, idx % cols)
        finally:
            self.gallery_container.setUpdatesEnabled(True)

    def _find_entry(self, entry_id):
        for idx, e in enumerate(self._filtered_entries):
            if e.get("id") == entry_id:
                return idx, e
        return -1, None

    def _open_preview_by_id(self, entry_id):
        idx, _ = self._find_entry(entry_id)
        if idx < 0:
            return
        dlg = ScreenshotPreviewDialog(self.store, self._filtered_entries, idx, self.t, parent=self)
        dlg.entryChanged.connect(self.refresh_all)
        dlg.exec()

    def _copy_entry_by_id(self, entry_id):
        _, entry = self._find_entry(entry_id)
        if entry:
            _copy_image_file_to_clipboard(self.store.get_filepath(entry))

    def _edit_note_by_id(self, entry_id):
        _, entry = self._find_entry(entry_id)
        if not entry:
            return
        text, ok = QInputDialog.getText(
            self,
            "Bezeichnung / Notiz bearbeiten",
            f"Bezeichnung für {entry.get('short_label')} ({entry.get('display_time')}):",
            text=entry.get("note", "")
        )
        if ok:
            self.store.update_note(entry_id, text)
            self.refresh_all()

    def _delete_entry_by_id(self, entry_id):
        _, entry = self._find_entry(entry_id)
        if not entry:
            return
        ans = QMessageBox.question(
            self,
            "Screenshot löschen?",
            f"Soll der Bodycam-Screenshot\n\n{entry.get('short_label')} ({entry.get('display_time')})\n\ngelöscht werden?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if ans == QMessageBox.Yes:
            self.store.delete_entry(entry_id)
            self.refresh_all()

    def _take_manual_screenshot(self):
        # Wählt passende Kategorie anhand des aktuellen Filters (Standard: Situation gesichert)
        ak = self.current_filter if self.current_filter in BODYCAM_ACTIONS else "situation"
        parent_win = self.window()
        was_visible = parent_win.isVisible() if parent_win else False
        if parent_win and was_visible:
            parent_win.hide()

        def _capture():
            def qt_fallback(path):
                scr = QApplication.primaryScreen()
                if scr:
                    return scr.grabWindow(0).save(path, "PNG")
                return False

            self.store.capture_and_add(action_key=ak, qt_grab_fallback=qt_fallback)
            if parent_win and was_visible:
                parent_win.show()
                parent_win.raise_()
                parent_win.activateWindow()
            self.refresh_all()

        QTimer.singleShot(280, _capture)


# =============================================================================
# 6. BODYCAM-ANFORDERUNG PRÜFEN, VIDEO SKIPPEN (±3 MIN) & MAKROS SENDEN
# =============================================================================

class BodycamRequestDialog(QDialog):
    """
    Assistent für Bodycam-Anforderungen:
    - Prüft Aufnahmeprogramm-Status (Medal / OBS / ShadowPlay)
    - Listet automatisch erkannte Discord-Anforderungen auf (oder manuelle Datum/Uhrzeit-Eingabe)
    - Berechnet exakten Video-Zeitcode ±3 Minuten anhand der Aufnahme-Startzeit
    - Öffnet das Video direkt am Skip-Zeitcode (VLC/MPV) oder schneidet ±3 Min. verlustfrei via FFmpeg aus
    - Sammelt automatisch passende Makro-Screenshots (Dienstbeginn + Abspeicherung/Dienstende) & lädt sie mit 1 Klick in Discord hoch
    """
    _pollDone = Signal(list)
    _clipDone = Signal(bool, str)
    _uploadDone = Signal(bool, str)

    def __init__(self, controller, request_store, token_getter, user_getter,
                 poll_fn=None, theme_data=None, initial_request=None, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.store = controller.store
        self.request_store = request_store
        self.get_token = token_getter
        self.get_user = user_getter
        self.poll_fn = poll_fn
        self.t = theme_data or {
            "bg": "#0c0c0e", "surface": "#121216", "card_bg": "#16161b",
            "border": "#23232b", "border_subtle": "#27272f",
            "text": "#f4f4f5", "text_muted": "#a1a1aa", "accent": "#4bd4a3"
        }
        self._analysis = None
        self._macro_checkboxes = []
        self._manual_video_path = ""
        self._last_cut_clip_path = ""
        self._active_req_id = ""

        self.setWindowTitle("LSPD Bodycam-Anforderung · Zeitcode, Video-Skip & Makro-Nachweis")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.resize(860, 740)
        self.setMinimumSize(700, 580)

        self._pollDone.connect(self._on_poll_finished)
        self._clipDone.connect(self._on_clip_finished)
        self._uploadDone.connect(self._on_upload_finished)

        self._init_ui()
        self._refresh_recorder_status()
        self._refresh_detected_requests_combo()

        if initial_request:
            self._apply_detected_request(initial_request)
        else:
            self._run_analysis()

    def _init_ui(self):
        t = self.t
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {t['bg']};
                color: {t['text']};
            }}
            QFrame#reqCard {{
                background-color: {t['surface']};
                border: 1px solid {t['border_subtle']};
                border-radius: 10px;
            }}
            QLabel {{
                color: {t['text']};
                background: transparent;
                border: none;
            }}
            QLineEdit, QComboBox, QTextEdit {{
                background-color: {t['card_bg']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 11px;
            }}
            QLineEdit:focus, QComboBox:focus, QTextEdit:focus {{
                border: 1px solid #4bd4a3;
            }}
            QPushButton {{
                background-color: {t['card_bg']};
                color: {t['text']};
                border: 1px solid {t['border_subtle']};
                border-radius: 8px;
                padding: 7px 13px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #21212b;
                border-color: #4bd4a3;
                color: #ffffff;
            }}
            QCheckBox {{
                color: {t['text']};
                font-size: 11px;
                font-weight: 600;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 16px;
                height: 16px;
                border: 1px solid #32323e;
                border-radius: 4px;
                background: #111116;
            }}
            QCheckBox::indicator:checked {{
                background: #4bd4a3;
                border-color: #4bd4a3;
            }}
            QScrollBar:vertical {{
                border: none;
                background: transparent;
                width: 7px;
            }}
            QScrollBar::handle:vertical {{
                background: #27272f;
                border-radius: 3px;
                min-height: 22px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: #4bd4a3;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                height: 0px;
                background: transparent;
                border: none;
            }}
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        title_lbl = QLabel("<span style='font-size:15px; font-weight:800;'>BODYCAM-ANFORDERUNG</span> <span style='color:#71717a; font-size:11px;'>| Zeitcode ±3 Min., Video-Skip & Makro-Nachweis</span>")
        hdr.addWidget(title_lbl)
        hdr.addStretch()
        self.rec_status_lbl = QLabel("")
        hdr.addWidget(self.rec_status_lbl)
        outer.addLayout(hdr)

        # Scroll body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent; border: none;")
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        blay = QVBoxLayout(body)
        blay.setContentsMargins(0, 0, 4, 0)
        blay.setSpacing(10)

        # --- CARD 1: EINGANG / UHRZEIT DER ANFORDERUNG ---
        c1 = QFrame()
        c1.setObjectName("reqCard")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(13, 10, 13, 11)
        c1l.setSpacing(8)

        c1_hdr = QHBoxLayout()
        c1_hdr.addWidget(QLabel("<b style='font-size:12px;'>1. Anforderung & Uhrzeit prüfen</b>"))
        c1_hdr.addStretch()
        self.btn_poll_discord = QPushButton("Discord-Anforderungen jetzt prüfen")
        self.btn_poll_discord.clicked.connect(self._poll_discord_now)
        c1_hdr.addWidget(self.btn_poll_discord)
        c1l.addLayout(c1_hdr)

        det_row = QHBoxLayout()
        det_row.setSpacing(8)
        det_row.addWidget(QLabel("Erkannte Discord-Anfragen:"))
        self.combo_detected = QComboBox()
        self.combo_detected.currentIndexChanged.connect(self._on_detected_selected)
        det_row.addWidget(self.combo_detected, 1)
        c1l.addLayout(det_row)

        inp_row = QHBoxLayout()
        inp_row.setSpacing(8)
        inp_row.addWidget(QLabel("Datum & Uhrzeit:"))
        import datetime as _dt
        self.dt_input = QLineEdit(_dt.datetime.now().strftime("%d.%m.%Y %H:%M"))
        self.dt_input.setPlaceholderText("z. B. 09.12.2026 16:45 oder 16:45 Uhr")
        self.dt_input.returnPressed.connect(self._run_analysis)
        inp_row.addWidget(self.dt_input, 2)

        bcfg = self.controller.get_bodycam_cfg()
        inp_row.addWidget(QLabel("Puffer (± Min.):"))
        self.buf_input = QLineEdit(str(bcfg.get("request_buffer_minutes", 3)))
        self.buf_input.setFixedWidth(48)
        self.buf_input.setAlignment(Qt.AlignCenter)
        inp_row.addWidget(self.buf_input)

        self.btn_analyze = QPushButton("Zeitcode && Makros berechnen")
        self.btn_analyze.setStyleSheet("""
            QPushButton {
                background-color: #4bd4a3;
                color: #0c0c0e;
                border: none;
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 11px;
                font-weight: 800;
            }
            QPushButton:hover { background-color: #34d399; }
        """)
        self.btn_analyze.clicked.connect(self._run_analysis)
        inp_row.addWidget(self.btn_analyze)
        c1l.addLayout(inp_row)

        blay.addWidget(c1)

        # --- CARD 2: VIDEO-ZEITCODE (±3 MIN.) & SKIP / CLIP-SCHNITT ---
        c2 = QFrame()
        c2.setObjectName("reqCard")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(13, 10, 13, 11)
        c2l.setSpacing(8)

        c2l.addWidget(QLabel("<b style='font-size:12px;'>2. Aufnahme-Zeitcode (±3 Min.) & Bodycam skippen</b>"))

        self.lbl_shift_info = QLabel("Noch keine Analyse ausgeführt.")
        self.lbl_shift_info.setWordWrap(True)
        self.lbl_shift_info.setStyleSheet("color: #a1a1aa; font-size: 11px;")
        c2l.addWidget(self.lbl_shift_info)

        # Big Timecode Strip
        tc_row = QHBoxLayout()
        tc_row.setSpacing(8)
        self.box_tc_start = self._make_tc_box("SKIP-START (-3 Min.)", "--:--:--", "#4bd4a3")
        self.box_tc_exact = self._make_tc_box("EXAKTE UHRZEIT", "--:--:--", "#f7bd2e")
        self.box_tc_end = self._make_tc_box("CLIP-ENDE (+3 Min.)", "--:--:--", "#5ea2ef")
        tc_row.addWidget(self.box_tc_start[0], 1)
        tc_row.addWidget(self.box_tc_exact[0], 1)
        tc_row.addWidget(self.box_tc_end[0], 1)
        c2l.addLayout(tc_row)

        # Video file row
        vid_row = QHBoxLayout()
        vid_row.setSpacing(8)
        self.lbl_video_file = QLabel("Video-Datei: —")
        self.lbl_video_file.setStyleSheet("color: #d4d4d8; font-size: 11px;")
        vid_row.addWidget(self.lbl_video_file, 1)

        btn_pick_vid = QPushButton("Video manuell wählen...")
        btn_pick_vid.clicked.connect(self._choose_manual_video)
        vid_row.addWidget(btn_pick_vid)
        c2l.addLayout(vid_row)

        # Video action buttons
        vact_row = QHBoxLayout()
        vact_row.setSpacing(8)

        self.btn_skip_video = QPushButton("Video ab Skip-Start öffnen")
        self.btn_skip_video.setStyleSheet("""
            QPushButton {
                background-color: rgba(94, 162, 239, 0.16);
                color: #5ea2ef;
                border: 1px solid rgba(94, 162, 239, 0.48);
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #5ea2ef; color: #0c0c0e; }
        """)
        self.btn_skip_video.clicked.connect(self._open_skipped_video)
        vact_row.addWidget(self.btn_skip_video, 1)

        self.btn_cut_clip = QPushButton("±3 Min. Clip ausschneiden (MP4)")
        self.btn_cut_clip.setStyleSheet("""
            QPushButton {
                background-color: rgba(247, 189, 46, 0.14);
                color: #f7bd2e;
                border: 1px solid rgba(247, 189, 46, 0.45);
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 700;
            }
            QPushButton:hover { background-color: #f7bd2e; color: #0c0c0e; }
        """)
        self.btn_cut_clip.clicked.connect(self._cut_clip_now)
        vact_row.addWidget(self.btn_cut_clip, 1)

        self.btn_copy_tc = QPushButton("Zeitcode kopieren")
        self.btn_copy_tc.clicked.connect(self._copy_timecode)
        vact_row.addWidget(self.btn_copy_tc)

        c2l.addLayout(vact_row)

        self.lbl_video_status = QLabel("")
        self.lbl_video_status.setWordWrap(True)
        self.lbl_video_status.setStyleSheet("color: #4bd4a3; font-size: 11px; font-weight: 600;")
        self.lbl_video_status.setVisible(False)
        c2l.addWidget(self.lbl_video_status)

        blay.addWidget(c2)

        # --- CARD 3: PASSENDE MAKRO-SCREENSHOTS & IN DISCORD SENDEN ---
        c3 = QFrame()
        c3.setObjectName("reqCard")
        c3l = QVBoxLayout(c3)
        c3l.setContentsMargins(13, 10, 13, 11)
        c3l.setSpacing(8)

        c3l.addWidget(QLabel("<b style='font-size:12px;'>3. Passende Makro-Screenshots (Dienstbeginn & Abspeicherung) senden</b>"))

        self.macros_list_widget = QWidget()
        self.macros_list_layout = QVBoxLayout(self.macros_list_widget)
        self.macros_list_layout.setContentsMargins(0, 0, 0, 0)
        self.macros_list_layout.setSpacing(5)
        c3l.addWidget(self.macros_list_widget)

        target_row = QHBoxLayout()
        target_row.setSpacing(8)
        target_row.addWidget(QLabel("Discord Ziel (Thread-Link / Channel-ID):"))
        self.target_channel_input = QLineEdit(str(bcfg.get("request_channel_id", "")))
        self.target_channel_input.setPlaceholderText("Discord Thread-Link oder Channel-ID einfügen...")
        target_row.addWidget(self.target_channel_input, 1)
        c3l.addLayout(target_row)

        self.msg_preview_edit = QTextEdit()
        self.msg_preview_edit.setFixedHeight(76)
        c3l.addWidget(self.msg_preview_edit)

        send_row = QHBoxLayout()
        send_row.setSpacing(8)

        self.btn_send_discord = QPushButton("Makro-Screenshots in Discord senden")
        self.btn_send_discord.setStyleSheet("""
            QPushButton {
                background-color: #4bd4a3;
                color: #0c0c0e;
                border: none;
                border-radius: 8px;
                padding: 9px 18px;
                font-size: 12px;
                font-weight: 800;
            }
            QPushButton:hover { background-color: #34d399; }
        """)
        self.btn_send_discord.clicked.connect(self._send_proof_discord)
        send_row.addWidget(self.btn_send_discord, 2)

        self.btn_copy_msg = QPushButton("Nachricht kopieren")
        self.btn_copy_msg.clicked.connect(self._copy_proof_text)
        send_row.addWidget(self.btn_copy_msg, 1)

        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.accept)
        send_row.addWidget(btn_close)

        c3l.addLayout(send_row)

        self.lbl_upload_status = QLabel("")
        self.lbl_upload_status.setWordWrap(True)
        self.lbl_upload_status.setStyleSheet("color: #4bd4a3; font-size: 11px; font-weight: 600;")
        self.lbl_upload_status.setVisible(False)
        c3l.addWidget(self.lbl_upload_status)

        blay.addWidget(c3)
        blay.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    def _make_tc_box(self, caption, val, color):
        frame = QFrame()
        frame.setObjectName("tcBox")
        frame.setStyleSheet("""
            QFrame#tcBox {
                background-color: #101014;
                border: 1px solid #24242d;
                border-radius: 8px;
            }
        """)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(2)
        c_lbl = QLabel(caption)
        c_lbl.setStyleSheet("color: #71717a; font-size: 9px; font-weight: 700; background: transparent; border: none;")
        v_lbl = QLabel(val)
        v_lbl.setStyleSheet(f"color: {color}; font-size: 17px; font-weight: 800; font-family: Consolas, monospace; background: transparent; border: none;")
        lay.addWidget(c_lbl)
        lay.addWidget(v_lbl)
        return frame, c_lbl, v_lbl

    def _refresh_recorder_status(self):
        bcfg = self.controller.get_bodycam_cfg()
        rec_info = detect_active_recording_status(
            bcfg.get("recorder_process", ""),
            bcfg.get("recorder_preset", ""),
            video_dir=bcfg.get("video_dir", "")
        )
        st_code = rec_info.get("state")
        prog = rec_info.get("program_label", "Aufnahme")
        self.rec_status_lbl.setToolTip(rec_info.get("detail", ""))
        if st_code == "disabled":
            self.rec_status_lbl.setText("● Aufnahme-Check aus")
            self.rec_status_lbl.setStyleSheet("color: #71717a; font-size: 11px; font-weight: 600;")
        elif st_code == "recording":
            cap_app = rec_info.get("captured_app", "")
            cap_suffix = f" ({cap_app[:18]})" if cap_app else ""
            self.rec_status_lbl.setText(f"● {prog} NIMMT AUF{cap_suffix}")
            self.rec_status_lbl.setStyleSheet("""
                background-color: rgba(75, 212, 163, 0.14);
                color: #4bd4a3;
                border: 1px solid rgba(75, 212, 163, 0.45);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 800;
            """)
        elif st_code == "standby":
            cap_app = rec_info.get("captured_app", "")
            cap_suffix = f" ({cap_app[:16]})" if cap_app else ""
            self.rec_status_lbl.setText(f"● {prog} BEREIT{cap_suffix}")
            self.rec_status_lbl.setStyleSheet("""
                background-color: rgba(94, 162, 239, 0.12);
                color: #93c5fd;
                border: 1px solid rgba(94, 162, 239, 0.4);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 700;
            """)
        elif st_code == "wrong_app":
            cap_app = rec_info.get("captured_app", "anderes Fenster")
            self.rec_status_lbl.setText(f"● {prog}: {cap_app[:18]} (nicht GTA!)")
            self.rec_status_lbl.setStyleSheet("""
                background-color: rgba(247, 189, 46, 0.16);
                color: #f7bd2e;
                border: 1px solid rgba(247, 189, 46, 0.55);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 800;
            """)
        elif st_code == "idle":
            self.rec_status_lbl.setText(f"● {prog} BEREIT (nimmt nicht auf)")
            self.rec_status_lbl.setStyleSheet("""
                background-color: rgba(247, 189, 46, 0.14);
                color: #f7bd2e;
                border: 1px solid rgba(247, 189, 46, 0.5);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 800;
            """)
        else:
            self.rec_status_lbl.setText(f"● {prog} läuft NICHT!")
            self.rec_status_lbl.setStyleSheet("""
                background-color: rgba(239, 68, 68, 0.16);
                color: #f87171;
                border: 1px solid rgba(239, 68, 68, 0.45);
                border-radius: 7px;
                padding: 4px 9px;
                font-size: 11px;
                font-weight: 800;
            """)

    def _refresh_detected_requests_combo(self):
        self.combo_detected.blockSignals(True)
        self.combo_detected.clear()
        reqs = self.request_store.list_requests() if self.request_store else []
        if not reqs:
            self.combo_detected.addItem("Keine Discord-Anforderungen erkannt (manuell unten eingeben)", None)
        else:
            self.combo_detected.addItem(f"— {len(reqs)} erkannte Discord-Anforderung(en) auswählen —", None)
            for r in reqs:
                done_tag = "✓ " if r.get("handled") else "● "
                lbl = f"{done_tag}[{r.get('requested_display', '?')}] {r.get('author', '')}: {r.get('title', '')[:55]}"
                self.combo_detected.addItem(lbl, r)
        self.combo_detected.blockSignals(False)

    def _on_detected_selected(self):
        req = self.combo_detected.currentData()
        if req:
            self._apply_detected_request(req)

    def _apply_detected_request(self, req):
        self._active_req_id = req.get("id", "")
        if req.get("requested_iso"):
            import datetime as _dt
            try:
                dt = _dt.datetime.fromisoformat(req["requested_iso"])
                self.dt_input.setText(dt.strftime("%d.%m.%Y %H:%M"))
            except Exception:
                pass
        if req.get("target_channel_id"):
            self.target_channel_input.setText(str(req["target_channel_id"]))
        self._run_analysis()

    def _poll_discord_now(self):
        if not self.poll_fn:
            return
        self.btn_poll_discord.setEnabled(False)
        self.btn_poll_discord.setText("Prüfe Discord...")
        import threading as _th

        def worker():
            try:
                new_reqs = self.poll_fn() or []
            except Exception:
                new_reqs = []
            self._pollDone.emit(new_reqs)

        _th.Thread(target=worker, daemon=True).start()

    def _on_poll_finished(self, new_reqs):
        self.btn_poll_discord.setEnabled(True)
        self.btn_poll_discord.setText("Discord-Anforderungen jetzt prüfen")
        self._refresh_detected_requests_combo()
        if new_reqs:
            self._apply_detected_request(new_reqs[0])

    def _choose_manual_video(self):
        bcfg = self.controller.get_bodycam_cfg()
        start_dir = bcfg.get("video_dir") or os.path.expanduser("~")
        fp, _ = QFileDialog.getOpenFileName(
            self, "Dienst-Aufnahme Video wählen", start_dir,
            "Video-Dateien (*.mp4 *.mkv *.mov *.webm *.avi);;Alle Dateien (*.*)"
        )
        if fp:
            self._manual_video_path = fp
            self._run_analysis()

    def _run_analysis(self):
        raw_dt = self.dt_input.text().strip()
        parsed_dt, _ = parse_german_datetime_from_text(raw_dt)
        if not parsed_dt:
            self.lbl_shift_info.setText("<span style='color:#f87171;'>Uhrzeit konnte nicht erkannt werden. Beispiel: <b>09.12.2026 16:45</b> oder <b>16:45</b></span>")
            return

        try:
            buf_min = max(1, min(30, int(self.buf_input.text().strip() or "3")))
        except Exception:
            buf_min = 3

        bcfg = self.controller.get_bodycam_cfg()
        vdir = bcfg.get("video_dir", "")
        analysis = analyze_bodycam_request(parsed_dt, self.store, video_dir=vdir, buffer_minutes=buf_min)

        if self._manual_video_path and os.path.isfile(self._manual_video_path):
            analysis["matched_video"] = {
                "path": self._manual_video_path,
                "filename": os.path.basename(self._manual_video_path),
                "size_mb": round(os.path.getsize(self._manual_video_path) / (1024 * 1024), 1),
            }

        self._analysis = analysis

        # Update timecode boxes
        self.box_tc_start[1].setText(f"SKIP-START (-{buf_min} Min.)")
        self.box_tc_end[1].setText(f"CLIP-ENDE (+{buf_min} Min.)")
        self.box_tc_start[2].setText(analysis["skip_start_tc"])
        self.box_tc_exact[2].setText(analysis["exact_tc"])
        self.box_tc_end[2].setText(analysis["clip_end_tc"])

        if analysis["rec_start_epoch"]:
            src_txt = {
                "shift": "Schicht-Startzeit (Dienstbeginn)",
                "video_synced": "Schicht + Video-Datei synchronisiert",
                "video_only": "Video-Datei Startzeit",
            }.get(analysis["rec_source"], "")
            self.lbl_shift_info.setText(
                f"<span style='color:#4bd4a3; font-weight:700;'>✓ Passende Aufnahme gefunden!</span> "
                f"Start: <b style='color:#f4f4f5;'>{analysis['rec_start_display']}</b> "
                f"<span style='color:#71717a;'>({src_txt})</span>"
            )
        else:
            self.lbl_shift_info.setText(
                f"<span style='color:#f7bd2e; font-weight:700;'>Keine Schicht-Aufnahme für {analysis['requested_display']} gefunden.</span> "
                f"<span style='color:#a1a1aa;'>Prüfe den Video-Ordner in den Einstellungen oder wähle die Video-Datei manuell aus.</span>"
            )

        mv = analysis.get("matched_video")
        if mv:
            self.lbl_video_file.setText(f"Video-Datei: <b style='color:#f4f4f5;'>{mv['filename']}</b> <span style='color:#71717a;'>({mv.get('size_mb', '?')} MB)</span>")
            self.lbl_video_file.setToolTip(mv["path"])
            self.btn_skip_video.setEnabled(True)
            self.btn_skip_video.setText(f"Video ab {analysis['skip_start_tc']} öffnen (Skip)")
            self.btn_cut_clip.setEnabled(bool(find_ffmpeg()) and analysis["skip_start_sec"] is not None)
            self.btn_cut_clip.setText(f"±{buf_min} Min. Clip ausschneiden (MP4)")
        else:
            self.lbl_video_file.setText("Video-Datei: <span style='color:#71717a;'>Keine passende Videodatei im Aufnahme-Ordner gefunden</span>")
            self.btn_skip_video.setEnabled(False)
            self.btn_cut_clip.setEnabled(False)

        # Populate matching macro screenshots list
        while self.macros_list_layout.count():
            it = self.macros_list_layout.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._macro_checkboxes = []

        entries = analysis.get("matched_entries", [])
        pre_ids = analysis.get("preselected_ids", set())
        if not entries:
            no_lbl = QLabel("Keine Bodycam-Makro-Screenshots für diesen Zeitraum gefunden.")
            no_lbl.setStyleSheet("color: #71717a; font-size: 11px; padding: 6px 0;")
            self.macros_list_layout.addWidget(no_lbl)
        else:
            for e in entries:
                ak = e.get("action_key", "situation")
                meta = BODYCAM_ACTIONS.get(ak, BODYCAM_ACTIONS["situation"])
                vts = f" · Video {e['video_timestamp']}" if e.get("video_timestamp") else ""
                note = f" — {e['note']}" if e.get("note") else ""
                cb = QCheckBox(f"[{e.get('short_label', meta['short_label'])}]  {e.get('display_time', '')}{vts}{note}")
                cb.setChecked(e["id"] in pre_ids)
                cb.stateChanged.connect(self._update_proof_preview_text)
                self.macros_list_layout.addWidget(cb)
                self._macro_checkboxes.append((cb, e))

        self._update_proof_preview_text()

    def _get_selected_entries(self):
        return [e for cb, e in self._macro_checkboxes if cb.isChecked()]

    def _update_proof_preview_text(self):
        if not self._analysis:
            return
        sel = self._get_selected_entries()
        self.msg_preview_edit.setPlainText(build_proof_message_text(self._analysis, sel))

    def _open_skipped_video(self):
        if not self._analysis or not self._analysis.get("matched_video"):
            return
        vp = self._analysis["matched_video"]["path"]
        start_sec = self._analysis.get("skip_start_sec") or 0
        QApplication.clipboard().setText(format_duration_hms(start_sec))
        kind, msg = open_video_at_offset(vp, start_sec)
        self.lbl_video_status.setText(msg)
        self.lbl_video_status.setStyleSheet(
            "color: #4bd4a3; font-size: 11px; font-weight: 600;" if kind != "error" else "color: #f87171; font-size: 11px; font-weight: 600;"
        )
        self.lbl_video_status.setVisible(True)

    def _cut_clip_now(self):
        if not self._analysis or not self._analysis.get("matched_video"):
            return
        vp = self._analysis["matched_video"]["path"]
        s_sec = self._analysis.get("skip_start_sec") or 0
        e_sec = self._analysis.get("clip_end_sec") or (s_sec + 360)
        tag = self._analysis["requested_dt"].strftime("%d-%m_%H-%M")

        self.btn_cut_clip.setEnabled(False)
        self.btn_cut_clip.setText("Schneide Clip (verlustfrei)...")
        self.lbl_video_status.setText("FFmpeg schneidet ±Minuten-Clip verlustfrei aus...")
        self.lbl_video_status.setStyleSheet("color: #f7bd2e; font-size: 11px; font-weight: 600;")
        self.lbl_video_status.setVisible(True)

        import threading as _th

        def worker():
            ok, out = cut_video_clip_ffmpeg(vp, s_sec, e_sec, self.store.base_dir, label_tag=tag)
            self._clipDone.emit(ok, out)

        _th.Thread(target=worker, daemon=True).start()

    def _on_clip_finished(self, ok, out):
        buf = self._analysis.get("buffer_minutes", 3) if self._analysis else 3
        self.btn_cut_clip.setEnabled(True)
        self.btn_cut_clip.setText(f"±{buf} Min. Clip ausschneiden (MP4)")
        if ok:
            self._last_cut_clip_path = out
            self.lbl_video_status.setText(f"✓ Clip gespeichert: {os.path.basename(out)} (öffnet im Explorer)")
            self.lbl_video_status.setStyleSheet("color: #4bd4a3; font-size: 11px; font-weight: 700;")
            _reveal_in_explorer(out)
        else:
            self.lbl_video_status.setText(f"Fehler beim Clip-Schnitt: {out}")
            self.lbl_video_status.setStyleSheet("color: #f87171; font-size: 11px; font-weight: 600;")
        self.lbl_video_status.setVisible(True)

    def _copy_timecode(self):
        if not self._analysis:
            return
        txt = f"{self._analysis['skip_start_tc']} - {self._analysis['clip_end_tc']} (Exakt: {self._analysis['exact_tc']})"
        QApplication.clipboard().setText(txt)
        self.btn_copy_tc.setText("Kopiert ✓")
        QTimer.singleShot(1400, lambda: self.btn_copy_tc.setText("Zeitcode kopieren"))

    def _copy_proof_text(self):
        QApplication.clipboard().setText(self.msg_preview_edit.toPlainText())
        self.btn_copy_msg.setText("Kopiert ✓")
        QTimer.singleShot(1400, lambda: self.btn_copy_msg.setText("Nachricht kopieren"))

    def _send_proof_discord(self):
        target = extract_discord_channel_id(self.target_channel_input.text().strip())
        if not target:
            QMessageBox.warning(self, "Ziel fehlt", "Bitte gib eine Discord Channel-ID oder einen Thread-Link für die Bodycam-Anforderung ein!")
            return

        sel = self._get_selected_entries()
        fpaths = [self.store.get_filepath(e) for e in sel]
        msg_txt = self.msg_preview_edit.toPlainText().strip()
        if not fpaths and not msg_txt:
            return

        self.btn_send_discord.setEnabled(False)
        self.btn_send_discord.setText("Sende Makro-Screenshots an Discord...")
        import threading as _th

        def worker():
            tok = self.get_token() if self.get_token else None
            ok, info = send_bodycam_proof_to_discord(tok, target, msg_txt, fpaths)
            self._uploadDone.emit(ok, info)

        _th.Thread(target=worker, daemon=True).start()

    def _on_upload_finished(self, ok, info):
        self.btn_send_discord.setEnabled(True)
        self.btn_send_discord.setText("Makro-Screenshots in Discord senden")
        self.lbl_upload_status.setText(("✓ " if ok else "Fehler: ") + str(info))
        self.lbl_upload_status.setStyleSheet(
            "color: #4bd4a3; font-size: 11px; font-weight: 700;" if ok else "color: #f87171; font-size: 11px; font-weight: 600;"
        )
        self.lbl_upload_status.setVisible(True)
        if ok and self._active_req_id and self.request_store:
            self.request_store.mark_handled(self._active_req_id, True)
            self._refresh_detected_requests_combo()
