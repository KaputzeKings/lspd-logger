import os
import sys
import json
import time
import uuid
import ctypes
import threading
import datetime
from ctypes import wintypes

try:
    from PIL import ImageGrab
except Exception:
    ImageGrab = None


# =============================================================================
# BODYCAM-LEITFADEN DEFINITIONEN & STANDARD-KONFIGURATION
# =============================================================================

BODYCAM_ACTIONS = {
    "dienstbeginn": {
        "key": "dienstbeginn",
        "title": "Aktivierung bei Dienstbeginn",
        "short_label": "Dienstbeginn",
        "badge": "AKTIVIERUNG",
        "color": "#4bd4a3",
        "file_tag": "Dienstbeginn",
        "description": "Bodycam aktivieren & Pflichtnachweis-Screenshot erstellen",
        "default_hotkey": "alt+1",
        "default_macros": [
            "/me nimmt die Bodycam heraus, aktiviert sie und überprüft die rote Kontrollleuchte.",
            "/do Die Bodycam zeichnet auf. Das Gehäuse ist wasserfest, stoßresistent und ballistisch geschützt."
        ]
    },
    "situation": {
        "key": "situation",
        "title": "Nach einer Situation",
        "short_label": "Situation gesichert",
        "badge": "GESPEICHERT",
        "color": "#5ea2ef",
        "file_tag": "Situation_gesichert",
        "description": "Bodycam-Aufnahmen auf LSPD-Server sichern & Screenshot erstellen",
        "default_hotkey": "alt+2",
        "default_macros": [
            "/me sichert die Bodycam-Aufnahmen und lädt sie auf die LSPD-Server hoch. Die Aufnahme läuft weiter.",
            "/do Die Aufnahmen der Bodycam wurden gesichert und hochgeladen. Die Bodycam zeichnet weiterhin auf."
        ]
    },
    "dienstende": {
        "key": "dienstende",
        "title": "Beim Dienstende",
        "short_label": "Dienstende",
        "badge": "DEAKTIVIERT",
        "color": "#ef4444",
        "file_tag": "Dienstende",
        "description": "Aufnahmen sichern, Bodycam deaktivieren & Screenshot erstellen",
        "default_hotkey": "alt+3",
        "default_macros": [
            "/me sichert die Aufnahmen der Bodycam, lädt sie auf die Server der LSPD hoch und beendet die Aufnahme.",
            "/do Die Aufnahmen der Bodycam wurden gesichert und hochgeladen. Die Bodycam wurde deaktiviert."
        ]
    },
    "uniformwechsel": {
        "key": "uniformwechsel",
        "title": "Nach einem Uniformwechsel",
        "short_label": "Uniformwechsel",
        "badge": "ÜBERPRÜFT",
        "color": "#a87ffb",
        "file_tag": "Uniformwechsel",
        "description": "Bodycam nach Uniformwechsel überprüfen & Screenshot erstellen",
        "default_hotkey": "alt+4",
        "default_macros": [
            "/me überprüft die Bodycam und stellt die ordnungsgemäße Funktion sicher."
        ]
    }
}

BODYCAM_ACTION_ORDER = ["dienstbeginn", "situation", "dienstende", "uniformwechsel"]

BODYCAM_247_INFO = {
    "title": "Alternative – Bodycam aus dem 24/7-Shop",
    "note": "Muss selbst bezahlt werden (wird nicht von der Organisation gestellt). Nur Westen tragen, die die Bodycam nicht verdecken.",
    "male_vests": ["1", "2", "4", "6"],
    "female_vests": ["1", "2"]
}


def get_default_video_dir():
    user_home = os.path.expanduser("~")
    for rel in [
        os.path.join("Videos", "Medal", "Clips"),
        os.path.join("Videos", "Medal"),
        "Videos",
    ]:
        p = os.path.join(user_home, rel)
        if os.path.isdir(p):
            return p
    return os.path.join(user_home, "Videos")


def get_default_bodycam_config():
    return {
        "enabled": True,
        "chat_key": "t",
        "auto_screenshot": True,
        "paste_mode": True,
        "chat_open_delay_ms": 180,
        "line_delay_ms": 650,
        "screenshot_delay_ms": 700,
        "rec_hud_mode": "always",
        "rec_hud_position": "Oben Links",
        "rec_hud_custom_x": None,
        "rec_hud_custom_y": None,
        "only_when_gta_running": True,
        "remind_if_inactive": True,
        "record_hotkey": "",
        "auto_toggle_recording": True,
        "recorder_preset": "Medal (Full-Session)",
        "recorder_process": "Medal.exe, MedalEncoder.exe",
        "check_recorder_running": True,
        "video_dir": get_default_video_dir(),
        "request_channel_id": "",
        "request_keywords": "",
        "request_watch_enabled": True,
        "request_buffer_minutes": 3,
        "hotkeys": {
            "dienstbeginn": "alt+1",
            "situation": "alt+2",
            "dienstende": "alt+3",
            "uniformwechsel": "alt+4",
            "open_gallery": "alt+g"
        },
        "macros": {
            k: list(v["default_macros"]) for k, v in BODYCAM_ACTIONS.items()
        }
    }


def merge_bodycam_config(loaded_bodycam):
    cfg = get_default_bodycam_config()
    if not isinstance(loaded_bodycam, dict):
        return cfg
    for k in ("enabled", "chat_key", "auto_screenshot", "paste_mode",
              "chat_open_delay_ms", "line_delay_ms", "screenshot_delay_ms",
              "rec_hud_mode", "rec_hud_position", "rec_hud_custom_x", "rec_hud_custom_y",
              "only_when_gta_running",
              "remind_if_inactive",
              "auto_toggle_recording", "recorder_preset", "recorder_process",
              "check_recorder_running", "video_dir", "request_channel_id",
              "request_keywords", "request_watch_enabled", "request_buffer_minutes"):
        if k in loaded_bodycam:
            cfg[k] = loaded_bodycam[k]
    if "record_hotkey" in loaded_bodycam:
        cfg["record_hotkey"] = normalize_hotkey_str(loaded_bodycam["record_hotkey"])
    if isinstance(loaded_bodycam.get("hotkeys"), dict):
        for hk, hv in loaded_bodycam["hotkeys"].items():
            cfg["hotkeys"][hk] = normalize_hotkey_str(hv)
    if isinstance(loaded_bodycam.get("macros"), dict):
        for mk, mv in loaded_bodycam["macros"].items():
            if mk in BODYCAM_ACTIONS and isinstance(mv, list):
                cleaned = [str(line).strip() for line in mv if str(line).strip()]
                if cleaned:
                    cfg["macros"][mk] = cleaned
    return cfg


def format_duration_hms(total_seconds):
    sec = max(0, int(total_seconds or 0))
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    return f"{hrs:02d}:{mins:02d}:{rem:02d}"


# =============================================================================
# HOTKEY NORMALISIERUNG & MATCHING (WINDOWS VK-BASIERT)
# =============================================================================

VK_TO_KEYNAME = {}
for _c in range(ord('a'), ord('z') + 1):
    VK_TO_KEYNAME[ord(chr(_c).upper())] = chr(_c)
for _d in range(0, 10):
    VK_TO_KEYNAME[0x30 + _d] = str(_d)
    VK_TO_KEYNAME[0x60 + _d] = f"num{_d}"
for _f in range(1, 13):
    VK_TO_KEYNAME[0x6F + _f] = f"f{_f}"

VK_TO_KEYNAME.update({
    0x08: "backspace",
    0x09: "tab",
    0x0D: "enter",
    0x13: "pause",
    0x1B: "esc",
    0x20: "space",
    0x21: "page_up",
    0x22: "page_down",
    0x23: "end",
    0x24: "home",
    0x25: "left",
    0x26: "up",
    0x27: "right",
    0x28: "down",
    0x2C: "print_screen",
    0x2D: "insert",
    0x2E: "delete",
    0x6A: "num_mul",
    0x6B: "num_add",
    0x6D: "num_sub",
    0x6E: "num_dec",
    0x6F: "num_div",
})

KEYNAME_TO_VK = {v: k for k, v in VK_TO_KEYNAME.items()}

MODIFIER_VKS = {
    0x10: "shift", 0xA0: "shift", 0xA1: "shift",
    0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
    0x12: "alt", 0xA4: "alt", 0xA5: "alt",
}

MODIFIER_ORDER = ("ctrl", "alt", "shift")

DISPLAY_NAMES = {
    "ctrl": "CTRL",
    "alt": "ALT",
    "shift": "SHIFT",
    "page_up": "Bild↑",
    "page_down": "Bild↓",
    "print_screen": "Druck",
    "insert": "Einfg",
    "delete": "Entf",
    "backspace": "Backspace",
    "space": "Leertaste",
    "enter": "Enter",
    "esc": "ESC",
    "num_mul": "Num*",
    "num_add": "Num+",
    "num_sub": "Num-",
    "num_dec": "Num,",
    "num_div": "Num/",
}


def normalize_hotkey_str(hotkey_str):
    if not hotkey_str:
        return ""
    raw = str(hotkey_str).strip().lower()
    if not raw or raw in ("none", "deaktiviert", "-"):
        return ""
    parts = [p.strip() for p in raw.replace(" ", "").split("+") if p.strip()]
    mods = set()
    main_key = ""
    aliases = {
        "strg": "ctrl", "control": "ctrl", "lctrl": "ctrl", "rctrl": "ctrl",
        "lalt": "alt", "ralt": "alt", "altgr": "alt",
        "lshift": "shift", "rshift": "shift",
        "del": "delete", "entf": "delete", "ins": "insert", "einfg": "insert",
        "pgup": "page_up", "pgdn": "page_down", "return": "enter",
        "numpad0": "num0", "numpad1": "num1", "numpad2": "num2",
        "numpad3": "num3", "numpad4": "num4", "numpad5": "num5",
        "numpad6": "num6", "numpad7": "num7", "numpad8": "num8", "numpad9": "num9",
    }
    for p in parts:
        p = aliases.get(p, p)
        if p in MODIFIER_ORDER:
            mods.add(p)
        else:
            main_key = p
    if not main_key:
        return ""
    ordered_mods = [m for m in MODIFIER_ORDER if m in mods]
    return "+".join(ordered_mods + [main_key])


def format_hotkey_display(hotkey_str):
    norm = normalize_hotkey_str(hotkey_str)
    if not norm:
        return "Nicht belegt"
    parts = norm.split("+")
    formatted = []
    for p in parts:
        if p in DISPLAY_NAMES:
            formatted.append(DISPLAY_NAMES[p])
        elif p.startswith("num") and len(p) == 4 and p[3].isdigit():
            formatted.append(f"Num {p[3]}")
        else:
            formatted.append(p.upper())
    return " + ".join(formatted)


def pynput_key_to_name_and_mod(key):
    """
    Konvertiert eine pynput-Taste auf Windows zuverlässig über VK-Code in
    (key_name, is_modifier). Funktioniert auch bei gedrücktem Alt/Ctrl!
    """
    vk = getattr(key, "vk", None)
    if vk is None and hasattr(key, "value"):
        vk = getattr(key.value, "vk", None)

    if vk in MODIFIER_VKS:
        return MODIFIER_VKS[vk], True

    name_attr = getattr(key, "name", "")
    if name_attr:
        low = name_attr.lower()
        if low in ("ctrl", "ctrl_l", "ctrl_r"):
            return "ctrl", True
        if low in ("alt", "alt_l", "alt_r", "alt_gr"):
            return "alt", True
        if low in ("shift", "shift_l", "shift_r"):
            return "shift", True

    if vk in VK_TO_KEYNAME:
        return VK_TO_KEYNAME[vk], False

    if name_attr:
        low = name_attr.lower()
        if low in KEYNAME_TO_VK:
            return low, False
        if low == "return":
            return "enter", False

    ch = getattr(key, "char", None)
    if ch and len(ch) == 1:
        c = ch.lower()
        if c in KEYNAME_TO_VK:
            return c, False

    return None, False


class HotkeyTracker:
    """
    Trackt aktuell gedrückte Modifier und prüft Tastendrücke gegen konfigurierte Hotkeys.
    Blockiert KEINE Tasten, sodass z. B. Medal-Clip-Tasten parallel weiter funktionieren.
    """
    def __init__(self):
        self.active_mods = set()
        self._last_trigger = {}
        self._cooldown_sec = 0.45

    def on_press(self, key, bindings):
        """
        bindings: dict[action_name, hotkey_str]
        Gibt passenden action_name zurück oder None.
        """
        kname, is_mod = pynput_key_to_name_and_mod(key)
        if not kname:
            return None
        if is_mod:
            self.active_mods.add(kname)
            return None

        # Sync Modifier-Zustand zusätzlich über Windows GetAsyncKeyState,
        # falls ein Release-Event verpasst wurde (z. B. Fokuswechsel / UAC).
        self._sync_win32_modifiers()

        ordered_mods = [m for m in MODIFIER_ORDER if m in self.active_mods]
        combo = "+".join(ordered_mods + [kname])

        now = time.time()
        for action_name, hk_str in bindings.items():
            norm = normalize_hotkey_str(hk_str)
            if norm and norm == combo:
                if now - self._last_trigger.get(action_name, 0.0) >= self._cooldown_sec:
                    self._last_trigger[action_name] = now
                    return action_name
        return None

    def on_release(self, key):
        kname, is_mod = pynput_key_to_name_and_mod(key)
        if is_mod and kname:
            self.active_mods.discard(kname)

    def _sync_win32_modifiers(self):
        try:
            u32 = ctypes.windll.user32
            lctrl = (u32.GetAsyncKeyState(0xA2) & 0x8000) != 0
            rctrl = (u32.GetAsyncKeyState(0xA3) & 0x8000) != 0
            lalt = (u32.GetAsyncKeyState(0xA4) & 0x8000) != 0
            ralt = (u32.GetAsyncKeyState(0xA5) & 0x8000) != 0
            shift = ((u32.GetAsyncKeyState(0x10) & 0x8000) != 0
                     or (u32.GetAsyncKeyState(0xA0) & 0x8000) != 0
                     or (u32.GetAsyncKeyState(0xA1) & 0x8000) != 0)

            # Auf deutschen Tastaturen sendet AltGr (RAlt) gleichzeitig LCtrl+RAlt -> als reines 'alt' behandeln!
            is_altgr = ralt and lctrl and not rctrl
            ctrl = (lctrl or rctrl) and not is_altgr
            alt = lalt or ralt

            for mod_name, pressed in (("ctrl", ctrl), ("alt", alt), ("shift", shift)):
                if pressed:
                    self.active_mods.add(mod_name)
                else:
                    self.active_mods.discard(mod_name)
        except Exception:
            pass


# =============================================================================
# WIN32 SENDINPUT & CLIPBOARD ENGINE (64-BIT SICHER FÜR GTA V / FIVEM / RAGEMP)
# =============================================================================

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_u", _INPUT_UNION),
    ]


_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
_user32.MapVirtualKeyW.restype = wintypes.UINT
_user32.OpenClipboard.argtypes = (wintypes.HWND,)
_user32.OpenClipboard.restype = wintypes.BOOL
_user32.CloseClipboard.argtypes = ()
_user32.CloseClipboard.restype = wintypes.BOOL
_user32.EmptyClipboard.argtypes = ()
_user32.EmptyClipboard.restype = wintypes.BOOL
_user32.GetClipboardData.argtypes = (wintypes.UINT,)
_user32.GetClipboardData.restype = ctypes.c_void_p
_user32.SetClipboardData.argtypes = (wintypes.UINT, ctypes.c_void_p)
_user32.SetClipboardData.restype = ctypes.c_void_p
_user32.IsClipboardFormatAvailable.argtypes = (wintypes.UINT,)
_user32.IsClipboardFormatAvailable.restype = wintypes.BOOL

_kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
_kernel32.GlobalAlloc.restype = ctypes.c_void_p
_kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
_kernel32.GlobalLock.restype = ctypes.c_void_p
_kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
_kernel32.GlobalUnlock.restype = wintypes.BOOL
_kernel32.GlobalFree.argtypes = (ctypes.c_void_p,)
_kernel32.GlobalFree.restype = ctypes.c_void_p

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _get_clipboard_text():
    for _ in range(6):
        if _user32.OpenClipboard(None):
            try:
                if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    return None
                handle = _user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return None
                ptr = _kernel32.GlobalLock(handle)
                if not ptr:
                    return None
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    _kernel32.GlobalUnlock(handle)
            finally:
                _user32.CloseClipboard()
        time.sleep(0.02)
    return None


def _set_clipboard_text(text):
    data = str(text)
    buf_size = (len(data) + 1) * ctypes.sizeof(ctypes.c_wchar)
    for _ in range(8):
        if _user32.OpenClipboard(None):
            try:
                _user32.EmptyClipboard()
                h_mem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, buf_size)
                if not h_mem:
                    return False
                ptr = _kernel32.GlobalLock(h_mem)
                if not ptr:
                    _kernel32.GlobalFree(h_mem)
                    return False
                try:
                    ctypes.memmove(ptr, ctypes.create_unicode_buffer(data), buf_size)
                finally:
                    _kernel32.GlobalUnlock(h_mem)
                if not _user32.SetClipboardData(CF_UNICODETEXT, h_mem):
                    _kernel32.GlobalFree(h_mem)
                    return False
                return True
            finally:
                _user32.CloseClipboard()
        time.sleep(0.025)
    return False


def _send_vk_event(vk, key_up=False):
    scan = _user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if key_up else 0
    if vk in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0xA3, 0xA5):
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=vk,
            wScan=scan,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0
        )
    )
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _tap_vk(vk, hold_sec=0.04):
    _send_vk_event(vk, key_up=False)
    time.sleep(hold_sec)
    _send_vk_event(vk, key_up=True)


def _send_ctrl_v():
    VK_LCONTROL = 0xA2
    VK_V = 0x56
    _send_vk_event(VK_LCONTROL, key_up=False)
    time.sleep(0.035)
    _send_vk_event(VK_V, key_up=False)
    time.sleep(0.04)
    _send_vk_event(VK_V, key_up=True)
    time.sleep(0.03)
    _send_vk_event(VK_LCONTROL, key_up=True)


def _send_unicode_text(text, char_delay=0.008):
    for ch in text:
        code = ord(ch)
        down = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
        )
        up = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        )
        _user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
        _user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
        if char_delay > 0:
            time.sleep(char_delay)


def _wait_and_release_modifiers(max_wait_sec=0.55):
    """
    Wartet kurz bis Alt/Ctrl/Shift vom Nutzer losgelassen wurden, damit
    beim Drücken der Chat-Taste (z.B. 'T') kein Alt+T / Ctrl+T im Spiel ankommt.
    """
    mod_vks = (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5)
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        if not any((_user32.GetAsyncKeyState(vk) & 0x8000) != 0 for vk in mod_vks):
            break
        time.sleep(0.02)

    # Sicherheitshalber Key-Up für noch logisch aktive Modifier senden
    for vk in (0xA4, 0xA5, 0x12, 0xA2, 0xA3, 0x11, 0xA0, 0xA1, 0x10):
        if (_user32.GetAsyncKeyState(vk) & 0x8000) != 0:
            _send_vk_event(vk, key_up=True)
    time.sleep(0.04)


def send_hotkey_combo(hotkey_str):
    """
    Sendet eine beliebige Tastenkombination (z. B. 'f9', 'alt+f9', 'ctrl+shift+r')
    um Aufnahmeprogramme wie OBS, NVIDIA ShadowPlay oder Medal automatisch zu starten/stoppen.
    """
    norm = normalize_hotkey_str(hotkey_str)
    if not norm:
        return False
    parts = norm.split("+")
    mod_map = {"ctrl": 0xA2, "alt": 0xA4, "shift": 0xA0}
    mod_vks = [mod_map[p] for p in parts[:-1] if p in mod_map]
    main_vk = KEYNAME_TO_VK.get(parts[-1])
    if not main_vk:
        return False

    _wait_and_release_modifiers()
    for mvk in mod_vks:
        _send_vk_event(mvk, key_up=False)
        time.sleep(0.03)
    _tap_vk(main_vk, hold_sec=0.045)
    time.sleep(0.03)
    for mvk in reversed(mod_vks):
        _send_vk_event(mvk, key_up=True)
        time.sleep(0.02)
    return True


def resolve_chat_vk(chat_key_str):
    norm = normalize_hotkey_str(chat_key_str or "t")
    if not norm:
        return KEYNAME_TO_VK["t"]
    last = norm.split("+")[-1]
    return KEYNAME_TO_VK.get(last, KEYNAME_TO_VK["t"])


def send_chat_macro_lines(lines, chat_key="t", paste_mode=True,
                          chat_open_delay_ms=180, line_delay_ms=650):
    """
    Sendet eine Liste von Chat-Zeilen (z. B. /me ..., /do ...) sauber in den Spielchat.
    """
    if not lines:
        return False

    chat_vk = resolve_chat_vk(chat_key)
    VK_RETURN = 0x0D
    open_delay = max(0.05, float(chat_open_delay_ms) / 1000.0)
    between_delay = max(0.15, float(line_delay_ms) / 1000.0)

    _wait_and_release_modifiers()

    saved_clip = _get_clipboard_text() if paste_mode else None
    try:
        for idx, raw_line in enumerate(lines):
            line = str(raw_line).strip()
            if not line:
                continue

            # 1. Chat öffnen (Standard: T)
            _tap_vk(chat_vk, hold_sec=0.035)
            time.sleep(open_delay)

            # 2. Text einfügen oder tippen
            if paste_mode and _set_clipboard_text(line):
                time.sleep(0.03)
                _send_ctrl_v()
                time.sleep(0.085)
            else:
                _send_unicode_text(line, char_delay=0.008)
                time.sleep(0.06)

            # 3. Absenden (Enter)
            _tap_vk(VK_RETURN, hold_sec=0.035)

            if idx < len(lines) - 1:
                time.sleep(between_delay)
        return True
    finally:
        if paste_mode and saved_clip is not None:
            time.sleep(0.06)
            _set_clipboard_text(saved_clip)


def _capture_win32_gdi(filepath):
    """Thread-sicherer Win32 GDI BitBlt Fallback für Screenshots."""
    try:
        import numpy as np
        import cv2
        gdi32 = ctypes.windll.gdi32
        SM_CXSCREEN = 0
        SM_CYSCREEN = 1
        SRCCOPY = 0x00CC0020
        CAPTUREBLT = 0x40000000
        DIB_RGB_COLORS = 0

        w = _user32.GetSystemMetrics(SM_CXSCREEN)
        h = _user32.GetSystemMetrics(SM_CYSCREEN)
        if w <= 0 or h <= 0:
            return False

        hdc_screen = _user32.GetDC(0)
        if not hdc_screen:
            return False
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
        hbm = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
        old_obj = gdi32.SelectObject(hdc_mem, hbm)
        try:
            ok = gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, SRCCOPY | CAPTUREBLT)
            if not ok:
                return False

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ("biSize", wintypes.DWORD),
                    ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD),
                ]

            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = w
            bmi.biHeight = -h  # top-down
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            buf = ctypes.create_string_buffer(w * h * 4)
            lines = gdi32.GetDIBits(hdc_mem, hbm, 0, h, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
            if lines == 0:
                return False

            arr = np.frombuffer(buf, dtype=np.uint8).reshape((h, w, 4))
            bgr = arr[:, :, :3]
            return bool(cv2.imwrite(filepath, bgr))
        finally:
            gdi32.SelectObject(hdc_mem, old_obj)
            gdi32.DeleteObject(hbm)
            gdi32.DeleteDC(hdc_mem)
            _user32.ReleaseDC(0, hdc_screen)
    except Exception:
        return False


# =============================================================================
# SCREENSHOT-AUFNAHME & GALERIE-SPEICHER
# =============================================================================

class BodycamGalleryStore:
    """
    Verwaltet Bodycam-Screenshots und ihre Metadaten in:
      <BASE_DIR>/bodycam_screenshots/gallery_index.json
    Berührt niemals den Medal-Ordner (triggert also nicht das Discord-Log-HUD).
    """

    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.screenshots_dir = os.path.join(base_dir, "bodycam_screenshots")
        self.index_file = os.path.join(self.screenshots_dir, "gallery_index.json")
        self.session_file = os.path.join(self.screenshots_dir, "bodycam_session.json")
        self.shifts_file = os.path.join(self.screenshots_dir, "bodycam_shifts.json")
        self._lock = threading.RLock()
        os.makedirs(self.screenshots_dir, exist_ok=True)
        self._entries = []
        self._session = self._default_session()
        self._shifts = []
        self.load()

    @staticmethod
    def _default_session():
        return {
            "active": False,
            "session_id": "",
            "started_at": "",
            "started_epoch": 0.0,
            "started_display": "",
            "ended_at": "",
            "ended_epoch": 0.0,
            "markers": []
        }

    def _load_session_unlocked(self):
        self._session = self._default_session()
        if os.path.exists(self.session_file):
            try:
                with open(self.session_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self._session.update(data)
                        if not isinstance(self._session.get("markers"), list):
                            self._session["markers"] = []
            except Exception:
                self._session = self._default_session()

    def _save_session_unlocked(self):
        os.makedirs(self.screenshots_dir, exist_ok=True)
        tmp_path = self.session_file + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._session, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, self.session_file)
        self._upsert_shift_archive_unlocked(self._session)

    def _load_shifts_unlocked(self):
        self._shifts = []
        if os.path.exists(self.shifts_file):
            try:
                with open(self.shifts_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        self._shifts = data
            except Exception:
                self._shifts = []

    def _upsert_shift_archive_unlocked(self, session_dict):
        sid = session_dict.get("session_id")
        if not sid:
            return
        snap = dict(session_dict)
        snap["markers"] = list(session_dict.get("markers", []))
        updated = False
        for i, sh in enumerate(self._shifts):
            if sh.get("session_id") == sid:
                self._shifts[i] = snap
                updated = True
                break
        if not updated:
            self._shifts.insert(0, snap)
        # Keep last 120 shifts sorted newest first
        self._shifts.sort(key=lambda s: float(s.get("started_epoch", 0.0) or 0.0), reverse=True)
        self._shifts = self._shifts[:120]
        try:
            tmp_path = self.shifts_file + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._shifts, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self.shifts_file)
        except Exception:
            pass

    def get_shifts_archive(self):
        with self._lock:
            out = [dict(s) for s in self._shifts]
            cur_sid = self._session.get("session_id")
            if cur_sid and not any(s.get("session_id") == cur_sid for s in out):
                out.insert(0, dict(self._session))
            return out

    def start_shift_session(self):
        with self._lock:
            now = datetime.datetime.now()
            now_epoch = time.time()
            self._session = {
                "active": True,
                "session_id": now.strftime("%Y-%m-%d_%H-%M-%S"),
                "started_at": now.isoformat(timespec="seconds"),
                "started_epoch": now_epoch,
                "started_display": now.strftime("%d.%m.%Y · %H:%M:%S"),
                "ended_at": "",
                "ended_epoch": 0.0,
                "markers": []
            }
            self._save_session_unlocked()
            return dict(self._session)

    def end_shift_session(self, ended_epoch=None):
        with self._lock:
            ep = float(ended_epoch) if ended_epoch is not None else time.time()
            s_ep = float(self._session.get("started_epoch", 0.0) or 0.0)
            if s_ep > 0 and ep < s_ep:
                ep = s_ep
            dt = datetime.datetime.fromtimestamp(ep)
            self._session["active"] = False
            self._session["ended_at"] = dt.isoformat(timespec="seconds")
            self._session["ended_epoch"] = ep
            self._save_session_unlocked()
            return dict(self._session)

    def _cleanup_stale_session_unlocked(self):
        """
        Verhindert '22-Stunden-Geisteraufnahmen':
        Wenn beim Start eine alte Session noch als 'active' gespeichert ist,
        während GrandRP/GTA gar nicht läuft (oder die Session > 10 Std. alt ist),
        wird sie automatisch sauber beendet.
        """
        if not self._session.get("active", False):
            return
        started_ep = float(self._session.get("started_epoch", 0.0) or 0.0)
        now_ep = time.time()
        age_sec = (now_ep - started_ep) if started_ep > 0 else 999999

        gta_running = False
        try:
            from bodycam_requests import is_gta_game_running
            gta_running = is_gta_game_running()
        except Exception:
            gta_running = False

        if (not gta_running) or (age_sec > 10 * 3600):
            # Sinnvollen Endzeitpunkt aus letztem Screenshot/Marker dieser Schicht bestimmen
            sid = self._session.get("session_id", "")
            last_ep = started_ep
            if sid:
                for e in self._entries:
                    if e.get("session_id") == sid:
                        try:
                            e_ep = datetime.datetime.fromisoformat(e.get("timestamp", "")).timestamp()
                            if e_ep > last_ep:
                                last_ep = e_ep
                        except Exception:
                            pass
                for m in self._session.get("markers", []):
                    off = int(m.get("offset_sec", 0) or 0)
                    if started_ep + off > last_ep:
                        last_ep = started_ep + off
            end_ep = last_ep if last_ep > started_ep else min(now_ep, started_ep + 60 if started_ep > 0 else now_ep)
            dt = datetime.datetime.fromtimestamp(end_ep)
            self._session["active"] = False
            self._session["ended_at"] = dt.isoformat(timespec="seconds")
            self._session["ended_epoch"] = end_ep
            self._save_session_unlocked()

    def get_shift_state(self):
        with self._lock:
            s = self._session
            active = bool(s.get("active", False))
            started_epoch = float(s.get("started_epoch", 0.0) or 0.0)
            ended_epoch = float(s.get("ended_epoch", 0.0) or 0.0)
            if active and started_epoch > 0:
                elapsed = max(0, int(time.time() - started_epoch))
            elif started_epoch > 0 and ended_epoch >= started_epoch:
                elapsed = max(0, int(ended_epoch - started_epoch))
            else:
                elapsed = 0

            sid = s.get("session_id", "")
            sit_count = 0
            if sid:
                for e in self._entries:
                    if e.get("session_id") == sid and e.get("action_key") == "situation":
                        sit_count += 1

            return {
                "active": active,
                "session_id": sid,
                "started_display": s.get("started_display", ""),
                "elapsed_sec": elapsed,
                "elapsed_str": format_duration_hms(elapsed),
                "situations_count": sit_count,
                "markers_count": len(s.get("markers", [])),
            }

    def add_timeline_marker(self, label, kind="log"):
        """
        Speichert während einer laufenden Dienst-Aufnahme einen Video-Zeitstempel
        (z. B. wenn im Discord-Log-HUD eine Inhaftierung/Shoprob/Event geloggt wird).
        """
        with self._lock:
            if not self._session.get("active", False):
                return None
            started_epoch = float(self._session.get("started_epoch", 0.0) or 0.0)
            offset_sec = max(0, int(time.time() - started_epoch)) if started_epoch > 0 else 0
            marker = {
                "offset_sec": offset_sec,
                "video_timestamp": format_duration_hms(offset_sec),
                "wall_time": datetime.datetime.now().strftime("%H:%M:%S"),
                "label": str(label).strip(),
                "kind": kind,
            }
            self._session.setdefault("markers", []).append(marker)
            self._save_session_unlocked()
            return marker

    def export_shift_timeline_text(self, session_id=None):
        """
        Erstellt eine fertige Kapitel-/Zeitstempel-Übersicht für die gesamte
        Dienst-Aufnahme (Bodycam-Screenshots + Einsatz-Marker chronologisch sortiert).
        """
        with self._lock:
            sid = session_id or self._session.get("session_id", "")
            if not sid and self._entries:
                sid = self._entries[0].get("session_id", "")

            items = []
            for e in self._entries:
                if sid and e.get("session_id") != sid:
                    continue
                if "video_offset_sec" in e and e.get("video_offset_sec") is not None:
                    off = int(e["video_offset_sec"])
                    vts = e.get("video_timestamp") or format_duration_hms(off)
                else:
                    off = 0
                    vts = "--:--:--"
                note = (e.get("note") or "").strip()
                desc = f"[{e.get('short_label', 'Bodycam')}]"
                if note:
                    desc += f" {note}"
                else:
                    desc += f" {e.get('title', '')}"
                items.append((off, vts, e.get("display_time", ""), desc))

            if sid and sid == self._session.get("session_id", ""):
                for m in self._session.get("markers", []):
                    off = int(m.get("offset_sec", 0))
                    vts = m.get("video_timestamp") or format_duration_hms(off)
                    items.append((off, vts, m.get("wall_time", ""), f"[Einsatz-Log] {m.get('label', '')}"))

            items.sort(key=lambda x: x[0])

            st = self.get_shift_state()
            header_date = self._session.get("started_display") or datetime.datetime.now().strftime("%d.%m.%Y · %H:%M:%S")
            status_txt = "LAUFEND" if st["active"] else f"Dauer: {st['elapsed_str']}"
            lines = [f"LSPD Bodycam-Schicht ({header_date} | {status_txt})", "-" * 54]
            if not items:
                lines.append("Noch keine Einträge in dieser Schicht vorhanden.")
            else:
                for _, vts, wtime, desc in items:
                    lines.append(f"{vts}  |  {desc}  ({wtime})")
            return "\n".join(lines)

    def load(self):
        with self._lock:
            self._entries = []
            if os.path.exists(self.index_file):
                try:
                    with open(self.index_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            self._entries = data
                except Exception:
                    self._entries = []
            self._load_session_unlocked()
            self._load_shifts_unlocked()
            self._sync_disk_unlocked()
            self._cleanup_stale_session_unlocked()
            return list(self._entries)

    def _save_unlocked(self):
        os.makedirs(self.screenshots_dir, exist_ok=True)
        tmp_path = self.index_file + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._entries, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, self.index_file)

    def _sync_disk_unlocked(self):
        """Entfernt fehlende Dateien aus dem Index und übernimmt manuell abgelegte PNGs."""
        changed = False
        valid = []
        known_files = set()
        for entry in self._entries:
            fname = entry.get("filename", "")
            fpath = os.path.join(self.screenshots_dir, fname)
            if fname and os.path.isfile(fpath):
                valid.append(entry)
                known_files.add(fname)
            else:
                changed = True
        self._entries = valid

        try:
            for fname in os.listdir(self.screenshots_dir):
                if fname.lower().endswith((".png", ".jpg", ".jpeg")) and fname not in known_files:
                    fpath = os.path.join(self.screenshots_dir, fname)
                    if not os.path.isfile(fpath):
                        continue
                    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(fpath))
                    inferred_key = self._infer_action_from_filename(fname)
                    meta = BODYCAM_ACTIONS.get(inferred_key, BODYCAM_ACTIONS["situation"])
                    self._entries.append({
                        "id": uuid.uuid4().hex[:12],
                        "filename": fname,
                        "action_key": meta["key"],
                        "title": meta["title"],
                        "short_label": meta["short_label"],
                        "badge": meta["badge"],
                        "color": meta["color"],
                        "timestamp": mtime.isoformat(timespec="seconds"),
                        "display_time": mtime.strftime("%d.%m.%Y · %H:%M:%S"),
                        "note": "",
                        "macros": list(meta["default_macros"])
                    })
                    changed = True
        except Exception:
            pass

        self._entries.sort(key=lambda e: e.get("timestamp", ""), reverse=True)
        if changed:
            try:
                self._save_unlocked()
            except Exception:
                pass

    @staticmethod
    def _infer_action_from_filename(fname):
        low = fname.lower()
        if "dienstbeginn" in low or "start" in low or "aktiv" in low:
            return "dienstbeginn"
        if "dienstende" in low or "ende" in low or "stop" in low:
            return "dienstende"
        if "uniform" in low or "check" in low:
            return "uniformwechsel"
        return "situation"

    def get_filepath(self, entry):
        return os.path.join(self.screenshots_dir, entry.get("filename", ""))

    def capture_and_add(self, action_key, macros=None, note="", qt_grab_fallback=None):
        """
        Erstellt einen Screenshot des Hauptbildschirms und legt ihn direkt mit
        Bezeichnung und Zeitstempel in der Bodycam-Galerie ab.
        """
        meta = BODYCAM_ACTIONS.get(action_key, BODYCAM_ACTIONS["situation"])
        now = datetime.datetime.now()
        stamp = now.strftime("%Y-%m-%d_%H-%M-%S")
        suffix = uuid.uuid4().hex[:4]
        filename = f"{stamp}_{meta['file_tag']}_{suffix}.png"
        filepath = os.path.join(self.screenshots_dir, filename)
        os.makedirs(self.screenshots_dir, exist_ok=True)

        captured = False
        if ImageGrab is not None:
            try:
                img = ImageGrab.grab(all_screens=False)
                img.save(filepath, "PNG")
                captured = os.path.isfile(filepath)
            except Exception:
                captured = False

        if not captured:
            captured = _capture_win32_gdi(filepath) and os.path.isfile(filepath)

        if not captured and qt_grab_fallback is not None:
            try:
                captured = bool(qt_grab_fallback(filepath))
            except Exception:
                captured = False

        if not captured:
            return None

        with self._lock:
            sid = ""
            v_off = None
            v_ts = ""
            if self._session.get("active") and float(self._session.get("started_epoch", 0.0) or 0.0) > 0:
                sid = self._session.get("session_id", "")
                v_off = max(0, int(time.time() - float(self._session["started_epoch"])))
                v_ts = format_duration_hms(v_off)

            entry = {
                "id": uuid.uuid4().hex[:12],
                "filename": filename,
                "action_key": meta["key"],
                "title": meta["title"],
                "short_label": meta["short_label"],
                "badge": meta["badge"],
                "color": meta["color"],
                "timestamp": now.isoformat(timespec="microseconds"),
                "display_time": now.strftime("%d.%m.%Y · %H:%M:%S"),
                "note": str(note or "").strip(),
                "macros": list(macros) if macros else list(meta["default_macros"]),
                "session_id": sid,
                "video_offset_sec": v_off,
                "video_timestamp": v_ts,
            }

            self._entries.insert(0, entry)
            self._save_unlocked()
        return entry

    def list_entries(self, action_filter=None, search_query=""):
        with self._lock:
            self._sync_disk_unlocked()
            result = list(self._entries)

        if action_filter and action_filter != "alle":
            result = [e for e in result if e.get("action_key") == action_filter]

        q = (search_query or "").strip().lower()
        if q:
            filtered = []
            for e in result:
                haystack = " ".join([
                    e.get("title", ""),
                    e.get("short_label", ""),
                    e.get("badge", ""),
                    e.get("note", ""),
                    e.get("display_time", ""),
                    e.get("filename", ""),
                    " ".join(e.get("macros", []))
                ]).lower()
                if q in haystack:
                    filtered.append(e)
            result = filtered
        return result

    def get_counts(self):
        with self._lock:
            self._sync_disk_unlocked()
            counts = {"alle": len(self._entries)}
            for k in BODYCAM_ACTION_ORDER:
                counts[k] = 0
            for e in self._entries:
                ak = e.get("action_key", "situation")
                if ak in counts:
                    counts[ak] += 1
            return counts

    def get_bodycam_status(self):
        """
        Ermittelt den aktuellen Bodycam-Status primär aus der aktiven Schicht-Session
        (mit Fallback auf den letzten Dienstbeginn-/Dienstende-Screenshot).
        """
        with self._lock:
            if self._session.get("session_id"):
                if self._session.get("active"):
                    return True, self._session.get("started_display", "")
                return False, self._session.get("ended_at", "").replace("T", " · ")
            for e in self._entries:
                ak = e.get("action_key")
                if ak == "dienstbeginn":
                    return True, e.get("display_time", "")
                if ak == "dienstende":
                    return False, e.get("display_time", "")
        return False, ""

    def update_note(self, entry_id, new_note):
        with self._lock:
            for e in self._entries:
                if e.get("id") == entry_id:
                    e["note"] = str(new_note or "").strip()
                    self._save_unlocked()
                    return e
        return None

    def update_action(self, entry_id, new_action_key):
        meta = BODYCAM_ACTIONS.get(new_action_key)
        if not meta:
            return None
        with self._lock:
            for e in self._entries:
                if e.get("id") == entry_id:
                    e["action_key"] = meta["key"]
                    e["title"] = meta["title"]
                    e["short_label"] = meta["short_label"]
                    e["badge"] = meta["badge"]
                    e["color"] = meta["color"]
                    self._save_unlocked()
                    return e
        return None

    def delete_entry(self, entry_id):
        with self._lock:
            target = None
            for i, e in enumerate(self._entries):
                if e.get("id") == entry_id:
                    target = self._entries.pop(i)
                    break
            if not target:
                return False
            fpath = self.get_filepath(target)
            try:
                if os.path.exists(fpath):
                    os.remove(fpath)
            except Exception:
                pass
            self._save_unlocked()
            return True


# =============================================================================
# BODYCAM-CONTROLLER (KOORDINIERT MAKROS, SCREENSHOT, TOAST & LOCKING)
# =============================================================================

class BodycamController:
    def __init__(self, base_dir, config_getter, logger=None, beep_fn=None):
        self.store = BodycamGalleryStore(base_dir)
        self.get_config = config_getter
        self.log = logger or (lambda msg: print(msg))
        self.play_beep = beep_fn or (lambda freq=1000, dur=120: None)
        self._exec_lock = threading.Lock()
        self.manual_rec_active = False
        self.manual_rec_started_epoch = 0.0
        self._suppress_rec_hk_until = 0.0

    def on_user_pressed_record_hotkey(self):
        """
        Passiver Sync: Wird ausgelöst, wenn der Nutzer direkt seine Aufnahme-Taste
        (z. B. END für Medal 'Lange Aufzeichnung' oder F9 für OBS) drückt.
        Ignoriert eigene synthetische Tastendrücke von ALT+1 / ALT+3.
        """
        if time.time() < self._suppress_rec_hk_until:
            return False
        self.manual_rec_active = not self.manual_rec_active
        if self.manual_rec_active:
            self.manual_rec_started_epoch = time.time()
            self.log("[Bodycam] Aufnahme-Taste erkannt -> Aufnahme AKTIV (sofort synchronisiert)")
        else:
            self.manual_rec_started_epoch = 0.0
            self.log("[Bodycam] Aufnahme-Taste erkannt -> Aufnahme GESTOPPT")
        return True

    def reset_manual_rec_state(self):
        self.manual_rec_active = False
        self.manual_rec_started_epoch = 0.0

    def get_bodycam_cfg(self):
        root_cfg = self.get_config() or {}
        return merge_bodycam_config(root_cfg.get("bodycam"))

    def trigger_action_async(self, action_key, from_ui=False,
                             on_toast=None, on_hide_toast=None,
                             on_gallery_updated=None,
                             on_status_changed=None,
                             qt_grab_fallback=None):
        """
        Startet eine Bodycam-Aktion (optional Aufnahme-Start/Stopp + Makros senden
        + automatischer Screenshot + Video-Zeitstempel) im Hintergrund-Thread.
        """
        if action_key not in BODYCAM_ACTIONS:
            return False
        if not self._exec_lock.acquire(blocking=False):
            self.log(f"[Bodycam] Aktion '{action_key}' übersprungen – vorheriges Makro läuft noch.")
            return False

        def worker():
            try:
                bcfg = self.get_bodycam_cfg()
                meta = BODYCAM_ACTIONS[action_key]
                macros = bcfg.get("macros", {}).get(action_key) or meta["default_macros"]
                auto_ss = bool(bcfg.get("auto_screenshot", True))
                rec_hk = normalize_hotkey_str(bcfg.get("record_hotkey", ""))
                auto_rec = bool(bcfg.get("auto_toggle_recording", True)) and bool(rec_hk)

                # Wenn aus dem F12-Fenster ausgelöst wurde, kurz warten bis Fokus zurück im Spiel ist
                if from_ui:
                    time.sleep(0.55)

                was_active = self.store.get_shift_state().get("active", False)
                rec_started = False
                rec_stopped = False
                recorder_missing_warn = ""

                # Bei Dienstbeginn: Aufnahme-Hotkey (falls konfiguriert & noch nicht manuell gestartet) ausführen
                if action_key == "dienstbeginn":
                    if auto_rec and not was_active and not self.manual_rec_active:
                        self.log(f"[Bodycam] Starte Dienst-Aufnahme via Hotkey '{rec_hk}'")
                        self._suppress_rec_hk_until = time.time() + 1.2
                        send_hotkey_combo(rec_hk)
                        self.manual_rec_active = True
                        self.manual_rec_started_epoch = time.time()
                        rec_started = True
                        time.sleep(0.55)
                    elif auto_rec and self.manual_rec_active:
                        self.log("[Bodycam] Aufnahme läuft bereits (manuell gestartet) – überspringe doppeltes Auslösen der Aufnahme-Taste.")

                    if bool(bcfg.get("check_recorder_running", True)):
                        try:
                            from bodycam_requests import detect_active_recording_status
                            rec_info = detect_active_recording_status(
                                bcfg.get("recorder_process", ""),
                                bcfg.get("recorder_preset", ""),
                                video_dir=bcfg.get("video_dir", "")
                            )
                            st_code = rec_info.get("state")
                            if st_code == "stopped":
                                recorder_missing_warn = f"ACHTUNG: {rec_info['program_label']} läuft NICHT!"
                                self.log(f"[Bodycam Warnung] {rec_info['detail']}")
                                try:
                                    self.play_beep(650, 140)
                                    self.play_beep(500, 180)
                                except Exception:
                                    pass
                            elif st_code == "wrong_app":
                                wrong_name = rec_info.get("captured_app", "anderes Fenster")
                                recorder_missing_warn = f"ACHTUNG: {rec_info['program_label']} nimmt '{wrong_name}' auf (NICHT GTA)!"
                                self.log(f"[Bodycam Warnung] {rec_info['detail']}")
                                try:
                                    self.play_beep(780, 120)
                                    self.play_beep(560, 160)
                                except Exception:
                                    pass
                            elif st_code == "idle":
                                recorder_missing_warn = f"ACHTUNG: {rec_info['program_label']} offen, nimmt aber NICHT auf!"
                                self.log(f"[Bodycam Warnung] {rec_info['detail']}")
                                try:
                                    self.play_beep(750, 120)
                                    self.play_beep(580, 160)
                                except Exception:
                                    pass
                            elif st_code == "recording":
                                self.log(f"[Bodycam] Aktive Aufnahme bestätigt: {rec_info['detail']}")
                        except Exception as re_err:
                            self.log(f"[Bodycam Recording Check Error] {re_err}")

                    self.store.start_shift_session()
                    if on_status_changed:
                        on_status_changed()

                self.log(f"[Bodycam] Starte Aktion '{action_key}' ({len(macros)} Makro-Zeilen)")
                send_chat_macro_lines(
                    lines=macros,
                    chat_key=bcfg.get("chat_key", "t"),
                    paste_mode=bool(bcfg.get("paste_mode", True)),
                    chat_open_delay_ms=int(bcfg.get("chat_open_delay_ms", 180)),
                    line_delay_ms=int(bcfg.get("line_delay_ms", 650)),
                )

                entry = None
                if auto_ss:
                    if on_hide_toast:
                        on_hide_toast()
                    ss_delay = max(0.15, float(bcfg.get("screenshot_delay_ms", 700)) / 1000.0)
                    time.sleep(ss_delay)
                    entry = self.store.capture_and_add(
                        action_key=action_key,
                        macros=macros,
                        qt_grab_fallback=qt_grab_fallback,
                    )
                    if entry:
                        self.log(f"[Bodycam] Screenshot gespeichert: {entry['filename']} (Video @ {entry.get('video_timestamp') or '--'})")
                    else:
                        self.log("[Bodycam] Warnung: Screenshot konnte nicht erstellt werden.")

                # Bei Dienstende: NACH Makro & Screenshot die Aufnahme sauber beenden + Schicht schließen
                if action_key == "dienstende":
                    if auto_rec and (was_active or self.manual_rec_active):
                        time.sleep(0.8)
                        self.log(f"[Bodycam] Beende Dienst-Aufnahme via Hotkey '{rec_hk}'")
                        self._suppress_rec_hk_until = time.time() + 1.2
                        send_hotkey_combo(rec_hk)
                        rec_stopped = True
                    self.reset_manual_rec_state()
                    self.store.end_shift_session()
                    if on_status_changed:
                        on_status_changed()

                # Akustisches Feedback
                try:
                    if action_key == "dienstbeginn":
                        self.play_beep(1150, 80)
                        self.play_beep(1550, 110)
                    elif action_key == "dienstende":
                        self.play_beep(1250, 80)
                        self.play_beep(850, 130)
                    else:
                        self.play_beep(1350, 100)
                except Exception:
                    pass

                if on_gallery_updated and (entry or action_key in ("dienstbeginn", "dienstende")):
                    on_gallery_updated()
                if on_status_changed:
                    on_status_changed()

                if on_toast:
                    vts = entry.get("video_timestamp", "") if entry else ""
                    vts_suffix = f" · Video @ {vts}" if vts else ""
                    rec_suffix = ""
                    if rec_started:
                        rec_suffix = " · Aufnahme gestartet"
                    elif rec_stopped:
                        rec_suffix = " · Aufnahme gestoppt"

                    if auto_ss and entry:
                        sub = f"Makros gesendet & Screenshot gespeichert{vts_suffix}{rec_suffix}"
                    elif auto_ss:
                        sub = f"Makros gesendet (Screenshot fehlgeschlagen){rec_suffix}"
                    else:
                        sub = f"Makros erfolgreich in den Chat gesendet{rec_suffix}"
                    if recorder_missing_warn:
                        on_toast(
                            f"⚠ {recorder_missing_warn}",
                            sub,
                            "#f7bd2e"
                        )
                    else:
                        on_toast(f"Bodycam · {meta['short_label']}", sub, meta["color"])

            except Exception as e:
                self.log(f"[Bodycam Error] {e}")
                if on_toast:
                    on_toast("Bodycam Fehler", str(e), "#ef4444")
            finally:
                self._exec_lock.release()

        threading.Thread(target=worker, daemon=True).start()
        return True
