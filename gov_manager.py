"""
GOV Shift & Activity Log Manager for LSPD/GOV Log Assistent (v1.7.1+).

Manages:
- Persistent GOV shift state (gov_shift_state.json) across restarts
- Official Discord Webhook support (100% ToS-compliant, supports thread_id,
  image attachments, PATCH editing of START post, and DELETE last post)
- Optional 100% ban-free Local / Clipboard mode (zero Discord API calls)
- START post creation (Datum, Dienstbeginn, Dienstende: -, Gesamtzeit: -, Aktivitäten: -)
- Separate Discord post per GOV activity (Schleuse, Event, Schutzanfragen, ...)
- ENDE workflow: edits the original START Discord message with Dienstende,
  auto-calculated Gesamtzeit and aggregated Aktivitäten, AND sends the ENDE
  screenshot as a separate Discord post titled ENDE.
- Human-readable Discord API error diagnostics and deletion sync via [9] / [ENTF].
"""

import os
import re
import json
import time
import datetime
import requests

GOV_DEFAULT_ACTIVITIES = [
    "Schleuse",
    "Event",
    "Schutzanfragen",
    "Personenschutz",
    "Bankenschutz",
]

GOV_ACTIVITY_COLORS = [
    "#5ea2ef",  # [3] Pro Blue
    "#a87ffb",  # [4] Free Purple
    "#f7bd2e",  # [5] Enterprise Yellow
    "#2dd4bf",  # [6] Neon Teal
    "#ec5ba3",  # [7] Starter Pink
]

_WEBHOOK_RE = re.compile(
    r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api(?:/v\d+)?/webhooks/\d{16,22}/[A-Za-z0-9_\-]{20,}$"
)


def is_valid_discord_webhook_url(url):
    if not url:
        return False
    clean = str(url).strip().split("?")[0].rstrip("/")
    return bool(_WEBHOOK_RE.match(clean))


def normalize_webhook_url(url):
    if not url:
        return ""
    return str(url).strip().split("?")[0].rstrip("/")


def get_default_gov_config():
    return {
        "user_badge": "",
        "forum_channel_id": "",
        "thread_id": "",
        "webhook_url": "",
        "local_only": False,
        "activities": list(GOV_DEFAULT_ACTIVITIES),
    }


def merge_gov_config(raw):
    cfg = get_default_gov_config()
    if isinstance(raw, dict):
        cfg["user_badge"] = str(raw.get("user_badge", "") or "").strip()
        cfg["forum_channel_id"] = str(raw.get("forum_channel_id", "") or "").strip()
        cfg["thread_id"] = str(raw.get("thread_id", "") or "").strip()
        cfg["webhook_url"] = normalize_webhook_url(raw.get("webhook_url", ""))
        cfg["local_only"] = bool(raw.get("local_only", False))
        acts = raw.get("activities")
        if isinstance(acts, list) and len(acts) > 0:
            cleaned = [str(a).strip() for a in acts if str(a).strip()]
            while len(cleaned) < 5:
                idx = len(cleaned)
                cleaned.append(
                    GOV_DEFAULT_ACTIVITIES[idx]
                    if idx < len(GOV_DEFAULT_ACTIVITIES)
                    else f"Aktivität {idx + 1}"
                )
            cfg["activities"] = cleaned[:5]
    return cfg


def apply_discord_markdown_style(text, style_cfg=None):
    """Applies the user's configured Discord markdown style (bold/italic/underline)."""
    if not text:
        return ""
    style = style_cfg or {}
    is_italic = bool(style.get("italic", False))
    is_bold = bool(style.get("bold", False))
    is_underline = bool(style.get("underline", False))

    out = str(text)
    if is_italic and is_bold:
        out = f"***{out}***"
    elif is_bold:
        out = f"**{out}**"
    elif is_italic:
        out = f"*{out}*"

    if is_underline:
        out = f"__{out}__"
    return out


def format_gov_duration(seconds):
    """
    Formats elapsed shift seconds into clean German duration matching the GOV template:
      18000 -> '5 Std'
      9000  -> '2 Std 30 Min'
      2700  -> '45 Min'
      20    -> '< 1 Min'
    """
    try:
        sec = max(0, float(seconds))
    except Exception:
        return "0 Min"

    total_mins = int(round(sec / 60.0))
    if total_mins < 1:
        return "< 1 Min"
    hours = total_mins // 60
    mins = total_mins % 60
    if hours > 0 and mins == 0:
        return f"{hours} Std"
    if hours > 0:
        return f"{hours} Std {mins} Min"
    return f"{mins} Min"


def format_gov_activities(activities_list):
    """
    Formats a list of logged GOV activities into a clean comma-separated string.
    Preserves order of first occurrence and appends '(Nx)' if repeated.
    Returns '-' when no activities were recorded.
    """
    if not activities_list:
        return "-"

    order = []
    counts = {}
    for item in activities_list:
        if isinstance(item, dict):
            name = str(item.get("name", "")).strip()
        else:
            name = str(item).strip()
        if not name:
            continue
        if name not in counts:
            order.append(name)
            counts[name] = 0
        counts[name] += 1

    if not order:
        return "-"

    parts = []
    for name in order:
        cnt = counts[name]
        parts.append(f"{name} ({cnt}x)" if cnt > 1 else name)
    return ", ".join(parts)


def format_gov_start_message(
    date_str,
    start_time_str,
    end_time_str="-",
    duration_str="-",
    activities_str="-",
    style_cfg=None,
):
    """
    Builds the exact GOV START post message (and the edited version upon ENDE):

      START
      Datum: 29.12.26
      Dienstbeginn: 17:00 Uhr
      Dienstende: -
      Gesamtzeit: -
      Aktivitäten: -
    """
    heading = apply_discord_markdown_style("START", style_cfg)
    act_val = str(activities_str).strip() if activities_str else "-"
    return (
        f"{heading}\n"
        f"Datum: {date_str}\n"
        f"Dienstbeginn: {start_time_str}\n"
        f"Dienstende: {end_time_str}\n"
        f"Gesamtzeit: {duration_str}\n"
        f"Aktivitäten: {act_val}"
    )


def format_gov_end_message(style_cfg=None):
    return apply_discord_markdown_style("ENDE", style_cfg)


def format_gov_activity_message(activity_name, style_cfg=None):
    return apply_discord_markdown_style(str(activity_name).strip(), style_cfg)


def extract_discord_message_id(resp_text):
    """Extracts the Discord message ID from a POST /messages JSON response."""
    if not resp_text:
        return ""
    try:
        data = json.loads(resp_text)
        if isinstance(data, dict) and data.get("id"):
            return str(data["id"])
    except Exception:
        pass
    return ""


def format_discord_error_short(resp_text, fallback="Fehler beim Senden."):
    """Translates raw Discord HTTP/JSON error payloads into clear German HUD messages."""
    raw = str(resp_text or "").strip()
    if not raw:
        return fallback
    code = None
    msg = ""
    try:
        idx = raw.find("{")
        if idx >= 0:
            data = json.loads(raw[idx:])
            if isinstance(data, dict):
                code = data.get("code")
                msg = str(data.get("message", "")).strip()
    except Exception:
        pass

    if code == 50001 or "missing access" in raw.lower() or "fehlender zugriff" in raw.lower():
        return "403: Kein Zugriff auf Thread (Account/Link in Einstellungen prüfen!)"
    if code == 50013 or "missing permissions" in raw.lower():
        return "403: Keine Schreibrechte in diesem Kanal/Thread."
    if code == 10003 or "unknown channel" in raw.lower():
        return "404: Kanal oder Thread-ID existiert nicht."
    if code == 10015 or "unknown webhook" in raw.lower():
        return "404: Webhook-URL ungültig oder gelöscht."
    if code == 50083 or "archived" in raw.lower():
        return "Thread ist archiviert – erst im Discord wieder öffnen."
    if "401" in raw or "unauthorized" in raw.lower():
        return "401: Discord-Login abgelaufen – Discord neu anmelden."
    if "429" in raw or "rate limit" in raw.lower():
        return "429: Discord Rate-Limit – kurz warten."
    if msg:
        return f"Discord-Fehler: {msg[:68]}"
    return fallback


def edit_discord_message(token, channel_id, message_id, new_content):
    """Edits an existing Discord message via HTTP PATCH."""
    if not token or not channel_id or not message_id:
        return False, "Unvollständige Parameter zum Bearbeiten der Nachricht"
    url = f"https://discord.com/api/v9/channels/{channel_id}/messages/{message_id}"
    headers = {
        "Authorization": token,
        "Content-Type": "application/json",
    }
    try:
        res = requests.patch(url, headers=headers, json={"content": new_content}, timeout=12)
        if res.status_code in (200, 201):
            return True, res.text
        return False, f"HTTP {res.status_code}: {res.text[:200]}"
    except Exception as e:
        return False, str(e)


# =============================================================================
# OFFICIAL DISCORD WEBHOOK API (100% ToS-compliant, zero user-token required)
# =============================================================================

def test_discord_webhook(webhook_url):
    """Validates an official Discord Webhook via GET and returns (ok, info_dict_or_err)."""
    clean = normalize_webhook_url(webhook_url)
    if not is_valid_discord_webhook_url(clean):
        return False, "Ungültiges Webhook-URL-Format (erwartet https://discord.com/api/webhooks/...)"
    try:
        res = requests.get(clean, timeout=8)
        if res.status_code == 200:
            return True, res.json()
        return False, format_discord_error_short(f"HTTP {res.status_code}: {res.text}")
    except Exception as e:
        return False, str(e)


def send_via_discord_webhook(webhook_url, content, file_paths=None, thread_id=""):
    """
    Posts a message (+ optional screenshots) via an official Discord Webhook.
    Passes wait=true so Discord returns the created message JSON (with 'id').
    Supports forum/channel threads via ?thread_id=...
    """
    clean = normalize_webhook_url(webhook_url)
    if not is_valid_discord_webhook_url(clean):
        return False, "Ungültige Webhook-URL"

    params = {"wait": "true"}
    if thread_id and str(thread_id).strip():
        params["thread_id"] = str(thread_id).strip()

    files = {}
    opened = []
    attachments = []
    try:
        for i, fp in enumerate(file_paths or []):
            if not fp or not os.path.exists(fp):
                continue
            f = open(fp, "rb")
            opened.append(f)
            fname = os.path.basename(fp)
            files[f"files[{i}]"] = (fname, f, "image/png")
            attachments.append({"id": i, "filename": fname})

        payload = {"content": str(content or "")}
        if attachments:
            payload["attachments"] = attachments

        if files:
            res = requests.post(
                clean,
                params=params,
                data={"payload_json": json.dumps(payload)},
                files=files,
                timeout=15,
            )
        else:
            res = requests.post(clean, params=params, json=payload, timeout=15)

        return res.status_code in (200, 201, 204), res.text
    except Exception as e:
        return False, str(e)
    finally:
        for f in opened:
            try:
                f.close()
            except Exception:
                pass


def edit_via_discord_webhook(webhook_url, message_id, new_content, thread_id=""):
    """Edits a message previously sent by the same official Discord Webhook."""
    clean = normalize_webhook_url(webhook_url)
    if not is_valid_discord_webhook_url(clean) or not message_id:
        return False, "Ungültige Webhook-URL oder Message-ID"

    params = {}
    if thread_id and str(thread_id).strip():
        params["thread_id"] = str(thread_id).strip()

    url = f"{clean}/messages/{message_id}"
    try:
        res = requests.patch(url, params=params, json={"content": str(new_content or "")}, timeout=12)
        if res.status_code in (200, 201):
            return True, res.text
        return False, f"HTTP {res.status_code}: {res.text[:200]}"
    except Exception as e:
        return False, str(e)


def delete_via_discord_webhook(webhook_url, message_id, thread_id=""):
    """Deletes a message previously sent by the same official Discord Webhook."""
    clean = normalize_webhook_url(webhook_url)
    if not is_valid_discord_webhook_url(clean) or not message_id:
        return False, "Ungültige Webhook-URL oder Message-ID"

    params = {}
    if thread_id and str(thread_id).strip():
        params["thread_id"] = str(thread_id).strip()

    url = f"{clean}/messages/{message_id}"
    try:
        res = requests.delete(url, params=params, timeout=10)
        if res.status_code in (200, 204):
            return True, "Gelöscht"
        return False, f"HTTP {res.status_code}: {res.text[:200]}"
    except Exception as e:
        return False, str(e)


class GovShiftStore:
    """Persists the active GOV shift state to gov_shift_state.json."""

    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.state_file = os.path.join(base_dir, "gov_shift_state.json")

    def load(self):
        default = {
            "active": False,
            "start_msg_id": "",
            "thread_id": "",
            "via_webhook": False,
            "date_str": "",
            "start_time_str": "",
            "start_epoch": 0.0,
            "activities": [],
            "end_msg_id": "",
            "last_msg_id": "",
            "last_msg_title": "",
            "last_ended_summary": "",
        }
        if not os.path.exists(self.state_file):
            return default
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                default.update(data)
                if not isinstance(default.get("activities"), list):
                    default["activities"] = []
        except Exception:
            pass
        return default

    def save(self, state):
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def reset_shift(self):
        state = self.load()
        state["active"] = False
        state["start_msg_id"] = ""
        state["activities"] = []
        state["last_msg_id"] = ""
        state["last_msg_title"] = ""
        self.save(state)
        return state

    def start_shift(self, thread_id, start_msg_id, now_dt=None, via_webhook=False):
        dt = now_dt or datetime.datetime.now()
        state = {
            "active": True,
            "start_msg_id": str(start_msg_id or ""),
            "thread_id": str(thread_id or ""),
            "via_webhook": bool(via_webhook),
            "date_str": dt.strftime("%d.%m.%y"),
            "start_time_str": dt.strftime("%H:%M Uhr"),
            "start_epoch": dt.timestamp(),
            "activities": [],
            "end_msg_id": "",
            "last_msg_id": str(start_msg_id or ""),
            "last_msg_title": "START",
            "last_ended_summary": "",
        }
        self.save(state)
        return state

    def add_activity(self, activity_name, msg_id="", now_dt=None):
        state = self.load()
        dt = now_dt or datetime.datetime.now()
        name_clean = str(activity_name).strip()
        entry = {
            "name": name_clean,
            "msg_id": str(msg_id or ""),
            "time": dt.strftime("%H:%M"),
        }
        if state.get("active"):
            state["activities"].append(entry)
        if msg_id:
            state["last_msg_id"] = str(msg_id)
            state["last_msg_title"] = name_clean
        self.save(state)
        return state

    def end_shift(self, end_msg_id="", summary_text=""):
        state = self.load()
        state["active"] = False
        state["end_msg_id"] = str(end_msg_id or "")
        if end_msg_id:
            state["last_msg_id"] = str(end_msg_id)
            state["last_msg_title"] = "ENDE"
        state["last_ended_summary"] = str(summary_text or "")
        self.save(state)
        return state

    def remove_by_message_id(self, msg_id):
        """
        Syncs local shift state if a Discord message was deleted via [9] / [ENTF].
        Returns a short description of what was synced (or '').
        """
        if not msg_id:
            return ""
        msg_id = str(msg_id)
        state = self.load()
        if state.get("last_msg_id") == msg_id:
            state["last_msg_id"] = ""
            state["last_msg_title"] = ""

        if not state.get("active"):
            self.save(state)
            return ""
        if state.get("start_msg_id") == msg_id:
            state["active"] = False
            state["start_msg_id"] = ""
            state["activities"] = []
            self.save(state)
            return "Schicht-Start zurückgesetzt"

        acts = state.get("activities", [])
        for i in range(len(acts) - 1, -1, -1):
            if str(acts[i].get("msg_id", "")) == msg_id:
                removed = acts.pop(i)
                state["activities"] = acts
                if acts and acts[-1].get("msg_id"):
                    state["last_msg_id"] = str(acts[-1]["msg_id"])
                    state["last_msg_title"] = str(acts[-1].get("name", ""))
                elif state.get("start_msg_id"):
                    state["last_msg_id"] = str(state["start_msg_id"])
                    state["last_msg_title"] = "START"
                self.save(state)
                return f"Aktivität '{removed.get('name', '')}' entfernt"
        self.save(state)
        return ""

    def get_elapsed_str(self):
        state = self.load()
        if not state.get("active") or not state.get("start_epoch"):
            return "-"
        return format_gov_duration(max(0.0, time.time() - float(state["start_epoch"])))

    def build_current_summary_text(self, style_cfg=None, as_ended=False):
        """Builds a ready-to-paste summary message for the active GOV shift."""
        state = self.load()
        now_dt = datetime.datetime.now()
        if not state.get("active"):
            return format_gov_start_message(
                date_str=now_dt.strftime("%d.%m.%y"),
                start_time_str=now_dt.strftime("%H:%M Uhr"),
                style_cfg=style_cfg,
            )
        acts_str = format_gov_activities(state.get("activities", []))
        if as_ended:
            dur = format_gov_duration(max(0.0, now_dt.timestamp() - float(state.get("start_epoch") or now_dt.timestamp())))
            end_str = now_dt.strftime("%H:%M Uhr")
        else:
            dur = "-"
            end_str = "-"
        return format_gov_start_message(
            date_str=state.get("date_str") or now_dt.strftime("%d.%m.%y"),
            start_time_str=state.get("start_time_str") or now_dt.strftime("%H:%M Uhr"),
            end_time_str=end_str,
            duration_str=dur,
            activities_str=acts_str,
            style_cfg=style_cfg,
        )
