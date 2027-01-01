from window_animator import WindowAnimator
import os
import sys
import time
import json
import base64
import re
import datetime
import threading
import winsound
import requests
import ctypes
from ctypes import wintypes
import cv2
import numpy as np

from PySide6.QtWidgets import (
    QApplication, QWidget, QDialog, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QFrame, QGridLayout, QLineEdit, QFileDialog, QMessageBox, QSystemTrayIcon, QMenu,
    QProgressBar, QTextEdit, QTabWidget, QComboBox, QSlider, QColorDialog, QScrollArea,
    QCheckBox
)
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPoint, QSize
from PySide6.QtGui import QPixmap, QColor, QFont, QFontDatabase, QIcon, QPainter, QAction, QKeyEvent
from pynput import keyboard
from grand_calculator import GrandCalculatorOverlay, load_grandkasten_db
from bodycam_manager import (
    BodycamController, BODYCAM_ACTIONS, BODYCAM_ACTION_ORDER, HotkeyTracker,
    get_default_bodycam_config, merge_bodycam_config, format_hotkey_display,
    normalize_hotkey_str
)
from bodycam_ui import BodycamToastHUD, BodycamRecHUD, HotkeyRecorderButton, BodycamRequestDialog
from bodycam_requests import (
    RECORDER_PRESETS, DiscordRequestStore, poll_discord_bodycam_requests,
    extract_discord_channel_id, analyze_bodycam_request, detect_active_recording_status,
    is_gta_game_running, is_windows_autostart_enabled, set_windows_autostart,
    find_grandrp_launcher_exe, create_grandrp_combo_desktop_shortcut
)
from gov_manager import (
    GovShiftStore, GOV_DEFAULT_ACTIVITIES, GOV_ACTIVITY_COLORS,
    get_default_gov_config, merge_gov_config, format_gov_start_message,
    format_gov_end_message, format_gov_activity_message, format_gov_duration,
    format_gov_activities, extract_discord_message_id, edit_discord_message,
    format_discord_error_short, is_valid_discord_webhook_url, normalize_webhook_url,
    test_discord_webhook, send_via_discord_webhook, edit_via_discord_webhook,
    delete_via_discord_webhook
)
from font_manager import load_bundled_fonts, get_verified_ui_fonts, format_qss_font_family
from gov_paste_hud import GovLocalPasteHUD
from govomat import (
    GovomatHUD,
    GlobalHotkeySignals as GovomatHotkeySignals,
    GlobalHotkeyListener as GovomatHotkeyListener,
)
from govomat_core import (
    DataStore as GovomatDataStore,
    HistoryStore as GovomatHistoryStore,
)
from settings_dialog import HOTKEY_DISPLAY as GOVOMAT_HOTKEY_DISPLAY

CURRENT_VERSION = "1.7.5"
_BODYCAM_HOTKEYS_PAUSED = False
DEFAULT_UPDATE_URL = "https://api.github.com/repos/KaputzeKings/lspd-logger/releases/latest"

# Base directory
def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
STATE_FILE = os.path.join(BASE_DIR, "logger_state.json")
MIDNIGHT_STATE_FILE = os.path.join(BASE_DIR, "midnight_state.json")
LOG_FILE = os.path.join(BASE_DIR, "debug.log")

def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")
    except Exception:
        pass
    print(msg)

def play_beep(freq=1000, duration=150):
    try:
        cfg = globals().get("CONFIG", {})
        if cfg.get("sound_enabled", True):
            import winsound
            winsound.Beep(freq, duration)
    except Exception:
        pass

def find_data_file(filename):
    candidates = []
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        candidates.append(os.path.join(meipass, filename))
        candidates.append(os.path.join(meipass, '_internal', filename))
    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, '_internal', filename))
        candidates.append(os.path.join(exe_dir, filename))
    file_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(file_dir, '_internal', filename))
    candidates.append(os.path.join(file_dir, filename))
    candidates.append(os.path.join(r"C:\Users\theop\.gemini\antigravity\scratch\pd_logger", filename))
    candidates.append(os.path.join(r"C:\Users\theop\.gemini\antigravity\scratch\pd_logger", "_internal", filename))
    candidates.append(os.path.join(r"C:\Users\theop\AppData\Local\Programs\LSPD_Log_Assistent", filename))
    candidates.append(os.path.join(r"C:\Users\theop\AppData\Local\Programs\LSPD_Log_Assistent", "_internal", filename))

    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None

def create_dot_pixmap(color_hex, size=8):
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color_hex))
    p.setPen(Qt.NoPen)
    p.drawEllipse(0, 0, size, size)
    p.end()
    return pix

def create_dot_icon(color_hex, size=8):
    return QIcon(create_dot_pixmap(color_hex, size))

def init_custom_fonts(app=None):
    font_path = find_data_file("InterVariable.ttf")
    loaded = False
    if font_path and os.path.exists(font_path):
        font_id = QFontDatabase.addApplicationFont(font_path)
        if font_id >= 0:
            log(f"[Font] Inter Font erfolgreich geladen: {font_path} (ID: {font_id})")
            loaded = True
        else:
            log(f"[Font] Fehler beim Laden von Inter: {font_path}")
    try:
        load_bundled_fonts(logger=log)
    except Exception as e:
        log(f"[Font] Bundled Fonts Hinweis: {e}")
    default_fam = "Inter" if loaded else "Segoe UI Variable Text"
    if app:
        cfg_fam = default_fam
        try:
            cfg = globals().get("CONFIG", {})
            if isinstance(cfg, dict):
                cand = str(cfg.get("hud", {}).get("font_family", "")).strip()
                if cand:
                    cfg_fam = cand
        except Exception:
            pass
        font = QFont(cfg_fam, 10)
        font.setStyleStrategy(QFont.PreferAntialias)
        app.setFont(font)
    return default_fam


def adjust_color(hex_color, factor):
    try:
        c = hex_color.lstrip('#')
        if len(c) == 6:
            r = min(255, max(0, int(int(c[0:2], 16) * factor)))
            g = min(255, max(0, int(int(c[2:4], 16) * factor)))
            b = min(255, max(0, int(int(c[4:6], 16) * factor)))
            return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        pass
    return hex_color

THEMES = {
    "Ember Dark (Velvet Obsidian)": {
        "bg": "#161616",
        "card_bg": "#101012",
        "border": "#262628",
        "accent": "#222226",
        "accent_hover": "#2a2a30",
        "accent_pressed": "#18181a",
        "text": "#ffffff",
        "text_muted": "#71717a",
        "btn_bg": "#18181a",
        "btn_hover": "#222226",
        "thumb_bg": "#0c0c0e"
    },
    "Schwarz-Grau-Weiß (Monochrome)": {
        "bg": "#161616",
        "card_bg": "#101012",
        "border": "#262628",
        "accent": "#222226",
        "accent_hover": "#2a2a30",
        "accent_pressed": "#18181a",
        "text": "#ffffff",
        "text_muted": "#71717a",
        "btn_bg": "#18181a",
        "btn_hover": "#222226",
        "thumb_bg": "#0c0c0e"
    },
    "Grandkasten Cyberpunk": {
        "bg": "#0a0a0c",
        "card_bg": "#13141a",
        "border": "#00d2ff",
        "accent": "#0077b6",
        "accent_hover": "#00d2ff",
        "accent_pressed": "#023e8a",
        "text": "#f3f4f6",
        "text_muted": "#94a3b8",
        "btn_bg": "#181820",
        "btn_hover": "#22222c",
        "thumb_bg": "#050505"
    },
    "Schwarz-Lila (Standard)": {
        "bg": "#0f0c18",
        "card_bg": "#171324",
        "border": "#a855f7",
        "accent": "#7e22ce",
        "accent_hover": "#9333ea",
        "accent_pressed": "#581c87",
        "text": "#f5f3ff",
        "text_muted": "#a78bfa",
        "btn_bg": "#1b162b",
        "btn_hover": "#2b2046",
        "thumb_bg": "#08060d"
    },
    "LSPD Cyber Blue": {
        "bg": "#070d1e",
        "card_bg": "#0f1c3f",
        "border": "#00d2ff",
        "accent": "#0077b6",
        "accent_hover": "#0096c7",
        "accent_pressed": "#023e8a",
        "text": "#ffffff",
        "text_muted": "#90e0ef",
        "btn_bg": "#12204a",
        "btn_hover": "#1a2f6c",
        "thumb_bg": "#040814"
    },
    "Tactical Stealth Red": {
        "bg": "#0d090a",
        "card_bg": "#1c1214",
        "border": "#ef4444",
        "accent": "#b91c1c",
        "accent_hover": "#dc2626",
        "accent_pressed": "#7f1d1d",
        "text": "#ffffff",
        "text_muted": "#fca5a5",
        "btn_bg": "#221316",
        "btn_hover": "#361a1f",
        "thumb_bg": "#080405"
    },
    "Emerald Special Forces": {
        "bg": "#06130b",
        "card_bg": "#0c2717",
        "border": "#10b981",
        "accent": "#047857",
        "accent_hover": "#059669",
        "accent_pressed": "#064e3b",
        "text": "#ffffff",
        "text_muted": "#6ee7b7",
        "btn_bg": "#11261b",
        "btn_hover": "#173827",
        "thumb_bg": "#030a06"
    },
    "Pure Dark Minimal": {
        "bg": "#121212",
        "card_bg": "#1e1e1e",
        "border": "#71717a",
        "accent": "#3f3f46",
        "accent_hover": "#52525b",
        "accent_pressed": "#27272a",
        "text": "#fafafa",
        "text_muted": "#a1a1aa",
        "btn_bg": "#27272a",
        "btn_hover": "#3f3f46",
        "thumb_bg": "#09090b"
    }
}

def get_theme_colors(hud_conf=None):
    if hud_conf is None:
        hud_conf = CONFIG.get("hud", {})
    theme_name = hud_conf.get("theme", "Ember Dark (Velvet Obsidian)")
    if theme_name in THEMES:
        return THEMES[theme_name]
    
    # Custom colors
    bg = hud_conf.get("custom_bg", "#0f0c18")
    accent = hud_conf.get("custom_accent", "#a855f7")
    text = hud_conf.get("custom_text", "#f5f3ff")
    return {
        "bg": bg,
        "card_bg": adjust_color(bg, 1.4),
        "border": accent,
        "accent": adjust_color(accent, 0.8),
        "accent_hover": accent,
        "accent_pressed": adjust_color(accent, 0.6),
        "text": text,
        "text_muted": adjust_color(text, 0.8),
        "btn_bg": adjust_color(bg, 1.6),
        "btn_hover": adjust_color(bg, 2.2),
        "thumb_bg": adjust_color(bg, 0.6)
    }

def get_default_watch_dir():
    user_home = os.path.expanduser("~")
    p1 = os.path.join(user_home, "Videos", "Medal", "Screenshots", "Grand Theft Auto V FiveM")
    if os.path.exists(p1):
        return p1
    p2 = os.path.join(user_home, "Videos", "Medal", "Screenshots")
    if os.path.exists(p2):
        return p2
    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        p3 = os.path.join(user_profile, "Videos", "Medal", "Screenshots", "Grand Theft Auto V FiveM")
        if os.path.exists(p3):
            return p3
    return p1

def get_default_config():
    return {
        "org_mode": "LSPD",
        "user_badge": "317108",
        "forum_channel_id": "1551241898340122756",
        "thread_id": "",
        "gov": get_default_gov_config(),
        "watch_dir": get_default_watch_dir(),
        "discord_token": "",
        "update_url": "",
        "sound_enabled": True,
        "prompter_seconds": 3,
        "calc_scale": 0.82,
        "calc_theme": "Ember Dark (Velvet Obsidian)",
        "log_titles": {
            "Inhaftierung": "{nr}. Inhaftierung",
            "Global": "{nr}. Global",
            "Local": "{nr}. Local",
            "Event": "{nr}. Event",
            "Shoprob": "{nr}. Shoprob",
            "FZ Raid": "{nr}. FZ-Raid",
            "Streifenpartner": "{nr}. Streifenpartner"
        },
        "log_style": {
            "bold": False,
            "underline": False,
            "italic": False
        },
        "counter_overrides": {},
        "bodycam": get_default_bodycam_config(),
        "hud": {
            "theme": "Ember Dark (Velvet Obsidian)",
            "scale": 1.0,
            "position": "Oben Rechts",
            "font_family": "Inter",
            "font_size": 11,
            "opacity": 0.96,
            "auto_close_sec": 25,
            "custom_bg": "#0f0c18",
            "custom_accent": "#a855f7",
            "custom_text": "#f5f3ff"
        }
    }

def load_config():
    config = get_default_config()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                config.update(loaded)
                if "hud" in loaded and isinstance(loaded["hud"], dict):
                    config["hud"] = {**get_default_config()["hud"], **loaded["hud"]}
                if "log_titles" in loaded and isinstance(loaded["log_titles"], dict):
                    config["log_titles"] = {**get_default_config()["log_titles"], **loaded["log_titles"]}
                if "log_style" in loaded and isinstance(loaded["log_style"], dict):
                    config["log_style"] = {**get_default_config()["log_style"], **loaded["log_style"]}
                if "counter_overrides" in loaded and isinstance(loaded["counter_overrides"], dict):
                    config["counter_overrides"] = loaded["counter_overrides"]
                config["bodycam"] = merge_bodycam_config(loaded.get("bodycam"))
                config["gov"] = merge_gov_config(loaded.get("gov"))
                raw_mode = str(loaded.get("org_mode", "LSPD")).upper()
                config["org_mode"] = "GOV" if raw_mode == "GOV" else "LSPD"
                if "discord_token" in loaded:
                    config["discord_token"] = str(loaded["discord_token"]).strip()
        except Exception as e:
            log(f"[Config Load Error] {e}")
    else:
        save_config(config)
    return config


def is_gov_mode(cfg=None):
    c = cfg if isinstance(cfg, dict) else CONFIG
    return str(c.get("org_mode", "LSPD")).upper() == "GOV"

def format_log_title_for_discord(cat_key, base_title, num, config=None):
    cfg = config or CONFIG
    titles = cfg.get("log_titles", {})
    default_tmpl = f"{{nr}}. {base_title}"
    tmpl = titles.get(cat_key, default_tmpl).strip()
    if not tmpl:
        tmpl = default_tmpl

    if "{nr}" in tmpl:
        text = tmpl.replace("{nr}", str(num))
    else:
        text = f"{num}. {tmpl}"

    style = cfg.get("log_style", {})
    is_italic = bool(style.get("italic", False))
    is_bold = bool(style.get("bold", False))
    is_underline = bool(style.get("underline", False))

    if is_italic and is_bold:
        text = f"***{text}***"
    elif is_bold:
        text = f"**{text}**"
    elif is_italic:
        text = f"*{text}*"

    if is_underline:
        text = f"__{text}__"

    return text

def delete_last_discord_log(token=None, thread_id=None, return_msg_id=False):
    def _ret(ok, msg, mid=""):
        return (ok, msg, mid) if return_msg_id else (ok, msg)

    if not token:
        token = get_discord_token()
    if not token:
        return _ret(False, "Kein Discord Token gefunden")
    if not thread_id:
        thread_id = get_active_thread_id(token)
    if not thread_id:
        return _ret(False, "Kein Forum-Thread gefunden")

    headers = {"Authorization": token}
    try:
        r_me = requests.get("https://discord.com/api/v9/users/@me", headers=headers, timeout=6)
        my_id = r_me.json().get("id") if r_me.status_code == 200 else None
    except Exception:
        my_id = None

    url = f"https://discord.com/api/v9/channels/{thread_id}/messages?limit=25"
    try:
        res = requests.get(url, headers=headers, timeout=8)
        if res.status_code != 200:
            return _ret(False, f"Fehler {res.status_code} beim Abrufen der Nachrichten")
        
        msgs = res.json()
        target_msg = None
        for m in msgs:
            if my_id and m.get("author", {}).get("id") != my_id:
                continue
            content = m.get("content", "")
            if "Zwischenstand:" in content or "Uprank-Punktesystem" in content:
                continue
            has_media = bool(m.get("attachments")) or ("http://" in content or "https://" in content)
            if has_media:
                target_msg = m
                break

        if not target_msg:
            return _ret(False, "Kein eigener Log-Post im Thread gefunden")

        msg_id = target_msg.get("id")
        content_preview = target_msg.get("content", "Log-Eintrag")
        del_url = f"https://discord.com/api/v9/channels/{thread_id}/messages/{msg_id}"
        del_res = requests.delete(del_url, headers=headers, timeout=8)
        
        if del_res.status_code in (200, 204):
            return _ret(True, content_preview, str(msg_id or ""))
        else:
            return _ret(False, f"Discord API Fehler {del_res.status_code}")
    except Exception as e:
        return _ret(False, str(e))

def save_config(config):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        log(f"[Config Save Error] {e}")
        return False

CONFIG = load_config()

# Windows DPAPI Decryption for Discord Token
class DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_byte))]

def decrypt_dpapi(cipher_bytes):
    blob_in = DATA_BLOB(len(cipher_bytes), ctypes.cast(ctypes.create_string_buffer(cipher_bytes), ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        data = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return data
    return None

def read_file_safe(filepath):
    try:
        with open(filepath, 'rb') as f:
            return f.read()
    except Exception:
        try:
            import ctypes
            from ctypes import wintypes
            GENERIC_READ = 0x80000000
            FILE_SHARE_READ = 0x00000001
            FILE_SHARE_WRITE = 0x00000002
            FILE_SHARE_DELETE = 0x00000004
            OPEN_EXISTING = 3
            FILE_ATTRIBUTE_NORMAL = 0x80

            h = ctypes.windll.kernel32.CreateFileW(
                filepath, GENERIC_READ,
                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                None, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None
            )
            if h != -1 and h != 0:
                size = ctypes.windll.kernel32.GetFileSize(h, None)
                if size > 0:
                    buf = ctypes.create_string_buffer(size)
                    bytes_read = wintypes.DWORD()
                    ctypes.windll.kernel32.ReadFile(h, buf, size, ctypes.byref(bytes_read), None)
                    ctypes.windll.kernel32.CloseHandle(h)
                    return buf.raw[:bytes_read.value]
                ctypes.windll.kernel32.CloseHandle(h)
        except Exception:
            pass
    return b""

def get_discord_token():
    manual_token = CONFIG.get("discord_token", "").strip()
    if manual_token:
        try:
            res = requests.get('https://discord.com/api/v9/users/@me', headers={'Authorization': manual_token}, timeout=5)
            if res.status_code == 200:
                return manual_token
        except Exception:
            pass

    appdata = os.environ.get('APPDATA', '')
    localappdata = os.environ.get('LOCALAPPDATA', '')

    targets = [
        os.path.join(appdata, 'discord'),
        os.path.join(appdata, 'discordcanary'),
        os.path.join(appdata, 'discordptb'),
        os.path.join(appdata, 'discorddevelopment'),
        os.path.join(localappdata, 'Google', 'Chrome', 'User Data', 'Default'),
        os.path.join(appdata, 'Opera Software', 'Opera GX Stable'),
        os.path.join(localappdata, 'BraveSoftware', 'Brave-Browser', 'User Data', 'Default'),
        os.path.join(localappdata, 'Microsoft', 'Edge', 'User Data', 'Default')
    ]

    tokens = []
    for base in targets:
        if not os.path.exists(base):
            continue
        local_state = os.path.join(base, 'Local State')
        if not os.path.exists(local_state):
            alt_local_state = os.path.join(os.path.dirname(base), 'Local State')
            if os.path.exists(alt_local_state):
                local_state = alt_local_state
            else:
                continue

        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            with open(local_state, 'r', encoding='utf-8') as f:
                state_data = json.load(f)
            enc_key = base64.b64decode(state_data['os_crypt']['encrypted_key'])[5:]
            master_key = decrypt_dpapi(enc_key)
            if not master_key:
                continue

            ldb_dir = os.path.join(base, 'Local Storage', 'leveldb')
            if not os.path.exists(ldb_dir):
                ldb_dir = os.path.join(base, 'leveldb')
            if not os.path.exists(ldb_dir):
                continue

            for file in os.listdir(ldb_dir):
                if not (file.endswith('.ldb') or file.endswith('.log')):
                    continue
                content = read_file_safe(os.path.join(ldb_dir, file))
                for match in re.findall(rb'dQw4w9WgXcQ:[^"]*', content):
                    raw_val = match.split(b':')[1]
                    try:
                        enc_tok = base64.b64decode(raw_val)
                        iv = enc_tok[3:15]
                        payload = enc_tok[15:]
                        aes = AESGCM(master_key)
                        tok = aes.decrypt(iv, payload, None).decode('utf-8')
                        if tok not in tokens:
                            tokens.append(tok)
                    except Exception:
                        pass
        except Exception:
            pass

    for t in tokens:
        try:
            res = requests.get('https://discord.com/api/v9/users/@me', headers={'Authorization': t}, timeout=5)
            if res.status_code == 200:
                return t
        except Exception:
            pass

    return None

def extract_kw_number(thread_name):
    """
    Extrahiert die Kalenderwoche (KW) aus dem Thread-Namen im Discord-Forum.
    Beispiele:
      'KW 46 I Justin Liebermann I 317108' -> 46
      'KW45 | Justin Liebermann' -> 45
      'Kalenderwoche 47' -> 47
    Gibt int >= 0 zurueck, sonst -1.
    """
    if not thread_name:
        return -1
    m = re.search(r'(?:kw|kalenderwoche)\s*[:#-]?\s*(\d+)', thread_name, re.IGNORECASE)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return -1

def extract_thread_id(raw_str):
    if not raw_str:
        return ""
    s = str(raw_str).strip()
    m = re.findall(r'\d{16,21}', s)
    if m:
        return m[-1]
    return s

_cached_user_info = {"id": None, "username": "", "token": None}

def get_my_discord_user(token):
    if not token:
        return None
    if _cached_user_info.get("token") == token and _cached_user_info.get("id"):
        return _cached_user_info
    try:
        res = requests.get('https://discord.com/api/v9/users/@me', headers={'Authorization': token}, timeout=5)
        if res.status_code == 200:
            data = res.json()
            _cached_user_info["token"] = token
            _cached_user_info["id"] = str(data.get('id'))
            _cached_user_info["username"] = data.get('username', '')
            _cached_user_info["discriminator"] = data.get('discriminator', '0')
            return _cached_user_info
    except Exception:
        pass
    return None

_cached_thread_info = {"id": None, "time": 0, "badge": None, "name": "", "kw": -1, "mode": "LSPD", "forum": ""}

def get_active_thread_id(token, badge=None, thread_override=None, force_refresh=False, org_mode=None, forum_override=None):
    mode = "GOV" if str(org_mode or CONFIG.get("org_mode", "LSPD")).upper() == "GOV" else "LSPD"
    gov_cfg = merge_gov_config(CONFIG.get("gov"))

    if thread_override and str(thread_override).strip():
        return extract_thread_id(thread_override)

    if mode == "GOV":
        manual_thread = gov_cfg.get("thread_id", "").strip()
        if manual_thread:
            return extract_thread_id(manual_thread)
        badge = str(badge or gov_cfg.get("user_badge") or CONFIG.get("user_badge", "")).strip()
        forum_channel = extract_thread_id(forum_override or gov_cfg.get("forum_channel_id", ""))
        if not forum_channel:
            return None
    else:
        manual_thread = CONFIG.get("thread_id", "").strip()
        if manual_thread:
            return extract_thread_id(manual_thread)
        badge = str(badge or CONFIG.get("user_badge", "")).strip()
        forum_channel = extract_thread_id(forum_override or CONFIG.get("forum_channel_id", "1551241898340122756"))
        if not forum_channel:
            return None

    clean_badge = re.sub(r'[^0-9]', '', badge)
    user_info = get_my_discord_user(token)
    my_id = user_info["id"] if user_info else None

    now = time.time()
    if (
        not force_refresh
        and _cached_thread_info["id"]
        and _cached_thread_info["badge"] == badge
        and _cached_thread_info.get("mode") == mode
        and _cached_thread_info.get("forum") == forum_channel
    ):
        if now - _cached_thread_info["time"] < 45:
            return _cached_thread_info["id"]

    headers = {'Authorization': token}
    candidates = {}

    queries = []
    if clean_badge:
        queries.append(f'https://discord.com/api/v9/channels/{forum_channel}/threads/search?name={clean_badge}')
    if badge and badge != clean_badge:
        queries.append(f'https://discord.com/api/v9/channels/{forum_channel}/threads/search?name={badge}')
    queries.append(f'https://discord.com/api/v9/channels/{forum_channel}/threads/search?sort_by=last_message_time&sort_order=desc')

    for q in queries:
        try:
            res = requests.get(q, headers=headers, timeout=6)
            if res.status_code == 200:
                for t in res.json().get('threads', []):
                    candidates[t['id']] = t
        except Exception as e:
            log(f"[Thread Search Error] {e}")

    # Fallback Suche nach oeffentlichen archivierten Threads falls noch nichts gefunden
    if not candidates:
        try:
            res = requests.get(f'https://discord.com/api/v9/channels/{forum_channel}/threads/archived/public', headers=headers, timeout=6)
            if res.status_code == 200:
                for t in res.json().get('threads', []):
                    candidates[t['id']] = t
        except Exception:
            pass

    # Hoch-flexible Zuordnung:
    # 1. Gehoert dem angemeldeten Discord-Benutzer (owner_id == my_id)
    # 2. Enthaelt die bereinigte Badge-Nummer (z.B. '317108' bei '#317108')
    # 3. Enthaelt den Namen oder Text
    matched = []
    for t in candidates.values():
        name = t.get('name', '')
        t_owner = str(t.get('owner_id', ''))
        is_my_thread = bool(my_id and t_owner == my_id)
        has_clean_badge = bool(clean_badge and clean_badge in name)
        has_badge_str = bool(badge and badge.lower() in name.lower())

        if is_my_thread or has_clean_badge or has_badge_str:
            matched.append(t)

    if matched:
        sorted_threads = sorted(
            matched,
            key=lambda t: (
                extract_kw_number(t.get('name', '')),
                not t.get('thread_metadata', {}).get('archived', False),
                int(t.get('id', 0))
            ),
            reverse=True
        )

        chosen = sorted_threads[0]
        kw = extract_kw_number(chosen.get('name', ''))
        kw_label = f"KW {kw}" if kw >= 0 else "Keine KW"

        if _cached_thread_info["id"] != chosen['id']:
            log(f"[Thread Finder] Aktives Logbuch gewaehlt ({kw_label}, hoechste KW): '{chosen.get('name')}' (ID: {chosen.get('id')})")

        _cached_thread_info["id"] = chosen['id']
        _cached_thread_info["time"] = now
        _cached_thread_info["badge"] = badge
        _cached_thread_info["name"] = chosen.get('name', '')
        _cached_thread_info["kw"] = kw
        _cached_thread_info["mode"] = mode
        _cached_thread_info["forum"] = forum_channel
        return chosen['id']

    if (
        _cached_thread_info["id"]
        and _cached_thread_info["badge"] == badge
        and _cached_thread_info.get("mode") == mode
        and _cached_thread_info.get("forum") == forum_channel
    ):
        return _cached_thread_info["id"]

    return None

def send_to_discord(token, thread_id, title, file_paths):
    url = f"https://discord.com/api/v9/channels/{thread_id}/messages"
    headers = {"Authorization": token}
    files = {}
    opened = []
    attachments = []
    try:
        for i, fp in enumerate(file_paths):
            f = open(fp, "rb")
            opened.append(f)
            fname = os.path.basename(fp)
            files[f"files[{i}]"] = (fname, f, "image/png")
            attachments.append({"id": i, "filename": fname})

        data = {
            "payload_json": json.dumps({
                "content": title,
                "attachments": attachments
            })
        }
        res = requests.post(url, headers=headers, data=data, files=files, timeout=15)
        return res.status_code in (200, 201), res.text
    except Exception as e:
        return False, str(e)
    finally:
        for f in opened:
            f.close()

def calculate_zwischenstand(token=None, thread_id=None):
    if not token:
        token = get_discord_token()
    if not token:
        return None, "Kein Token gefunden"
    if not thread_id:
        thread_id = get_active_thread_id(token)
    if not thread_id:
        return None, "Kein Forum-Thread gefunden"

    headers = {'Authorization': token}
    url = f'https://discord.com/api/v9/channels/{thread_id}/messages?limit=100'
    try:
        res = requests.get(url, headers=headers, timeout=8)
        if res.status_code != 200:
            return None, f"Fehler {res.status_code}"
        
        messages = res.json()
        counts = {
            'GL/LO': 0,
            'Shoprob etc.': 0,
            'Events': 0,
            'FZ-Raid': 0,
            'Inhaftierungen': 0,
            'Streifenpartner': 0
        }
        detailed_counts = {
            'Inhaftierung': 0,
            'Global': 0,
            'Local': 0,
            'Event': 0,
            'Shoprob': 0,
            'FZ Raid': 0,
            'Streifenpartner': 0
        }
        highest_prefix = {k: 0 for k in detailed_counts}

        for m in messages:
            content = m.get('content', '').strip()
            files = len(m.get('attachments', []))

            snapshots = m.get('message_snapshots', [])
            if snapshots and isinstance(snapshots, list) and len(snapshots) > 0:
                snap_msg = snapshots[0].get('message', {})
                content = snap_msg.get('content', '').strip()
                files = len(snap_msg.get('attachments', []))

            if 'Uprank-Punktesystem' in content or 'Zwischenstand:' in content:
                continue

            has_media = (files > 0) or ('http://' in content or 'https://' in content)
            if not has_media:
                continue

            clean = re.sub(r'<@!?[0-9]+>', '', content).strip().lower()
            clean_text = clean.replace('*', '').replace('_', '').replace('~', '').replace('#', '').strip()
            match_num = re.match(r'^([0-9]+)\s*[\.\-\)]?\s*(.*)', clean_text)
            prefix_num = int(match_num.group(1)) if match_num else 0

            if 'event' in clean:
                counts['Events'] += 1
                detailed_counts['Event'] += 1
                if prefix_num > highest_prefix['Event']:
                    highest_prefix['Event'] = prefix_num
            elif 'fz' in clean or 'fort zancudo' in clean:
                counts['FZ-Raid'] += 1
                detailed_counts['FZ Raid'] += 1
                if prefix_num > highest_prefix['FZ Raid']:
                    highest_prefix['FZ Raid'] = prefix_num
            elif any(k in clean for k in ['shop', 'ammu', 'geisel']):
                counts['Shoprob etc.'] += 1
                detailed_counts['Shoprob'] += 1
                if prefix_num > highest_prefix['Shoprob']:
                    highest_prefix['Shoprob'] = prefix_num
            elif 'inhaftierung' in clean or 'knast' in clean or 'sg' in clean or re.search(r'\binh\b', clean) or clean.startswith('inh'):
                counts['Inhaftierungen'] += 1
                detailed_counts['Inhaftierung'] += 1
                if prefix_num > highest_prefix['Inhaftierung']:
                    highest_prefix['Inhaftierung'] = prefix_num
            elif any(k in clean for k in ['streifenpartner', 'partner', 'rookie']):
                counts['Streifenpartner'] += 1
                detailed_counts['Streifenpartner'] += 1
                if prefix_num > highest_prefix['Streifenpartner']:
                    highest_prefix['Streifenpartner'] = prefix_num
            elif 'global' in clean or re.search(r'\bgl\b', clean):
                counts['GL/LO'] += 1
                detailed_counts['Global'] += 1
                if prefix_num > highest_prefix['Global']:
                    highest_prefix['Global'] = prefix_num
            elif 'local' in clean or re.search(r'\blo\b', clean):
                counts['GL/LO'] += 1
                detailed_counts['Local'] += 1
                if prefix_num > highest_prefix['Local']:
                    highest_prefix['Local'] = prefix_num

        next_numbers = {}
        overrides = CONFIG.get("counter_overrides", {})
        for cat in detailed_counts:
            cnt = detailed_counts[cat]
            pref = highest_prefix.get(cat, 0)
            # Schutz: Wenn eine Nachricht alte Nummern aus einer vorherigen Woche enthaelt (z.B. 17 bei nur 2 Logs),
            # darf sie die Zaehlung der aktuellen Woche nicht ruinieren.
            if pref > 0 and pref <= cnt + 1:
                base_num = max(cnt, pref)
            else:
                base_num = cnt
            auto_next = base_num + 1

            if cat in overrides:
                try:
                    ov = int(overrides[cat])
                    if ov > 0:
                        next_numbers[cat] = ov
                        continue
                except (ValueError, TypeError):
                    pass

            next_numbers[cat] = auto_next

        counts['next_numbers'] = next_numbers
        counts['detailed_counts'] = detailed_counts

        formatted = (
            "Zwischenstand:\n"
            f"GL/LO: {counts['GL/LO']}/3\n"
            f"Shoprob etc.: {counts['Shoprob etc.']}/3\n"
            f"Events: {counts['Events']}/5\n"
            f"FZ-Raid: {counts['FZ-Raid']}/1\n"
            f"Inhaftierungen: {counts['Inhaftierungen']}/7\n"
            f"Streifenpartner: {counts['Streifenpartner']}/2"
        )
        return counts, formatted
    except Exception as e:
        return None, str(e)

def analyze_image_recommendation(image_path):
    try:
        img = cv2.imread(image_path)
        if img is None:
            return None
        h, w = img.shape[:2]
        
        roi_center = img[int(0.6*h):int(0.85*h), int(0.35*w):int(0.65*w)]
        hsv_c = cv2.cvtColor(roi_center, cv2.COLOR_BGR2HSV)
        green_mask = cv2.inRange(hsv_c, (35, 100, 100), (85, 255, 255))
        if np.sum(green_mask > 0) > 2000:
            return "inhaftierung"

        skull_roi = img[int(h * 0.948):int(h * 0.985), int(w * 0.068):int(w * 0.088)]
        hsv_s = cv2.cvtColor(skull_roi, cv2.COLOR_BGR2HSV)
        
        red1 = cv2.inRange(hsv_s, (0, 150, 150), (10, 255, 255))
        red2 = cv2.inRange(hsv_s, (170, 150, 150), (180, 255, 255))
        if np.sum((red1 | red2) > 0) > 75:
            return "global"

        blue_mask = cv2.inRange(hsv_s, (95, 150, 150), (125, 255, 255))
        if np.sum(blue_mask > 0) > 75:
            return "local"
    except Exception:
        pass
    return None

# Auto-Updater Logic
def is_newer_version(remote, local):
    def parse_v(v):
        v = str(v).lstrip('v').strip()
        parts = [int(x) for x in re.findall(r'\d+', v)]
        return parts if parts else [0]
    try:
        return parse_v(remote) > parse_v(local)
    except Exception:
        return False

def check_remote_version(custom_url=None):
    raw_url = (custom_url or CONFIG.get("update_url", "") or DEFAULT_UPDATE_URL).strip()
    if not raw_url:
        return None
    
    url = raw_url
    gh_match = re.search(r'github\.com/([^/]+)/([^/]+)', raw_url)
    if gh_match and "api.github.com" not in raw_url and "raw.githubusercontent.com" not in raw_url:
        owner = gh_match.group(1)
        repo = gh_match.group(2).replace(".git", "").split("/")[0]
        url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
    elif re.match(r'^[a-zA-Z0-9_\-\.]+/[a-zA-Z0-9_\-\.]+$', raw_url):
        url = f"https://api.github.com/repos/{raw_url}/releases/latest"

    try:
        headers = {"User-Agent": "LSPD-Log-Assistent"}
        res = requests.get(url, headers=headers, timeout=5)
        if res.status_code != 200 or "<html" in res.text[:200].lower():
            fallback_url = "https://raw.githubusercontent.com/KaputzeKings/lspd-logger/main/version.json"
            if url != fallback_url:
                res = requests.get(fallback_url, headers=headers, timeout=5)
            if res.status_code != 200 or "<html" in res.text[:200].lower():
                return None
        data = res.json()
        
        if "tag_name" in data:
            remote_ver = data.get("tag_name", "").lstrip("v").strip()
            changelog = data.get("body", "Neue Version verfügbar.")
            download_url = ""
            assets = data.get("assets", [])
            for a in assets:
                name = a.get("name", "").lower()
                if name.endswith(".zip") or name.endswith(".exe"):
                    download_url = a.get("browser_download_url")
                    break
            if not download_url and data.get("zipball_url"):
                download_url = data.get("zipball_url")
        else:
            remote_ver = str(data.get("version", "")).lstrip("v").strip()
            changelog = data.get("changelog", "Neue Version verfügbar.")
            download_url = data.get("download_url", "")

        has_update = is_newer_version(remote_ver, CURRENT_VERSION) and bool(download_url)
        return {
            "has_update": has_update,
            "version": remote_ver,
            "changelog": changelog,
            "download_url": download_url
        }
    except Exception as e:
        log(f"[Updater Check] {e}")
        return None

def apply_update_and_restart(source_folder, temp_dir):
    import subprocess
    app_dir = BASE_DIR
    exe_name = "LSPD_Log_Assistent.exe"
    bat_path = os.path.join(temp_dir, "apply_update.bat")

    script = f"""@echo off
taskkill /f /im {exe_name} >nul 2>&1
timeout /t 1 /nobreak >nul

if exist "{app_dir}\\config.json" (
    copy /y "{app_dir}\\config.json" "{temp_dir}\\config_backup.json" >nul
)

xcopy /e /y /q "{source_folder}\\*" "{app_dir}\\"

if exist "{temp_dir}\\config_backup.json" (
    copy /y "{temp_dir}\\config_backup.json" "{app_dir}\\config.json" >nul
    del /f /q "{temp_dir}\\config_backup.json" 2>nul
)

start "" "{app_dir}\\{exe_name}"
exit
"""
    try:
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(script)
        log(f"[Updater] Starte Update-Script: {bat_path}")
        subprocess.Popen(["cmd.exe", "/c", bat_path], shell=True, creationflags=0x00000008)
        time.sleep(0.3)
        os._exit(0)
    except Exception as e:
        log(f"[Apply Update Error] {e}")

def calculate_overlay_geometry(scale=1.0, position="Oben Rechts"):
    primary = QApplication.primaryScreen()
    if primary:
        avail = primary.availableGeometry()
    else:
        avail = None

    avail_x = avail.x() if avail else 0
    avail_y = avail.y() if avail else 0
    avail_w = avail.width() if avail else 1920
    avail_h = avail.height() if avail else 1080

    base_w = 415
    base_h = 595
    w = int(base_w * scale)
    h = int(base_h * scale)

    # Adaptive limits: Overlay never exceeds available screen space on small resolutions (e.g. 720p/1366x768)
    w = min(w, max(260, avail_w - 30))
    h = min(h, max(380, avail_h - 30))

    margin_x = 30
    margin_y = 35

    if position == "Oben Links":
        x = avail_x + margin_x
        y = avail_y + margin_y
    elif position == "Unten Rechts":
        x = avail_x + avail_w - w - margin_x
        y = avail_y + avail_h - h - margin_y
    elif position == "Unten Links":
        x = avail_x + margin_x
        y = avail_y + avail_h - h - margin_y
    elif position == "Mitte":
        x = avail_x + (avail_w - w) // 2
        y = avail_y + (avail_h - h) // 2
    else: # Oben Rechts
        x = avail_x + avail_w - w - margin_x
        y = avail_y + margin_y

    # Safe clamp within available screen geometry
    x = max(avail_x, min(x, avail_x + avail_w - w))
    y = max(avail_y, min(y, avail_y + avail_h - h))

    return x, y, w, h

class OverlaySignal(QObject):
    show_overlay = Signal(str, str)
    hide_overlay = Signal()
    key_pressed = Signal(str)
    update_stats = Signal(dict)
    open_settings = Signal()
    open_settings_tab = Signal(int)
    show_update_dialog = Signal(dict)
    show_msg = Signal(str, str, str)
    update_progress = Signal(int, str)
    reload_theme = Signal()
    toggle_calculator = Signal()
    toggle_prompter = Signal()
    trigger_bodycam = Signal(str, bool)
    toggle_bodycam_gallery = Signal()
    bodycam_toast = Signal(str, str, str)
    bodycam_hide_toast = Signal()
    bodycam_gallery_updated = Signal()
    bodycam_status_changed = Signal()
    bodycam_record_hotkey_toggled = Signal()
    bodycam_log_marker = Signal(str)
    bodycam_request_detected = Signal(dict)
    bodycam_qt_capture = Signal(str, object)
    overlay_notify = Signal(str, int)
    gov_shift_updated = Signal()
    clipboard_copy_text = Signal(str)
    gov_paste_queue = Signal(str, list)
    user_ctrl_v_pressed = Signal()
    toggle_rec_hud_drag = Signal()
    reset_rec_hud_pos = Signal()

overlay_signal = OverlaySignal()

# Update Dialog
class UpdateDialog(QDialog):
    def __init__(self, update_info, parent=None):
        super().__init__(parent)
        self.update_info = update_info
        self.setWindowTitle("LSPD Log Assistent - Update verfügbar")
        self.setFixedSize(500, 390)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.init_ui()
        overlay_signal.update_progress.connect(self.on_progress)

    def init_ui(self):
        colors = get_theme_colors()
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {colors['bg']};
                border: 2px solid {colors['border']};
                border-radius: 12px;
            }}
            QLabel {{
                color: {colors['text']};
            }}
            QTextEdit {{
                background-color: {colors['card_bg']};
                color: {colors['text_muted']};
                border: 1px solid {colors['border']};
                border-radius: 6px;
                padding: 8px;
                font-size: 11px;
            }}
            QProgressBar {{
                background-color: {colors['card_bg']};
                border: 1px solid {colors['border']};
                border-radius: 6px;
                text-align: center;
                color: #ffffff;
                font-weight: bold;
                font-size: 11px;
                height: 22px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors['accent']}, stop:1 {colors['accent_hover']});
                border-radius: 5px;
            }}
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors['accent']}, stop:1 {colors['accent_hover']});
                color: #ffffff;
                border-radius: 6px;
                padding: 8px 14px;
                font-size: 12px;
                font-weight: bold;
                border: 1px solid {colors['border']};
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {colors['accent_hover']}, stop:1 {colors['border']});
            }}
            QPushButton#btnLater {{
                background: #261122;
                border: 1px solid #701a75;
                color: #f472b6;
            }}
            QPushButton#btnLater:hover {{
                background: #3b1434;
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(f"<span style='color: #ffffff; font-size: 15px;'><b>Neues Update verfügbar</b></span>")
        layout.addWidget(title)

        new_ver = self.update_info.get("version", "Neu")
        v_label = QLabel(f"Version <span style='color: {colors['border']};'><b>v{new_ver}</b></span> ist bereit zum Download (Deine Version: v{CURRENT_VERSION}).")
        v_label.setStyleSheet(f"font-size: 12px; color: {colors['text_muted']};")
        layout.addWidget(v_label)

        layout.addWidget(QLabel("Was ist neu in diesem Update:"))
        self.changelog_box = QTextEdit()
        self.changelog_box.setReadOnly(True)
        changelog_text = self.update_info.get("changelog", "Keine Versionshinweise vorhanden.")
        self.changelog_box.setPlainText(changelog_text)
        layout.addWidget(self.changelog_box)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-size: 11px;")
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)

        self.btn_layout = QHBoxLayout()
        self.btn_layout.setSpacing(10)

        self.btn_update = QPushButton("⬇️ Jetzt automatisch aktualisieren")
        self.btn_update.clicked.connect(self.start_download)
        self.btn_layout.addWidget(self.btn_update)

        self.btn_later = QPushButton("Später")
        self.btn_later.setObjectName("btnLater")
        self.btn_later.clicked.connect(self.reject)
        self.btn_layout.addWidget(self.btn_later)

        layout.addLayout(self.btn_layout)

    def start_download(self):
        download_url = self.update_info.get("download_url")
        if not download_url:
            QMessageBox.warning(self, "Fehler", "Keine Download-URL gefunden!")
            return

        self.btn_update.setEnabled(False)
        self.btn_later.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.status_label.setVisible(True)
        self.status_label.setText("Lade Update herunter...")

        threading.Thread(target=self._download_worker, args=(download_url,), daemon=True).start()

    def _download_worker(self, download_url):
        import tempfile
        try:
            try:
                temp_dir = tempfile.mkdtemp(prefix="lspd_upd_")
            except Exception:
                temp_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), f"lspd_upd_{int(time.time())}")
                os.makedirs(temp_dir, exist_ok=True)
            
            is_zip = download_url.lower().endswith(".zip") or ".zip?" in download_url.lower()
            fname = "update.zip" if is_zip else "LSPD_Log_Assistent_new.exe"
            dest_file = os.path.join(temp_dir, fname)

            if os.path.exists(dest_file):
                try:
                    os.remove(dest_file)
                except Exception:
                    dest_file = os.path.join(temp_dir, f"update_{int(time.time())}.zip" if is_zip else f"LSPD_Log_Assistent_{int(time.time())}.exe")

            res = requests.get(download_url, stream=True, timeout=30)
            if res.status_code != 200:
                overlay_signal.update_progress.emit(-1, f"Download-Fehler (HTTP {res.status_code})")
                return

            total_size = int(res.headers.get('content-length', 0))
            downloaded = 0

            with open(dest_file, "wb") as f:
                for chunk in res.iter_content(chunk_size=1024 * 128):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            pct = int((downloaded / total_size) * 85)
                            mb_down = downloaded / (1024 * 1024)
                            mb_tot = total_size / (1024 * 1024)
                            overlay_signal.update_progress.emit(pct, f"Heruntergeladen: {mb_down:.1f} MB / {mb_tot:.1f} MB ({pct}%)")
                        else:
                            mb_down = downloaded / (1024 * 1024)
                            overlay_signal.update_progress.emit(50, f"Heruntergeladen: {mb_down:.1f} MB...")

            overlay_signal.update_progress.emit(90, "Entpacke Update-Dateien...")
            extracted_dir = os.path.join(temp_dir, "extracted")
            if os.path.exists(extracted_dir):
                import shutil
                shutil.rmtree(extracted_dir, ignore_errors=True)
            os.makedirs(extracted_dir, exist_ok=True)

            if is_zip:
                import zipfile
                with zipfile.ZipFile(dest_file, 'r') as zip_ref:
                    zip_ref.extractall(extracted_dir)
                source_folder = extracted_dir
                for sub in os.listdir(extracted_dir):
                    sub_path = os.path.join(extracted_dir, sub)
                    if os.path.isdir(sub_path) and os.path.exists(os.path.join(sub_path, "LSPD_Log_Assistent.exe")):
                        source_folder = sub_path
                        break
            else:
                source_folder = extracted_dir
                import shutil
                shutil.copy(dest_file, os.path.join(source_folder, "LSPD_Log_Assistent.exe"))

            overlay_signal.update_progress.emit(100, "Update bereit! Starte neu...")
            time.sleep(0.5)
            apply_update_and_restart(source_folder, temp_dir)

        except Exception as e:
            import traceback
            log(f"[Updater Download Error] {traceback.format_exc()}")
            overlay_signal.update_progress.emit(-1, f"Fehler: {str(e)}")

    def on_progress(self, pct, status):
        self.status_label.setWordWrap(True)
        if pct >= 0:
            self.progress_bar.setValue(pct)
            self.status_label.setText(status)
        else:
            self.status_label.setText(str(status))
            self.btn_update.setEnabled(True)
            self.btn_later.setEnabled(True)

# Full Customizable Grandkasten Setup Dialog with Pure Monochrome Design (Schwarz-Weiß-Grau)
class SetupDialog(QDialog):
    def __init__(self, parent=None, initial_tab=0):
        super().__init__(parent)
        self.setWindowTitle("LSPD Dienst-Assistent - Einstellungen")
        self.setFixedSize(810, 710)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setWindowOpacity(0.0)
        self.init_ui()
        if hasattr(self, 'tabs') and 0 <= initial_tab < self.tabs.count():
            self.tabs.setCurrentIndex(initial_tab)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, '_anim_opened', False):
            self._anim_opened = True
            WindowAnimator.animate_open(self, target_opacity=1.0, duration=170, slide_distance=12)

    def reject(self):
        if getattr(self, '_is_animating_close', False):
            return
        WindowAnimator.animate_close(self, on_finished=lambda: super(SetupDialog, self).reject(), duration=130, slide_distance=8)

    def _create_card(self, title_text, subtitle_text=""):
        card = QFrame()
        card.setObjectName("cardFrame")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(6)

        header = QLabel(
            f"<span style='color: #ffffff; font-weight: bold; font-size: 11px; letter-spacing: 0.5px;'>{title_text}</span> "
            f"<span style='color: #888888; font-size: 10px; font-weight: normal;'>{subtitle_text}</span>"
        )
        card_layout.addWidget(header)
        return card, card_layout

    def init_ui(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #0c0c0e;
                border: 1px solid #23232b;
                border-radius: 14px;
            }
            QTabWidget::pane {
                border: 1px solid #23232b;
                background: #101014;
                border-radius: 12px;
                top: 6px;
            }
            QTabBar {
                qproperty-drawBase: 0;
            }
            QTabBar::tab {
                background: #141418;
                color: #71717a;
                padding: 8px 13px;
                border-radius: 9px;
                font-weight: 600;
                font-size: 11px;
                margin-right: 4px;
                border: 1px solid #23232b;
            }
            QTabBar::tab:selected {
                background: #212128;
                color: #ffffff;
                border: 1px solid #383848;
                font-weight: 700;
            }
            QTabBar::tab:hover:!selected {
                background: #181820;
                color: #d4d4d8;
                border-color: #2c2c36;
            }
            QFrame#cardFrame {
                background-color: #141418;
                border: 1px solid #22222a;
                border-radius: 12px;
            }
            QLabel {
                color: #e4e4e7;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#hintLabel {
                color: #71717a;
                font-size: 10px;
                font-weight: normal;
            }
            QLineEdit, QComboBox {
                background-color: #111114;
                color: #ffffff;
                border: 1px solid #23232b;
                border-radius: 8px;
                padding: 7px 11px;
                font-size: 11px;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #3b82f6;
                background-color: #14141b;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border-left: 1px solid #23232b;
            }
            QComboBox QAbstractItemView {
                background-color: #141418;
                color: #ffffff;
                selection-background-color: #212128;
                selection-color: #ffffff;
                border: 1px solid #2a2a34;
                border-radius: 8px;
                padding: 4px;
            }
            QPushButton {
                background-color: #16161b;
                color: #d4d4d8;
                border: 1px solid #23232b;
                border-radius: 8px;
                padding: 8px 16px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #212128;
                color: #ffffff;
                border: 1px solid #383848;
            }
            QPushButton#btnSave {
                background-color: #4bd4a3;
                color: #0c0c0e;
                border: 1px solid #4bd4a3;
                border-radius: 8px;
                padding: 9px 24px;
                font-size: 12px;
                font-weight: 700;
            }
            QPushButton#btnSave:hover {
                background-color: #34d399;
                border-color: #34d399;
            }
            QPushButton#btnCancel {
                background-color: #141418;
                color: #71717a;
                border: 1px solid #23232b;
                border-radius: 8px;
                padding: 9px 18px;
                font-size: 12px;
            }
            QPushButton#btnCancel:hover {
                background-color: #1a1a20;
                color: #d4d4d8;
            }
            QSlider::groove:horizontal {
                height: 6px;
                background: #1c1c22;
                border-radius: 3px;
            }
            QSlider::sub-page:horizontal {
                background: #3b82f6;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #ffffff;
                border: 1px solid #3b82f6;
                width: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }
            QCheckBox {
                color: #f4f4f5;
                font-size: 11px;
                font-weight: 600;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 17px;
                height: 17px;
                border: 1px solid #2a2a34;
                border-radius: 5px;
                background: #111114;
            }
            QCheckBox::indicator:hover {
                border-color: #3b82f6;
            }
            QCheckBox::indicator:checked {
                background: #10b981;
                border: 1px solid #4bd4a3;
            }
            QScrollBar:vertical {
                border: none;
                background: transparent;
                width: 7px;
                margin: 2px 0;
            }
            QScrollBar::handle:vertical {
                background: #27272f;
                min-height: 24px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover {
                background: #4bd4a3;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                height: 0px;
                background: transparent;
                border: none;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        # Header Title (Pure Monochrome)
        title_bar = QHBoxLayout()
        self.title_lbl = QLabel(
            "<span style='color: #ffffff; font-size: 14px;'><b>LSPD</b> <span style='font-weight: 500; color: #a1a1aa;'>Einstellungen</span></span> "
            "<span style='color: #52525b; font-size: 11px; font-weight: normal;'>• Velvet Obsidian</span>"
        )
        title_bar.addWidget(self.title_lbl)
        title_bar.addStretch()
        version_lbl = QLabel(f"<span style='color: #888888; font-size: 10px; font-weight: bold;'>v{CURRENT_VERSION}</span>")
        title_bar.addWidget(version_lbl)
        layout.addLayout(title_bar)

        self.tabs = QTabWidget()

        # ==================== TAB 1: Dienst & Discord ====================
        tab_service_scroll = QScrollArea()
        tab_service_scroll.setWidgetResizable(True)
        tab_service_scroll.setFrameShape(QFrame.NoFrame)
        tab_service_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        tab_service = QWidget()
        tab_service.setStyleSheet("background: transparent;")
        l_serv = QVBoxLayout(tab_service)
        l_serv.setContentsMargins(12, 12, 12, 12)
        l_serv.setSpacing(10)

        # Card 0: Organisations-Modus (LSPD / GOV)
        c0, c0_lay = self._create_card("Organisations-Modus (LSPD / GOV)", "Wechsel zwischen Polizei & Regierung")
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        mode_row.addWidget(QLabel("Aktiver Modus:"))
        self.org_mode_combo = QComboBox()
        self.org_mode_combo.addItem("LSPD – Polizei (Bußgeld, TOW, Rechte & LSPD-Logs)", "LSPD")
        self.org_mode_combo.addItem("GOV – Regierung (Schicht-Logs START/ENDE & Aktivitäten, ohne Strafenkatalog/Rechte)", "GOV")
        cur_org = "GOV" if is_gov_mode() else "LSPD"
        for i in range(self.org_mode_combo.count()):
            if self.org_mode_combo.itemData(i) == cur_org:
                self.org_mode_combo.setCurrentIndex(i)
                break
        self.org_mode_combo.currentIndexChanged.connect(self._on_org_mode_ui_changed)
        mode_row.addWidget(self.org_mode_combo, 1)
        c0_lay.addLayout(mode_row)
        self.org_mode_hint = QLabel("")
        self.org_mode_hint.setObjectName("hintLabel")
        self.org_mode_hint.setWordWrap(True)
        c0_lay.addWidget(self.org_mode_hint)
        l_serv.addWidget(c0)

        # Card 1: Beamten-Profil
        c1, c1_lay = self._create_card("Beamten-Profil & Dienstnummer", "Wichtig für Protokolle & Logbuch-Suche")
        c1_lay.addWidget(QLabel("Reisepassnummer / Badge-ID:"))
        self.badge_input = QLineEdit()
        self.badge_input.setPlaceholderText("z. B. 317595")
        self.badge_input.setText(str(CONFIG.get("user_badge", "")))
        c1_lay.addWidget(self.badge_input)
        h1 = QLabel("Wird für deine automatischen Logs, Thread-Erkennung und Bodycam-Anforderungen verwendet.")
        h1.setObjectName("hintLabel")
        c1_lay.addWidget(h1)
        l_serv.addWidget(c1)

        # Card 2: Screenshot Überwachung
        c2, c2_lay = self._create_card("Medal Screenshot-Ordner", "Lokale Überwachung")
        c2_lay.addWidget(QLabel("Überwachter Ordner für Logs & Screenshots:"))
        dir_lay = QHBoxLayout()
        self.dir_input = QLineEdit()
        self.dir_input.setText(CONFIG.get("watch_dir", get_default_watch_dir()))
        dir_lay.addWidget(self.dir_input)
        browse_btn = QPushButton("Durchsuchen")
        browse_btn.clicked.connect(self.choose_directory)
        dir_lay.addWidget(browse_btn)
        c2_lay.addLayout(dir_lay)
        h2 = QLabel("Standard: Medal Clips oder GTA V Screenshot-Ordner (automatischer Upload bei neuem Bild).")
        h2.setObjectName("hintLabel")
        c2_lay.addWidget(h2)
        l_serv.addWidget(c2)

        # Card 3: Discord Forum & Logbuch-Synchronisation (LSPD + eigener GOV Discord!)
        c3, c3_lay = self._create_card("Discord Logbuch & Token", "Separate Server für LSPD & GOV")

        # LSPD Discord Container
        self.lspd_discord_box = QWidget()
        self.lspd_discord_box.setStyleSheet("background: transparent;")
        ld_lay = QVBoxLayout(self.lspd_discord_box)
        ld_lay.setContentsMargins(0, 0, 0, 0)
        ld_lay.setSpacing(6)
        ld_lay.addWidget(QLabel("LSPD Forum Thread-Link oder Thread-ID (Optional):"))
        self.thread_input = QLineEdit()
        self.thread_input.setPlaceholderText("Leer lassen für automatische LSPD KW-Suche (oder Thread-Link / ID einfügen)")
        self.thread_input.setText(CONFIG.get("thread_id", ""))
        ld_lay.addWidget(self.thread_input)
        kw_hint = QLabel("<span style='color: #888888; font-size: 10px; font-weight: normal;'>"
                         "<b>Automatisches LSPD-Logbuch:</b> Wählt automatisch deinen Thread mit der <b>höchsten Kalenderwoche (KW)</b>. "
                         "Alternativ: Rechtsklick in Discord auf deinen Thread ➔ <i>Link kopieren</i> und oben einfügen.</span>")
        kw_hint.setStyleSheet("border: none; margin-top: 2px;")
        kw_hint.setWordWrap(True)
        ld_lay.addWidget(kw_hint)
        c3_lay.addWidget(self.lspd_discord_box)

        # GOV Discord Container (Eigener neuer Discord-Server!)
        gov_cfg = merge_gov_config(CONFIG.get("gov"))
        self.gov_discord_box = QWidget()
        self.gov_discord_box.setStyleSheet("background: transparent;")
        gd_lay = QVBoxLayout(self.gov_discord_box)
        gd_lay.setContentsMargins(0, 0, 0, 0)
        gd_lay.setSpacing(6)

        gd_lay.addWidget(QLabel("<span style='color: #4bd4a3;'>●</span> Offizielle GOV Discord Webhook-URL (Empfohlen – 100 % bannfrei):"))
        self.gov_webhook_input = QLineEdit()
        self.gov_webhook_input.setPlaceholderText("Optional: https://discord.com/api/webhooks/... (direktes Posten & START-Edit ohne Account-Token)")
        self.gov_webhook_input.setText(gov_cfg.get("webhook_url", ""))
        gd_lay.addWidget(self.gov_webhook_input)

        gd_lay.addWidget(QLabel("<span style='color: #5ea2ef;'>●</span> GOV Logbuch Thread-Link oder Channel-ID (Neuer GOV-Discord):"))
        self.gov_thread_input = QLineEdit()
        self.gov_thread_input.setPlaceholderText("Discord-Link zu deinem GOV-Logbuch Thread oder Channel einfügen")
        self.gov_thread_input.setText(gov_cfg.get("thread_id", ""))
        gd_lay.addWidget(self.gov_thread_input)

        gd_row2 = QHBoxLayout()
        gd_row2.setSpacing(8)
        gd_col_f = QVBoxLayout()
        gd_col_f.setSpacing(3)
        gd_col_f.addWidget(QLabel("GOV Forum-Channel-ID / Link (Optional für Auto-Suche):"))
        self.gov_forum_input = QLineEdit()
        self.gov_forum_input.setPlaceholderText("Optional: Link/ID des GOV-Forums")
        self.gov_forum_input.setText(gov_cfg.get("forum_channel_id", ""))
        gd_col_f.addWidget(self.gov_forum_input)
        gd_row2.addLayout(gd_col_f, 2)

        gd_col_b = QVBoxLayout()
        gd_col_b.setSpacing(3)
        gd_col_b.addWidget(QLabel("GOV Name / Badge (Optional):"))
        self.gov_badge_input = QLineEdit()
        self.gov_badge_input.setPlaceholderText("z. B. 62654 oder Name")
        self.gov_badge_input.setText(gov_cfg.get("user_badge", ""))
        gd_col_b.addWidget(self.gov_badge_input)
        gd_row2.addLayout(gd_col_b, 1)
        gd_lay.addLayout(gd_row2)

        self.cb_gov_local_only = QCheckBox("Sicherer Lokal-Modus (Nur Zwischenablage – kein Discord-API-Versand, 0 % Bann-Risiko)")
        self.cb_gov_local_only.setChecked(bool(gov_cfg.get("local_only", False)))
        gd_lay.addWidget(self.cb_gov_local_only)

        # Aktive GOV-Schicht Schnellsteuerung
        gov_st_box = QFrame()
        gov_st_box.setStyleSheet("background: #0d0d10; border: 1px solid #23232b; border-radius: 6px;")
        gst_lay = QHBoxLayout(gov_st_box)
        gst_lay.setContentsMargins(8, 5, 8, 5)
        gst_lay.setSpacing(8)
        self.lbl_gov_shift_info = QLabel()
        self.lbl_gov_shift_info.setStyleSheet("border: none; font-size: 10px; color: #a1a1aa;")
        gst_lay.addWidget(self.lbl_gov_shift_info, 1)
        btn_gov_copy = QPushButton("Schicht-Text kopieren")
        btn_gov_copy.setStyleSheet("QPushButton { padding: 4px 10px; font-size: 10px; }")
        btn_gov_copy.clicked.connect(self._copy_current_gov_shift_text)
        gst_lay.addWidget(btn_gov_copy)
        btn_gov_reset = QPushButton("Schicht zurücksetzen")
        btn_gov_reset.setStyleSheet("QPushButton { padding: 4px 10px; font-size: 10px; color: #f87171; border-color: #381a1f; }")
        btn_gov_reset.clicked.connect(self._reset_active_gov_shift)
        gst_lay.addWidget(btn_gov_reset)
        gd_lay.addWidget(gov_st_box)
        self._refresh_gov_shift_settings_label()

        gov_hint = QLabel("<span style='color: #888888; font-size: 10px; font-weight: normal;'>"
                          "<b>Tipp (100 % bannfrei):</b> Wenn du eine offizielle <b>Webhook-URL</b> einträgst (plus optional deine Thread-ID für Forum-Threads), "
                          "sendet &amp; bearbeitet die App deine GOV-Logs direkt ohne Account-Token. Alternativ trackt der <b>Lokal-Modus</b> alles offline und kopiert den fertigen Text in deine Zwischenablage.</span>")
        gov_hint.setStyleSheet("border: none; margin-top: 2px;")
        gov_hint.setWordWrap(True)
        gd_lay.addWidget(gov_hint)
        c3_lay.addWidget(self.gov_discord_box)

        c3_lay.addWidget(QLabel("Discord-Token (Optional - nur falls automatische Erkennung fehlschlägt):"))
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.token_input.setPlaceholderText("Automatisch aus Discord Desktop / Browser erkannt (oder manuell einfügen)")
        self.token_input.setText(CONFIG.get("discord_token", ""))
        c3_lay.addWidget(self.token_input)

        # Live Status Box
        diag_box = QFrame()
        diag_box.setStyleSheet("background: #0d0d10; border: 1px solid #23232b; border-radius: 6px; padding: 6px;")
        db_lay = QVBoxLayout(diag_box)
        db_lay.setContentsMargins(8, 6, 8, 6)
        db_lay.setSpacing(4)

        self.lbl_diag_token = QLabel("<span style='color: #71717a;'>● Discord-Account:</span> <i>Wird geprüft...</i>")
        self.lbl_diag_token.setStyleSheet("border: none; font-size: 11px;")
        db_lay.addWidget(self.lbl_diag_token)

        self.lbl_diag_thread = QLabel("<span style='color: #71717a;'>● Logbuch-Status:</span> <i>Wird geprüft...</i>")
        self.lbl_diag_thread.setStyleSheet("border: none; font-size: 11px;")
        db_lay.addWidget(self.lbl_diag_thread)

        c3_lay.addWidget(diag_box)

        btn_test_diag = QPushButton("🔍 Discord & Logbuch-Verbindung testen")
        btn_test_diag.setCursor(Qt.PointingHandCursor)
        btn_test_diag.setStyleSheet("QPushButton { background: #18202c; color: #5ea2ef; border: 1px solid #2b3d54; border-radius: 6px; padding: 6px 12px; font-weight: bold; font-size: 11px; } QPushButton:hover { background: #202d3f; color: #93c5fd; }")
        btn_test_diag.clicked.connect(self._run_connection_test)
        c3_lay.addWidget(btn_test_diag)

        l_serv.addWidget(c3)

        l_serv.addStretch()
        tab_service_scroll.setWidget(tab_service)
        self.tabs.addTab(tab_service_scroll, "Dienst && Discord")

        # ==================== TAB 2: Log-Beschriftung & Stil ====================
        tab_formatting = QWidget()
        l_form = QVBoxLayout(tab_formatting)
        l_form.setContentsMargins(12, 12, 12, 12)
        l_form.setSpacing(10)

        # Card 1: Schriftstil (Markdown)
        cf1, cf1_lay = self._create_card("Discord Schriftstil beim Senden", "Markdown-Formatierung")
        style_cfg = CONFIG.get("log_style", {})
        
        chk_lay = QHBoxLayout()
        chk_lay.setSpacing(16)
        self.cb_bold = QCheckBox("Fett (**Text**)")
        self.cb_bold.setChecked(style_cfg.get("bold", False))
        self.cb_bold.stateChanged.connect(self._update_style_preview)
        chk_lay.addWidget(self.cb_bold)

        self.cb_underline = QCheckBox("Unterstrichen (__Text__)")
        self.cb_underline.setChecked(style_cfg.get("underline", False))
        self.cb_underline.stateChanged.connect(self._update_style_preview)
        chk_lay.addWidget(self.cb_underline)

        self.cb_italic = QCheckBox("Kursiv (*Text*)")
        self.cb_italic.setChecked(style_cfg.get("italic", False))
        self.cb_italic.stateChanged.connect(self._update_style_preview)
        chk_lay.addWidget(self.cb_italic)
        chk_lay.addStretch()
        cf1_lay.addLayout(chk_lay)

        # Live Preview Box
        preview_box = QFrame()
        preview_box.setStyleSheet("background: #0d0d0d; border: 1px solid #333333; border-radius: 5px; padding: 8px;")
        pv_lay = QHBoxLayout(preview_box)
        pv_lay.setContentsMargins(8, 4, 8, 4)
        pv_ico = QLabel("<span style='color: #5ea2ef;'>●</span>")
        pv_ico.setStyleSheet("font-size: 14px; border: none;")
        pv_lay.addWidget(pv_ico)
        self.lbl_style_preview = QLabel()
        self.lbl_style_preview.setStyleSheet("border: none; font-size: 12px;")
        pv_lay.addWidget(self.lbl_style_preview, 1)
        cf1_lay.addWidget(preview_box)
        l_form.addWidget(cf1)

        # Card 2: Titel-Vorlagen & Zähler der Kategorien
        cf2, cf2_lay = self._create_card("Log-Beschriftungen & Zähler-Steuerung", "{nr} = Zähler | Nr = Manuelle nächste Zahl")
        h_tmpl = QLabel("Verwende <b>{nr}</b> für die fortlaufende Nummer. Unter <b>Nächste Nr.</b> kannst du den Zähler bei Bedarf manuell anpassen (leer lassen für vollautomatische Zählung aus dem Wochen-Logbuch).")
        h_tmpl.setObjectName("hintLabel")
        h_tmpl.setWordWrap(True)
        cf2_lay.addWidget(h_tmpl)

        titles_cfg = CONFIG.get("log_titles", {})
        ov_cfg = CONFIG.get("counter_overrides", {})
        
        t_grid = QGridLayout()
        t_grid.setHorizontalSpacing(12)
        t_grid.setVerticalSpacing(6)

        t_grid.addWidget(QLabel("<span style='color: #888888; font-size: 10px; font-weight: bold;'>KATEGORIE</span>"), 0, 0)
        t_grid.addWidget(QLabel("<span style='color: #888888; font-size: 10px; font-weight: bold;'>DISCORD-VORLAGE</span>"), 0, 1)
        t_grid.addWidget(QLabel("<span style='color: #888888; font-size: 10px; font-weight: bold;'>NÄCHSTE NR.</span>"), 0, 2)

        def _make_num_inp(cat_k):
            inp = QLineEdit()
            inp.setFixedWidth(65)
            inp.setPlaceholderText("Auto")
            cur = ov_cfg.get(cat_k, "")
            inp.setText(str(cur) if cur else "")
            return inp

        t_grid.addWidget(QLabel("<span style='color: #4bd4a3;'>●</span> Inhaftierung:"), 1, 0)
        self.title_inh = QLineEdit()
        self.title_inh.setText(titles_cfg.get("Inhaftierung", "{nr}. Inhaftierung"))
        self.title_inh.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_inh, 1, 1)
        self.override_inh = _make_num_inp("Inhaftierung")
        t_grid.addWidget(self.override_inh, 1, 2)

        t_grid.addWidget(QLabel("<span style='color: #ef4444;'>●</span> Global:"), 2, 0)
        self.title_global = QLineEdit()
        self.title_global.setText(titles_cfg.get("Global", "{nr}. Global"))
        self.title_global.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_global, 2, 1)
        self.override_global = _make_num_inp("Global")
        t_grid.addWidget(self.override_global, 2, 2)

        t_grid.addWidget(QLabel("<span style='color: #5ea2ef;'>●</span> Local:"), 3, 0)
        self.title_local = QLineEdit()
        self.title_local.setText(titles_cfg.get("Local", "{nr}. Local"))
        self.title_local.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_local, 3, 1)
        self.override_local = _make_num_inp("Local")
        t_grid.addWidget(self.override_local, 3, 2)

        t_grid.addWidget(QLabel("<span style='color: #a87ffb;'>●</span> Event:"), 4, 0)
        self.title_event = QLineEdit()
        self.title_event.setText(titles_cfg.get("Event", "{nr}. Event"))
        self.title_event.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_event, 4, 1)
        self.override_event = _make_num_inp("Event")
        t_grid.addWidget(self.override_event, 4, 2)

        t_grid.addWidget(QLabel("<span style='color: #f7bd2e;'>●</span> Shoprob:"), 5, 0)
        self.title_shoprob = QLineEdit()
        self.title_shoprob.setText(titles_cfg.get("Shoprob", "{nr}. Shoprob"))
        self.title_shoprob.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_shoprob, 5, 1)
        self.override_shoprob = _make_num_inp("Shoprob")
        t_grid.addWidget(self.override_shoprob, 5, 2)

        t_grid.addWidget(QLabel("<span style='color: #2dd4bf;'>●</span> FZ-Raid:"), 6, 0)
        self.title_fz = QLineEdit()
        self.title_fz.setText(titles_cfg.get("FZ Raid", "{nr}. FZ-Raid"))
        self.title_fz.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_fz, 6, 1)
        self.override_fz = _make_num_inp("FZ Raid")
        t_grid.addWidget(self.override_fz, 6, 2)

        t_grid.addWidget(QLabel("<span style='color: #ec5ba3;'>●</span> Streifenpartner:"), 7, 0)
        self.title_partner = QLineEdit()
        self.title_partner.setText(titles_cfg.get("Streifenpartner", "{nr}. Streifenpartner"))
        self.title_partner.textChanged.connect(self._update_style_preview)
        t_grid.addWidget(self.title_partner, 7, 1)
        self.override_partner = _make_num_inp("Streifenpartner")
        t_grid.addWidget(self.override_partner, 7, 2)

        cf2_lay.addLayout(t_grid)

        btn_reset_titles = QPushButton("Beschriftungen & Zähler auf Automatik zurücksetzen")
        btn_reset_titles.clicked.connect(self._reset_titles_to_defaults)
        cf2_lay.addWidget(btn_reset_titles)

        self.card_lspd_titles = cf2
        l_form.addWidget(cf2)

        # Card 2b: GOV Schicht-Aktivitäten [3]-[7]
        cf_gov, cf_gov_lay = self._create_card("GOV Schicht-Log & Aktivitäten [3]–[7]", "1 eigener Post pro Aktivität + automatisches START/ENDE-Update")
        h_gov_act = QLabel(
            "<b>Ablauf im GOV-Modus:</b> <b>[1] START</b> sendet dein Start-Foto mit Datum & Dienstbeginn. "
            "Jede Aktivität <b>[3]–[7]</b> wird als <b>eigener Post</b> mit Foto gesendet & automatisch mitgezählt. "
            "Bei <b>[2] ENDE</b> wird dein erster START-Post automatisch mit <b>Dienstende, Gesamtzeit & allen Aktivitäten</b> bearbeitet und das ENDE-Foto gepostet!"
        )
        h_gov_act.setObjectName("hintLabel")
        h_gov_act.setWordWrap(True)
        cf_gov_lay.addWidget(h_gov_act)

        gov_acts = merge_gov_config(CONFIG.get("gov")).get("activities", list(GOV_DEFAULT_ACTIVITIES))
        gov_grid = QGridLayout()
        gov_grid.setHorizontalSpacing(12)
        gov_grid.setVerticalSpacing(6)
        self.gov_activity_inputs = []
        for idx in range(5):
            slot_num = idx + 3
            col_hex = GOV_ACTIVITY_COLORS[idx] if idx < len(GOV_ACTIVITY_COLORS) else "#a1a1aa"
            gov_grid.addWidget(QLabel(f"<span style='color: {col_hex};'>●</span> Taste [{slot_num}] Aktivität:"), idx, 0)
            inp = QLineEdit()
            inp.setText(gov_acts[idx] if idx < len(gov_acts) else GOV_DEFAULT_ACTIVITIES[idx])
            inp.setPlaceholderText(GOV_DEFAULT_ACTIVITIES[idx])
            inp.textChanged.connect(self._update_style_preview)
            gov_grid.addWidget(inp, idx, 1)
            self.gov_activity_inputs.append(inp)
        cf_gov_lay.addLayout(gov_grid)

        btn_reset_gov = QPushButton("GOV-Aktivitäten auf Standard zurücksetzen (Schleuse, Event, Schutzanfragen...)")
        btn_reset_gov.clicked.connect(self._reset_gov_activities)
        cf_gov_lay.addWidget(btn_reset_gov)

        self.card_gov_titles = cf_gov
        l_form.addWidget(cf_gov)
        l_form.addStretch()
        self.tabs.addTab(tab_formatting, "Log-Beschriftung && Stil")

        # ==================== TAB 3: Grandkasten Rechner & F10 ====================
        tab_calc = QWidget()
        l_calc = QVBoxLayout(tab_calc)
        l_calc.setContentsMargins(12, 12, 12, 12)
        l_calc.setSpacing(10)

        # Card 1: F12 Dienst-Rechner
        cc1, cc1_lay = self._create_card("F12 Dienst-Rechner", "Grandkasten DE1 Bußgeld & Wanted Rechner")
        
        calc_grid = QGridLayout()
        calc_grid.setHorizontalSpacing(14)
        calc_grid.setVerticalSpacing(8)

        calc_grid.addWidget(QLabel("F12 Rechner Design-Theme:"), 0, 0)
        self.calc_theme_combo = QComboBox()
        self.calc_theme_combo.addItems([
            "Ember Dark (Velvet Obsidian)",
            "Schwarz-Grau-Weiß (Monochrome)",
            "Grandkasten Cyberpunk",
            "Schwarz-Lila (Standard)",
            "LSPD Cyber Blue",
            "Tactical Stealth Red",
            "Emerald Special Forces"
        ])
        curr_ct = CONFIG.get("calc_theme", "Schwarz-Grau-Weiß (Monochrome)")
        c_idx = self.calc_theme_combo.findText(curr_ct)
        if c_idx >= 0:
            self.calc_theme_combo.setCurrentIndex(c_idx)
        calc_grid.addWidget(self.calc_theme_combo, 0, 1)

        calc_grid.addWidget(QLabel("F12 Fenstergröße / Skalierung:"), 1, 0)
        self.calc_scale_combo = QComboBox()
        self.calc_scale_combo.addItem("Mini (25% - 1 Spalte)", 0.25)
        self.calc_scale_combo.addItem("Halb (50% - 2 Spalten)", 0.50)
        self.calc_scale_combo.addItem("Kompakt (75% - 3 Spalten)", 0.75)
        self.calc_scale_combo.addItem("Standard (82% - 3 Spalten)", 0.82)
        self.calc_scale_combo.addItem("Groß (88%)", 0.88)
        self.calc_scale_combo.addItem("Sehr groß (95%)", 0.95)
        self.calc_scale_combo.addItem("Vollbild (100%)", 1.00)
        c_scale = float(CONFIG.get("calc_scale", 0.82))
        for i in range(self.calc_scale_combo.count()):
            if abs(self.calc_scale_combo.itemData(i) - c_scale) < 0.02:
                self.calc_scale_combo.setCurrentIndex(i)
                break
        calc_grid.addWidget(self.calc_scale_combo, 1, 1)

        cc1_lay.addLayout(calc_grid)
        self.hc1_hint = QLabel("Tipp: Du kannst die Größe auch direkt im geöffneten F12-Fenster oben rechts per Dropdown umschalten.")
        self.hc1_hint.setObjectName("hintLabel")
        self.hc1_hint.setWordWrap(True)
        cc1_lay.addWidget(self.hc1_hint)
        l_calc.addWidget(cc1)

        # Card 2: F10 Teleprompter
        cc2, cc2_lay = self._create_card("F10 Teleprompter & Rechte", "Automatische Miranda-Warnung")
        self.card_prompter_settings = cc2
        
        promp_grid = QGridLayout()
        promp_grid.setHorizontalSpacing(14)
        promp_grid.setVerticalSpacing(8)

        promp_grid.addWidget(QLabel("Teleprompter Seiten-Takt:"), 0, 0)
        self.prompter_speed_combo = QComboBox()
        self.prompter_speed_combo.addItem("3 Sekunden (Empfohlen)", 3)
        self.prompter_speed_combo.addItem("4 Sekunden", 4)
        self.prompter_speed_combo.addItem("5 Sekunden", 5)
        self.prompter_speed_combo.addItem("6 Sekunden", 6)
        self.prompter_speed_combo.addItem("7 Sekunden", 7)
        self.prompter_speed_combo.addItem("8 Sekunden", 8)
        self.prompter_speed_combo.addItem("9 Sekunden", 9)
        self.prompter_speed_combo.addItem("10 Sekunden (Langsam)", 10)
        curr_ps = int(CONFIG.get("prompter_seconds", 3))
        for i in range(self.prompter_speed_combo.count()):
            if self.prompter_speed_combo.itemData(i) == curr_ps:
                self.prompter_speed_combo.setCurrentIndex(i)
                break
        promp_grid.addWidget(self.prompter_speed_combo, 0, 1)
        cc2_lay.addLayout(promp_grid)

        auto_box = QFrame()
        auto_box.setStyleSheet("background: #111111; border: 1px solid #242424; border-radius: 5px; padding: 6px;")
        ab_lay = QHBoxLayout(auto_box)
        ab_lay.setContentsMargins(8, 4, 8, 4)
        ab_ico = QLabel("<span style='color: #f7bd2e;'>●</span>")
        ab_ico.setStyleSheet("font-size: 14px; border: none;")
        ab_lay.addWidget(ab_ico)
        ab_lbl = QLabel("<span style='color: #888888; font-size: 10px; font-weight: normal;'>"
                        "<b>Automatische Rechte:</b> Nach Druck auf [F10] wechselt der Teleprompter alle eingestellten Sekunden "
                        "automatisch zur nächsten Seite und schließt sich nach dem Durchlauf selbstständig.</span>")
        ab_lbl.setStyleSheet("border: none;")
        ab_lay.addWidget(ab_lbl, 1)
        cc2_lay.addWidget(auto_box)
        l_calc.addWidget(cc2)

        l_calc.addStretch()
        self.tabs.addTab(tab_calc, "Grandkasten Rechner && F10")

        # ==================== TAB 4: Ingame-HUD & Audio ====================
        tab_hud = QWidget()
        l_hud = QVBoxLayout(tab_hud)
        l_hud.setContentsMargins(12, 12, 12, 12)
        l_hud.setSpacing(10)

        hud_conf = CONFIG.get("hud", {})

        # Card 1: Ingame HUD
        ch1, ch1_lay = self._create_card("Ingame Stats-HUD (Overlay)", "Live-Anzeige im Spiel")
        
        hud_grid = QGridLayout()
        hud_grid.setHorizontalSpacing(14)
        hud_grid.setVerticalSpacing(8)

        hud_grid.addWidget(QLabel("HUD Farb-Theme:"), 0, 0)
        self.theme_combo = QComboBox()
        theme_names = list(THEMES.keys()) + ["Benutzerdefiniert"]
        self.theme_combo.addItems(theme_names)
        curr_theme = hud_conf.get("theme", "Schwarz-Grau-Weiß (Monochrome)")
        idx = self.theme_combo.findText(curr_theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        hud_grid.addWidget(self.theme_combo, 0, 1)

        # Custom colors
        hud_grid.addWidget(QLabel("Farben (Benutzerdefiniert):"), 1, 0)
        custom_row = QHBoxLayout()
        self.btn_bg_color = QPushButton("Hintergrund")
        self.btn_bg_color.clicked.connect(self.pick_bg_color)
        custom_row.addWidget(self.btn_bg_color)
        self.btn_accent_color = QPushButton("Akzent/Border")
        self.btn_accent_color.clicked.connect(self.pick_accent_color)
        custom_row.addWidget(self.btn_accent_color)
        self.btn_text_color = QPushButton("Textfarbe")
        self.btn_text_color.clicked.connect(self.pick_text_color)
        custom_row.addWidget(self.btn_text_color)
        hud_grid.addLayout(custom_row, 1, 1)

        self.custom_bg = hud_conf.get("custom_bg", "#0a0a0a")
        self.custom_accent = hud_conf.get("custom_accent", "#555555")
        self.custom_text = hud_conf.get("custom_text", "#ffffff")

        hud_grid.addWidget(QLabel("Bildschirm-Position:"), 2, 0)
        self.pos_combo = QComboBox()
        self.pos_combo.addItems(["Oben Rechts", "Oben Links", "Unten Rechts", "Unten Links", "Mitte"])
        self.pos_combo.setCurrentText(hud_conf.get("position", "Oben Rechts"))
        hud_grid.addWidget(self.pos_combo, 2, 1)

        hud_grid.addWidget(QLabel("HUD-Skalierung:"), 3, 0)
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("Kompakt (85%)", 0.85)
        self.scale_combo.addItem("Standard (100%)", 1.0)
        self.scale_combo.addItem("Groß (115%)", 1.15)
        self.scale_combo.addItem("Sehr groß (130%)", 1.30)
        curr_scale = float(hud_conf.get("scale", 1.0))
        for i in range(self.scale_combo.count()):
            if abs(self.scale_combo.itemData(i) - curr_scale) < 0.05:
                self.scale_combo.setCurrentIndex(i)
                break
        hud_grid.addWidget(self.scale_combo, 3, 1)

        hud_grid.addWidget(QLabel("Schriftart (100 geprüft) & Größe:"), 4, 0)
        f_row = QHBoxLayout()
        self.font_combo = QComboBox()
        self.font_combo.setMaxVisibleItems(18)
        self.verified_fonts = get_verified_ui_fonts(100, logger=log)
        for f_i, fam in enumerate(self.verified_fonts):
            self.font_combo.addItem(fam)
            f_obj = QFont(fam, 10)
            f_obj.setStyleStrategy(QFont.PreferAntialias)
            self.font_combo.setItemData(f_i, f_obj, Qt.FontRole)
        curr_font = hud_conf.get("font_family", "Inter")
        f_idx = self.font_combo.findText(curr_font)
        if f_idx >= 0:
            self.font_combo.setCurrentIndex(f_idx)
        self.font_combo.currentTextChanged.connect(self._update_font_preview)
        f_row.addWidget(self.font_combo, 2)

        self.font_size_combo = QComboBox()
        self.font_size_combo.addItem("10pt", 10)
        self.font_size_combo.addItem("11pt", 11)
        self.font_size_combo.addItem("12pt", 12)
        self.font_size_combo.addItem("13pt", 13)
        curr_fsize = int(hud_conf.get("font_size", 11))
        for i in range(self.font_size_combo.count()):
            if self.font_size_combo.itemData(i) == curr_fsize:
                self.font_size_combo.setCurrentIndex(i)
                break
        self.font_size_combo.currentIndexChanged.connect(lambda _: self._update_font_preview())
        f_row.addWidget(self.font_size_combo, 1)
        hud_grid.addLayout(f_row, 4, 1)

        # Live Font Preview Box
        self.font_preview_lbl = QLabel()
        self.font_preview_lbl.setWordWrap(True)
        self.font_preview_lbl.setFixedHeight(44)
        self.font_preview_lbl.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        hud_grid.addWidget(QLabel(f"<span style='color:#71717a; font-size:10px;'>Live-Vorschau ({len(self.verified_fonts)} Fonts):</span>"), 5, 0)
        hud_grid.addWidget(self.font_preview_lbl, 5, 1)

        hud_grid.addWidget(QLabel("Transparenz / Deckkraft:"), 6, 0)
        op_lay = QHBoxLayout()
        self.op_slider = QSlider(Qt.Horizontal)
        self.op_slider.setRange(75, 100)
        curr_op = int(float(hud_conf.get("opacity", 0.96)) * 100)
        self.op_slider.setValue(curr_op)
        self.op_label = QLabel(f"{curr_op}%")
        self.op_label.setStyleSheet("color: #ffffff; font-weight: bold; min-width: 38px;")
        self.op_slider.valueChanged.connect(lambda v: self.op_label.setText(f"{v}%"))
        op_lay.addWidget(self.op_slider)
        op_lay.addWidget(self.op_label)
        hud_grid.addLayout(op_lay, 6, 1)

        ch1_lay.addLayout(hud_grid)
        l_hud.addWidget(ch1)

        # Card 2: Audio & Feedback
        ch2, ch2_lay = self._create_card("Akustik & Feedback", "Soundeffekte")
        self.cb_sound = QCheckBox("Signalton bei Uploads && Aktionen abspielen")
        self.cb_sound.setChecked(CONFIG.get("sound_enabled", True))
        ch2_lay.addWidget(self.cb_sound)
        l_hud.addWidget(ch2)

        # Card 3: Preview
        ch3, ch3_lay = self._create_card("Schnell-Test", "Live-Vorschau")
        self.btn_preview = QPushButton("Ingame-HUD Vorschau testen")
        self.btn_preview.clicked.connect(self.trigger_hud_preview)
        ch3_lay.addWidget(self.btn_preview)
        l_hud.addWidget(ch3)

        l_hud.addStretch()
        self.tabs.addTab(tab_hud, "Ingame-HUD && Audio")

        # ==============================================================
        # TAB 4: BODYCAM-MAKROS & HOTKEYS
        # ==============================================================
        tab_bc_scroll = QScrollArea()
        tab_bc_scroll.setWidgetResizable(True)
        tab_bc_scroll.setFrameShape(QFrame.NoFrame)
        tab_bc_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        tab_bc = QWidget()
        tab_bc.setStyleSheet("background: transparent;")
        l_bc = QVBoxLayout(tab_bc)
        l_bc.setContentsMargins(14, 14, 14, 14)
        l_bc.setSpacing(10)

        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))

        # Card 1: Automatisierung & Chat-Timing
        cbc1, cbc1_lay = self._create_card("Bodycam-Automatisierung", "Chat-Makros & Auto-Screenshot")
        self.cb_bc_enabled = QCheckBox("Bodycam-Makro-Hotkeys global aktivieren (ALT+1 bis ALT+4 für Chat-Makros)")
        self.cb_bc_enabled.setChecked(bool(bcfg.get("enabled", True)))
        cbc1_lay.addWidget(self.cb_bc_enabled)

        self.cb_govomat_hotkeys = QCheckBox("GOVomat-Hotkeys global aktivieren (Ende-Taste && In-Game Tasten 7/8/9)")
        self.cb_govomat_hotkeys.setChecked(bool(CONFIG.get("govomat_hotkeys_enabled", True)))
        cbc1_lay.addWidget(self.cb_govomat_hotkeys)

        self.cb_bc_auto_ss = QCheckBox("Automatischen Nachweis-Screenshot nach jedem Makro in der Bodycam-Galerie speichern")
        self.cb_bc_auto_ss.setChecked(bool(bcfg.get("auto_screenshot", True)))
        cbc1_lay.addWidget(self.cb_bc_auto_ss)

        self.cb_bc_paste_mode = QCheckBox("Zwischenablage-Modus (Strg+V – schnell && empfohlen für Umlaute ä/ö/ü/ß)")
        self.cb_bc_paste_mode.setChecked(bool(bcfg.get("paste_mode", True)))
        cbc1_lay.addWidget(self.cb_bc_paste_mode)

        timing_row = QHBoxLayout()
        timing_row.setSpacing(10)

        lbl_ck = QLabel("Chat-Taste:")
        self.bc_chat_key = QLineEdit(str(bcfg.get("chat_key", "t")).upper())
        self.bc_chat_key.setFixedWidth(52)
        self.bc_chat_key.setAlignment(Qt.AlignCenter)
        timing_row.addWidget(lbl_ck)
        timing_row.addWidget(self.bc_chat_key)

        lbl_od = QLabel("Chat-Öffnen (ms):")
        self.bc_open_delay = QLineEdit(str(bcfg.get("chat_open_delay_ms", 180)))
        self.bc_open_delay.setFixedWidth(64)
        self.bc_open_delay.setAlignment(Qt.AlignCenter)
        timing_row.addWidget(lbl_od)
        timing_row.addWidget(self.bc_open_delay)

        lbl_ld = QLabel("Zeilen-Pause (ms):")
        self.bc_line_delay = QLineEdit(str(bcfg.get("line_delay_ms", 650)))
        self.bc_line_delay.setFixedWidth(64)
        self.bc_line_delay.setAlignment(Qt.AlignCenter)
        timing_row.addWidget(lbl_ld)
        timing_row.addWidget(self.bc_line_delay)

        lbl_sd = QLabel("Screenshot (ms):")
        self.bc_ss_delay = QLineEdit(str(bcfg.get("screenshot_delay_ms", 700)))
        self.bc_ss_delay.setFixedWidth(64)
        self.bc_ss_delay.setAlignment(Qt.AlignCenter)
        timing_row.addWidget(lbl_sd)
        timing_row.addWidget(self.bc_ss_delay)
        timing_row.addStretch()
        cbc1_lay.addLayout(timing_row)

        l_bc.addWidget(cbc1)

        # Card 1b: Ganztags-Aufnahme (OBS / ShadowPlay / Medal) & Live REC-HUD
        cbc_rec, cbc_rec_lay = self._create_card(
            "Dienst-Aufnahme & Live REC-HUD",
            "Perfekt für 1 Aufnahme über die gesamte Schicht (Video-Zeitstempel + Auto-Start/Stopp)"
        )
        rec_row1 = QHBoxLayout()
        rec_row1.setSpacing(10)

        rec_row1.addWidget(QLabel("Live REC-HUD:"))
        self.bc_rec_mode = QComboBox()
        self.bc_rec_mode.addItem("Immer dezent anzeigen", "always")
        self.bc_rec_mode.addItem("Nur bei aktiver Bodycam", "active_only")
        self.bc_rec_mode.addItem("Ausgeschaltet", "off")
        cur_rmode = bcfg.get("rec_hud_mode", "always")
        for i in range(self.bc_rec_mode.count()):
            if self.bc_rec_mode.itemData(i) == cur_rmode:
                self.bc_rec_mode.setCurrentIndex(i)
                break
        rec_row1.addWidget(self.bc_rec_mode, 1)

        rec_row1.addWidget(QLabel("Position:"))
        self.bc_rec_pos = QComboBox()
        self.bc_rec_pos.addItems(["Oben Links", "Oben Rechts", "Oben Mitte", "Unten Links", "Unten Rechts", "Benutzerdefiniert"])
        self.bc_rec_pos.setCurrentText(bcfg.get("rec_hud_position", "Oben Links"))
        rec_row1.addWidget(self.bc_rec_pos, 1)
        cbc_rec_lay.addLayout(rec_row1)

        rec_pos_row = QHBoxLayout()
        rec_pos_row.setSpacing(8)
        self.btn_bc_drag_hud = QPushButton("REC-Symbol mit Maus frei verschieben")
        self.btn_bc_drag_hud.setCursor(Qt.PointingHandCursor)
        self.btn_bc_drag_hud.setToolTip("Blendet das Aufnahme-Symbol sofort verschiebbar ein – einfach an deine Wunschstelle ziehen und mit ✓ Fixieren speichern")
        self.btn_bc_drag_hud.clicked.connect(lambda: (self.bc_rec_pos.setCurrentText("Benutzerdefiniert"), overlay_signal.toggle_rec_hud_drag.emit()))
        rec_pos_row.addWidget(self.btn_bc_drag_hud, 2)

        self.btn_bc_reset_pos = QPushButton("↺ Position zurücksetzen")
        self.btn_bc_reset_pos.setCursor(Qt.PointingHandCursor)
        self.btn_bc_reset_pos.clicked.connect(lambda: (self.bc_rec_pos.setCurrentText("Oben Links"), overlay_signal.reset_rec_hud_pos.emit()))
        rec_pos_row.addWidget(self.btn_bc_reset_pos, 1)
        cbc_rec_lay.addLayout(rec_pos_row)

        self.cb_bc_only_gta = QCheckBox("REC-HUD && Bodycam-Makros NUR anzeigen/aktivieren, wenn GrandRP / GTA V läuft")
        self.cb_bc_only_gta.setChecked(bool(bcfg.get("only_when_gta_running", True)))
        cbc_rec_lay.addWidget(self.cb_bc_only_gta)

        self.cb_bc_remind = QCheckBox("Warnen, falls Bodycam beim Loggen noch inaktiv ist (Vergessen-Schutz)")
        self.cb_bc_remind.setChecked(bool(bcfg.get("remind_if_inactive", True)))
        cbc_rec_lay.addWidget(self.cb_bc_remind)

        autostart_row = QHBoxLayout()
        autostart_row.setSpacing(8)
        self.cb_bc_autostart = QCheckBox("Mit Windows starten (wartet unsichtbar im Hintergrund bis GrandRP startet)")
        self.cb_bc_autostart.setChecked(is_windows_autostart_enabled())
        autostart_row.addWidget(self.cb_bc_autostart, 1)

        self.btn_create_grand_shortcut = QPushButton("GrandRP + LSPD Desktop-Starter erstellen")
        self.btn_create_grand_shortcut.setToolTip("Erstellt eine Verknüpfung auf dem Desktop, die GrandRP und LSPD Logger zusammen mit 1 Klick startet")
        self.btn_create_grand_shortcut.clicked.connect(self._create_grandrp_desktop_starter)
        autostart_row.addWidget(self.btn_create_grand_shortcut)
        cbc_rec_lay.addLayout(autostart_row)

        rec_hk_row = QHBoxLayout()
        rec_hk_row.setSpacing(10)
        rec_hk_lbl = QLabel("<span style='color:#ef4444;'>●</span> Aufnahme-Taste (z. B. END für Medal „Lange Aufzeichnung“ / OBS):")
        self.bc_record_hotkey_btn = HotkeyRecorderButton(bcfg.get("record_hotkey", ""))
        rec_hk_row.addWidget(rec_hk_lbl, 1)
        rec_hk_row.addWidget(self.bc_record_hotkey_btn)
        cbc_rec_lay.addLayout(rec_hk_row)

        self.cb_bc_auto_rec = QCheckBox("Aufnahme bei Dienstbeginn automatisch starten && bei Dienstende automatisch beenden")
        self.cb_bc_auto_rec.setChecked(bool(bcfg.get("auto_toggle_recording", True)))
        cbc_rec_lay.addWidget(self.cb_bc_auto_rec)

        rec_hint = QLabel("Tipp: Wenn deine Aufnahme bei Dienstbeginn startet, speichert jeder Screenshot & Einsatz-Log automatisch den exakten Video-Zeitstempel (z.B. 01:14:22) für deine Schicht-Timeline!")
        rec_hint.setObjectName("hintLabel")
        rec_hint.setWordWrap(True)
        cbc_rec_lay.addWidget(rec_hint)
        l_bc.addWidget(cbc_rec)

        # Card 1c: Aufnahmeprogramm-Check & Bodycam-Anforderungen (Discord + Video-Skip ±3 Min.)
        cbc_req, cbc_req_lay = self._create_card(
            "Aufnahmeprogramm-Check & Bodycam-Anforderungen",
            "Prüft ob Medal/OBS läuft, findet Video + Zeitcode (±3 Min.) & sendet Makro-Screenshots"
        )
        pr_row = QHBoxLayout()
        pr_row.setSpacing(8)
        pr_row.addWidget(QLabel("Programm:"))
        self.bc_recorder_preset = QComboBox()
        self.bc_recorder_preset.addItems(list(RECORDER_PRESETS.keys()))
        cur_preset = bcfg.get("recorder_preset", "Medal (Full-Session)")
        if cur_preset in RECORDER_PRESETS:
            self.bc_recorder_preset.setCurrentText(cur_preset)
        pr_row.addWidget(self.bc_recorder_preset, 1)

        pr_row.addWidget(QLabel("Prozess(e):"))
        self.bc_recorder_proc = QLineEdit(str(bcfg.get("recorder_process", "Medal.exe, MedalEncoder.exe")))
        self.bc_recorder_proc.setPlaceholderText("z. B. Medal.exe, obs64.exe")
        pr_row.addWidget(self.bc_recorder_proc, 1)
        cbc_req_lay.addLayout(pr_row)

        def _on_preset_changed(name):
            if name in RECORDER_PRESETS and name != "Benutzerdefiniert":
                self.bc_recorder_proc.setText(RECORDER_PRESETS[name]["processes"])

        self.bc_recorder_preset.currentTextChanged.connect(_on_preset_changed)

        self.cb_bc_check_proc = QCheckBox("Bei Dienstbeginn (ALT+1) automatisch prüfen, ob Aufnahmeprogramm läuft")
        self.cb_bc_check_proc.setChecked(bool(bcfg.get("check_recorder_running", True)))
        cbc_req_lay.addWidget(self.cb_bc_check_proc)

        vdir_row = QHBoxLayout()
        vdir_row.setSpacing(8)
        vdir_row.addWidget(QLabel("Video-Ordner:"))
        self.bc_video_dir = QLineEdit(str(bcfg.get("video_dir", "")))
        self.bc_video_dir.setPlaceholderText("Ordner deiner Dienst-Aufnahmen (z. B. Videos\\Medal\\Clips)")
        vdir_row.addWidget(self.bc_video_dir, 1)
        btn_vdir = QPushButton("Ordner...")
        btn_vdir.clicked.connect(lambda: self._choose_bc_video_dir())
        vdir_row.addWidget(btn_vdir)
        cbc_req_lay.addLayout(vdir_row)

        req_ch_row = QHBoxLayout()
        req_ch_row.setSpacing(8)
        req_ch_row.addWidget(QLabel("Anforderungs-Channel:"))
        self.bc_req_channel = QLineEdit(str(bcfg.get("request_channel_id", "")))
        self.bc_req_channel.setPlaceholderText("Discord Channel-/Forum-Link oder ID (optional für Auto-Erkennung)")
        req_ch_row.addWidget(self.bc_req_channel, 1)
        cbc_req_lay.addLayout(req_ch_row)

        req_kw_row = QHBoxLayout()
        req_kw_row.setSpacing(8)
        req_kw_row.addWidget(QLabel("Stichwörter:"))
        self.bc_req_keywords = QLineEdit(str(bcfg.get("request_keywords", "")))
        self.bc_req_keywords.setPlaceholderText("z. B. Ingame-Name (Badge & @Mention werden automatisch erkannt)")
        req_kw_row.addWidget(self.bc_req_keywords, 1)

        req_kw_row.addWidget(QLabel("Puffer (±Min):"))
        self.bc_req_buffer = QLineEdit(str(bcfg.get("request_buffer_minutes", 3)))
        self.bc_req_buffer.setFixedWidth(48)
        self.bc_req_buffer.setAlignment(Qt.AlignCenter)
        req_kw_row.addWidget(self.bc_req_buffer)
        cbc_req_lay.addLayout(req_kw_row)

        self.cb_bc_req_watch = QCheckBox("Discord Anforderungs-Channel automatisch im Hintergrund überwachen")
        self.cb_bc_req_watch.setChecked(bool(bcfg.get("request_watch_enabled", True)))
        cbc_req_lay.addWidget(self.cb_bc_req_watch)

        l_bc.addWidget(cbc_req)

        # Card 2: Frei belegbare Hotkeys
        cbc2, cbc2_lay = self._create_card("Bodycam-Hotkeys", "Klicken & gewünschte Taste drücken (Backspace = Leeren)")
        hk_hint = QLabel("Tipp: Du kannst „Nach einer Situation“ auch direkt auf deine Medal-/Clip-Taste legen – Clip, Chat-Makros & Galerie-Screenshot laufen dann gleichzeitig!")
        hk_hint.setObjectName("hintLabel")
        hk_hint.setWordWrap(True)
        cbc2_lay.addWidget(hk_hint)

        hk_grid = QGridLayout()
        hk_grid.setSpacing(8)
        self.bc_hotkey_buttons = {}
        bc_hotkeys = bcfg.get("hotkeys", {})

        hk_rows = [
            ("dienstbeginn", "Dienstbeginn (Aktivierung)", BODYCAM_ACTIONS["dienstbeginn"]["color"], "alt+1"),
            ("situation", "Nach Situation (Bodycam speichern)", BODYCAM_ACTIONS["situation"]["color"], "alt+2"),
            ("dienstende", "Dienstende (Deaktivierung)", BODYCAM_ACTIONS["dienstende"]["color"], "alt+3"),
            ("uniformwechsel", "Uniformwechsel (Überprüfung)", BODYCAM_ACTIONS["uniformwechsel"]["color"], "alt+4"),
            ("open_gallery", "Bodycam-Galerie direkt öffnen", "#f7bd2e", "alt+g"),
        ]
        for r_idx, (hk_key, hk_label, hk_col, hk_def) in enumerate(hk_rows):
            lbl = QLabel(f"<span style='color:{hk_col};'>●</span> {hk_label}")
            rec = HotkeyRecorderButton(bc_hotkeys.get(hk_key, hk_def))
            self.bc_hotkey_buttons[hk_key] = rec
            hk_grid.addWidget(lbl, r_idx, 0)
            hk_grid.addWidget(rec, r_idx, 1)
        hk_grid.setColumnStretch(0, 1)
        cbc2_lay.addLayout(hk_grid)
        l_bc.addWidget(cbc2)

        # Card 3: Makro-Texte
        cbc3, cbc3_lay = self._create_card("Bodycam-Makros (Leitfaden)", "1 Zeile = 1 Chat-Befehl (/me oder /do)")
        self.bc_macro_edits = {}
        bc_macros = bcfg.get("macros", {})

        for ak in BODYCAM_ACTION_ORDER:
            meta = BODYCAM_ACTIONS[ak]
            mlbl = QLabel(f"<span style='color:{meta['color']};'>●</span> {meta['title']}")
            cbc3_lay.addWidget(mlbl)
            edit = QTextEdit()
            edit.setFixedHeight(54 if len(meta["default_macros"]) > 1 else 36)
            edit.setStyleSheet("""
                QTextEdit {
                    background-color: #111114;
                    color: #f4f4f5;
                    border: 1px solid #23232b;
                    border-radius: 8px;
                    padding: 5px 8px;
                    font-size: 11px;
                }
                QTextEdit:focus {
                    border: 1px solid #4bd4a3;
                }
            """)
            lines = bc_macros.get(ak) or meta["default_macros"]
            edit.setPlainText("\n".join(lines))
            self.bc_macro_edits[ak] = edit
            cbc3_lay.addWidget(edit)

        btn_reset_bc = QPushButton("Standard Bodycam-Leitfaden & Hotkeys wiederherstellen")
        btn_reset_bc.clicked.connect(self._reset_bodycam_defaults)
        cbc3_lay.addWidget(btn_reset_bc)
        l_bc.addWidget(cbc3)

        l_bc.addStretch()
        tab_bc_scroll.setWidget(tab_bc)
        self.tabs.addTab(tab_bc_scroll, "Bodycam && Makros")

        layout.addWidget(self.tabs)

        # Bottom Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.save_btn = QPushButton("Einstellungen speichern && anwenden")
        self.save_btn.setObjectName("btnSave")
        self.save_btn.clicked.connect(self.save_and_close)
        bottom_bar.addWidget(self.save_btn, 2)

        self.cancel_btn = QPushButton("Abbrechen")
        self.cancel_btn.setObjectName("btnCancel")
        self.cancel_btn.clicked.connect(self.reject)
        bottom_bar.addWidget(self.cancel_btn, 1)

        layout.addLayout(bottom_bar)
        self._on_org_mode_ui_changed()
        self._update_font_preview()
        self._update_style_preview()

    def _selected_org_mode(self):
        if hasattr(self, 'org_mode_combo'):
            val = self.org_mode_combo.currentData()
            return "GOV" if str(val or "LSPD").upper() == "GOV" else "LSPD"
        return "GOV" if is_gov_mode() else "LSPD"

    def _on_org_mode_ui_changed(self):
        gov = (self._selected_org_mode() == "GOV")
        if hasattr(self, 'title_lbl'):
            org_tag = "GOV" if gov else "LSPD"
            self.setWindowTitle(f"{org_tag} Dienst-Assistent - Einstellungen")
            self.title_lbl.setText(
                f"<span style='color: #ffffff; font-size: 14px;'><b>{org_tag}</b> <span style='font-weight: 500; color: #a1a1aa;'>Einstellungen</span></span> "
                f"<span style='color: #52525b; font-size: 11px; font-weight: normal;'>• Velvet Obsidian</span>"
            )
        if hasattr(self, 'org_mode_hint'):
            if gov:
                self.org_mode_hint.setText(
                    "GOV aktiv: Schicht-Logs (START / ENDE mit automatischer Bearbeitungs-Funktion + Aktivitäten als eigene Posts), "
                    "Bodycam-Makros, Galerie, Live REC-HUD & Anforderungen bleiben aktiv – Strafenkatalog & Rechte (F10) sind ausgeblendet."
                )
            else:
                self.org_mode_hint.setText(
                    "LSPD aktiv: Vollständiges LSPD-Logbuch (KW-Suche, Zwischenstand), Bußgeld- & TOW-Rechner (F12), Teleprompter & Rechte (F10) sowie Bodycam."
                )
        if hasattr(self, 'lspd_discord_box'):
            self.lspd_discord_box.setVisible(not gov)
        if hasattr(self, 'gov_discord_box'):
            self.gov_discord_box.setVisible(gov)
        if hasattr(self, 'card_lspd_titles'):
            self.card_lspd_titles.setVisible(not gov)
        if hasattr(self, 'card_gov_titles'):
            self.card_gov_titles.setVisible(gov)
        if hasattr(self, 'card_prompter_settings'):
            self.card_prompter_settings.setVisible(not gov)
        if hasattr(self, 'hc1_hint'):
            if gov:
                self.hc1_hint.setText(
                    "Im GOV-Modus öffnet [F12] direkt deine Bodycam & Galerie (ohne Strafenkatalog & Rechte). Hier stellst du Design und Größe des F12-Fensters ein."
                )
            else:
                self.hc1_hint.setText(
                    "Tipp: Du kannst die Größe auch direkt im geöffneten F12-Rechner oben rechts per Dropdown umschalten."
                )
        if hasattr(self, 'tabs') and self.tabs.count() >= 3:
            self.tabs.setTabText(2, "F12 Bodycam-Fenster" if gov else "Grandkasten Rechner && F10")
        self._update_style_preview()

    def _update_font_preview(self):
        if not hasattr(self, 'font_preview_lbl') or not hasattr(self, 'font_combo'):
            return
        fam = self.font_combo.currentText() or "Inter"
        fsize = int(self.font_size_combo.currentData() or 11) if hasattr(self, 'font_size_combo') else 11
        qss_fam = format_qss_font_family(fam)
        self.font_preview_lbl.setStyleSheet(
            f"background: #0d0d10; color: #f4f4f5; border: 1px solid #262632; border-radius: 7px; "
            f"padding: 4px 10px; font-family: {qss_fam}; font-size: {fsize}px; font-weight: 600;"
        )
        self.font_preview_lbl.setText(f"{fam}  •  START 17:00 Uhr  •  Schleuse & Übung äöüß §")

    def _reset_gov_activities(self):
        if hasattr(self, 'gov_activity_inputs'):
            for idx, inp in enumerate(self.gov_activity_inputs):
                inp.setText(GOV_DEFAULT_ACTIVITIES[idx] if idx < len(GOV_DEFAULT_ACTIVITIES) else "")
        self._update_style_preview()

    def _update_style_preview(self):
        if self._selected_org_mode() == "GOV":
            act_name = self.gov_activity_inputs[0].text().strip() if (hasattr(self, 'gov_activity_inputs') and self.gov_activity_inputs) else "Schleuse"
            raw = act_name or "Schleuse"
        else:
            tmpl = self.title_inh.text().strip() or "{nr}. Inhaftierung"
            raw = tmpl.replace("{nr}", "12") if "{nr}" in tmpl else f"12. {tmpl}"
        
        is_b = self.cb_bold.isChecked()
        is_u = self.cb_underline.isChecked()
        is_i = self.cb_italic.isChecked()

        # Build discord representation
        disc = raw
        if is_i and is_b: disc = f"***{disc}***"
        elif is_b: disc = f"**{disc}**"
        elif is_i: disc = f"*{disc}*"
        if is_u: disc = f"__{disc}__"

        # Build HTML styling
        css_styles = []
        if is_b: css_styles.append("font-weight: bold; color: #ffffff;")
        else: css_styles.append("font-weight: normal; color: #dddddd;")
        if is_u: css_styles.append("text-decoration: underline;")
        if is_i: css_styles.append("font-style: italic;")
        
        style_attr = " ".join(css_styles)
        self.lbl_style_preview.setText(
            f"<span style='color: #888888;'>Discord-Vorschau:</span> <span style='{style_attr}'>{raw}</span> "
            f"<span style='color: #666666; font-size: 10px;'>({disc})</span>"
        )

    def _reset_titles_to_defaults(self):
        self.title_inh.setText("{nr}. Inhaftierung")
        self.title_global.setText("{nr}. Global")
        self.title_local.setText("{nr}. Local")
        self.title_event.setText("{nr}. Event")
        self.title_shoprob.setText("{nr}. Shoprob")
        self.title_fz.setText("{nr}. FZ-Raid")
        self.title_partner.setText("{nr}. Streifenpartner")
        for w in [getattr(self, 'override_inh', None), getattr(self, 'override_global', None),
                  getattr(self, 'override_local', None), getattr(self, 'override_event', None),
                  getattr(self, 'override_shoprob', None), getattr(self, 'override_fz', None),
                  getattr(self, 'override_partner', None)]:
            if w:
                w.clear()
        CONFIG["counter_overrides"] = {}
        self._update_style_preview()

    def _reset_bodycam_defaults(self):
        defaults = get_default_bodycam_config()
        if hasattr(self, 'cb_bc_enabled'):
            self.cb_bc_enabled.setChecked(True)
            if hasattr(self, 'cb_govomat_hotkeys'):
                self.cb_govomat_hotkeys.setChecked(True)
            self.cb_bc_auto_ss.setChecked(True)
            self.cb_bc_paste_mode.setChecked(True)
            self.bc_chat_key.setText("T")
            self.bc_open_delay.setText(str(defaults["chat_open_delay_ms"]))
            self.bc_line_delay.setText(str(defaults["line_delay_ms"]))
            self.bc_ss_delay.setText(str(defaults["screenshot_delay_ms"]))
            if hasattr(self, 'bc_rec_mode'):
                self.bc_rec_mode.setCurrentIndex(0)
                self.bc_rec_pos.setCurrentText("Oben Links")
                self.cb_bc_only_gta.setChecked(True)
                self.cb_bc_remind.setChecked(True)
                self.bc_record_hotkey_btn.setHotkey("")
                self.cb_bc_auto_rec.setChecked(True)
            for hk_key, btn in self.bc_hotkey_buttons.items():
                btn.setHotkey(defaults["hotkeys"].get(hk_key, ""))
            for ak, edit in self.bc_macro_edits.items():
                edit.setPlainText("\n".join(BODYCAM_ACTIONS[ak]["default_macros"]))

    def _refresh_gov_shift_settings_label(self):
        if not hasattr(self, 'lbl_gov_shift_info'):
            return
        st = GovShiftStore(BASE_DIR).load()
        if st.get("active"):
            acts = format_gov_activities(st.get("activities", []))
            elap = GovShiftStore(BASE_DIR).get_elapsed_str()
            self.lbl_gov_shift_info.setText(
                f"<span style='color:#4bd4a3;'>● Aktive GOV-Schicht:</span> Seit <b>{st.get('start_time_str','-')}</b> ({elap}) · Aktivitäten: <b>{acts}</b>"
            )
        else:
            self.lbl_gov_shift_info.setText("<span style='color:#71717a;'>● GOV-Schicht:</span> Derzeit keine aktive Schicht")

    def _copy_current_gov_shift_text(self):
        store = GovShiftStore(BASE_DIR)
        st = store.load()
        txt = store.build_current_summary_text(style_cfg=CONFIG.get("log_style"), as_ended=bool(st.get("active")))
        QApplication.clipboard().setText(txt)
        QMessageBox.information(self, "In Zwischenablage kopiert", f"Folgender GOV-Schichttext wurde kopiert:\n\n{txt}")

    def _reset_active_gov_shift(self):
        GovShiftStore(BASE_DIR).reset_shift()
        self._refresh_gov_shift_settings_label()
        overlay_signal.gov_shift_updated.emit()

    def _run_connection_test(self):
        mode = self._selected_org_mode()

        if mode == "GOV" and hasattr(self, 'cb_gov_local_only') and self.cb_gov_local_only.isChecked():
            self.lbl_diag_token.setText("<span style='color: #4bd4a3;'>● Modus:</span> <b>Sicherer Lokal-Modus (0 % Bann-Risiko)</b>")
            self.lbl_diag_thread.setText("<span style='color: #4bd4a3;'>● Versand:</span> Text wird lokal berechnet & in die Zwischenablage kopiert")
            QMessageBox.information(self, "Sicherer Lokal-Modus aktiv", "Im sicheren Lokal-Modus werden keine Discord-API-Anfragen gesendet.\n\nBei [1] START, [3]–[7] Aktivitäten und [2] ENDE wird der fertige Text automatisch berechnet und in deine Zwischenablage kopiert!")
            return

        if mode == "GOV" and hasattr(self, 'gov_webhook_input') and self.gov_webhook_input.text().strip():
            wh_url = self.gov_webhook_input.text().strip()
            ok_wh, wh_info = test_discord_webhook(wh_url)
            if ok_wh and isinstance(wh_info, dict):
                wh_name = wh_info.get("name", "Discord Webhook")
                wh_ch = wh_info.get("channel_id", "")
                tid_opt = extract_thread_id(self.gov_thread_input.text().strip())
                self.lbl_diag_token.setText(f"<span style='color: #4bd4a3;'>● Offizieller Webhook:</span> <b>{wh_name}</b> (100 % bannfrei)")
                self.lbl_diag_thread.setText(f"<span style='color: #4bd4a3;'>● Ziel:</span> Kanal {wh_ch}" + (f" → Thread {tid_opt}" if tid_opt else ""))
                QMessageBox.information(self, "Webhook erfolgreich geprüft!", f"Offizieller Discord-Webhook verbunden:\n\nName: {wh_name}\nKanal-ID: {wh_ch}" + (f"\nThread-ID: {tid_opt}" if tid_opt else "") + "\n\nDirektes Posten & START-Edit laufen komplett ohne Account-Token!")
            else:
                self.lbl_diag_token.setText(f"<span style='color: #ef4444;'>● Webhook-Fehler:</span> <b>{wh_info}</b>")
                self.lbl_diag_thread.setText("<span style='color: #ef4444;'>● GOV-Logbuch:</span> Webhook nicht erreichbar")
                QMessageBox.warning(self, "Webhook ungültig", f"Die eingegebene Webhook-URL konnte nicht erreicht werden:\n\n{wh_info}")
            return

        token = self.token_input.text().strip() or get_discord_token()
        if not token:
            self.lbl_diag_token.setText("<span style='color: #ef4444;'>● Discord-Account:</span> <b>Kein Token gefunden!</b> (Starte Discord Desktop oder füge deinen Token oben ein)")
            self.lbl_diag_thread.setText("<span style='color: #ef4444;'>● Logbuch:</span> Nicht erreichbar (Kein Token)")
            return

        headers = {'Authorization': token}
        user_info = None
        try:
            r_me = requests.get('https://discord.com/api/v9/users/@me', headers=headers, timeout=5)
            if r_me.status_code == 200:
                u = r_me.json()
                disc = u.get('discriminator', '0')
                uname = u.get('username', '') if disc in ('0', '', None) else f"{u.get('username')}#{disc}"
                user_info = f"{uname} (ID: {u.get('id')})"
                self.lbl_diag_token.setText(f"<span style='color: #4bd4a3;'>● Discord-Account:</span> <b>{user_info}</b>")
            else:
                self.lbl_diag_token.setText(f"<span style='color: #ef4444;'>● Discord-Account:</span> Token ungültig (Fehler {r_me.status_code})")
                return
        except Exception as e:
            self.lbl_diag_token.setText(f"<span style='color: #ef4444;'>● Discord-Account:</span> Verbindungsfehler ({e})")
            return

        if mode == "GOV":
            badge = self.gov_badge_input.text().strip() or self.badge_input.text().strip()
            manual_tid = extract_thread_id(self.gov_thread_input.text().strip())
            forum_ov = extract_thread_id(self.gov_forum_input.text().strip())
            tid = get_active_thread_id(token, badge=badge, thread_override=manual_tid, force_refresh=True, org_mode="GOV", forum_override=forum_ov)
        else:
            badge = self.badge_input.text().strip()
            manual_tid = extract_thread_id(self.thread_input.text().strip())
            tid = get_active_thread_id(token, badge=badge, thread_override=manual_tid, force_refresh=True, org_mode="LSPD")

        if tid:
            th_name = ""
            access_err = None
            try:
                r_t = requests.get(f'https://discord.com/api/v9/channels/{tid}', headers=headers, timeout=6)
                if r_t.status_code == 200:
                    th_name = r_t.json().get('name', '')
                else:
                    access_err = (r_t.status_code, format_discord_error_short(f"HTTP {r_t.status_code}: {r_t.text}"))
            except Exception as e:
                access_err = (0, str(e))

            if access_err:
                st_code, err_txt = access_err
                self.lbl_diag_thread.setText(f"<span style='color: #ef4444;'>● {mode}-Logbuch (ID {tid}):</span> <b>{err_txt}</b>")
                QMessageBox.warning(
                    self,
                    f"Kein Zugriff auf Logbuch (HTTP {st_code})",
                    f"Erkannter Discord-Account:\n{user_info}\n\n"
                    f"Ziel-Thread / Kanal-ID: {tid}\n"
                    f"Fehler: {err_txt}\n\n"
                    "Mögliche Ursachen:\n"
                    "1. Die App hat einen anderen Discord-Account (z. B. im Browser) erkannt, der nicht auf diesem Server ist.\n"
                    "2. Der Thread ist archiviert/gesperrt oder der kopierte Link ist falsch.\n"
                    "3. Für 100 % bannfreies Senden nutze oben eine offizielle Discord Webhook-URL oder den sicheren Lokal-Modus."
                )
            else:
                self.lbl_diag_thread.setText(f"<span style='color: #4bd4a3;'>● Aktives {mode}-Logbuch:</span> <b>{th_name or tid}</b>")
                QMessageBox.information(self, "Verbindung erfolgreich!", f"Modus: {mode}\nDiscord-Account: {user_info}\n\nAktives Logbuch:\n{th_name or tid}\n(ID: {tid})\n\nZugriff bestätigt!")
        else:
            self.lbl_diag_thread.setText(f"<span style='color: #f7bd2e;'>● {mode}-Logbuch:</span> <b>Nicht gefunden!</b> Füge deinen Thread-Link oder Channel-Link ein.")
            if mode == "GOV":
                QMessageBox.warning(self, "Kein GOV-Logbuch gefunden", "Kein GOV-Logbuch gefunden.\n\nLösung:\nKlicke im neuen GOV-Discord mit Rechtsklick auf deinen Logbuch-Thread (oder Kanal) -> 'Link kopieren' und füge ihn oben bei 'GOV Logbuch Thread-Link' ein (oder trage eine offizielle Webhook-URL ein)!")
            else:
                QMessageBox.warning(self, "Kein Logbuch gefunden", "Das Logbuch konnte nicht automatisch gefunden werden.\n\nLösung:\n1. Prüfe ob deine Reisepassnummer oben korrekt eingetragen ist.\n2. Alternativ: Klicke in Discord mit Rechtsklick auf deinen Logbuch-Thread -> 'Link kopieren' und füge den Link in das Feld 'Forum Thread-Link' ein!")

    def choose_directory(self):
        curr = self.dir_input.text()
        chosen = QFileDialog.getExistingDirectory(self, "Medal Screenshot Ordner auswählen", curr or os.path.expanduser("~"))
        if chosen:
            self.dir_input.setText(chosen)

    def _choose_bc_video_dir(self):
        curr = self.bc_video_dir.text() if hasattr(self, 'bc_video_dir') else ""
        chosen = QFileDialog.getExistingDirectory(self, "Bodycam Video-Aufnahme-Ordner auswählen", curr or os.path.expanduser("~"))
        if chosen and hasattr(self, 'bc_video_dir'):
            self.bc_video_dir.setText(chosen)

    def _create_grandrp_desktop_starter(self):
        detected = find_grandrp_launcher_exe()
        start_dir = os.path.dirname(detected) if detected else os.path.expanduser("~")
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "GrandRP Launcher oder RAGEMP (.exe / .lnk) auswählen",
            detected or start_dir,
            "Programme & Verknüpfungen (*.exe *.lnk);;Alle Dateien (*.*)"
        )
        if not chosen:
            return
        ok, info = create_grandrp_combo_desktop_shortcut(chosen, BASE_DIR)
        if ok:
            QMessageBox.information(
                self,
                "Desktop-Starter erstellt!",
                f"Fertig! Auf deinem Desktop wurde die Verknüpfung erstellt:\n\n{info}\n\n"
                "Ab jetzt einfach darauf doppelklicken — dann starten GrandRP und der LSPD Log Assistent automatisch zusammen!"
            )
        else:
            QMessageBox.warning(self, "Fehler", f"Verknüpfung konnte nicht erstellt werden:\n{info}")

    def pick_bg_color(self):
        col = QColorDialog.getColor(QColor(self.custom_bg), self, "Hintergrundfarbe wählen")
        if col.isValid():
            self.custom_bg = col.name()
            self.theme_combo.setCurrentText("Benutzerdefiniert")

    def pick_accent_color(self):
        col = QColorDialog.getColor(QColor(self.custom_accent), self, "Akzentfarbe wählen")
        if col.isValid():
            self.custom_accent = col.name()
            self.theme_combo.setCurrentText("Benutzerdefiniert")

    def pick_text_color(self):
        col = QColorDialog.getColor(QColor(self.custom_text), self, "Textfarbe wählen")
        if col.isValid():
            self.custom_text = col.name()
            self.theme_combo.setCurrentText("Benutzerdefiniert")

    def trigger_hud_preview(self):
        self.apply_to_config_runtime()
        overlay_signal.reload_theme.emit()

    def apply_to_config_runtime(self):
        CONFIG["org_mode"] = self._selected_org_mode()
        CONFIG["user_badge"] = self.badge_input.text().strip()
        CONFIG["watch_dir"] = self.dir_input.text().strip() or get_default_watch_dir()
        if hasattr(self, 'thread_input'):
            CONFIG["thread_id"] = extract_thread_id(self.thread_input.text().strip())
        if hasattr(self, 'gov_thread_input'):
            gov_acts = []
            if hasattr(self, 'gov_activity_inputs'):
                for idx, inp in enumerate(self.gov_activity_inputs):
                    txt = inp.text().strip()
                    gov_acts.append(txt or (GOV_DEFAULT_ACTIVITIES[idx] if idx < len(GOV_DEFAULT_ACTIVITIES) else f"Aktivität {idx+1}"))
            else:
                gov_acts = list(GOV_DEFAULT_ACTIVITIES)
            CONFIG["gov"] = {
                "user_badge": self.gov_badge_input.text().strip() if hasattr(self, 'gov_badge_input') else "",
                "forum_channel_id": extract_thread_id(self.gov_forum_input.text().strip()) if hasattr(self, 'gov_forum_input') else "",
                "thread_id": extract_thread_id(self.gov_thread_input.text().strip()),
                "webhook_url": normalize_webhook_url(self.gov_webhook_input.text().strip()) if hasattr(self, 'gov_webhook_input') else "",
                "local_only": bool(self.cb_gov_local_only.isChecked()) if hasattr(self, 'cb_gov_local_only') else False,
                "activities": gov_acts,
            }
        if hasattr(self, 'token_input'):
            CONFIG["discord_token"] = self.token_input.text().strip()
        CONFIG["calc_scale"] = float(self.calc_scale_combo.currentData())
        if hasattr(self, 'calc_theme_combo'):
            CONFIG["calc_theme"] = self.calc_theme_combo.currentText()
        if hasattr(self, 'prompter_speed_combo'):
            CONFIG["prompter_seconds"] = int(self.prompter_speed_combo.currentData())
        if hasattr(self, 'cb_sound'):
            CONFIG["sound_enabled"] = self.cb_sound.isChecked()

        CONFIG["log_style"] = {
            "bold": self.cb_bold.isChecked(),
            "underline": self.cb_underline.isChecked(),
            "italic": self.cb_italic.isChecked()
        }

        CONFIG["log_titles"] = {
            "Inhaftierung": self.title_inh.text().strip() or "{nr}. Inhaftierung",
            "Global": self.title_global.text().strip() or "{nr}. Global",
            "Local": self.title_local.text().strip() or "{nr}. Local",
            "Event": self.title_event.text().strip() or "{nr}. Event",
            "Shoprob": self.title_shoprob.text().strip() or "{nr}. Shoprob",
            "FZ Raid": self.title_fz.text().strip() or "{nr}. FZ-Raid",
            "Streifenpartner": self.title_partner.text().strip() or "{nr}. Streifenpartner"
        }

        overrides = {}
        for cat, w in [
            ("Inhaftierung", getattr(self, 'override_inh', None)),
            ("Global", getattr(self, 'override_global', None)),
            ("Local", getattr(self, 'override_local', None)),
            ("Event", getattr(self, 'override_event', None)),
            ("Shoprob", getattr(self, 'override_shoprob', None)),
            ("FZ Raid", getattr(self, 'override_fz', None)),
            ("Streifenpartner", getattr(self, 'override_partner', None))
        ]:
            if w:
                txt = w.text().strip()
                if txt.isdigit() and int(txt) > 0:
                    overrides[cat] = int(txt)
        CONFIG["counter_overrides"] = overrides

        if hasattr(self, 'cb_bc_enabled'):
            def _safe_int(val, fallback, lo=50, hi=5000):
                try:
                    return max(lo, min(hi, int(str(val).strip())))
                except Exception:
                    return fallback

            bc_hotkeys = {}
            for hk_key, btn in self.bc_hotkey_buttons.items():
                bc_hotkeys[hk_key] = btn.hotkey()

            bc_macros = {}
            for ak, edit in self.bc_macro_edits.items():
                lines = [ln.strip() for ln in edit.toPlainText().splitlines() if ln.strip()]
                bc_macros[ak] = lines if lines else list(BODYCAM_ACTIONS[ak]["default_macros"])

            chat_k = normalize_hotkey_str(self.bc_chat_key.text().strip() or "t")
            chat_k = chat_k.split("+")[-1] if chat_k else "t"

            prev_bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
            sel_rec_pos = self.bc_rec_pos.currentText() if hasattr(self, 'bc_rec_pos') else "Oben Links"
            CONFIG["govomat_hotkeys_enabled"] = bool(self.cb_govomat_hotkeys.isChecked()) if hasattr(self, 'cb_govomat_hotkeys') else True

            CONFIG["bodycam"] = {
                "enabled": self.cb_bc_enabled.isChecked(),
                "chat_key": chat_k,
                "auto_screenshot": self.cb_bc_auto_ss.isChecked(),
                "paste_mode": self.cb_bc_paste_mode.isChecked(),
                "chat_open_delay_ms": _safe_int(self.bc_open_delay.text(), 180, 50, 2000),
                "line_delay_ms": _safe_int(self.bc_line_delay.text(), 650, 150, 4000),
                "screenshot_delay_ms": _safe_int(self.bc_ss_delay.text(), 700, 150, 4000),
                "rec_hud_mode": self.bc_rec_mode.currentData() if hasattr(self, 'bc_rec_mode') else "always",
                "rec_hud_position": sel_rec_pos,
                "rec_hud_custom_x": prev_bcfg.get("rec_hud_custom_x") if sel_rec_pos == "Benutzerdefiniert" else None,
                "rec_hud_custom_y": prev_bcfg.get("rec_hud_custom_y") if sel_rec_pos == "Benutzerdefiniert" else None,
                "only_when_gta_running": self.cb_bc_only_gta.isChecked() if hasattr(self, 'cb_bc_only_gta') else True,
                "remind_if_inactive": self.cb_bc_remind.isChecked() if hasattr(self, 'cb_bc_remind') else True,
                "record_hotkey": self.bc_record_hotkey_btn.hotkey() if hasattr(self, 'bc_record_hotkey_btn') else "",
                "auto_toggle_recording": self.cb_bc_auto_rec.isChecked() if hasattr(self, 'cb_bc_auto_rec') else True,
                "recorder_preset": self.bc_recorder_preset.currentText() if hasattr(self, 'bc_recorder_preset') else "Medal (Full-Session)",
                "recorder_process": self.bc_recorder_proc.text().strip() if hasattr(self, 'bc_recorder_proc') else "Medal.exe, MedalEncoder.exe",
                "check_recorder_running": self.cb_bc_check_proc.isChecked() if hasattr(self, 'cb_bc_check_proc') else True,
                "video_dir": self.bc_video_dir.text().strip() if hasattr(self, 'bc_video_dir') else "",
                "request_channel_id": extract_discord_channel_id(self.bc_req_channel.text().strip()) if hasattr(self, 'bc_req_channel') else "",
                "request_keywords": self.bc_req_keywords.text().strip() if hasattr(self, 'bc_req_keywords') else "",
                "request_watch_enabled": self.cb_bc_req_watch.isChecked() if hasattr(self, 'cb_bc_req_watch') else True,
                "request_buffer_minutes": _safe_int(self.bc_req_buffer.text() if hasattr(self, 'bc_req_buffer') else 3, 3, 1, 30),
                "hotkeys": bc_hotkeys,
                "macros": bc_macros,
            }

        CONFIG["hud"] = {
            "theme": self.theme_combo.currentText(),
            "scale": float(self.scale_combo.currentData()),
            "position": self.pos_combo.currentText(),
            "font_family": self.font_combo.currentText(),
            "font_size": int(self.font_size_combo.currentData()),
            "opacity": float(self.op_slider.value()) / 100.0,
            "auto_close_sec": 25,
            "custom_bg": self.custom_bg,
            "custom_accent": self.custom_accent,
            "custom_text": self.custom_text
        }

    def save_and_close(self):
        if getattr(self, "_is_saving", False) or getattr(self, "_is_animating_close", False):
            return
        mode = self._selected_org_mode()
        badge = self.badge_input.text().strip()
        gov_tid = self.gov_thread_input.text().strip() if hasattr(self, 'gov_thread_input') else ""
        gov_fid = self.gov_forum_input.text().strip() if hasattr(self, 'gov_forum_input') else ""
        gov_badge = self.gov_badge_input.text().strip() if hasattr(self, 'gov_badge_input') else ""
        gov_wh = self.gov_webhook_input.text().strip() if hasattr(self, 'gov_webhook_input') else ""
        gov_local = bool(self.cb_gov_local_only.isChecked()) if hasattr(self, 'cb_gov_local_only') else False

        if mode == "LSPD" and not badge:
            QMessageBox.warning(self, "Fehlende Eingabe", "Bitte gib deine Reisepassnummer / Badge-ID ein!")
            return
        if mode == "GOV" and not (gov_local or gov_wh or gov_tid or gov_fid or gov_badge or badge):
            QMessageBox.warning(self, "Fehlende Eingabe", "Bitte füge im GOV-Modus eine Webhook-URL, deinen GOV Logbuch Thread-Link ein oder aktiviere den sicheren Lokal-Modus!")
            return
        if mode == "GOV" and gov_wh and not is_valid_discord_webhook_url(gov_wh):
            QMessageBox.warning(self, "Ungültige Webhook-URL", "Die GOV Webhook-URL hat kein gültiges Discord-Format.\nErwartet: https://discord.com/api/webhooks/...")
            return

        self._is_saving = True
        self.apply_to_config_runtime()
        if hasattr(self, 'cb_bc_autostart'):
            set_windows_autostart(self.cb_bc_autostart.isChecked())
        save_config(CONFIG)
        global _cached_thread_info
        _cached_thread_info = {"id": None, "time": 0, "badge": None, "name": "", "kw": -1, "mode": mode, "forum": ""}
        log(f"[Setup] Gespeichert: Modus={mode}, Badge={badge or gov_badge}, Font={CONFIG['hud']['font_family']}, Theme={CONFIG['hud']['theme']}")
        overlay_signal.reload_theme.emit()
        WindowAnimator.animate_close(self, on_finished=self.accept, duration=130, slide_distance=8)

class PDOverlayWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowOpacity(0.0)
        self.current_screenshot = None
        self.pending_two_shot = self.load_pending_state()
        self.gov_store = GovShiftStore(BASE_DIR)
        self._is_sending = False
        self.next_numbers = {
            'Inhaftierung': 1,
            'Global': 1,
            'Local': 1,
            'Event': 1,
            'Shoprob': 1,
            'FZ Raid': 1,
            'Streifenpartner': 1
        }
        self.init_ui()
        threading.Thread(target=self._fetch_stats_async, daemon=True).start()

    def load_pending_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return None

    def save_pending_state(self, state):
        self.pending_two_shot = state
        try:
            with open(STATE_FILE, "w") as f:
                json.dump(state, f)
        except Exception:
            pass

    def clear_pending_state(self):
        self.pending_two_shot = None
        if os.path.exists(STATE_FILE):
            try:
                os.remove(STATE_FILE)
            except Exception:
                pass

    def init_ui(self):
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)
        self._no_activate = True

        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            old_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, old_style | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW)
        except Exception as e:
            log(f"[Win32 Init Error] {e}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self.card = QFrame(self)
        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setSpacing(6)
        self.card_layout.setContentsMargins(12, 12, 12, 12)

        # Header Title
        self.header_label = QLabel()
        self.card_layout.addWidget(self.header_label)

        # Stats frame
        self.stats_frame = QFrame()
        self.stats_layout = QVBoxLayout(self.stats_frame)
        self.stats_layout.setContentsMargins(6, 6, 6, 6)
        self.stats_layout.setSpacing(2)

        self.stats_title = QLabel("AKTUELLE STATISTIK")
        self.stats_title.setStyleSheet("font-size: 10px; font-weight: 700; color: #71717a; letter-spacing: 0.5px;")
        self.stats_layout.addWidget(self.stats_title)

        self.stats_line1 = QLabel("GL/LO: ?/3  |  Shop: ?/3  |  Events: ?/5")
        self.stats_layout.addWidget(self.stats_line1)

        self.stats_line2 = QLabel("FZ: ?/1  |  Inh: ?/7  |  Partner: ?/2")
        self.stats_layout.addWidget(self.stats_line2)

        self.card_layout.addWidget(self.stats_frame)

        # Status text
        self.status_label = QLabel("")
        self.status_label.setVisible(False)
        self.card_layout.addWidget(self.status_label)

        # Thumbnail Image
        self.thumb_label = QLabel()
        self.thumb_label.setAlignment(Qt.AlignCenter)
        self.card_layout.addWidget(self.thumb_label)

        # Action Buttons Grid (3 rows x 2 columns)
        self.grid = QGridLayout()
        self.grid.setSpacing(6)

        self.btn_inhaftierung = QPushButton(" [1] 1. Inhaftierung")
        self.btn_inhaftierung.setIcon(create_dot_icon("#4bd4a3", 10))
        self.btn_inhaftierung.setIconSize(QSize(10, 10))
        self.btn_inhaftierung.clicked.connect(lambda: self._on_slot_action(1))
        self.grid.addWidget(self.btn_inhaftierung, 0, 0)

        self.btn_global = QPushButton(" [2] 1. Global")
        self.btn_global.setIcon(create_dot_icon("#ef4444", 10))
        self.btn_global.setIconSize(QSize(10, 10))
        self.btn_global.clicked.connect(lambda: self._on_slot_action(2))
        self.grid.addWidget(self.btn_global, 0, 1)

        self.btn_local = QPushButton(" [3] 1. Local")
        self.btn_local.setIcon(create_dot_icon("#5ea2ef", 10))
        self.btn_local.setIconSize(QSize(10, 10))
        self.btn_local.clicked.connect(lambda: self._on_slot_action(3))
        self.grid.addWidget(self.btn_local, 1, 0)

        self.btn_event = QPushButton(" [4] 1. Event (1/2)")
        self.btn_event.setIcon(create_dot_icon("#a87ffb", 10))
        self.btn_event.setIconSize(QSize(10, 10))
        self.btn_event.clicked.connect(lambda: self._on_slot_action(4))
        self.grid.addWidget(self.btn_event, 1, 1)

        self.btn_shoprob = QPushButton(" [5] 1. Shoprob (1/2)")
        self.btn_shoprob.setIcon(create_dot_icon("#f7bd2e", 10))
        self.btn_shoprob.setIconSize(QSize(10, 10))
        self.btn_shoprob.clicked.connect(lambda: self._on_slot_action(5))
        self.grid.addWidget(self.btn_shoprob, 2, 0)

        self.btn_fz = QPushButton(" [6] 1. FZ-Raid (1/2)")
        self.btn_fz.setIcon(create_dot_icon("#2dd4bf", 10))
        self.btn_fz.setIconSize(QSize(10, 10))
        self.btn_fz.clicked.connect(lambda: self._on_slot_action(6))
        self.grid.addWidget(self.btn_fz, 2, 1)

        self.card_layout.addLayout(self.grid)

        # Streifenpartner / 5th GOV Activity Button
        self.btn_streifenpartner = QPushButton(" [7] 1. Streifenpartner")
        self.btn_streifenpartner.setIcon(create_dot_icon("#ec5ba3", 10))
        self.btn_streifenpartner.setIconSize(QSize(10, 10))
        self.btn_streifenpartner.clicked.connect(lambda: self._on_slot_action(7))
        self.card_layout.addWidget(self.btn_streifenpartner)

        # Intermediate Summary Button
        self.btn_send_summary = QPushButton("[8] / [Z] Zwischenstand in Chat senden")
        self.btn_send_summary.clicked.connect(self.handle_send_summary)
        self.card_layout.addWidget(self.btn_send_summary)

        # Delete Last Log Button
        self.btn_delete_last = QPushButton("[9] / [ENTF] Letzten Log löschen")
        self.btn_delete_last.clicked.connect(self.handle_delete_last_log)
        self.card_layout.addWidget(self.btn_delete_last)

        # Cancel Button
        self.btn_cancel = QPushButton("[ESC] Verwerfen (Nicht posten)")
        self.btn_cancel.clicked.connect(self.close_overlay)
        self.card_layout.addWidget(self.btn_cancel)

        # Notification Bar
        self.notify_label = QLabel("")
        self.notify_label.setAlignment(Qt.AlignCenter)
        self.notify_label.setVisible(False)
        self.card_layout.addWidget(self.notify_label)

        layout.addWidget(self.card)

        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.timeout.connect(self.close_overlay)

        self.apply_theme()

    def _render_header_html(self):
        hud = CONFIG.get("hud", {})
        font_size = int(hud.get("font_size", 11))
        font_family = hud.get("font_family", "Inter")
        qss_font = format_qss_font_family(font_family)
        if is_gov_mode():
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            badge_text = gov_cfg.get("user_badge") or str(CONFIG.get("user_badge", "")).strip()
            badge_pill = (
                f" <span style='background: #181820; color: #a1a1aa; border: 1px solid #282835; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.82)}px; font-weight: 600;'>#{badge_text}</span>"
                if badge_text else ""
            )
            st = self.gov_store.load()
            if st.get("active"):
                st_pill = f" <span style='background: #10241b; color: #4bd4a3; border: 1px solid #1f4d39; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.80)}px; font-weight: 700;'>AKTIV {st.get('start_time_str', '').replace(' Uhr', '')}</span>"
            else:
                st_pill = f" <span style='background: #1a1a22; color: #71717a; border: 1px solid #282832; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.80)}px; font-weight: 600;'>BEREIT</span>"
            self.header_label.setText(
                f"<span style='font-size: {int(font_size * 1.15)}px; font-weight: 800; color: #4bd4a3;'>GOV</span> "
                f"<span style='font-size: {int(font_size * 1.05)}px; font-weight: 600; color: #a1a1aa;'>Schicht-Assistent</span>"
                f"{badge_pill}{st_pill}"
            )
        else:
            badge_text = str(CONFIG.get("user_badge", "317108"))
            kw_val = _cached_thread_info.get("kw", -1)
            kw_pill = f" <span style='background: #151d28; color: #5ea2ef; border: 1px solid #1e2c3f; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.82)}px; font-weight: 700;'>KW {kw_val}</span>" if kw_val > 0 else ""
            self.header_label.setText(
                f"<span style='font-size: {int(font_size * 1.15)}px; font-weight: 800; color: #ffffff;'>LSPD</span> "
                f"<span style='font-size: {int(font_size * 1.05)}px; font-weight: 600; color: #71717a;'>Log Assistent</span> "
                f"<span style='background: #181820; color: #a1a1aa; border: 1px solid #282835; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.82)}px; font-weight: 600;'>#{badge_text}</span>"
                f"{kw_pill}"
            )
        self.header_label.setStyleSheet(f"font-size: {int(font_size * 1.15)}px; border: none; font-family: {qss_font};")

    def refresh_gov_stats(self):
        if not is_gov_mode():
            return
        self._render_header_html()
        st = self.gov_store.load()
        self.stats_title.setText("GOV SCHICHT-STATUS")
        if st.get("active"):
            elapsed = self.gov_store.get_elapsed_str()
            acts_txt = format_gov_activities(st.get("activities", []))
            if len(acts_txt) > 48:
                acts_txt = acts_txt[:45] + "..."
            self.stats_line1.setText(
                f"Start: <b>{st.get('start_time_str', '-')}</b> ({st.get('date_str', '-')})  •  Zeit: <b>{elapsed}</b>"
            )
            self.stats_line2.setText(f"Aktivitäten: <b>{acts_txt}</b>")
        else:
            last_sum = st.get("last_ended_summary", "")
            self.stats_line1.setText("Keine aktive Schicht – <b>[1] START</b> drücken")
            if last_sum:
                self.stats_line2.setText(f"<span style='color:#71717a;'>Letzte Schicht: {last_sum}</span>")
            else:
                self.stats_line2.setText("Aktivitäten: <b>-</b>")

    def apply_theme(self):
        hud = CONFIG.get("hud", {})
        colors = get_theme_colors(hud)
        scale = float(hud.get("scale", 1.0))
        font_family = hud.get("font_family", "Inter")
        qss_font = format_qss_font_family(font_family)
        font_size = int(hud.get("font_size", 11))
        opacity = float(hud.get("opacity", 0.96))
        
        self.setWindowOpacity(opacity)
        font = QFont(font_family, font_size)
        font.setStyleStrategy(QFont.PreferAntialias)
        self.setFont(font)
        
        pos = hud.get("position", "Oben Rechts")
        x, y, w, h = calculate_overlay_geometry(scale, pos)
        self.setGeometry(x, y, w, h)

        self._render_header_html()

        self.card.setStyleSheet(f"""
            QFrame {{
                background-color: {colors['bg']};
                border: 1px solid {colors['border']};
                border-radius: {int(14 * scale)}px;
                font-family: {qss_font};
            }}
        """)

        self.stats_frame.setStyleSheet(f"""
            QFrame {{
                background-color: {colors['card_bg']};
                border: 1px solid #22222a;
                border-radius: {int(10 * scale)}px;
                padding: {int(6 * scale)}px {int(8 * scale)}px;
            }}
        """)
        self.stats_title.setStyleSheet(f"color: #71717a; font-size: {int(font_size * 0.88)}px; font-weight: 700; letter-spacing: 0.6px; border: none; font-family: {qss_font};")
        self.stats_line1.setStyleSheet(f"color: {colors['text']}; font-size: {int(font_size * 0.92)}px; border: none; font-family: {qss_font};")
        self.stats_line2.setStyleSheet(f"color: {colors['text']}; font-size: {int(font_size * 0.92)}px; border: none; font-family: {qss_font};")

        self.status_label.setStyleSheet(f"color: #3b82f6; font-size: {int(font_size * 0.95)}px; font-weight: bold; border: none; font-family: {qss_font};")
        self.notify_label.setStyleSheet(f"color: #10b981; font-size: {int(font_size * 1.05)}px; font-weight: bold; border: none; font-family: {qss_font};")

        thumb_w = int(350 * scale)
        thumb_h = int(155 * scale)
        self.thumb_label.setFixedSize(thumb_w, thumb_h)
        self.thumb_label.setStyleSheet(f"background-color: {colors['thumb_bg']}; border-radius: {int(8 * scale)}px; border: 1px solid #22222a;")

        self.btn_base_style = f"""
            QPushButton {{
                background-color: {colors['btn_bg']};
                color: {colors['text']};
                border-radius: {int(9 * scale)}px;
                padding: {int(6 * scale)}px {int(8 * scale)}px;
                font-size: {font_size}px;
                font-weight: 600;
                border: 1px solid #23232b;
                text-align: left;
                font-family: {qss_font};
            }}
            QPushButton:hover {{
                background-color: {colors['btn_hover']};
                color: #ffffff;
                border: 1px solid #383848;
            }}
            QPushButton:pressed {{
                background-color: #111114;
            }}
        """

        self.btn_send_summary.setStyleSheet(f"""
            QPushButton {{
                background-color: #212128;
                color: #ffffff;
                border-radius: {int(9 * scale)}px;
                padding: {int(8 * scale)}px {int(12 * scale)}px;
                font-size: {font_size}px;
                font-weight: 700;
                border: 1px solid #353546;
                text-align: center;
                font-family: {qss_font};
            }}
            QPushButton:hover {{
                background-color: #2d2d3a;
                border-color: #4f4f66;
            }}
            QPushButton:pressed {{
                background-color: #181820;
            }}
        """)

        self.btn_delete_last.setStyleSheet(f"""
            QPushButton {{
                background-color: #181113;
                color: #f87171;
                border-radius: {int(9 * scale)}px;
                padding: {int(7 * scale)}px {int(12 * scale)}px;
                font-size: {font_size}px;
                font-weight: 600;
                border: 1px solid #381a1f;
                font-family: {qss_font};
                text-align: center;
            }}
            QPushButton:hover {{
                background-color: #261317;
                color: #fecaca;
                border-color: #ef4444;
            }}
            QPushButton:pressed {{
                background-color: #120a0b;
            }}
        """)

        self.btn_cancel.setStyleSheet(f"""
            QPushButton {{
                background-color: #141418;
                color: #a1a1aa;
                border-radius: {int(9 * scale)}px;
                padding: {int(7 * scale)}px {int(12 * scale)}px;
                font-size: {font_size}px;
                font-weight: 600;
                border: 1px solid #23232b;
                font-family: {qss_font};
                text-align: center;
            }}
            QPushButton:hover {{
                background-color: #1c1c22;
                color: #ffffff;
                border-color: #3f3f4e;
            }}
            QPushButton:pressed {{
                background-color: #0d0d10;
            }}
        """)

        self.btn_send_summary.setVisible(not is_gov_mode())
        if is_gov_mode():
            self.refresh_gov_stats()
        else:
            self.stats_title.setText("AKTUELLE STATISTIK")

        self.reset_button_styles()

    def get_next_number(self, cat):
        return self.next_numbers.get(cat, 1)

    def update_button_labels(self, recommendation=None):
        hud = CONFIG.get("hud", {})
        scale = float(hud.get("scale", 1.0))
        dot_sz = max(8, int(10 * scale))

        if is_gov_mode():
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            acts = gov_cfg.get("activities", list(GOV_DEFAULT_ACTIVITIES))
            st = self.gov_store.load()

            self.btn_inhaftierung.setIcon(create_dot_icon("#4bd4a3", dot_sz))
            self.btn_inhaftierung.setIconSize(QSize(dot_sz, dot_sz))
            self.btn_global.setIcon(create_dot_icon("#ef4444", dot_sz))
            self.btn_global.setIconSize(QSize(dot_sz, dot_sz))

            act_btns = [self.btn_local, self.btn_event, self.btn_shoprob, self.btn_fz, self.btn_streifenpartner]
            for idx, btn in enumerate(act_btns):
                col = GOV_ACTIVITY_COLORS[idx] if idx < len(GOV_ACTIVITY_COLORS) else "#a1a1aa"
                name = acts[idx] if idx < len(acts) else f"Aktivität {idx + 1}"
                btn.setIcon(create_dot_icon(col, dot_sz))
                btn.setIconSize(QSize(dot_sz, dot_sz))
                btn.setText(f" [{idx + 3}] {name}")

            self.btn_inhaftierung.setText(" [1] START (Schicht)")
            self.btn_global.setText(" [2] ENDE (Schicht)")
            if not st.get("active"):
                self.status_label.setText("Schicht starten? Drücke [1] START für Dienstbeginn.")
                self.status_label.setVisible(True)
                self.highlight_button(self.btn_inhaftierung, "#4bd4a3", "#122019")
            else:
                self.status_label.setText(f"Schicht aktiv seit {st.get('start_time_str', '-')} – [3]–[7] Aktivität oder [2] ENDE")
                self.status_label.setVisible(True)
                self.highlight_button(self.btn_global, "#ef4444", "#241215")
            return

        inh_num = self.get_next_number("Inhaftierung")
        gl_num = self.get_next_number("Global")
        lo_num = self.get_next_number("Local")
        ev_num = self.get_next_number("Event")
        sh_num = self.get_next_number("Shoprob")
        fz_num = self.get_next_number("FZ Raid")
        sp_num = self.get_next_number("Streifenpartner")

        self.btn_inhaftierung.setIcon(create_dot_icon("#4bd4a3", dot_sz))
        self.btn_inhaftierung.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_global.setIcon(create_dot_icon("#ef4444", dot_sz))
        self.btn_global.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_local.setIcon(create_dot_icon("#5ea2ef", dot_sz))
        self.btn_local.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_event.setIcon(create_dot_icon("#a87ffb", dot_sz))
        self.btn_event.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_shoprob.setIcon(create_dot_icon("#f7bd2e", dot_sz))
        self.btn_shoprob.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_fz.setIcon(create_dot_icon("#2dd4bf", dot_sz))
        self.btn_fz.setIconSize(QSize(dot_sz, dot_sz))
        self.btn_streifenpartner.setIcon(create_dot_icon("#ec5ba3", dot_sz))
        self.btn_streifenpartner.setIconSize(QSize(dot_sz, dot_sz))

        self.btn_inhaftierung.setText(f" [1] {inh_num}. Inhaftierung")
        self.btn_global.setText(f" [2] {gl_num}. Global")
        self.btn_local.setText(f" [3] {lo_num}. Local")

        if self.pending_two_shot and self.pending_two_shot.get("type") == "Event":
            self.status_label.setText("Event: Foto 1 aktiv. Das hier als Foto 2 senden?")
            self.status_label.setVisible(True)
            self.btn_event.setText(f" [4] {ev_num}. Event (2/2)")
            self.highlight_button(self.btn_event, "#a87ffb", "#1c1428")
        else:
            self.btn_event.setText(f" [4] {ev_num}. Event (1/2)")

        if self.pending_two_shot and self.pending_two_shot.get("type") == "Ammu-Rob":
            self.status_label.setText("Shoprob: Foto 1 aktiv. Das hier als Foto 2 senden?")
            self.status_label.setVisible(True)
            self.btn_shoprob.setText(f" [5] {sh_num}. Shoprob (2/2)")
            self.highlight_button(self.btn_shoprob, "#f7bd2e", "#261a10")
        else:
            self.btn_shoprob.setText(f" [5] {sh_num}. Shoprob (1/2)")

        if self.pending_two_shot and self.pending_two_shot.get("type") == "FZ Raid":
            self.status_label.setText("FZ-Raid: Foto 1 aktiv. Das hier als Foto 2 senden?")
            self.status_label.setVisible(True)
            self.btn_fz.setText(f" [6] {fz_num}. FZ-Raid (2/2)")
            self.highlight_button(self.btn_fz, "#2dd4bf", "#102320")
        else:
            self.btn_fz.setText(f" [6] {fz_num}. FZ-Raid (1/2)")

        self.btn_streifenpartner.setText(f" [7] {sp_num}. Streifenpartner")

        if not self.pending_two_shot:
            self.status_label.setVisible(False)
            if recommendation == "inhaftierung":
                self.highlight_button(self.btn_inhaftierung, "#4bd4a3", "#122019")
                self.btn_inhaftierung.setText(f" [1] {inh_num}. Inhaftierung")
            elif recommendation == "global":
                self.highlight_button(self.btn_global, "#ef4444", "#241215")
                self.btn_global.setText(f" [2] {gl_num}. Global")
            elif recommendation == "local":
                self.highlight_button(self.btn_local, "#5ea2ef", "#121a28")
                self.btn_local.setText(f" [3] {lo_num}. Local")

    def update_stats_ui(self, counts):
        if is_gov_mode():
            self.refresh_gov_stats()
            return
        if counts:
            if 'next_numbers' in counts and isinstance(counts['next_numbers'], dict):
                self.next_numbers.update(counts['next_numbers'])
                self.update_button_labels()
            gl = f"<b>{counts.get('GL/LO', 0)}</b>/3"
            sh = f"<b>{counts.get('Shoprob etc.', 0)}</b>/3"
            ev = f"<b>{counts.get('Events', 0)}</b>/5"
            fz = f"<b>{counts.get('FZ-Raid', 0)}</b>/1"
            inh = f"<b>{counts.get('Inhaftierungen', 0)}</b>/7"
            part = f"<b>{counts.get('Streifenpartner', 0)}</b>/2"
            self.stats_line1.setText(f"GL/LO: {gl}  •  Shop: {sh}  •  Events: {ev}")
            self.stats_line2.setText(f"FZ: {fz}  •  Inh: {inh}  •  Partner: {part}")
            
            # Aktualisiere KW-Pill im Header
            badge_text = str(CONFIG.get("user_badge", "317108"))
            kw_val = _cached_thread_info.get("kw", -1)
            hud = CONFIG.get("hud", {})
            font_size = int(hud.get("font_size", 11))
            kw_pill = f" <span style='background: #151d28; color: #5ea2ef; border: 1px solid #1e2c3f; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.82)}px; font-weight: 700;'>KW {kw_val}</span>" if kw_val > 0 else ""
            self.header_label.setText(
                f"<span style='font-size: {int(font_size * 1.15)}px; font-weight: 800; color: #ffffff;'>LSPD</span> "
                f"<span style='font-size: {int(font_size * 1.05)}px; font-weight: 600; color: #71717a;'>Log Assistent</span> "
                f"<span style='background: #181820; color: #a1a1aa; border: 1px solid #282835; border-radius: 6px; padding: 2px 7px; font-size: {int(font_size * 0.82)}px; font-weight: 600;'>#{badge_text}</span>"
                f"{kw_pill}"
            )
            log(f"[UI] Stats: GL/LO={gl}, Shop={sh}, Ev={ev}, FZ={fz}, Inh={inh}, Partner={part} | KW={kw_val}")

    def display_screenshot(self, screenshot_path, recommendation=None):
        log(f"[UI] display_screenshot: {screenshot_path}")
        self.current_screenshot = screenshot_path
        self.pending_two_shot = self.load_pending_state()
        
        pix = QPixmap(screenshot_path)
        if not pix.isNull():
            hud = CONFIG.get("hud", {})
            scale = float(hud.get("scale", 1.0))
            thumb_w = int(350 * scale)
            thumb_h = int(155 * scale)
            scaled = pix.scaled(thumb_w, thumb_h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self.thumb_label.setPixmap(scaled)

        self.reset_button_styles()
        self.update_button_labels(recommendation)

        self.notify_label.setVisible(False)
        self.apply_theme()
        self._normal_pos = self.pos()
        target_op = float(CONFIG.get("hud", {}).get("opacity", 0.96))
        WindowAnimator.animate_open(self, target_opacity=target_op, duration=190, slide_distance=14, no_activate=True)
        auto_sec = float(CONFIG.get("hud", {}).get("auto_close_sec", 25))
        if auto_sec > 0:
            self.auto_timer.start(int(auto_sec * 1000))

        try:
            hwnd = int(self.winId())
            # SWP_NOSIZE (0x0001) | SWP_NOMOVE (0x0002) | SWP_NOACTIVATE (0x0010) | SWP_SHOWWINDOW (0x0040) = 0x0053
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0053)
        except Exception as e:
            log(f"[Win32 Error] {e}")

        threading.Thread(target=self._fetch_stats_async, daemon=True).start()

    def _fetch_stats_async(self):
        if is_gov_mode():
            overlay_signal.gov_shift_updated.emit()
            return
        counts, _ = calculate_zwischenstand()
        if counts:
            overlay_signal.update_stats.emit(counts)

    def highlight_button(self, btn, border_color, bg_color=None):
        hud = CONFIG.get("hud", {})
        scale = float(hud.get("scale", 1.0))
        font_size = int(hud.get("font_size", 11))
        qss_font = format_qss_font_family(hud.get("font_family", "Inter"))
        bg = bg_color or "#18241d"
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {bg};
                color: #ffffff;
                border-radius: {int(9 * scale)}px;
                padding: {int(6 * scale)}px {int(8 * scale)}px;
                font-size: {font_size}px;
                font-weight: 700;
                border: 1.5px solid {border_color};
                text-align: left;
                font-family: {qss_font};
            }}
            QPushButton:hover {{
                background-color: {adjust_color(bg, 1.25)};
                border-color: {border_color};
            }}
        """)

    def reset_button_styles(self):
        self.btn_inhaftierung.setStyleSheet(self.btn_base_style)
        self.btn_global.setStyleSheet(self.btn_base_style)
        self.btn_local.setStyleSheet(self.btn_base_style)
        self.btn_event.setStyleSheet(self.btn_base_style)
        self.btn_shoprob.setStyleSheet(self.btn_base_style)
        self.btn_fz.setStyleSheet(self.btn_base_style)
        self.btn_streifenpartner.setStyleSheet(self.btn_base_style)
        self.update_button_labels()

    def _on_slot_action(self, slot_num):
        if getattr(self, "_is_sending", False):
            return
        if is_gov_mode():
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            acts = gov_cfg.get("activities", list(GOV_DEFAULT_ACTIVITIES))
            if slot_num == 1:
                self.handle_gov_start()
            elif slot_num == 2:
                self.handle_gov_end()
            elif 3 <= slot_num <= 7:
                idx = slot_num - 3
                act_name = acts[idx] if idx < len(acts) else f"Aktivität {idx + 1}"
                self.handle_gov_activity(act_name)
            return

        if slot_num == 1:
            self.handle_action("Inhaftierung", "Inhaftierung")
        elif slot_num == 2:
            self.handle_action("Global", "Global")
        elif slot_num == 3:
            self.handle_action("Local", "Local")
        elif slot_num == 4:
            self.handle_event_action("Event")
        elif slot_num == 5:
            self.handle_shoprob_action("Shoprob")
        elif slot_num == 6:
            self.handle_fz_action("FZ Raid")
        elif slot_num == 7:
            self.handle_action("Streifenpartner", "Streifenpartner")

    def handle_gov_start(self):
        if self._is_sending:
            return
        self._is_sending = True
        self.auto_timer.stop()
        shot = self.current_screenshot
        self.show_notification("Sende GOV START (Schichtbeginn)...")
        threading.Thread(target=self._gov_start_async, args=(shot,), daemon=True).start()

    def _gov_start_async(self, screenshot_path):
        try:
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            now_dt = datetime.datetime.now()
            date_str = now_dt.strftime("%d.%m.%y")
            start_time_str = now_dt.strftime("%H:%M Uhr")
            msg_text = format_gov_start_message(
                date_str=date_str,
                start_time_str=start_time_str,
                end_time_str="-",
                duration_str="-",
                activities_str="-",
                style_cfg=CONFIG.get("log_style"),
            )

            # 1. Sicherer Lokal-Modus (0 % Bann-Risiko – Smart Strg+V Auto-Queue für Foto + Text)
            if gov_cfg.get("local_only"):
                self.gov_store.start_shift(thread_id="", start_msg_id="", now_dt=now_dt, via_webhook=False)
                steps = []
                if screenshot_path and os.path.exists(screenshot_path):
                    steps.append({
                        "kind": "image",
                        "label": "START-Foto",
                        "value": screenshot_path,
                        "hint": "In Discord 1× Strg+V drücken → Foto wird eingefügt (START-Text wechselt automatisch danach!).",
                    })
                steps.append({
                    "kind": "text",
                    "label": "START-Text",
                    "value": msg_text,
                    "hint": "Foto drin! Jetzt nochmal Strg+V → START-Text einfügen & Enter drücken.",
                })
                overlay_signal.gov_paste_queue.emit(f"GOV START ({start_time_str})", steps)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV START ({start_time_str})")
                    play_beep(1500, 100)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                overlay_signal.overlay_notify.emit(f"START bereit! In Discord 2× Strg+V (Foto → Text)", 1700)
                log(f"[GOV Local] Schicht gestartet ({start_time_str})")
                return

            file_list = [screenshot_path] if (screenshot_path and os.path.exists(screenshot_path)) else []
            wh_url = gov_cfg.get("webhook_url", "")

            # 2. Offizieller Discord Webhook (100 % bannfrei)
            if is_valid_discord_webhook_url(wh_url):
                thread_opt = extract_thread_id(gov_cfg.get("thread_id", ""))
                success, resp = send_via_discord_webhook(wh_url, msg_text, file_list, thread_id=thread_opt)
                via_wh = True
                used_tid = thread_opt
            else:
                token = get_discord_token()
                if not token:
                    overlay_signal.overlay_notify.emit("Kein Discord Token / Webhook gefunden.", 2600)
                    return
                used_tid = get_active_thread_id(token, org_mode="GOV")
                if not used_tid:
                    overlay_signal.overlay_notify.emit("Kein GOV-Logbuch eingestellt! (Einstellungen → Dienst & Discord)", 3200)
                    return
                success, resp = send_to_discord(token, used_tid, msg_text, file_list)
                via_wh = False

            if success:
                msg_id = extract_discord_message_id(resp)
                self.gov_store.start_shift(thread_id=used_tid, start_msg_id=msg_id, now_dt=now_dt, via_webhook=via_wh)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV START ({start_time_str})")
                except Exception:
                    pass
                try:
                    play_beep(1500, 100)
                    play_beep(1900, 150)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                overlay_signal.overlay_notify.emit(f"START gepostet ({start_time_str}) – Schicht aktiv!", 1700)
                log(f"[GOV] Schicht gestartet: msg_id={msg_id}, thread={used_tid}, webhook={via_wh}, start={start_time_str}")
            else:
                log(f"[GOV Start Error] {resp}")
                overlay_signal.overlay_notify.emit(format_discord_error_short(resp, "Fehler beim Senden von START."), 3200)
        finally:
            self._is_sending = False

    def handle_gov_activity(self, activity_name):
        if self._is_sending:
            return
        self._is_sending = True
        self.auto_timer.stop()
        shot = self.current_screenshot
        self.show_notification(f"Sende GOV Aktivität '{activity_name}'...")
        threading.Thread(target=self._gov_activity_async, args=(activity_name, shot), daemon=True).start()

    def _gov_activity_async(self, activity_name, screenshot_path):
        try:
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            msg_text = format_gov_activity_message(activity_name, CONFIG.get("log_style"))

            if gov_cfg.get("local_only"):
                self.gov_store.add_activity(activity_name, msg_id="")
                steps = []
                if screenshot_path and os.path.exists(screenshot_path):
                    steps.append({
                        "kind": "image",
                        "label": "Foto",
                        "value": screenshot_path,
                        "hint": f"In Discord 1× Strg+V drücken → Foto einfügen ('{activity_name}' folgt automatisch!).",
                    })
                steps.append({
                    "kind": "text",
                    "label": activity_name,
                    "value": msg_text,
                    "hint": f"Foto drin! Jetzt nochmal Strg+V → '{activity_name}' einfügen & Enter drücken.",
                })
                overlay_signal.gov_paste_queue.emit(f"GOV Aktivität: {activity_name}", steps)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV: {activity_name}")
                    play_beep(1400, 90)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                overlay_signal.overlay_notify.emit(f"'{activity_name}' bereit! In Discord 2× Strg+V (Foto → Text)", 1600)
                log(f"[GOV Local] Aktivität erfasst: {activity_name}")
                return

            file_list = [screenshot_path] if (screenshot_path and os.path.exists(screenshot_path)) else []
            wh_url = gov_cfg.get("webhook_url", "")

            if is_valid_discord_webhook_url(wh_url):
                thread_opt = extract_thread_id(gov_cfg.get("thread_id", ""))
                success, resp = send_via_discord_webhook(wh_url, msg_text, file_list, thread_id=thread_opt)
            else:
                token = get_discord_token()
                if not token:
                    overlay_signal.overlay_notify.emit("Kein Discord Token / Webhook gefunden.", 2600)
                    return
                thread_id = get_active_thread_id(token, org_mode="GOV")
                if not thread_id:
                    overlay_signal.overlay_notify.emit("Kein GOV-Logbuch eingestellt!", 3000)
                    return
                success, resp = send_to_discord(token, thread_id, msg_text, file_list)

            if success:
                msg_id = extract_discord_message_id(resp)
                self.gov_store.add_activity(activity_name, msg_id=msg_id)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV: {activity_name}")
                except Exception:
                    pass
                try:
                    play_beep(1400, 90)
                    play_beep(1800, 120)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                overlay_signal.overlay_notify.emit(f"'{activity_name}' gepostet!", 1500)
                log(f"[GOV] Aktivität gepostet: {activity_name} (msg_id={msg_id})")
            else:
                log(f"[GOV Activity Error] {resp}")
                overlay_signal.overlay_notify.emit(format_discord_error_short(resp, f"Fehler beim Senden von {activity_name}."), 3200)
        finally:
            self._is_sending = False

    def handle_gov_end(self):
        if self._is_sending:
            return
        self._is_sending = True
        self.auto_timer.stop()
        shot = self.current_screenshot
        self.show_notification("Beende Schicht: Bearbeite START & sende ENDE...")
        threading.Thread(target=self._gov_end_async, args=(shot,), daemon=True).start()

    def _gov_end_async(self, screenshot_path):
        try:
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            st = self.gov_store.load()
            end_dt = datetime.datetime.now()
            end_time_str = end_dt.strftime("%H:%M Uhr")

            duration_str = "-"
            updated_start = ""
            summary_short = end_time_str

            if st.get("active"):
                start_epoch = float(st.get("start_epoch") or end_dt.timestamp())
                duration_str = format_gov_duration(max(0.0, end_dt.timestamp() - start_epoch))
                acts_str = format_gov_activities(st.get("activities", []))
                updated_start = format_gov_start_message(
                    date_str=st.get("date_str") or end_dt.strftime("%d.%m.%y"),
                    start_time_str=st.get("start_time_str") or end_time_str,
                    end_time_str=end_time_str,
                    duration_str=duration_str,
                    activities_str=acts_str,
                    style_cfg=CONFIG.get("log_style"),
                )
                summary_short = f"{st.get('start_time_str', '').replace(' Uhr', '')}–{end_time_str} ({duration_str})"

            if gov_cfg.get("local_only"):
                end_heading = format_gov_end_message(CONFIG.get("log_style"))
                steps = []
                if screenshot_path and os.path.exists(screenshot_path):
                    steps.append({
                        "kind": "image",
                        "label": "ENDE-Foto",
                        "value": screenshot_path,
                        "hint": "Schritt 1: In Discord 1× Strg+V → ENDE-Foto einfügen!",
                    })
                steps.append({
                    "kind": "text",
                    "label": "ENDE-Titel",
                    "value": end_heading,
                    "hint": "Schritt 2: Nochmal Strg+V → 'ENDE' einfügen & Enter drücken!",
                })
                if updated_start:
                    steps.append({
                        "kind": "text",
                        "label": "START-Edit",
                        "value": updated_start,
                        "hint": f"Schritt 3 ({duration_str}): Ersten START-Post bearbeiten → Strg+A, Strg+V & Enter!",
                    })
                overlay_signal.gov_paste_queue.emit(f"GOV ENDE ({duration_str})", steps)
                self.gov_store.end_shift(end_msg_id="", summary_text=summary_short)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV ENDE ({end_time_str}, {duration_str})")
                    play_beep(1500, 100)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                overlay_signal.overlay_notify.emit(f"ENDE ({duration_str}) bereit! Foto → ENDE → START-Edit", 2000)
                log(f"[GOV Local] Schicht beendet ({duration_str})")
                return

            file_list = [screenshot_path] if (screenshot_path and os.path.exists(screenshot_path)) else []
            end_msg = format_gov_end_message(CONFIG.get("log_style"))
            wh_url = gov_cfg.get("webhook_url", "")
            edited_ok = False

            if is_valid_discord_webhook_url(wh_url):
                thread_opt = extract_thread_id(gov_cfg.get("thread_id", ""))
                if st.get("active") and st.get("start_msg_id") and updated_start:
                    edit_thread = st.get("thread_id") or thread_opt
                    edited_ok, edit_err = edit_via_discord_webhook(wh_url, st["start_msg_id"], updated_start, thread_id=edit_thread)
                    if not edited_ok:
                        log(f"[GOV Webhook Edit START Warning] {edit_err}")
                success, resp = send_via_discord_webhook(wh_url, end_msg, file_list, thread_id=thread_opt)
            else:
                token = get_discord_token()
                if not token:
                    overlay_signal.overlay_notify.emit("Kein Discord Token / Webhook gefunden.", 2600)
                    return
                thread_id = get_active_thread_id(token, org_mode="GOV")
                if not thread_id:
                    overlay_signal.overlay_notify.emit("Kein GOV-Logbuch eingestellt!", 3000)
                    return
                if st.get("active") and st.get("start_msg_id") and updated_start:
                    edit_thread = st.get("thread_id") or thread_id
                    edited_ok, edit_err = edit_discord_message(token, edit_thread, st["start_msg_id"], updated_start)
                    if not edited_ok:
                        log(f"[GOV Edit START Warning] {edit_err}")
                success, resp = send_to_discord(token, thread_id, end_msg, file_list)

            if success:
                end_msg_id = extract_discord_message_id(resp)
                self.gov_store.end_shift(end_msg_id=end_msg_id, summary_text=summary_short)
                try:
                    overlay_signal.bodycam_log_marker.emit(f"GOV ENDE ({end_time_str}, {duration_str})")
                except Exception:
                    pass
                try:
                    play_beep(1500, 100)
                    play_beep(2000, 160)
                except Exception:
                    pass
                overlay_signal.gov_shift_updated.emit()
                if edited_ok:
                    overlay_signal.overlay_notify.emit(f"ENDE gepostet & START aktualisiert ({duration_str})!", 2100)
                elif st.get("active"):
                    overlay_signal.overlay_notify.emit("ENDE gepostet (START-Post konnte nicht bearbeitet werden).", 2600)
                else:
                    overlay_signal.overlay_notify.emit("ENDE gepostet (keine aktive START-Nachricht gefunden).", 2300)
                log(f"[GOV] Schicht beendet: end_msg_id={end_msg_id}, edited_start={edited_ok}, duration={duration_str}")
            else:
                log(f"[GOV End Error] {resp}")
                overlay_signal.overlay_notify.emit(format_discord_error_short(resp, "Fehler beim Senden von ENDE."), 3200)
        finally:
            self._is_sending = False

    def handle_overlay_notify(self, text, close_ms=0):
        self.show_notification(text)
        if close_ms and close_ms > 0:
            QTimer.singleShot(int(close_ms), self.close_overlay)

    def handle_action(self, cat_key, base_title):
        num = self.get_next_number(cat_key)
        send_title = format_log_title_for_discord(cat_key, base_title, num)
        self.auto_timer.stop()
        self.show_notification(f"Sende {send_title}...")
        threading.Thread(target=self._send_async, args=(cat_key, send_title, [self.current_screenshot]), daemon=True).start()

    def handle_event_action(self, base_title="Event"):
        self.auto_timer.stop()
        num = self.get_next_number("Event")
        send_title = format_log_title_for_discord("Event", base_title, num)
        if self.pending_two_shot and self.pending_two_shot.get("type") == "Event":
            p1 = self.pending_two_shot.get("path")
            p2 = self.current_screenshot
            self.clear_pending_state()
            self.show_notification(f"Sende {send_title} (2 Fotos)...")
            threading.Thread(target=self._send_async, args=("Event", send_title, [p1, p2]), daemon=True).start()
        else:
            self.save_pending_state({"type": "Event", "path": self.current_screenshot, "time": time.time()})
            self.show_notification(f"{num}. Event (Foto 1/2) gespeichert. Warte auf Foto 2.")
            try:
                play_beep(900, 80)
                play_beep(1300, 80)
            except Exception:
                pass
            QTimer.singleShot(1800, self.close_overlay)

    def handle_shoprob_action(self, base_title="Shoprob"):
        self.auto_timer.stop()
        num = self.get_next_number("Shoprob")
        send_title = format_log_title_for_discord("Shoprob", base_title, num)
        if self.pending_two_shot and self.pending_two_shot.get("type") == "Ammu-Rob":
            p1 = self.pending_two_shot.get("path")
            p2 = self.current_screenshot
            self.clear_pending_state()
            self.show_notification(f"Sende {send_title} (2 Fotos)...")
            threading.Thread(target=self._send_async, args=("Shoprob", send_title, [p1, p2]), daemon=True).start()
        else:
            self.save_pending_state({"type": "Ammu-Rob", "path": self.current_screenshot, "time": time.time()})
            self.show_notification(f"{num}. Shoprob (Foto 1/2) gespeichert. Warte auf Foto 2.")
            try:
                play_beep(900, 80)
                play_beep(1300, 80)
            except Exception:
                pass
            QTimer.singleShot(1800, self.close_overlay)

    def handle_fz_action(self, base_title="FZ-Raid"):
        self.auto_timer.stop()
        num = self.get_next_number("FZ Raid")
        send_title = format_log_title_for_discord("FZ Raid", base_title, num)
        if self.pending_two_shot and self.pending_two_shot.get("type") == "FZ Raid":
            p1 = self.pending_two_shot.get("path")
            p2 = self.current_screenshot
            self.clear_pending_state()
            self.show_notification(f"Sende {send_title} (2 Fotos)...")
            threading.Thread(target=self._send_async, args=("FZ Raid", send_title, [p1, p2]), daemon=True).start()
        else:
            self.save_pending_state({"type": "FZ Raid", "path": self.current_screenshot, "time": time.time()})
            self.show_notification(f"{num}. FZ-Raid (Foto 1/2) gespeichert. Warte auf Foto 2.")
            try:
                play_beep(900, 80)
                play_beep(1300, 80)
            except Exception:
                pass
            QTimer.singleShot(1800, self.close_overlay)

    def handle_delete_last_log(self):
        self.auto_timer.stop()
        self.show_notification("Suche & lösche letzten Log aus Discord...")
        threading.Thread(target=self._delete_last_log_async, daemon=True).start()

    def _delete_last_log_async(self):
        if is_gov_mode():
            gov_cfg = merge_gov_config(CONFIG.get("gov"))
            wh_url = gov_cfg.get("webhook_url", "")
            st = self.gov_store.load()
            if gov_cfg.get("local_only"):
                if st.get("active") and st.get("activities"):
                    removed = st["activities"].pop()
                    self.gov_store.save(st)
                    overlay_signal.gov_shift_updated.emit()
                    overlay_signal.overlay_notify.emit(f"Lokale Aktivität '{removed.get('name', '')}' entfernt.", 2000)
                elif st.get("active"):
                    self.gov_store.reset_shift()
                    overlay_signal.gov_shift_updated.emit()
                    overlay_signal.overlay_notify.emit("Lokale GOV-Schicht zurückgesetzt.", 2000)
                else:
                    overlay_signal.overlay_notify.emit("Kein lokaler GOV-Eintrag vorhanden.", 2000)
                return
            if is_valid_discord_webhook_url(wh_url) and st.get("last_msg_id"):
                tid_opt = st.get("thread_id") or extract_thread_id(gov_cfg.get("thread_id", ""))
                ok_d, err_d = delete_via_discord_webhook(wh_url, st["last_msg_id"], thread_id=tid_opt)
                if ok_d:
                    title_old = st.get("last_msg_title") or "Webhook-Log"
                    sync_note = self.gov_store.remove_by_message_id(st["last_msg_id"])
                    overlay_signal.gov_shift_updated.emit()
                    try:
                        play_beep(1200, 80)
                        play_beep(700, 120)
                    except Exception:
                        pass
                    extra = f" ({sync_note})" if sync_note else ""
                    overlay_signal.overlay_notify.emit(f"'{title_old}' gelöscht{extra}.", 2200)
                else:
                    log(f"[GOV Webhook Delete Error] {err_d}")
                    overlay_signal.overlay_notify.emit(format_discord_error_short(err_d, "Fehler beim Löschen."), 2800)
                return

        success, info, deleted_id = delete_last_discord_log(return_msg_id=True)
        if success:
            extra_sync = ""
            if is_gov_mode() and deleted_id:
                sync_note = self.gov_store.remove_by_message_id(deleted_id)
                if sync_note:
                    extra_sync = f" ({sync_note})"
                overlay_signal.gov_shift_updated.emit()
            try:
                play_beep(1200, 80)
                play_beep(700, 120)
            except Exception:
                pass
            clean_title = info.replace('*', '').replace('_', '').replace('~', '').strip().splitlines()[0] if info else "Log"
            overlay_signal.overlay_notify.emit(f"'{clean_title}' gelöscht{extra_sync}.", 2200)
            threading.Thread(target=self._fetch_stats_async, daemon=True).start()
        else:
            log(f"[Delete Log Error] {info}")
            overlay_signal.overlay_notify.emit(format_discord_error_short(info, f"Fehler: {info}"), 2800)

    def handle_send_summary(self):
        self.auto_timer.stop()
        self.show_notification("Berechne & sende Zwischenstand...")
        threading.Thread(target=self._send_summary_async, daemon=True).start()

    def _send_summary_async(self):
        token = get_discord_token()
        if not token:
            self.show_notification("Kein Discord Token gefunden.")
            QTimer.singleShot(2500, self.close_overlay)
            return

        thread_id = get_active_thread_id(token)
        if not thread_id:
            self.show_notification("Forum-Thread nicht gefunden.")
            QTimer.singleShot(2500, self.close_overlay)
            return

        counts, formatted = calculate_zwischenstand(token, thread_id)
        if not counts or not formatted:
            self.show_notification("Fehler beim Zählen.")
            QTimer.singleShot(2500, self.close_overlay)
            return

        success, resp = send_to_discord(token, thread_id, formatted, [])
        if success:
            try:
                play_beep(1400, 100)
                play_beep(1800, 150)
            except Exception:
                pass
            self.show_notification("Zwischenstand in Discord gepostet.")
            overlay_signal.update_stats.emit(counts)
            QTimer.singleShot(1800, self.close_overlay)
        else:
            log(f"[Summary Send Error] {resp}")
            self.show_notification("Sende-Fehler aufgetreten.")
            QTimer.singleShot(2500, self.close_overlay)

    def _send_async(self, cat_key, title, file_paths):
        token = get_discord_token()
        if not token:
            self.show_notification("Kein Discord Token gefunden.")
            QTimer.singleShot(2500, self.close_overlay)
            return

        thread_id = get_active_thread_id(token)
        if not thread_id:
            self.show_notification("Forum-Thread nicht gefunden.")
            QTimer.singleShot(2500, self.close_overlay)
            return

        success, resp = send_to_discord(token, thread_id, title, file_paths)
        if success:
            try:
                clean_marker = title.replace('*', '').replace('_', '').replace('~', '').strip()
                overlay_signal.bodycam_log_marker.emit(clean_marker)
            except Exception:
                pass
            if cat_key in self.next_numbers:
                self.next_numbers[cat_key] += 1
                if "counter_overrides" in CONFIG and isinstance(CONFIG["counter_overrides"], dict):
                    if cat_key in CONFIG["counter_overrides"]:
                        CONFIG["counter_overrides"][cat_key] = self.next_numbers[cat_key]
                        save_config(CONFIG)
                self.update_button_labels()
            try:
                play_beep(1500, 100)
                play_beep(1900, 150)
            except Exception:
                pass
            clean_display = title.replace('*', '').replace('_', '').strip()
            self.show_notification(f"{clean_display} gepostet.")
            threading.Thread(target=self._fetch_stats_async, daemon=True).start()
            QTimer.singleShot(1500, self.close_overlay)
        else:
            log(f"[Upload Error] {resp}")
            overlay_signal.overlay_notify.emit(format_discord_error_short(resp, "Fehler beim Senden."), 3000)

    def show_notification(self, text):
        self.notify_label.setText(text)
        self.notify_label.setVisible(True)

    def close_overlay(self):
        self.auto_timer.stop()
        WindowAnimator.animate_close(self, on_finished=self.hide, duration=140, slide_distance=10)

    def on_hotkey_pressed(self, key_char):
        if key_char == "esc":
            closed = False
            if self.isVisible():
                self.close_overlay()
                closed = True
            if hasattr(self, 'calc_overlay') and hasattr(self.calc_overlay, 'floating_prompter'):
                if self.calc_overlay.floating_prompter.isVisible():
                    self.calc_overlay.floating_prompter.animate_close()
                    closed = True
            if closed:
                log("[Hotkey] ESC -> Overlay / Prompter geschlossen")
            return

        if not self.isVisible():
            return
        log(f"[Hotkey] Taste gedrückt: {key_char}")
        if key_char in ("1", "2", "3", "4", "5", "6", "7"):
            self._on_slot_action(int(key_char))
        elif key_char in ("8", "z", "Z"):
            if not is_gov_mode():
                self.handle_send_summary()
        elif key_char in ("9", "del", "delete", "entf"):
            self.handle_delete_last_log()

def watch_medal_folder():
    seen_files = set()
    current_watch_dir = CONFIG.get("watch_dir") or get_default_watch_dir()
    if os.path.exists(current_watch_dir):
        seen_files = set(os.listdir(current_watch_dir))

    log(f"[Watcher] Überwache: {current_watch_dir} ({len(seen_files)} Dateien vorhanden)")

    while True:
        try:
            time.sleep(0.5)
            watch_path = CONFIG.get("watch_dir") or get_default_watch_dir()
            if not os.path.exists(watch_path):
                time.sleep(2.0)
                continue
            current_files = set(os.listdir(watch_path))
            new_files = current_files - seen_files
            for fname in new_files:
                if fname.lower().endswith((".png", ".jpg", ".jpeg")):
                    full_path = os.path.join(watch_path, fname)
                    time.sleep(0.3)
                    log(f"[Watcher] Neuer Screenshot: {fname}")
                    rec = None if is_gov_mode() else analyze_image_recommendation(full_path)
                    log(f"[Watcher] Empfehlung: {rec}")
                    overlay_signal.show_overlay.emit(full_path, rec or "")
            seen_files = current_files
        except Exception as e:
            log(f"[Watcher Exception] {e}")

def midnight_summary_scheduler():
    log("[Midnight Scheduler] Aktiviert für 00:00 Uhr.")
    while True:
        try:
            if is_gov_mode():
                time.sleep(60)
                continue
            now = datetime.datetime.now()
            today_str = now.strftime("%Y-%m-%d")

            last_sent = None
            if os.path.exists(MIDNIGHT_STATE_FILE):
                try:
                    with open(MIDNIGHT_STATE_FILE, "r") as f:
                        last_sent = json.load(f).get("last_sent")
                except Exception:
                    pass

            if now.hour == 0 and now.minute in [0, 1] and last_sent != today_str:
                log(f"[Midnight Scheduler] 00:00 Uhr! Sende Zusammenfassung...")
                token = get_discord_token()
                if token:
                    thread_id = get_active_thread_id(token)
                    if thread_id:
                        counts, formatted = calculate_zwischenstand(token, thread_id)
                        if counts and formatted:
                            success, resp = send_to_discord(token, thread_id, formatted, [])
                            if success:
                                log(f"[Midnight Scheduler] Gesendet:\n{formatted}")
                                try:
                                    with open(MIDNIGHT_STATE_FILE, "w") as f:
                                        json.dump({"last_sent": today_str, "time": str(now)}, f)
                                except Exception:
                                    pass
                            else:
                                log(f"[Midnight Scheduler] Sende-Fehler: {resp}")
            time.sleep(30)
        except Exception as e:
            log(f"[Midnight Scheduler Exception] {e}")
            time.sleep(60)

def start_keyboard_listener():
    tracker = HotkeyTracker()

    def on_press(key):
        try:
            # 1. Bodycam-Hotkeys prüfen (sofern aktiviert & Settings-Dialog nicht offen)
            if not _BODYCAM_HOTKEYS_PAUSED:
                bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
                if bcfg.get("enabled", True):
                    all_bc_bindings = dict(bcfg.get("hotkeys", {}))
                    rec_hk = bcfg.get("record_hotkey", "").strip()
                    if rec_hk:
                        all_bc_bindings["_record_hotkey"] = rec_hk
                    matched_bc = tracker.on_press(key, all_bc_bindings)
                    if matched_bc == "_record_hotkey":
                        if not bcfg.get("only_when_gta_running", True) or is_gta_game_running():
                            overlay_signal.bodycam_record_hotkey_toggled.emit()
                        # Nicht returnen falls andere Listener die Taste brauchen – Medal bekommt sie sowieso!
                        return
                    elif matched_bc == "open_gallery":
                        log("[Keyboard] Bodycam-Galerie Hotkey erkannt")
                        overlay_signal.toggle_bodycam_gallery.emit()
                        return
                    elif matched_bc in BODYCAM_ACTIONS:
                        if bcfg.get("only_when_gta_running", True) and not is_gta_game_running():
                            log(f"[Keyboard] Bodycam-Hotkey '{matched_bc}' ignoriert (GrandRP / GTA V läuft nicht)")
                            return
                        log(f"[Keyboard] Bodycam-Hotkey erkannt -> {matched_bc}")
                        overlay_signal.trigger_bodycam.emit(matched_bc, False)
                        return
                else:
                    tracker.on_press(key, {})
            else:
                tracker.on_press(key, {})

            # 1b. Passiver Strg+V-Listener für die Smart GOV Lokal-Paste-Queue
            try:
                is_ctrl_v = (
                    (getattr(key, 'char', None) == '\x16')
                    or (getattr(key, 'vk', None) == 0x56 and 'ctrl' in tracker.active_mods)
                )
                if is_ctrl_v:
                    overlay_signal.user_ctrl_v_pressed.emit()
            except Exception:
                pass

            # 2. Bestehende Overlay-/F10-/F12-Hotkeys
            if hasattr(key, 'char') and key.char and not tracker.active_mods:
                c = key.char.lower()
                if c in ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'z']:
                    overlay_signal.key_pressed.emit(c)
            elif key == keyboard.Key.esc:
                overlay_signal.key_pressed.emit("esc")
            elif key in (keyboard.Key.delete, getattr(keyboard.Key, 'delete', None)) and not tracker.active_mods:
                overlay_signal.key_pressed.emit("del")
            elif key == keyboard.Key.f10 or str(key) == 'Key.f10' or getattr(key, 'name', '') == 'f10':
                if not tracker.active_mods and not is_gov_mode():
                    log("[Keyboard] F10 Taste erkannt -> Toggle Teleprompter HUD")
                    overlay_signal.toggle_prompter.emit()
            elif key == keyboard.Key.f12 or str(key) == 'Key.f12' or getattr(key, 'name', '') == 'f12':
                if not tracker.active_mods:
                    log("[Keyboard] F12 Taste erkannt -> Toggle Rechner")
                    overlay_signal.toggle_calculator.emit()
        except Exception:
            pass

    def on_release(key):
        try:
            tracker.on_release(key)
        except Exception:
            pass

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.daemon = True
    listener.start()

def create_tray_icon():
    colors = get_theme_colors()
    pix = QPixmap(64, 64)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    gov = is_gov_mode()
    p.setBrush(QColor("#0f2e23" if gov else colors['accent']))
    p.setPen(QColor("#4bd4a3" if gov else colors['border']))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setFont(QFont("Inter", 18 if gov else 24, QFont.Bold))
    p.setPen(QColor("#ffffff"))
    p.drawText(pix.rect(), int(Qt.AlignCenter), "GOV" if gov else "PD")
    p.end()
    return QIcon(pix)

def main():
    log(f"[Main] Starte QApplication (v{CURRENT_VERSION})...")
    app = QApplication(sys.argv)
    init_custom_fonts(app)
    app.setQuitOnLastWindowClosed(False)

    global CONFIG
    CONFIG = load_config()

    badge = str(CONFIG.get("user_badge", "")).strip()
    if not badge or badge in ["", "DEINE_REISEPASSNUMMER", "000000"]:
        setup = SetupDialog()
        if setup.exec() != QDialog.Accepted:
            log("[Main] Setup abgebrochen, beende.")
            sys.exit(0)
        CONFIG = load_config()

    overlay = PDOverlayWindow()

    overlay_signal.show_overlay.connect(overlay.display_screenshot)
    overlay_signal.key_pressed.connect(overlay.on_hotkey_pressed)
    overlay_signal.update_stats.connect(overlay.update_stats_ui)
    overlay_signal.overlay_notify.connect(overlay.handle_overlay_notify)
    overlay_signal.gov_shift_updated.connect(overlay.refresh_gov_stats)
    overlay_signal.clipboard_copy_text.connect(lambda txt: QApplication.clipboard().setText(txt))

    bodycam_controller = BodycamController(BASE_DIR, lambda: CONFIG, logger=log, beep_fn=play_beep)
    bodycam_request_store = DiscordRequestStore(BASE_DIR)
    bodycam_toast = BodycamToastHUD()
    bodycam_rec_hud = BodycamRecHUD(bodycam_controller)
    gov_paste_hud = GovLocalPasteHUD(beep_fn=play_beep)
    overlay_signal.gov_paste_queue.connect(
        lambda title, steps: gov_paste_hud.start_queue(title, steps, font_family=CONFIG.get("hud", {}).get("font_family", "Inter"))
    )
    overlay_signal.user_ctrl_v_pressed.connect(gov_paste_hud.on_user_ctrl_v)

    # Integrierter GOVomat (100 % unveränderter Original-Code, eigener Datenordner govomat_data)
    govomat_data_dir = os.path.join(BASE_DIR, "govomat_data")
    govomat_hud = GovomatHUD(
        data_store=GovomatDataStore(govomat_data_dir),
        history_store=GovomatHistoryStore(govomat_data_dir),
    )
    govomat_signals = GovomatHotkeySignals()
    govomat_signals.toggle_requested.connect(govomat_hud.toggle_visibility)
    govomat_signals.ctrl_v_pressed.connect(govomat_hud.paste_hud.on_user_ctrl_v)
    govomat_signals.passive_key_pressed.connect(govomat_hud.handle_passive_key)
    govomat_listener = GovomatHotkeyListener(
        hotkey_getter=lambda: (govomat_hud.config.get("toggle_hotkey", "end") if CONFIG.get("govomat_hotkeys_enabled", True) else "__disabled__"),
        paste_active_getter=govomat_hud.paste_hud.is_queue_active,
        signals=govomat_signals,
        passive_active_getter=lambda: bool(CONFIG.get("govomat_hotkeys_enabled", True)) and govomat_hud.isVisible() and govomat_hud.is_passive_mode(),
    )
    govomat_listener.start()
    app.aboutToQuit.connect(govomat_listener.stop)
    app._govomat_refs = (govomat_hud, govomat_listener, govomat_signals)

    def _on_rec_hud_position_saved(x, y):
        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
        bcfg["rec_hud_position"] = "Benutzerdefiniert"
        bcfg["rec_hud_custom_x"] = int(x)
        bcfg["rec_hud_custom_y"] = int(y)
        CONFIG["bodycam"] = bcfg
        save_config(CONFIG)
        bodycam_toast.show_toast("REC-Position gespeichert", f"Aufnahme-Symbol bei ({x}, {y}) fixiert.", "#4bd4a3", 2400)

    bodycam_rec_hud.positionSaved.connect(_on_rec_hud_position_saved)

    def toggle_rec_hud_drag_mode():
        bodycam_rec_hud.set_drag_mode(not bodycam_rec_hud.is_drag_mode())

    def reset_rec_hud_position():
        if bodycam_rec_hud.is_drag_mode():
            bodycam_rec_hud.set_drag_mode(False)
        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
        bcfg["rec_hud_position"] = "Oben Links"
        bcfg["rec_hud_custom_x"] = None
        bcfg["rec_hud_custom_y"] = None
        CONFIG["bodycam"] = bcfg
        save_config(CONFIG)
        bodycam_rec_hud.refresh_state()
        bodycam_toast.show_toast("REC-Position zurückgesetzt", "Aufnahme-Symbol wieder auf Oben Links.", "#5ea2ef", 2200)

    overlay_signal.toggle_rec_hud_drag.connect(toggle_rec_hud_drag_mode)
    overlay_signal.reset_rec_hud_pos.connect(reset_rec_hud_position)

    calc_overlay = GrandCalculatorOverlay(
        CONFIG.get("calc_theme", "Grandkasten Cyberpunk"),
        bodycam_controller=bodycam_controller,
        org_mode=CONFIG.get("org_mode", "LSPD"),
        font_family=CONFIG.get("hud", {}).get("font_family", "Inter")
    )
    overlay.calc_overlay = calc_overlay
    bodycam_rec_hud.sessionAutoEnded.connect(calc_overlay.refresh_bodycam_gallery)

    def _update_pending_req_badge():
        try:
            unhandled = [r for r in bodycam_request_store.list_requests() if not r.get("handled")]
            calc_overlay.set_pending_bodycam_requests(len(unhandled))
        except Exception:
            pass

    _update_pending_req_badge()

    def poll_bodycam_requests_once(notify_new=True):
        bcfg = bodycam_controller.get_bodycam_cfg()
        ch_id = bcfg.get("request_channel_id", "").strip()
        if not ch_id:
            return []
        tok = get_discord_token()
        if not tok:
            return []
        me = get_my_discord_user(tok)
        my_id = me.get("id") if me else None
        found = poll_discord_bodycam_requests(
            token=tok,
            my_user_id=my_id,
            channel_id_raw=ch_id,
            badge=CONFIG.get("user_badge", ""),
            extra_keywords=bcfg.get("request_keywords", "")
        )
        newly_added = []
        for req in found:
            if bodycam_request_store.add_if_new(req):
                newly_added.append(req)
                if notify_new:
                    overlay_signal.bodycam_request_detected.emit(req)
        return newly_added

    def handle_bodycam_request_detected(req):
        try:
            _update_pending_req_badge()
            tc_hint = ""
            if req.get("requested_iso"):
                try:
                    rdt = datetime.datetime.fromisoformat(req["requested_iso"])
                    bcfg = bodycam_controller.get_bodycam_cfg()
                    an = analyze_bodycam_request(
                        rdt, bodycam_controller.store,
                        video_dir=bcfg.get("video_dir", ""),
                        buffer_minutes=int(bcfg.get("request_buffer_minutes", 3))
                    )
                    if an.get("rec_start_epoch"):
                        tc_hint = f" · Video {an['skip_start_tc']}–{an['clip_end_tc']}"
                except Exception:
                    pass
            play_beep(1100, 90)
            play_beep(1450, 120)
            bodycam_toast.show_toast(
                "Neue Bodycam-Anforderung erkannt!",
                f"{req.get('requested_display', '?')}{tc_hint} · Im Tab Bodycam prüfen",
                accent_color="#f7bd2e",
                duration_ms=6500
            )
            log(f"[Bodycam Request] Neue Anforderung erkannt: {req.get('title')} ({req.get('requested_display')}){tc_hint}")
        except Exception as e:
            log(f"[Bodycam Request Notify Error] {e}")

    overlay_signal.bodycam_request_detected.connect(handle_bodycam_request_detected)

    def open_bodycam_request_dialog(initial_req=None):
        dlg = BodycamRequestDialog(
            controller=bodycam_controller,
            request_store=bodycam_request_store,
            token_getter=get_discord_token,
            user_getter=get_my_discord_user,
            poll_fn=lambda: poll_bodycam_requests_once(notify_new=False),
            theme_data=calc_overlay.theme_data,
            initial_request=initial_req,
            parent=None
        )
        dlg.exec()
        _update_pending_req_badge()

    calc_overlay.openBodycamRequestsRequested.connect(lambda: open_bodycam_request_dialog(None))

    def handle_bodycam_toast(title, subtitle, color):
        try:
            bodycam_toast.show_toast(title, subtitle, accent_color=color)
        except Exception as e:
            log(f"[Bodycam Toast Error] {e}")

    overlay_signal.bodycam_toast.connect(handle_bodycam_toast)
    overlay_signal.bodycam_hide_toast.connect(lambda: bodycam_toast.hide())

    def handle_bodycam_status_changed():
        try:
            bodycam_rec_hud.refresh_state(force_probe=True)
        except Exception as e:
            log(f"[Bodycam REC HUD Error] {e}")

    overlay_signal.bodycam_status_changed.connect(handle_bodycam_status_changed)

    def handle_bodycam_record_hotkey_toggled():
        try:
            if bodycam_controller.on_user_pressed_record_hotkey():
                bodycam_rec_hud.refresh_state(force_probe=True)
                calc_overlay.refresh_bodycam_gallery()
        except Exception as e:
            log(f"[Bodycam Rec Hotkey Sync Error] {e}")

    overlay_signal.bodycam_record_hotkey_toggled.connect(handle_bodycam_record_hotkey_toggled)

    _last_inactive_warn = {"t": 0.0}

    def handle_bodycam_log_marker(label_text):
        try:
            bcfg = bodycam_controller.get_bodycam_cfg()
            st = bodycam_controller.store.get_shift_state()
            if st.get("active"):
                mk = bodycam_controller.store.add_timeline_marker(label_text, kind="log")
                if mk:
                    log(f"[Bodycam Timeline] Marker gesetzt: {mk['video_timestamp']} -> {label_text}")
                    bodycam_rec_hud.refresh_state(force_probe=True)
                    calc_overlay.refresh_bodycam_gallery()
                return

            # Schicht war noch nicht per ALT+1 gestartet -> prüfen ob Medal/OBS bereits aktiv aufnimmt!
            rec_info = detect_active_recording_status(
                bcfg.get("recorder_process", ""),
                bcfg.get("recorder_preset", ""),
                video_dir=bcfg.get("video_dir", "")
            )
            if rec_info.get("state") == "recording":
                # Aufnahme läuft bereits -> Schicht-Tracking automatisch mitlaufen lassen (kein nerviger Fehlalarm!)
                bodycam_controller.store.start_shift_session()
                bodycam_controller.store.add_timeline_marker(label_text, kind="log")
                bodycam_rec_hud.refresh_state(force_probe=True)
                calc_overlay.refresh_bodycam_gallery()
                log(f"[Bodycam Auto-Sync] Aktive Aufnahme erkannt ({rec_info.get('detail')}) -> Schicht automatisch synchronisiert.")
                return

            if bcfg.get("remind_if_inactive", True):
                now_t = time.time()
                if now_t - _last_inactive_warn["t"] > 180.0:
                    _last_inactive_warn["t"] = now_t
                    hk_start = format_hotkey_display(bcfg.get("hotkeys", {}).get("dienstbeginn", "alt+1"))
                    bodycam_rec_hud.flash_inactive_warning(7.0)
                    bodycam_toast.show_toast(
                        "Bodycam & Aufnahme noch AUS!",
                        f"Du hast gerade geloggt – starte Aufnahme & Makros mit {hk_start}.",
                        accent_color="#f7bd2e",
                        duration_ms=4500
                    )
        except Exception as e:
            log(f"[Bodycam Marker Error] {e}")

    overlay_signal.bodycam_log_marker.connect(handle_bodycam_log_marker)

    def handle_bodycam_qt_capture(path, state_box):
        try:
            scr = QApplication.primaryScreen()
            state_box["ok"] = bool(scr.grabWindow(0).save(path, "PNG")) if scr else False
        except Exception:
            state_box["ok"] = False
        finally:
            state_box["ev"].set()

    overlay_signal.bodycam_qt_capture.connect(handle_bodycam_qt_capture)

    def handle_bodycam_gallery_updated():
        try:
            calc_overlay.refresh_bodycam_gallery()
        except Exception as e:
            log(f"[Bodycam Gallery Refresh Error] {e}")

    overlay_signal.bodycam_gallery_updated.connect(handle_bodycam_gallery_updated)

    def handle_trigger_bodycam(action_key, from_ui=False):
        def _qt_grab(path):
            state_box = {"ok": False, "ev": threading.Event()}
            overlay_signal.bodycam_qt_capture.emit(path, state_box)
            state_box["ev"].wait(timeout=3.0)
            return state_box["ok"]

        bodycam_controller.trigger_action_async(
            action_key=action_key,
            from_ui=from_ui,
            on_toast=lambda t, s, c: overlay_signal.bodycam_toast.emit(t, s, c),
            on_hide_toast=lambda: overlay_signal.bodycam_hide_toast.emit(),
            on_gallery_updated=lambda: overlay_signal.bodycam_gallery_updated.emit(),
            on_status_changed=lambda: overlay_signal.bodycam_status_changed.emit(),
            qt_grab_fallback=_qt_grab
        )

    overlay_signal.trigger_bodycam.connect(handle_trigger_bodycam)
    calc_overlay.bodycamActionRequested.connect(lambda ak: handle_trigger_bodycam(ak, True))

    def toggle_bodycam_gallery():
        log("[Bodycam] toggle_bodycam_gallery getriggert")
        try:
            calc_overlay.show_bodycam_gallery(toggle=True)
        except Exception as e:
            log(f"[Bodycam Gallery Error] {e}")

    overlay_signal.toggle_bodycam_gallery.connect(toggle_bodycam_gallery)

    def toggle_calc():
        log("[Calc] toggle_calc getriggert")
        try:
            if calc_overlay.isVisible() and not getattr(calc_overlay, '_is_animating_close', False):
                if hasattr(calc_overlay, 'animate_close'):
                    calc_overlay.animate_close()
                else:
                    calc_overlay.hide()
            else:
                if hasattr(calc_overlay, 'show_calculator'):
                    calc_overlay.show_calculator()
                elif hasattr(calc_overlay, 'show_overlay'):
                    calc_overlay.show_overlay()
                else:
                    calc_overlay.show()
        except Exception as e:
            log(f"[Calc Error] {e}")

    overlay_signal.toggle_calculator.connect(toggle_calc)

    def toggle_prompter_hud():
        if is_gov_mode():
            return
        if govomat_hud.isVisible() and govomat_hud.is_passive_mode():
            return
        log("[Prompter] toggle_prompter_hud getriggert")
        try:
            if hasattr(calc_overlay, 'toggle_floating_prompter'):
                calc_overlay.toggle_floating_prompter()
        except Exception as e:
            log(f"[Prompter Error] {e}")

    overlay_signal.toggle_prompter.connect(toggle_prompter_hud)

    def sync_org_mode_and_tray():
        gov = is_gov_mode()
        font_fam = CONFIG.get("hud", {}).get("font_family", "Inter")
        try:
            f_app = QFont(font_fam, 10)
            f_app.setStyleStrategy(QFont.PreferAntialias)
            app.setFont(f_app)
        except Exception:
            pass
        try:
            calc_overlay.set_org_mode("GOV" if gov else "LSPD")
            calc_overlay.set_ui_font(font_fam)
        except Exception as e:
            log(f"[Mode Sync Calc Error] {e}")
        try:
            act_prompter.setVisible(not gov)
            act_summary.setVisible(not gov)
            act_calc.setText("Bodycam & Galerie (F12)" if gov else "Bußgeld- & TOW-Rechner (F12)")
            tray.setIcon(create_tray_icon())
            mode_name = "GOV" if gov else "LSPD"
            badge_disp = (merge_gov_config(CONFIG.get("gov")).get("user_badge") or CONFIG.get("user_badge", "")) if gov else CONFIG.get("user_badge", "")
            tray.setToolTip(f"{mode_name} Log Assistent v{CURRENT_VERSION} | Badge: [{badge_disp}]")
        except Exception:
            pass

    def reload_hud_theme():
        global _cached_thread_info
        _cached_thread_info = {"id": None, "time": 0, "badge": None, "name": "", "kw": -1, "mode": CONFIG.get("org_mode", "LSPD"), "forum": ""}
        overlay.apply_theme()
        calc_theme_name = CONFIG.get("calc_theme", "Grandkasten Cyberpunk")
        calc_overlay.update_theme(calc_theme_name)
        calc_overlay.refresh_bodycam_gallery()
        try:
            bodycam_rec_hud.refresh_state(force_probe=True)
        except Exception:
            pass
        try:
            update_tray_bodycam_labels()
        except Exception:
            pass
        sync_org_mode_and_tray()

    overlay_signal.reload_theme.connect(reload_hud_theme)

    def show_settings_dialog(initial_tab=0):
        global _BODYCAM_HOTKEYS_PAUSED
        _BODYCAM_HOTKEYS_PAUSED = True
        try:
            dlg = SetupDialog(initial_tab=initial_tab)
            accepted = (dlg.exec() == QDialog.Accepted)
        finally:
            _BODYCAM_HOTKEYS_PAUSED = False
        if accepted:
            global CONFIG
            CONFIG = load_config()
            reload_hud_theme()
            try:
                calc = locals().get('calc_overlay') or globals().get('calc_overlay')
                if calc:
                    if hasattr(calc, 'on_theme_changed_from_ui'):
                        calc.on_theme_changed_from_ui(CONFIG.get("calc_theme", "Schwarz-Grau-Weiß (Monochrome)"))
                    if hasattr(calc, 'combo_header_scale'):
                        c_sc = float(CONFIG.get("calc_scale", 0.82))
                        for i in range(calc.combo_header_scale.count()):
                            if abs(calc.combo_header_scale.itemData(i) - c_sc) < 0.03:
                                calc.combo_header_scale.setCurrentIndex(i)
                                break
                    calc.refresh_bodycam_gallery()
            except Exception as e:
                log(f"[Settings Sync Error] {e}")
            threading.Thread(target=lambda: overlay._fetch_stats_async(), daemon=True).start()

    overlay_signal.open_settings.connect(lambda: show_settings_dialog(0))
    overlay_signal.open_settings_tab.connect(show_settings_dialog)
    calc_overlay.openBodycamSettingsRequested.connect(lambda: show_settings_dialog(4))

    # Update dialog slot
    def handle_show_update(info):
        UpdateDialog(info).exec()

    overlay_signal.show_update_dialog.connect(handle_show_update)

    def handle_show_msg(title, text, mtype):
        box = QMessageBox()
        box.setWindowTitle(title)
        box.setText(text)
        colors = get_theme_colors()
        box.setStyleSheet(f"""
            QMessageBox {{
                background-color: {colors['bg']};
                color: {colors['text']};
            }}
            QLabel {{
                color: {colors['text']};
                font-size: 12px;
            }}
            QPushButton {{
                background-color: {colors['accent']};
                color: #ffffff;
                border-radius: 4px;
                padding: 6px 16px;
                font-weight: bold;
            }}
        """)
        box.setIcon(QMessageBox.Information if mtype == "info" else QMessageBox.Warning)
        box.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        box.exec()

    overlay_signal.show_msg.connect(handle_show_msg)

    # System Tray Icon
    tray = QSystemTrayIcon(create_tray_icon(), app)
    tray.setToolTip(f"LSPD Log Assistent v{CURRENT_VERSION} | Badge: [{CONFIG.get('user_badge')}]")

    colors = get_theme_colors()
    tray_menu = QMenu()
    tray_menu.setStyleSheet(f"""
        QMenu {{
            background-color: {colors['bg']};
            color: {colors['text']};
            border: 1px solid {colors['border']};
            padding: 4px;
        }}
        QMenu::item {{
            padding: 6px 20px;
            border-radius: 4px;
        }}
        QMenu::item:selected {{
            background-color: {colors['accent']};
            color: #ffffff;
        }}
    """)

    def trigger_test_overlay():
        wdir = CONFIG.get("watch_dir") or get_default_watch_dir()
        latest_file = None
        if os.path.exists(wdir):
            files = [os.path.join(wdir, f) for f in os.listdir(wdir) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
            if files:
                latest_file = max(files, key=os.path.getmtime)
        
        if not latest_file:
            dummy_path = os.path.join(BASE_DIR, "test_preview.png")
            dummy = np.zeros((720, 1280, 3), dtype=np.uint8)
            dummy[:] = (30, 20, 15)
            cv2.putText(dummy, "LSPD TEST PREVIEW", (380, 360), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
            cv2.imwrite(dummy_path, dummy)
            latest_file = dummy_path

        overlay_signal.show_overlay.emit(latest_file, "inhaftierung")

    act_test = QAction("Test-Overlay öffnen", tray_menu)
    act_test.triggered.connect(trigger_test_overlay)
    tray_menu.addAction(act_test)

    act_calc = QAction("Bußgeld- & TOW-Rechner (F12)", tray_menu)
    act_calc.triggered.connect(toggle_calc)
    tray_menu.addAction(act_calc)

    act_prompter = QAction("Teleprompter & Rechte (F10)", tray_menu)
    act_prompter.triggered.connect(toggle_prompter_hud)
    tray_menu.addAction(act_prompter)

    act_bodycam_gal = QAction("Bodycam-Galerie öffnen", tray_menu)
    act_bodycam_gal.triggered.connect(lambda: calc_overlay.show_bodycam_gallery(toggle=False))
    tray_menu.addAction(act_bodycam_gal)

    govomat_hk_disp = GOVOMAT_HOTKEY_DISPLAY.get(
        str(govomat_hud.config.get("toggle_hotkey", "end")).lower(),
        str(govomat_hud.config.get("toggle_hotkey", "end")).upper(),
    )
    act_govomat_toggle = QAction(f"GOVomat öffnen / ausblenden ({govomat_hk_disp})", tray_menu)
    act_govomat_toggle.triggered.connect(govomat_hud.toggle_visibility)
    tray_menu.addAction(act_govomat_toggle)

    def toggle_govomat_hotkeys_tray():
        new_val = not bool(CONFIG.get("govomat_hotkeys_enabled", True))
        CONFIG["govomat_hotkeys_enabled"] = new_val
        save_config(CONFIG)
        act_govomat_hotkeys.setChecked(new_val)
        bodycam_toast.show_toast(
            "GOVomat-Hotkeys",
            "Aktiviert (Ende & In-Game Tasten sind AN)" if new_val else "Deaktiviert (Ende & In-Game Tasten sind AUS)",
            "#4bd4a3" if new_val else "#ef4444",
            2400
        )

    act_govomat_hotkeys = QAction(f"GOVomat-Hotkeys aktiv ({govomat_hk_disp})", tray_menu)
    act_govomat_hotkeys.setCheckable(True)
    act_govomat_hotkeys.setChecked(bool(CONFIG.get("govomat_hotkeys_enabled", True)))
    act_govomat_hotkeys.triggered.connect(toggle_govomat_hotkeys_tray)
    tray_menu.addAction(act_govomat_hotkeys)

    def open_govomat_settings_from_tray():
        if not govomat_hud.isVisible():
            govomat_hud.show_passive_safe()
        govomat_hud.open_settings()
        hk_now = str(govomat_hud.config.get("toggle_hotkey", "end")).lower()
        hk_d = GOVOMAT_HOTKEY_DISPLAY.get(hk_now, hk_now.upper())
        act_govomat_toggle.setText(f"GOVomat öffnen / ausblenden ({hk_d})")
        act_govomat_hotkeys.setText(f"GOVomat-Hotkeys aktiv ({hk_d})")

    act_govomat_settings = QAction("GOVomat Einstellungen & Vorlagen", tray_menu)
    act_govomat_settings.triggered.connect(open_govomat_settings_from_tray)
    tray_menu.addAction(act_govomat_settings)

    def toggle_bc_macro_hotkeys():
        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
        new_val = not bool(bcfg.get("enabled", True))
        bcfg["enabled"] = new_val
        CONFIG["bodycam"] = bcfg
        save_config(CONFIG)
        act_bc_hotkeys_enabled.setChecked(new_val)
        calc_overlay.refresh_bodycam_gallery()
        bodycam_toast.show_toast(
            "Bodycam-Makro-Hotkeys",
            "Aktiviert (ALT+1 bis ALT+4 sind AN)" if new_val else "Deaktiviert (ALT+1 bis ALT+4 sind AUS)",
            "#4bd4a3" if new_val else "#ef4444",
            2400
        )

    def toggle_rec_hud_visible():
        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
        cur_m = bcfg.get("rec_hud_mode", "always")
        new_m = "off" if cur_m != "off" else "always"
        bcfg["rec_hud_mode"] = new_m
        CONFIG["bodycam"] = bcfg
        save_config(CONFIG)
        act_bc_rec_visible.setChecked(new_m != "off")
        bodycam_rec_hud.refresh_state()

    calc_overlay.toggleBodycamHotkeysRequested.connect(toggle_bc_macro_hotkeys)
    calc_overlay.toggleRecHudDragRequested.connect(toggle_rec_hud_drag_mode)

    bc_submenu = QMenu("Bodycam-Makros", tray_menu)
    bc_submenu.setStyleSheet(tray_menu.styleSheet())

    act_bc_hotkeys_enabled = QAction("Makro-Hotkeys aktiv (ALT+1–4)", bc_submenu)
    act_bc_hotkeys_enabled.setCheckable(True)
    act_bc_hotkeys_enabled.setChecked(bool(merge_bodycam_config(CONFIG.get("bodycam")).get("enabled", True)))
    act_bc_hotkeys_enabled.triggered.connect(toggle_bc_macro_hotkeys)
    bc_submenu.addAction(act_bc_hotkeys_enabled)

    act_bc_move_rec = QAction("REC-Symbol frei verschieben (Maus)", bc_submenu)
    act_bc_move_rec.triggered.connect(toggle_rec_hud_drag_mode)
    bc_submenu.addAction(act_bc_move_rec)

    act_bc_reset_rec = QAction("REC-Symbol Position zurücksetzen (Oben Links)", bc_submenu)
    act_bc_reset_rec.triggered.connect(reset_rec_hud_position)
    bc_submenu.addAction(act_bc_reset_rec)

    act_bc_rec_visible = QAction("REC-Symbol anzeigen", bc_submenu)
    act_bc_rec_visible.setCheckable(True)
    act_bc_rec_visible.setChecked(merge_bodycam_config(CONFIG.get("bodycam")).get("rec_hud_mode", "always") != "off")
    act_bc_rec_visible.triggered.connect(toggle_rec_hud_visible)
    bc_submenu.addAction(act_bc_rec_visible)

    bc_submenu.addSeparator()
    bc_tray_actions = {}
    for ak in BODYCAM_ACTION_ORDER:
        meta = BODYCAM_ACTIONS[ak]
        a = QAction(meta["short_label"], bc_submenu)
        a.triggered.connect(lambda checked=False, k=ak: handle_trigger_bodycam(k, True))
        bc_submenu.addAction(a)
        bc_tray_actions[ak] = a
    bc_submenu.addSeparator()
    act_bc_req = QAction("Bodycam-Anforderung prüfen (±3 Min.)", bc_submenu)
    act_bc_req.triggered.connect(lambda: open_bodycam_request_dialog(None))
    bc_submenu.addAction(act_bc_req)

    act_bc_timeline = QAction("Schicht-Timeline kopieren (Video-Zeitstempel)", bc_submenu)
    act_bc_timeline.triggered.connect(lambda: (
        QApplication.clipboard().setText(bodycam_controller.store.export_shift_timeline_text()),
        bodycam_toast.show_toast("Schicht-Timeline kopiert", "Alle Video-Zeitstempel der Schicht liegen in der Zwischenablage.", "#f7bd2e")
    ))
    bc_submenu.addAction(act_bc_timeline)
    tray_menu.addMenu(bc_submenu)

    def update_tray_bodycam_labels():
        bcfg = merge_bodycam_config(CONFIG.get("bodycam"))
        hks = bcfg.get("hotkeys", {})
        gal_hk = format_hotkey_display(hks.get("open_gallery", "alt+g"))
        act_bodycam_gal.setText(f"Bodycam-Galerie öffnen ({gal_hk})")
        act_bc_hotkeys_enabled.setChecked(bool(bcfg.get("enabled", True)))
        act_bc_rec_visible.setChecked(bcfg.get("rec_hud_mode", "always") != "off")
        act_govomat_hotkeys.setChecked(bool(CONFIG.get("govomat_hotkeys_enabled", True)))
        for ak, action_item in bc_tray_actions.items():
            meta = BODYCAM_ACTIONS[ak]
            hk_disp = format_hotkey_display(hks.get(ak, meta["default_hotkey"]))
            action_item.setText(f"{meta['short_label']} ({hk_disp})")

    update_tray_bodycam_labels()

    act_summary = QAction("Zwischenstand jetzt senden", tray_menu)
    act_summary.triggered.connect(overlay.handle_send_summary)
    tray_menu.addAction(act_summary)

    def manual_check_updates():
        tray.showMessage("LSPD Update", "Prüfe auf Updates...", QSystemTrayIcon.Information, 2000)
        def run_check():
            info = check_remote_version()
            if info and info.get("has_update"):
                overlay_signal.show_update_dialog.emit(info)
            elif info:
                overlay_signal.show_msg.emit(
                    "LSPD Update",
                    f"<b>Du nutzt bereits die aktuellste Version (v{CURRENT_VERSION})!</b><br><br>Es ist kein neues Update erforderlich.",
                    "info"
                )
            else:
                overlay_signal.show_msg.emit(
                    "LSPD Update",
                    "<b>Update-Prüfung fehlgeschlagen.</b><br><br>Konnte keine Verbindung zum GitHub-Server herstellen.",
                    "warn"
                )
        threading.Thread(target=run_check, daemon=True).start()

    act_update = QAction("Nach Updates suchen", tray_menu)
    act_update.triggered.connect(manual_check_updates)
    tray_menu.addAction(act_update)

    def toggle_sound_tray():
        new_val = not CONFIG.get("sound_enabled", True)
        CONFIG["sound_enabled"] = new_val
        save_config(CONFIG)
        act_sound.setChecked(new_val)
        if new_val:
            play_beep(1200, 100)

    act_sound = QAction("Signalton (Piep-Sound)", tray_menu)
    act_sound.setCheckable(True)
    act_sound.setChecked(CONFIG.get("sound_enabled", True))
    act_sound.triggered.connect(toggle_sound_tray)
    tray_menu.addAction(act_sound)

    def toggle_autostart_tray():
        new_val = not is_windows_autostart_enabled()
        ok, _ = set_windows_autostart(new_val)
        act_autostart.setChecked(is_windows_autostart_enabled())
        if ok:
            bodycam_toast.show_toast(
                "Autostart mit GrandRP (Standby)",
                "Aktiviert – startet lautlos mit Windows & erscheint automatisch mit GrandRP!" if new_val else "Windows-Autostart deaktiviert.",
                "#4bd4a3" if new_val else "#71717a"
            )

    act_autostart = QAction("Automatisch starten (wartet auf GrandRP)", tray_menu)
    act_autostart.setCheckable(True)
    act_autostart.setChecked(is_windows_autostart_enabled())
    act_autostart.triggered.connect(toggle_autostart_tray)
    tray_menu.addAction(act_autostart)

    def delete_last_log_from_tray():
        def worker():
            s, info, deleted_id = delete_last_discord_log(return_msg_id=True)
            if s:
                extra_sync = ""
                if is_gov_mode() and deleted_id:
                    sync_note = overlay.gov_store.remove_by_message_id(deleted_id)
                    if sync_note:
                        extra_sync = f"<br><br><i>{sync_note}</i>"
                    overlay_signal.gov_shift_updated.emit()
                try:
                    play_beep(1200, 80)
                    play_beep(700, 120)
                except Exception:
                    pass
                mode_lbl = "GOV" if is_gov_mode() else "LSPD"
                overlay_signal.show_msg.emit(f"{mode_lbl} Log Assistent", f"Letzter Log wurde erfolgreich aus Discord gelöscht:<br><br><b>{info}</b>{extra_sync}", "info")
                if not is_gov_mode():
                    c, _ = calculate_zwischenstand()
                    if c:
                        overlay_signal.update_stats.emit(c)
            else:
                mode_lbl = "GOV" if is_gov_mode() else "LSPD"
                overlay_signal.show_msg.emit(f"{mode_lbl} Log Assistent", f"Konnte letzten Log nicht löschen:<br><br>{info}", "warn")
        threading.Thread(target=worker, daemon=True).start()

    act_delete_log = QAction("Letzten Discord-Log löschen", tray_menu)
    act_delete_log.triggered.connect(delete_last_log_from_tray)
    tray_menu.addAction(act_delete_log)

    act_settings = QAction("Einstellungen (HUD / Badge / Pfade)", tray_menu)
    act_settings.triggered.connect(show_settings_dialog)
    tray_menu.addAction(act_settings)

    def open_watch_folder():
        wdir = CONFIG.get("watch_dir") or get_default_watch_dir()
        if os.path.exists(wdir):
            os.startfile(wdir)
        else:
            QMessageBox.information(None, "Ordner nicht gefunden", f"Der Ordner existiert noch nicht:\n{wdir}")

    act_folder = QAction("Medal-Ordner öffnen", tray_menu)
    act_folder.triggered.connect(open_watch_folder)
    tray_menu.addAction(act_folder)

    tray_menu.addSeparator()

    act_exit = QAction("Beenden", tray_menu)
    act_exit.triggered.connect(app.quit)
    tray_menu.addAction(act_exit)

    tray.setContextMenu(tray_menu)
    sync_org_mode_and_tray()
    QTimer.singleShot(600, calc_overlay.prewarm)
    tray.show()

    mode_str = "GOV" if is_gov_mode() else "LSPD"
    badge_str = (merge_gov_config(CONFIG.get("gov")).get("user_badge") or CONFIG.get("user_badge", "317108")) if is_gov_mode() else CONFIG.get("user_badge", "317108")
    tray.showMessage(
        f"{mode_str} Log Assistent v{CURRENT_VERSION} aktiv!",
        f"Modus: {mode_str} · Badge #{badge_str} · Schriftart: {CONFIG.get('hud', {}).get('font_family', 'Inter')}.",
        QSystemTrayIcon.Information,
        3000
    )

    def initial_fetch():
        if is_gov_mode():
            overlay_signal.gov_shift_updated.emit()
            return
        c, _ = calculate_zwischenstand()
        if c:
            overlay_signal.update_stats.emit(c)
    threading.Thread(target=initial_fetch, daemon=True).start()

    def auto_check_updates():
        time.sleep(6)
        info = check_remote_version()
        if info and info.get("has_update"):
            log(f"[Updater] Neues Update gefunden: {info.get('version')}")
            overlay_signal.show_update_dialog.emit(info)
    threading.Thread(target=auto_check_updates, daemon=True).start()

    watcher_thread = threading.Thread(target=watch_medal_folder, daemon=True)
    watcher_thread.start()

    midnight_thread = threading.Thread(target=midnight_summary_scheduler, daemon=True)
    midnight_thread.start()

    def bodycam_request_watcher_loop():
        time.sleep(10)
        while True:
            try:
                bcfg = bodycam_controller.get_bodycam_cfg()
                if bcfg.get("request_watch_enabled", True) and bcfg.get("request_channel_id", "").strip():
                    poll_bodycam_requests_once(notify_new=True)
            except Exception as e:
                log(f"[Bodycam Request Watcher Error] {e}")
            time.sleep(50)

    bc_req_thread = threading.Thread(target=bodycam_request_watcher_loop, daemon=True)
    bc_req_thread.start()

    start_keyboard_listener()

    log(f"[Main] Bereit und aktiv für Badge {badge_str} (v{CURRENT_VERSION}).")
    sys.exit(app.exec())

import traceback

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"[FATAL ERROR] {e}\n{traceback.format_exc()}")
