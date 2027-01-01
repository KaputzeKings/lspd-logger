import os
import re
import json
import time
import shutil
import ctypes
import datetime
import subprocess
import threading
from ctypes import wintypes

import requests

from bodycam_manager import format_duration_hms, BODYCAM_ACTIONS

try:
    import cv2
except Exception:
    cv2 = None


# =============================================================================
# 1. AUFNAHMEPROGRAMM PROZESS-CHECK (WIN32 TOOLHELP32, KEIN KONSOLE-FLACKERN)
# =============================================================================

RECORDER_PRESETS = {
    "Medal (Full-Session)": {
        "processes": "Medal.exe, MedalEncoder.exe",
        "subdir": os.path.join("Videos", "Medal", "Clips"),
    },
    "OBS Studio": {
        "processes": "obs64.exe, obs32.exe",
        "subdir": "Videos",
    },
    "NVIDIA App / ShadowPlay": {
        "processes": "NVIDIA Overlay.exe, NVIDIA Share.exe, nvcontainer.exe",
        "subdir": "Videos",
    },
    "AMD Software / ReLive": {
        "processes": "AMDRSServ.exe, RadeonSoftware.exe",
        "subdir": "Videos",
    },
    "Benutzerdefiniert": {
        "processes": "",
        "subdir": "Videos",
    },
}


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def list_running_process_names():
    """Liest alle laufenden Windows-Prozessnamen blitzschnell über CreateToolhelp32Snapshot."""
    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
    k32.Process32NextW.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.restype = wintypes.BOOL

    names = set()
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return names
    try:
        pe = _PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                if pe.szExeFile:
                    names.add(pe.szExeFile.lower())
                if not k32.Process32NextW(snap, ctypes.byref(pe)):
                    break
    finally:
        k32.CloseHandle(snap)
    return names


def check_recorder_process(process_spec, preset_name=""):
    """
    Prüft, ob mindestens einer der konfigurierten Aufnahme-Prozesse läuft.
    Gibt (is_running: bool, matched_name: str, target_list: list[str]) zurück.
    """
    spec = (process_spec or "").strip()
    if not spec and preset_name in RECORDER_PRESETS:
        spec = RECORDER_PRESETS[preset_name]["processes"]

    targets = [p.strip() for p in re.split(r"[,;|\n]+", spec) if p.strip()]
    if not targets:
        return True, "", []

    running = list_running_process_names()
    for t in targets:
        tl = t.lower()
        tl_exe = tl if tl.endswith(".exe") else tl + ".exe"
        if tl in running or tl_exe in running:
            return True, t, targets
        # Teilmatch (z.B. 'medal' trifft 'medal.exe')
        for r in running:
            if tl in r:
                return True, r, targets
    return False, "", targets


def _read_file_tail_text(filepath, max_bytes=48000):
    try:
        size = os.path.getsize(filepath)
        with open(filepath, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
            raw = f.read()
        return raw.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _is_file_exclusively_locked(filepath):
    """Prüft ohne die Datei zu verändern, ob ein Aufnahmeprogramm sie gerade aktiv schreibt."""
    try:
        GENERIC_READ = 0x80000000
        OPEN_EXISTING = 3
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
        )
        k32.CreateFileW.restype = wintypes.HANDLE
        h = k32.CreateFileW(filepath, GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
        if h == INVALID_HANDLE_VALUE:
            err = ctypes.windll.kernel32.GetLastError()
            return err == 32  # ERROR_SHARING_VIOLATION
        k32.CloseHandle(h)
        return False
    except Exception:
        return False


GTA_CAPTURE_KEYWORDS = (
    "grand theft auto", "gta", "fivem", "ragemp", "rage multiplayer", "rage mp",
    "grandrp", "grand rp", "alt:v", "altv", "screen", "desktop", "monitor", "display",
    "fullscreen", "vollbild", "rockstar", "los santos", "gtav"
)

GTA_PROCESS_NAMES = (
    "gta5.exe", "gta5_enhanced.exe", "gtav.exe", "ragemp_v.exe", "ragemp.exe",
    "grandrp.exe", "fivem.exe", "fivem_gtaprocess.exe", "fivem_b", "altv.exe"
)


_GTA_CACHE_LOCK = threading.Lock()
_GTA_CACHE = {"ts": 0.0, "val": False}


def is_gta_game_running(max_age=1.2):
    """Prüft blitzschnell (mit kurzem TTL-Cache), ob GrandRP (RAGEMP / GTA V) oder FiveM gerade wirklich läuft."""
    now = time.monotonic()
    with _GTA_CACHE_LOCK:
        if max_age > 0 and (now - _GTA_CACHE["ts"]) < max_age:
            return _GTA_CACHE["val"]
    running = list_running_process_names()
    found = False
    for p in running:
        for kw in GTA_PROCESS_NAMES:
            if p == kw or p.startswith(kw):
                found = True
                break
        if found:
            break
    with _GTA_CACHE_LOCK:
        _GTA_CACHE["ts"] = time.monotonic()
        _GTA_CACHE["val"] = found
    return found


def _get_medal_rpc_captured_app():
    """
    Liest aus %APPDATA%\\Medal\\.logs\\discord-rpc.log, WELCHES Spiel/Fenster Medal
    gerade erfasst und OB es 'Recording' (echte Vollaufnahme) oder nur 'Clipping'
    (passiver Clip-Buffer / Instant Replay) meldet.
    Gibt (has_info: bool, is_active: bool, mode_word: str, app_name: str) zurück.
    """
    appdata = os.environ.get("APPDATA", "")
    rpc_log = os.path.join(appdata, "Medal", ".logs", "discord-rpc.log")
    if not appdata or not os.path.isfile(rpc_log):
        return False, False, "", ""

    tail = _read_file_tail_text(rpc_log, max_bytes=48000)
    if "NEW LOGS STARTING" in tail:
        tail = tail.rsplit("NEW LOGS STARTING", 1)[-1]

    last_mode = ""
    last_push = None
    last_clear_idx = -1
    last_push_idx = -1

    lines = tail.splitlines()
    for idx, line in enumerate(lines):
        if "Clearing activity update through RPC" in line:
            last_clear_idx = idx
        elif "Pushing activity update through RPC:" in line:
            m = re.search(r"Pushing activity update through RPC:\s*(Clipping|Recording|Playing)?\s*(.+)$", line, re.IGNORECASE)
            if m:
                last_mode = (m.group(1) or "").strip().lower()
                last_push = m.group(2).strip()
                last_push_idx = idx

    if last_push_idx == -1 and last_clear_idx == -1:
        return False, False, "", ""
    if last_push_idx > last_clear_idx and last_push:
        return True, True, last_mode, last_push
    return True, False, "", ""


def _check_medal_recording_state(video_dir=""):
    """
    Prüft den Medal-Status OHNE falsches 'MEDAL REC' beim passiven 'Clipt jetzt' (15m Clip-Buffer)!
    In Medal bedeutet 'capturing' im Log bereits den normalen Clip-Buffer ('Clipt jetzt: GTA V'),
    NICHT unbedingt eine gestartete 'Lange Aufzeichnung' (z. B. Taste END).
    Daher gilt:
      - Aktiv wachsende/geschriebene Video-Datei auf der Platte -> 'recording'
      - Medal 'capturing' (Clipt jetzt) -> 'standby' (Medal bereit, KEIN falsches MEDAL REC!)
      - Medal 'ready'/'running'/'inactive' -> 'idle'
    (Für sofortige <0.1s Erkennung der 'Langen Aufzeichnung' wird zusätzlich die konfigurierte
    Aufnahme-Taste wie END passiv mitgetrackt!)
    """
    # 1. Echte aktiv wachsende Video-Datei (falls direkt auf Platte geschrieben wird)
    disk_rec, disk_msg = _check_active_disk_recording(video_dir)
    if disk_rec:
        return "recording", disk_msg, ""

    appdata = os.environ.get("APPDATA", "")
    log_path = os.path.join(appdata, "Medal", ".logs", "recorder-management.log")
    last_state = ""
    if appdata and os.path.isfile(log_path):
        tail = _read_file_tail_text(log_path, max_bytes=12000)
        if "NEW LOGS STARTING" in tail:
            tail = tail.rsplit("NEW LOGS STARTING", 1)[-1]
        matches = re.findall(r"recorder state:\s*[a-zA-Z0-9_]+\s*->\s*([a-zA-Z0-9_]+)", tail, re.IGNORECASE)
        if matches:
            last_state = matches[-1].lower()

    if last_state and last_state != "capturing":
        return "idle", f"Medal offen ({last_state})", ""

    has_rpc, rpc_active, rpc_mode, rpc_app = _get_medal_rpc_captured_app()

    if has_rpc and not rpc_active and last_state != "capturing":
        return "idle", "Medal offen, kein Spiel aktiv", ""

    if last_state == "capturing":
        gta_running = is_gta_game_running()
        if has_rpc and rpc_active and rpc_app:
            low_app = rpc_app.lower()
            is_gta_or_screen = any(kw in low_app for kw in GTA_CAPTURE_KEYWORDS)
            if is_gta_or_screen or gta_running:
                return "standby", f"Medal bereit (Clipt jetzt: {rpc_app})", rpc_app
            return "wrong_app", f"Medal hängt an '{rpc_app}' – NICHT GTA/GrandRP!", rpc_app
        return "standby", "Medal bereit (Clip-Buffer aktiv)", ""

    return "idle", "Medal offen, nimmt aktuell NICHT auf", ""


def _check_obs_recording_state(video_dir=""):
    """
    Prüft den ECHTEN OBS-Studio Aufnahmestatus über das aktuelle OBS-Log
    ('==== Recording Start ====' vs. '==== Recording Stop ====') + Datei-Check.
    """
    appdata = os.environ.get("APPDATA", "")
    logs_dir = os.path.join(appdata, "obs-studio", "logs")
    if appdata and os.path.isdir(logs_dir):
        try:
            txt_files = [
                os.path.join(logs_dir, f)
                for f in os.listdir(logs_dir)
                if f.lower().endswith(".txt")
            ]
            if txt_files:
                latest_log = max(txt_files, key=os.path.getmtime)
                tail = _read_file_tail_text(latest_log, max_bytes=64000)
                idx_start = tail.rfind("==== Recording Start ====")
                idx_stop = tail.rfind("==== Recording Stop ====")
                idx_shut = tail.rfind("==== Shutting down ====")
                if idx_start != -1 and idx_start > idx_stop and idx_start > idx_shut:
                    return True, "OBS Studio nimmt aktiv auf", "recording"
                if idx_shut > idx_start or idx_stop >= idx_start:
                    # Noch kurz prüfen, ob gerade eine Datei aktiv geschrieben wird
                    disk_rec, disk_msg = _check_active_disk_recording(video_dir)
                    if disk_rec:
                        return True, disk_msg, "recording"
                    return False, "OBS Studio offen, nimmt NICHT auf", "idle"
        except Exception:
            pass

    disk_rec, disk_msg = _check_active_disk_recording(video_dir)
    if disk_rec:
        return True, disk_msg, "recording"
    return False, "OBS Studio offen, nimmt NICHT auf", "idle"


def _check_active_disk_recording(video_dir=""):
    """
    Universeller Check für ShadowPlay / ReLive / OBS / Sonstige:
    Prüft ob eine Video-Datei im Aufnahme-Ordner gerade frisch geschrieben (<= 12 Sek.)
    oder zum Schreiben exklusiv gesperrt ist.
    """
    if not video_dir or not os.path.isdir(video_dir):
        return False, ""
    now = time.time()
    recent_exts = (".mp4", ".mkv", ".mov", ".flv", ".ts", ".webm", ".dvr")
    try:
        checked = 0
        for root, dirs, files in os.walk(video_dir):
            dirs[:] = [d for d in dirs if d.lower() not in ("clips_export", "__pycache__", "thumbnails")]
            for fn in files:
                if not fn.lower().endswith(recent_exts):
                    continue
                fp = os.path.join(root, fn)
                checked += 1
                if checked > 120:
                    break
                try:
                    mt = os.path.getmtime(fp)
                    age = now - mt
                    if age <= 12.0:
                        return True, f"Aktive Video-Aufnahme erkannt ({fn})"
                    if age <= 600.0 and _is_file_exclusively_locked(fp):
                        return True, f"Video-Datei wird aktiv geschrieben ({fn})"
                except Exception:
                    pass
    except Exception:
        pass
    return False, ""


_REC_STATUS_CACHE_LOCK = threading.Lock()
_REC_STATUS_CACHE = {}
_REC_BG_REFRESHING = set()


def get_cached_recording_status(process_spec, preset_name="", video_dir="", max_age=2.0):
    """
    Non-blocking Variante für die UI: Gibt sofort den zuletzt gecachten Status zurück (0 ms)
    und aktualisiert im Hintergrund-Thread, falls der Cache abgelaufen ist.
    """
    key = (str(process_spec or ""), str(preset_name or ""), str(video_dir or ""))
    now = time.monotonic()
    cached = None
    needs_refresh = False
    with _REC_STATUS_CACHE_LOCK:
        entry = _REC_STATUS_CACHE.get(key)
        if entry is not None:
            cached = dict(entry["val"])
            if (now - entry["ts"]) >= max_age:
                needs_refresh = True
        else:
            needs_refresh = True

        if needs_refresh and key not in _REC_BG_REFRESHING:
            _REC_BG_REFRESHING.add(key)
            def _bg():
                try:
                    detect_active_recording_status(process_spec, preset_name, video_dir=video_dir, max_age=0.0)
                finally:
                    with _REC_STATUS_CACHE_LOCK:
                        _REC_BG_REFRESHING.discard(key)
            threading.Thread(target=_bg, daemon=True).start()

    if cached is not None:
        return cached
    program_label = (preset_name or "Aufnahme").split(" ")[0]
    return {
        "state": "standby",
        "process_running": True,
        "is_recording": False,
        "program_label": program_label,
        "matched_process": "",
        "captured_app": "",
        "detail": f"{program_label} wird geprüft...",
    }


def detect_active_recording_status(process_spec, preset_name="", video_dir="", max_age=1.1):
    """
    Echter 3-Stufen-Aufnahmestatus-Check (mit kurzem TTL-Cache gegen Doppel-Scans):
      - 'recording': Programm läuft UND nimmt wirklich aktiv auf!
      - 'idle':      Programm ist offen, nimmt aber NICHT auf!
      - 'stopped':   Aufnahmeprogramm läuft gar nicht!
      - 'disabled':  Kein Prozess konfiguriert.
    """
    key = (str(process_spec or ""), str(preset_name or ""), str(video_dir or ""))
    now = time.monotonic()
    if max_age > 0:
        with _REC_STATUS_CACHE_LOCK:
            entry = _REC_STATUS_CACHE.get(key)
            if entry is not None and (now - entry["ts"]) < max_age:
                return dict(entry["val"])

    def _store_and_return(res):
        with _REC_STATUS_CACHE_LOCK:
            _REC_STATUS_CACHE[key] = {"ts": time.monotonic(), "val": dict(res)}
        return res

    program_label = (preset_name or "Aufnahme").split(" ")[0]
    proc_ok, matched_proc, targets = check_recorder_process(process_spec, preset_name)
    if not targets:
        return _store_and_return({
            "state": "disabled",
            "process_running": True,
            "is_recording": False,
            "program_label": program_label,
            "matched_process": "",
            "detail": "Kein Aufnahmeprogramm konfiguriert",
        })

    if not proc_ok:
        return _store_and_return({
            "state": "stopped",
            "process_running": False,
            "is_recording": False,
            "program_label": program_label,
            "matched_process": "",
            "detail": f"{program_label} läuft nicht ({', '.join(targets)})",
        })

    # Programm läuft -> jetzt ECHTEN aktiven Aufnahmestatus prüfen!
    low_preset = (preset_name or "").lower()
    low_spec = (process_spec or "").lower()
    is_medal = ("medal" in low_preset) or ("medal" in low_spec)
    is_obs = ("obs" in low_preset) or ("obs64" in low_spec) or ("obs32" in low_spec)

    if is_medal:
        m_state, detail, captured_app = _check_medal_recording_state(video_dir=video_dir)
        return _store_and_return({
            "state": m_state,
            "process_running": True,
            "is_recording": (m_state == "recording"),
            "program_label": program_label,
            "matched_process": matched_proc,
            "captured_app": captured_app,
            "detail": detail,
        })
    elif is_obs:
        rec_on, detail, _ = _check_obs_recording_state(video_dir=video_dir)
    else:
        rec_on, detail = _check_active_disk_recording(video_dir=video_dir)
        if not rec_on:
            detail = f"{program_label} offen, keine aktive Aufnahme-Datei im Video-Ordner"

    return _store_and_return({
        "state": "recording" if rec_on else "idle",
        "process_running": True,
        "is_recording": bool(rec_on),
        "program_label": program_label,
        "matched_process": matched_proc,
        "captured_app": "",
        "detail": detail,
    })


# =============================================================================
# 2. DEUTSCHER DATUMS- & UHRZEIT-PARSER FÜR BODYCAM-ANFORDERUNGEN
# =============================================================================

def parse_german_datetime_from_text(text, reference_dt=None):
    """
    Extrahiert Datum und Uhrzeit aus einem deutschen Anforderungstext.
    Beispiele:
      '09.12.2026 16:45' / '09.12.2026 um 16:45 Uhr' / '09.12. 16:45:12'
      '2026-12-09 16:45' / 'heute um 16:45 Uhr' / '16:45'
    Gibt (datetime | None, matched_str) zurück.
    """
    if not text:
        return None, ""
    ref = reference_dt or datetime.datetime.now()
    s = str(text).strip()

    # 1. Vollständiges deutsches Datum + Uhrzeit: DD.MM.YYYY ... HH:MM(:SS)
    m = re.search(
        r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?\s*(?:um|gegen|ab|ca\.?|[-–|,])?\s*(\d{1,2})[:.](\d{2})(?::(\d{2}))?",
        s, re.IGNORECASE
    )
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        yr_raw = m.group(3)
        if yr_raw:
            year = int(yr_raw)
            if year < 100:
                year += 2000
        else:
            year = ref.year
        hr, mn, sc = int(m.group(4)), int(m.group(5)), int(m.group(6) or 0)
        try:
            return datetime.datetime(year, month, day, hr, mn, sc), m.group(0).strip()
        except ValueError:
            pass

    # 2. ISO-Datum + Uhrzeit: YYYY-MM-DD HH:MM(:SS)
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})\s*[T ]?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if m:
        try:
            dt = datetime.datetime(
                int(m.group(1)), int(m.group(2)), int(m.group(3)),
                int(m.group(4)), int(m.group(5)), int(m.group(6) or 0)
            )
            return dt, m.group(0).strip()
        except ValueError:
            pass

    # 3. Uhrzeit und Datum getrennt im selben Text
    date_part = None
    md = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", s)
    if md:
        d, mo = int(md.group(1)), int(md.group(2))
        yr = int(md.group(3)) if md.group(3) else ref.year
        if yr < 100:
            yr += 2000
        try:
            date_part = datetime.date(yr, mo, d)
        except ValueError:
            date_part = None
    elif re.search(r"\bgestern\b", s, re.IGNORECASE):
        date_part = (ref - datetime.timedelta(days=1)).date()

    # 4. Nur Uhrzeit: HH:MM(:SS) (bevorzugt mit 'Uhr' oder 'um/ca.')
    mt = re.search(r"(?:um|gegen|ca\.?)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(?:uhr)?", s, re.IGNORECASE)
    if mt:
        hr, mn, sc = int(mt.group(1)), int(mt.group(2)), int(mt.group(3) or 0)
        if 0 <= hr <= 23 and 0 <= mn <= 59 and 0 <= sc <= 59:
            base_date = date_part or ref.date()
            try:
                dt = datetime.datetime(base_date.year, base_date.month, base_date.day, hr, mn, sc)
                # Falls kein Datum angegeben und Uhrzeit > 15 Min. in der Zukunft liegt -> wahrscheinlich gestern
                if date_part is None and dt > ref + datetime.timedelta(minutes=15):
                    dt = dt - datetime.timedelta(days=1)
                return dt, mt.group(0).strip()
            except ValueError:
                pass

    return None, ""


# =============================================================================
# 3. VIDEO-SCANNER, ZEITCODE-BERECHNUNG (±3 MIN), SKIP & FFMPEG CLIP-CUTTER
# =============================================================================

VIDEO_EXTENSIONS = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".flv")


def get_video_duration_sec(video_path):
    """Ermittelt die Videolänge in Sekunden über OpenCV (schnell) oder ffprobe."""
    if cv2 is not None:
        try:
            cap = cv2.VideoCapture(video_path)
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
                frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
                cap.release()
                if fps > 0.1 and frames > 0:
                    return float(frames / fps)
            else:
                cap.release()
        except Exception:
            pass

    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            res = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", video_path],
                capture_output=True, text=True, timeout=6,
                creationflags=0x08000000
            )
            if res.returncode == 0 and res.stdout.strip():
                return float(res.stdout.strip())
        except Exception:
            pass
    return 0.0


def scan_video_recordings(video_dir, max_files=200):
    """
    Durchsucht den Aufnahme-Ordner (inkl. Unterordner) nach Video-Dateien und
    berechnet geschätzte Start-/Endzeiten.
    """
    if not video_dir or not os.path.isdir(video_dir):
        return []

    found = []
    for root, dirs, files in os.walk(video_dir):
        # Keine generierten Beweis-Clips erneut einscannen
        dirs[:] = [d for d in dirs if d.lower() not in ("clips_export", "__pycache__", "thumbnails", "temp")]
        for fn in files:
            if fn.lower().endswith(VIDEO_EXTENSIONS):
                fp = os.path.join(root, fn)
                try:
                    st = os.stat(fp)
                    found.append((st.st_mtime, st.st_ctime, st.st_size, fp))
                except Exception:
                    pass

    found.sort(key=lambda x: x[0], reverse=True)
    results = []
    for mtime, ctime, size, fp in found[:max_files]:
        if size < 100_000:  # <100 KB ignorieren (kaputte/leere Temp-Dateien)
            continue
        results.append({
            "path": fp,
            "filename": os.path.basename(fp),
            "mtime": mtime,
            "ctime": ctime,
            "size_mb": round(size / (1024 * 1024), 1),
        })
    return results


def extract_medal_filename_start_epoch(filename):
    """
    Medal kodiert die exakte Start-Uhrzeit direkt im Dateinamen, z. B.:
    'MedalTVMoonSweepers20261124204535722.mp4' -> 2026-11-24 20:45:35
    """
    m = re.search(r"(20\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})", str(filename or ""))
    if not m:
        return None
    try:
        dt = datetime.datetime(
            int(m.group(1)), int(m.group(2)), int(m.group(3)),
            int(m.group(4)), int(m.group(5)), int(m.group(6))
        )
        return dt.timestamp()
    except ValueError:
        return None


def find_matching_video_for_time(video_dir, target_epoch, shift_start_epoch=None, shift_end_epoch=None):
    """
    Findet die passende Dienst-Aufnahme-Datei (.mp4/.mkv/...) für den gesuchten Zeitpunkt.
    Nutzt Medal-Dateinamen-Zeitstempel (exakt!) oder Dateizeit + Videodauer (mtime - duration).
    """
    videos = scan_video_recordings(video_dir)
    if not videos:
        return None

    best = None
    best_score = float("inf")

    for v in videos:
        # Grober Vorfilter: Datei muss zeitlich in der Nähe des Ziels liegen (±18 Std.)
        fn_start = extract_medal_filename_start_epoch(v["filename"])
        if fn_start is None and abs(v["mtime"] - target_epoch) > 18 * 3600 and abs(v["ctime"] - target_epoch) > 18 * 3600:
            continue
        if fn_start is not None and abs(fn_start - target_epoch) > 18 * 3600:
            continue

        dur = get_video_duration_sec(v["path"])
        if fn_start is not None:
            est_start = fn_start
            est_end = (fn_start + dur) if dur > 1.0 else max(v["mtime"], fn_start + 60)
        elif dur > 1.0:
            est_start = v["mtime"] - dur
            est_end = v["mtime"]
        else:
            est_start = min(v["ctime"], v["mtime"])
            est_end = v["mtime"]

        v["duration_sec"] = dur
        v["est_start_epoch"] = est_start
        v["est_end_epoch"] = est_end

        # 1. Perfekter Treffer: target_epoch liegt im Video-Zeitraum (mit ±3 Min. Toleranz)
        if (est_start - 180) <= target_epoch <= (est_end + 180):
            # Wenn Schicht bekannt ist, bevorzuge Video dessen Startzeit nah an shift_start_epoch liegt
            if shift_start_epoch:
                score = abs(est_start - shift_start_epoch)
            else:
                score = 0.0
            if score < best_score:
                best_score = score
                best = v
        # 2. Alternativ: Video überlappt mit Schicht-Start
        elif shift_start_epoch and abs(est_start - shift_start_epoch) <= 600:
            score = 1000.0 + abs(est_start - shift_start_epoch)
            if score < best_score:
                best_score = score
                best = v

    return best


def analyze_bodycam_request(requested_dt, store, video_dir="", buffer_minutes=3):
    """
    Kern-Analyse für eine Bodycam-Anforderung (z.B. '09.12.2026 16:45'):
    1. Sucht die zugehörige Schicht aus bodycam_shifts.json (exakte Start-Uhrzeit)
    2. Sucht die passende Video-Datei im Aufnahme-Ordner
    3. Berechnet exakten Zeitcode sowie [Zeitcode - 3 Min.] bis [Zeitcode + 3 Min.]
    4. Sammelt automatisch die passenden Makro-Screenshots (Dienstbeginn + Abspeicherung/Dienstende)
    """
    req_epoch = requested_dt.timestamp()
    buf_sec = max(1, int(buffer_minutes or 3)) * 60

    # 1. Passende Schicht im Archiv suchen
    shifts = store.get_shifts_archive()
    matched_shift = None
    now_epoch = time.time()

    for sh in shifts:
        s_start = float(sh.get("started_epoch", 0.0) or 0.0)
        if s_start <= 0:
            continue
        is_active = bool(sh.get("active", False))
        s_end = now_epoch if is_active else float(sh.get("ended_epoch", 0.0) or 0.0)
        if s_end <= s_start:
            # Falls Dienstende nie gedrückt wurde, nimm max 12 Std. Schichtfenster an
            s_end = s_start + 12 * 3600
        if (s_start - 180) <= req_epoch <= (s_end + 600):
            matched_shift = sh
            break

    shift_start = float(matched_shift.get("started_epoch", 0.0)) if matched_shift else None
    shift_end = None
    if matched_shift:
        shift_end = now_epoch if matched_shift.get("active") else float(matched_shift.get("ended_epoch", 0.0) or 0.0)

    # 2. Passende Video-Datei im Aufnahme-Ordner suchen
    matched_video = find_matching_video_for_time(
        video_dir=video_dir,
        target_epoch=req_epoch,
        shift_start_epoch=shift_start,
        shift_end_epoch=shift_end,
    )

    # 3. Referenz-Startzeit bestimmen (Schicht-Start hat Vorrang falls vorhanden, sonst Video-Start)
    rec_start_epoch = None
    rec_source = "none"
    if shift_start and shift_start > 0:
        rec_start_epoch = shift_start
        rec_source = "shift"
        # Falls Video vorhanden und innerhalb von 10 Min. zur Schicht gestartet wurde, ist Video-Start für Player-Skip noch genauer!
        if matched_video and matched_video.get("duration_sec", 0) > 10:
            v_start = matched_video["est_start_epoch"]
            if abs(v_start - shift_start) <= 600:
                rec_start_epoch = v_start
                rec_source = "video_synced"
    elif matched_video:
        rec_start_epoch = matched_video["est_start_epoch"]
        rec_source = "video_only"

    exact_sec = None
    skip_start_sec = None
    clip_end_sec = None
    exact_tc = "--:--:--"
    skip_start_tc = "--:--:--"
    clip_end_tc = "--:--:--"
    rec_start_display = "Unbekannt"

    if rec_start_epoch is not None:
        rec_start_display = datetime.datetime.fromtimestamp(rec_start_epoch).strftime("%d.%m.%Y · %H:%M:%S")
        exact_sec = max(0, int(round(req_epoch - rec_start_epoch)))
        skip_start_sec = max(0, exact_sec - buf_sec)
        clip_end_sec = exact_sec + buf_sec
        if matched_video and matched_video.get("duration_sec", 0) > 1.0:
            max_dur = int(matched_video["duration_sec"])
            exact_sec = min(exact_sec, max_dur)
            skip_start_sec = min(skip_start_sec, max_dur)
            clip_end_sec = min(clip_end_sec, max_dur)
        exact_tc = format_duration_hms(exact_sec)
        skip_start_tc = format_duration_hms(skip_start_sec)
        clip_end_tc = format_duration_hms(clip_end_sec)

    # 4. Passende Makro-Screenshots der Schicht finden (Dienstbeginn + Abspeicherung/Situation/Uniform/Dienstende)
    all_entries = store.list_entries()
    matched_entries = []
    if matched_shift and matched_shift.get("session_id"):
        sid = matched_shift["session_id"]
        matched_entries = [e for e in all_entries if e.get("session_id") == sid]

    if not matched_entries:
        # Zeitfenster-Fallback: alle Bodycam-Screenshots im Bereich [Start - 5 Min, Ziel + 4 Std]
        win_start = (rec_start_epoch - 300) if rec_start_epoch else (req_epoch - 6 * 3600)
        win_end = (shift_end + 600) if (shift_end and shift_end > req_epoch) else (req_epoch + 4 * 3600)
        for e in all_entries:
            try:
                e_dt = datetime.datetime.fromisoformat(e.get("timestamp", ""))
                e_ep = e_dt.timestamp()
                if win_start <= e_ep <= win_end:
                    matched_entries.append(e)
            except Exception:
                pass

    # Chronologisch sortieren (Dienstbeginn zuerst -> Situation/Uniform -> Dienstende)
    matched_entries.sort(key=lambda e: e.get("timestamp", ""))

    # Intelligente Vorauswahl: Dienstbeginn + nächstliegende Abspeicherung (Situation nach req_dt oder Dienstende) + Uniformwechsel davor
    preselected_ids = set()
    dienstbeginn_entries = [e for e in matched_entries if e.get("action_key") == "dienstbeginn"]
    if dienstbeginn_entries:
        preselected_ids.add(dienstbeginn_entries[0]["id"])

    # Nächste Abspeicherung nach oder nahe der angeforderten Uhrzeit
    save_candidates = [e for e in matched_entries if e.get("action_key") in ("situation", "dienstende")]
    after_saves = []
    for e in save_candidates:
        try:
            e_ep = datetime.datetime.fromisoformat(e.get("timestamp", "")).timestamp()
            if e_ep >= req_epoch - 180:
                after_saves.append((abs(e_ep - req_epoch), e))
        except Exception:
            pass
    if after_saves:
        after_saves.sort(key=lambda x: x[0])
        preselected_ids.add(after_saves[0][1]["id"])
    elif save_candidates:
        preselected_ids.add(save_candidates[-1]["id"])

    # Uniformwechsel vor der Situation ebenfalls vorauswählen
    for e in matched_entries:
        if e.get("action_key") == "uniformwechsel":
            try:
                e_ep = datetime.datetime.fromisoformat(e.get("timestamp", "")).timestamp()
                if e_ep <= req_epoch + 60:
                    preselected_ids.add(e["id"])
            except Exception:
                pass

    # Falls nur wenige Einträge, Dienstende zusätzlich vormerken wenn keine Situation vorhanden
    if not preselected_ids and matched_entries:
        for e in matched_entries[:4]:
            preselected_ids.add(e["id"])

    return {
        "requested_dt": requested_dt,
        "requested_display": requested_dt.strftime("%d.%m.%Y · %H:%M:%S"),
        "buffer_minutes": int(buffer_minutes or 3),
        "matched_shift": matched_shift,
        "matched_video": matched_video,
        "rec_start_epoch": rec_start_epoch,
        "rec_start_display": rec_start_display,
        "rec_source": rec_source,
        "exact_sec": exact_sec,
        "skip_start_sec": skip_start_sec,
        "clip_end_sec": clip_end_sec,
        "exact_tc": exact_tc,
        "skip_start_tc": skip_start_tc,
        "clip_end_tc": clip_end_tc,
        "matched_entries": matched_entries,
        "preselected_ids": preselected_ids,
    }


def find_video_player():
    """Sucht nach VLC oder MPV für direktes Springen zum exakten Video-Zeitcode."""
    vlc_candidates = [
        shutil.which("vlc"),
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
    ]
    for p in vlc_candidates:
        if p and os.path.isfile(p):
            return "vlc", p

    mpv = shutil.which("mpv")
    if mpv and os.path.isfile(mpv):
        return "mpv", mpv

    return "default", ""


def find_ffmpeg():
    p = shutil.which("ffmpeg")
    if p and os.path.isfile(p):
        return p
    winget = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "ffmpeg.exe")
    if os.path.isfile(winget):
        return winget
    return ""


def open_video_at_offset(video_path, start_sec=0):
    """
    Öffnet das Video direkt an start_sec (in VLC/MPV automatisch geskippt,
    sonst im Windows Standard-Player). Gibt (player_kind, message) zurück.
    """
    if not video_path or not os.path.isfile(video_path):
        return "error", "Video-Datei nicht gefunden."

    sec = max(0, int(start_sec or 0))
    kind, exe = find_video_player()
    try:
        if kind == "vlc":
            subprocess.Popen([exe, f"--start-time={sec}", video_path])
            return "vlc", f"In VLC ab {format_duration_hms(sec)} geöffnet!"
        if kind == "mpv":
            subprocess.Popen([exe, f"--start={sec}", video_path])
            return "mpv", f"In MPV ab {format_duration_hms(sec)} geöffnet!"
        os.startfile(video_path)
        return "default", f"Im Standard-Player geöffnet – springe zu {format_duration_hms(sec)} (in Zwischenablage kopiert)."
    except Exception as e:
        return "error", str(e)


def cut_video_clip_ffmpeg(video_path, start_sec, end_sec, base_dir, label_tag="Beweis"):
    """
    Schneidet verlustfrei (-c copy) den exakten ±3-Minuten-Clip aus der Dienst-Aufnahme aus.
    """
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False, "FFmpeg nicht gefunden (für verlustfreien Clip-Schnitt)."
    if not video_path or not os.path.isfile(video_path):
        return False, "Video-Datei nicht gefunden."

    s_sec = max(0, int(start_sec or 0))
    e_sec = max(s_sec + 10, int(end_sec or (s_sec + 360)))
    duration = e_sec - s_sec

    out_dir = os.path.join(base_dir, "bodycam_screenshots", "clips_export")
    os.makedirs(out_dir, exist_ok=True)
    safe_tag = re.sub(r"[^a-zA-Z0-9_\-]+", "_", str(label_tag)).strip("_") or "Beweis"
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_path = os.path.join(out_dir, f"Bodycam_{safe_tag}_{stamp}.mp4")

    cmd = [
        ffmpeg, "-y",
        "-ss", str(s_sec),
        "-i", video_path,
        "-t", str(duration),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        "-movflags", "+faststart",
        out_path
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60, creationflags=0x08000000)
        if res.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 10_000:
            return True, out_path
        err = (res.stderr or "").splitlines()[-3:]
        return False, "FFmpeg Fehler: " + " | ".join(err)
    except Exception as e:
        return False, str(e)


# =============================================================================
# 4. DISCORD BODYCAM-ANFORDERUNGS-WATCHER & 1-KLICK MAKRO-UPLOADER
# =============================================================================

def extract_discord_channel_id(raw_str):
    if not raw_str:
        return ""
    s = str(raw_str).strip()
    nums = re.findall(r"\d{16,21}", s)
    return nums[-1] if nums else s


def build_proof_message_text(analysis, selected_entries):
    """Erstellt einen sauberen Begleittext für die Bodycam-Anforderung in Discord."""
    lines = [
        "**Bodycam-Nachweis (Makros)**",
        f"• Angeforderte Uhrzeit: `{analysis.get('requested_display', '')}`",
    ]
    if analysis.get("rec_start_epoch"):
        lines.append(f"• Aufnahme-Start: `{analysis.get('rec_start_display', '')}`")
        lines.append(
            f"• Video-Zeitcode (±{analysis.get('buffer_minutes', 3)} Min.): "
            f"`{analysis.get('skip_start_tc', '--:--:--')}` – `{analysis.get('clip_end_tc', '--:--:--')}` "
            f"(Exakt: `{analysis.get('exact_tc', '--:--:--')}`)"
        )
    if selected_entries:
        labels = [
            f"{e.get('short_label', 'Makro')} ({e.get('display_time', '')})"
            for e in selected_entries
        ]
        lines.append("• Angehängte Makros: " + " | ".join(labels))
    return "\n".join(lines)


def send_bodycam_proof_to_discord(token, target_channel_or_thread_id, message_text, file_paths):
    """Lädt ausgewählte Makro-Screenshots (bis zu 10 Bilder) direkt in den Discord-Anforderungs-Thread hoch."""
    if not token:
        return False, "Kein Discord-Token gefunden."
    cid = extract_discord_channel_id(target_channel_or_thread_id)
    if not cid:
        return False, "Keine gültige Discord Channel-/Thread-ID angegeben."

    valid_files = [fp for fp in (file_paths or []) if fp and os.path.isfile(fp)][:10]
    url = f"https://discord.com/api/v9/channels/{cid}/messages"
    headers = {"Authorization": token}
    opened = []
    files_payload = {}
    attachments = []
    try:
        for i, fp in enumerate(valid_files):
            f = open(fp, "rb")
            opened.append(f)
            fname = os.path.basename(fp)
            files_payload[f"files[{i}]"] = (fname, f, "image/png")
            attachments.append({"id": i, "filename": fname})

        payload = {"content": message_text}
        if attachments:
            payload["attachments"] = attachments

        if files_payload:
            res = requests.post(
                url, headers=headers,
                data={"payload_json": json.dumps(payload)},
                files=files_payload, timeout=25
            )
        else:
            res = requests.post(url, headers={**headers, "Content-Type": "application/json"}, json=payload, timeout=15)

        if res.status_code in (200, 201):
            return True, f"{len(valid_files)} Makro-Screenshot(s) erfolgreich gesendet!"
        return False, f"Discord Fehler {res.status_code}: {res.text[:180]}"
    except Exception as e:
        return False, str(e)
    finally:
        for f in opened:
            try:
                f.close()
            except Exception:
                pass


class DiscordRequestStore:
    """Speichert erkannte Discord Bodycam-Anforderungen persistent, damit nichts doppelt alarmiert."""

    def __init__(self, base_dir):
        self.path = os.path.join(base_dir, "bodycam_screenshots", "detected_requests.json")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._data = {"seen_ids": [], "requests": []}
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        self._data["seen_ids"] = list(d.get("seen_ids", []))[-250:]
                        self._data["requests"] = list(d.get("requests", []))[:40]
            except Exception:
                pass

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def list_requests(self):
        return list(self._data.get("requests", []))

    def add_if_new(self, req_obj):
        rid = str(req_obj.get("id", ""))
        if not rid or rid in self._data["seen_ids"]:
            return False
        self._data["seen_ids"].append(rid)
        self._data["seen_ids"] = self._data["seen_ids"][-250:]
        self._data["requests"].insert(0, req_obj)
        self._data["requests"] = self._data["requests"][:40]
        self.save()
        return True

    def mark_handled(self, req_id, handled=True):
        for r in self._data["requests"]:
            if r.get("id") == req_id:
                r["handled"] = bool(handled)
                self.save()
                return True
        return False


def poll_discord_bodycam_requests(token, my_user_id, channel_id_raw, badge="", extra_keywords=""):
    """
    Prüft einen Discord Text-Channel ODER Forum-Channel auf neue Bodycam-Anforderungen,
    die dich betreffen (@Mention, Badge/Reisepassnummer oder Stichwort).
    """
    cid = extract_discord_channel_id(channel_id_raw)
    if not token or not cid:
        return []

    headers = {"Authorization": token}
    clean_badge = re.sub(r"[^0-9]", "", str(badge or ""))
    kw_list = [k.strip().lower() for k in re.split(r"[,;\n]+", str(extra_keywords or "")) if k.strip()]

    def _matches_me(text):
        if not text:
            return False
        low = text.lower()
        if my_user_id and f"<@{my_user_id}>" in text or (my_user_id and f"<@!{my_user_id}>" in text):
            return True
        if clean_badge and clean_badge in low:
            return True
        for kw in kw_list:
            if kw and kw in low:
                return True
        return False

    detected = []

    # 1. Als normaler Text-Channel abfragen
    try:
        r = requests.get(f"https://discord.com/api/v9/channels/{cid}/messages?limit=25", headers=headers, timeout=8)
        if r.status_code == 200:
            msgs = r.json()
            if isinstance(msgs, list):
                for m in msgs:
                    author = m.get("author", {})
                    if my_user_id and str(author.get("id", "")) == str(my_user_id):
                        continue
                    content = m.get("content", "")
                    # Embeds ebenfalls durchsuchen (viele LSPD-Bots nutzen Embeds für Bodycam-Anfragen!)
                    embed_texts = []
                    for emb in m.get("embeds", []):
                        for fld in ("title", "description"):
                            if emb.get(fld):
                                embed_texts.append(str(emb[fld]))
                        for ef in emb.get("fields", []):
                            embed_texts.append(f"{ef.get('name', '')} {ef.get('value', '')}")
                    full_text = "\n".join([content] + embed_texts).strip()
                    if not _matches_me(full_text):
                        continue

                    ts_raw = m.get("timestamp", "")
                    try:
                        ref_dt = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
                    except Exception:
                        ref_dt = datetime.datetime.now()

                    parsed_dt, matched_time_str = parse_german_datetime_from_text(full_text, reference_dt=ref_dt)
                    detected.append({
                        "id": str(m.get("id")),
                        "target_channel_id": cid,
                        "author": author.get("username", "Unbekannt"),
                        "title": (content or (embed_texts[0] if embed_texts else "Bodycam-Anforderung"))[:90],
                        "full_text": full_text[:600],
                        "received_at": ref_dt.strftime("%d.%m.%Y · %H:%M"),
                        "requested_iso": parsed_dt.isoformat(timespec="seconds") if parsed_dt else "",
                        "requested_display": parsed_dt.strftime("%d.%m.%Y · %H:%M") if parsed_dt else "Uhrzeit manuell prüfen",
                        "matched_time_str": matched_time_str,
                        "handled": False,
                    })
    except Exception:
        pass

    # 2. Falls Forum-Channel: aktive Threads durchsuchen
    try:
        r2 = requests.get(
            f"https://discord.com/api/v9/channels/{cid}/threads/search?sort_by=last_message_time&sort_order=desc",
            headers=headers, timeout=8
        )
        if r2.status_code == 200:
            threads = r2.json().get("threads", [])
            for th in threads[:20]:
                tid = str(th.get("id", ""))
                tname = th.get("name", "")
                if not tid:
                    continue
                # Erste Nachricht des Threads abrufen, falls Titel passt oder allgemein die letzten 10 Threads
                first_text = tname
                ref_dt = datetime.datetime.now()
                author_name = "Forum-Thread"
                try:
                    rm = requests.get(f"https://discord.com/api/v9/channels/{tid}/messages?limit=3", headers=headers, timeout=6)
                    if rm.status_code == 200:
                        tmsgs = rm.json()
                        if tmsgs:
                            starter = tmsgs[-1]
                            author_name = starter.get("author", {}).get("username", "Forum")
                            parts = [tname, starter.get("content", "")]
                            for emb in starter.get("embeds", []):
                                if emb.get("title"): parts.append(str(emb["title"]))
                                if emb.get("description"): parts.append(str(emb["description"]))
                                for ef in emb.get("fields", []):
                                    parts.append(f"{ef.get('name', '')} {ef.get('value', '')}")
                            first_text = "\n".join([p for p in parts if p]).strip()
                            ts_raw = starter.get("timestamp", "")
                            if ts_raw:
                                ref_dt = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
                except Exception:
                    pass

                if not _matches_me(first_text):
                    continue

                parsed_dt, matched_time_str = parse_german_datetime_from_text(first_text, reference_dt=ref_dt)
                detected.append({
                    "id": f"thread_{tid}",
                    "target_channel_id": tid,
                    "author": author_name,
                    "title": tname[:90] or "Forum Bodycam-Anforderung",
                    "full_text": first_text[:600],
                    "received_at": ref_dt.strftime("%d.%m.%Y · %H:%M"),
                    "requested_iso": parsed_dt.isoformat(timespec="seconds") if parsed_dt else "",
                    "requested_display": parsed_dt.strftime("%d.%m.%Y · %H:%M") if parsed_dt else "Uhrzeit manuell prüfen",
                    "matched_time_str": matched_time_str,
                    "handled": False,
                })
    except Exception:
        pass

    return detected


# =============================================================================
# 5. WINDOWS AUTOSTART (LAUTLOSER STANDBY BIS GRANDRP STARTET) & COMBO-STARTER
# =============================================================================

_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE_NAME = "LSPDLogAssistent"


def get_app_launch_command():
    """Gibt den exakten Startbefehl für LSPD Log Assistent (EXE oder Python-Script) zurück."""
    import sys as _sys
    if getattr(_sys, "frozen", False):
        return f'"{os.path.abspath(_sys.executable)}"'
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pd_logger_overlay.py")
    pyw = os.path.join(os.path.dirname(_sys.executable), "pythonw.exe")
    exe = pyw if os.path.isfile(pyw) else _sys.executable
    return f'"{exe}" "{script}"'


def is_windows_autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, _RUN_VALUE_NAME)
            return bool(str(val or "").strip())
    except Exception:
        return False


def set_windows_autostart(enabled):
    """
    Aktiviert/Deaktiviert den Windows-Autostart (HKCU, ohne Admin-Rechte).
    Die App startet lautlos im Standby und blendet das HUD automatisch ein, sobald GrandRP läuft.
    """
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = get_app_launch_command()
                winreg.SetValueEx(key, _RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True, "Windows-Autostart aktualisiert."
    except Exception as e:
        return False, str(e)


def find_grandrp_launcher_exe():
    """Sucht automatisch nach GrandRP Launcher / RAGEMP auf dem PC."""
    local = os.environ.get("LOCALAPPDATA", "")
    prog = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    prog86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
    user = os.path.expanduser("~")

    candidates = [
        os.path.join(local, "Programs", "grand-launcher", "Grand Launcher.exe"),
        os.path.join(local, "Grand Launcher", "Grand Launcher.exe"),
        r"C:\RAGEMP\updater.exe",
        r"C:\RAGEMP\ragemp_v.exe",
        r"D:\RAGEMP\updater.exe",
        r"D:\RAGEMP\ragemp_v.exe",
        os.path.join(prog, "RAGEMP", "updater.exe"),
        os.path.join(prog86, "RAGEMP", "updater.exe"),
        os.path.join(user, "Desktop", "Grand Launcher.lnk"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def create_grandrp_combo_desktop_shortcut(grandrp_path, base_dir):
    """
    Erstellt auf dem Desktop eine Verknüpfung 'GrandRP + LSPD Assistent.lnk',
    die mit einem Doppelklick sowohl GrandRP / RAGEMP als auch den LSPD Log Assistent startet.
    """
    if not grandrp_path or not os.path.isfile(grandrp_path):
        return False, "Kein gültiger GrandRP / RAGEMP Pfad ausgewählt."

    try:
        app_cmd = get_app_launch_command()
        # Silent VBS-Wrapper erstellen, damit kein schwarzes CMD-Fenster aufblitzt
        vbs_path = os.path.join(base_dir, "Start_GrandRP_und_LSPD.vbs")
        esc_app = app_cmd.replace('"', '""')
        esc_grand = f'"{os.path.abspath(grandrp_path)}"'.replace('"', '""')
        vbs_content = (
            'Set WshShell = CreateObject("WScript.Shell")\n'
            f'WshShell.Run "{esc_app}", 1, False\n'
            'WScript.Sleep 600\n'
            f'WshShell.Run "{esc_grand}", 1, False\n'
        )
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(vbs_content)

        # Desktop-Pfad sauber ermitteln (auch bei OneDrive Desktop!)
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                raw_d, _ = winreg.QueryValueEx(k, "Desktop")
                expanded = os.path.expandvars(str(raw_d))
                if os.path.isdir(expanded):
                    desktop = expanded
        except Exception:
            pass

        lnk_path = os.path.join(desktop, "GrandRP + LSPD Assistent.lnk")
        icon_loc = os.path.abspath(grandrp_path) if grandrp_path.lower().endswith(".exe") else ""
        ps_script = (
            '$ws = New-Object -ComObject WScript.Shell; '
            f'$sc = $ws.CreateShortcut("{lnk_path}"); '
            f'$sc.TargetPath = "wscript.exe"; '
            f'$sc.Arguments = """{vbs_path}"""; '
            f'$sc.WorkingDirectory = "{base_dir}"; '
            '$sc.Description = "Startet GrandRP und den LSPD Log Assistent zusammen"; '
            + (f'$sc.IconLocation = "{icon_loc},0"; ' if icon_loc else '')
            + '$sc.Save()'
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True, text=True, timeout=12, creationflags=0x08000000
        )
        if res.returncode == 0 and os.path.isfile(lnk_path):
            return True, lnk_path
        return False, res.stderr.strip() or "Verknüpfung konnte nicht erstellt werden."
    except Exception as e:
        return False, str(e)
