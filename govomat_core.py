"""
GOVomat Core Logic & Data Layer.

Provides:
- Configuration, Discord templates, and exam question pool defaults & persistence (DataStore)
- History persistence (HistoryStore, max 200 entries, newest first)
- Safe Discord template rendering (missing placeholders never crash)
- Waffenschein ExamSession state machine (4 Pflicht, 2 Mittel, 1 K.O. = 7 slots)
"""

from __future__ import annotations

import copy
import datetime
import json
import os
import random
import sys
from typing import Any


def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()

SUPPORTED_POSITIONS = [
    "Oben Rechts",
    "Oben Links",
    "Unten Rechts",
    "Unten Links",
    "Mitte",
]

SUPPORTED_HOTKEYS = [
    "end",
    "f9",
    "f8",
    "f10",
    "f11",
    "alt+g",
]

CATEGORY_ORDER = ("pflicht", "mittel", "ko")

CATEGORY_META: dict[str, dict[str, Any]] = {
    "pflicht": {
        "key": "7",
        "label": "Pflichtfrage",
        "plural": "Pflichtfragen",
        "short": "P",
        "count": 4,
        "color": "#f97316",
    },
    "mittel": {
        "key": "8",
        "label": "Mittel / Schwer",
        "plural": "Mittel / Schwer",
        "short": "M",
        "count": 2,
        "color": "#a87ffb",
    },
    "ko": {
        "key": "9",
        "label": "K.O.-Frage",
        "plural": "K.O.-Fragen",
        "short": "KO",
        "count": 1,
        "color": "#ef4444",
    },
}

TEMPLATE_LABELS: dict[str, str] = {
    "hausratsversicherung": "Hausratsversicherung",
    "waffenschein_zivilist_bestanden": "Waffenschein Zivilist (Bestanden)",
    "waffenschein_zivilist_nicht_bestanden": "Waffenschein Zivilist (Nicht bestanden)",
    "waffenschein_beamter": "Waffenschein Beamter",
}

DEFAULT_CONFIG: dict[str, Any] = {
    "examiner_name": "",
    "toggle_hotkey": "end",
    "position": "Oben Rechts",
    "opacity": 0.97,
    "sound_enabled": False,
    "pass_points": 5,
    "ko_instant_fail": True,
    "organizations": ["LSPD", "SAHP", "FIB", "NG", "USSS", "GOV", "EMS"],
}

DEFAULT_TEMPLATES: dict[str, dict[str, str]] = {
    "hausratsversicherung": {
        "title": "{name} | {id}",
        "body": "**Datum:** {datum}\n**Hausnummer:** {hausnummer}",
    },
    "waffenschein_zivilist_bestanden": {
        "title": "{name} | {id}",
        "body": "**Datum:** {datum}\n**Relation:** {relation}\n**Ergebnis:** <:Ja:1238020199350013974>",
    },
    "waffenschein_zivilist_nicht_bestanden": {
        "title": "{name} | {id}",
        "body": "**Datum:** {datum}\n**Relation:** {relation}\n**Ergebnis:** <:Nein:1238020314336596049>",
    },
    "waffenschein_beamter": {
        "title": "{name} | {id}",
        "body": "**Datum:** {datum}\n**Relation:** Beamter [{organisation}]\n**Ergebnis:** <:Ja:1238020199350013974>",
    },
}

DEFAULT_QUESTIONS: dict[str, list[dict[str, str]]] = {
    "pflicht": [
        {
            "question": "Wo kann ein Waffenschein erworben werden?",
            "answer": "Bei der Regierung. (§ 1 Abs. 1 WaffG)",
        },
        {
            "question": "Was gilt allgemein als Waffe?",
            "answer": "Jeder Gegenstand, der eine Person physisch verletzen kann. (§ 3 Abs. 1 WaffG)",
        },
        {
            "question": "Was ist eine Langwaffe?",
            "answer": "Eine Waffe, für deren Abfeuern beide Hände nötig sind, z. B. Sturmgewehr, Scharfschützengewehr oder Schrotflinte. (§ 3 Abs. 4 WaffG)",
        },
        {
            "question": "Was ist eine Handfeuerwaffe?",
            "answer": "Eine Waffe, die mit einer Hand abgefeuert werden kann, z. B. Pistole, Pistole Kaliber 50, Revolver oder Taser. (§ 3 Abs. 3 WaffG)",
        },
        {
            "question": "Wann gilt eine Waffe als legal?",
            "answer": "Wenn sie eine Seriennummer besitzt und nicht aus dem Bestand einer staatlichen Organisation stammt (gesetzliche Ausnahmen für Beamte im Dienst). (§ 4 Abs. 1 WaffG)",
        },
        {
            "question": "Wann darf eine Waffe zum eigenen Schutz eingesetzt werden?",
            "answer": "Nur, wenn die Verhältnismäßigkeit gegeben ist. (§ 7 Abs. 1 WaffG)",
        },
        {
            "question": "Sind der Verkauf und die Weitergabe von Waffen erlaubt?",
            "answer": "Nein, grundsätzlich sind Handel und Weitergabe strafbar; gesetzliche Ausnahmen bleiben bestehen. (§ 11 Abs. 1–3 WaffG)",
        },
        {
            "question": "Was benötigt man, um Munition legal mitführen zu dürfen?",
            "answer": "Einen gültigen Waffenschein. (§ 1 Abs. 1 WaffG)",
        },
        {
            "question": "Darf ein Bürger seine Schusswaffe trotz gültigem Waffenschein offen auf der Straße tragen?",
            "answer": "Nein, das offene Tragen ist verboten. (§ 8 Abs. 1 WaffG)",
        },
        {
            "question": "Benötigt man für Hieb- und Stichwaffen einen Waffenschein?",
            "answer": "Nein, diese dürfen ohne Waffenlizenz mitgeführt werden. Ihre Verwendung ist jedoch nur im Rahmen von Sport oder Arbeit erlaubt. (§ 4 Abs. 2 und § 3 Abs. 2 WaffG)",
        },
        {
            "question": "Wo sind die Strafen für Waffenverstöße und der Entzug des Waffenscheins geregelt?",
            "answer": "Im staatlichen Strafkatalog. (§ 2 Abs. 1 WaffG)",
        },
        {
            "question": "Wer darf die Voraussetzungen für die Ausstellung eines Waffenscheins festlegen?",
            "answer": "Die Regierung. (§ 1 Abs. 2 WaffG)",
        },
    ],
    "mittel": [
        {
            "question": "Darf man trotz Waffenschein eine Waffe in einem staatlichen Gebäude mitführen?",
            "answer": "Nein, grundsätzlich dürfen das nur Beamte im Dienst. (§ 8 Abs. 2 WaffG)",
        },
        {
            "question": "Darf ein Beamter außer Dienst einen lackierten („painted“) Revolver mit sich führen?",
            "answer": "Ja, wenn er sich mit seinem Dienstausweis als Exekutivbeamter ausweisen kann. (§ 4 Abs. 3 WaffG)",
        },
        {
            "question": "Ist es ein Verstoß, während des Sports einen Baseballschläger offen zu tragen?",
            "answer": "Nein, Hieb- und Stichwaffen im Rahmen von Sport oder Arbeit sind ausgenommen. (§ 8 Abs. 1 i. V. m. § 3 Abs. 2 WaffG)",
        },
        {
            "question": "Axt tragen ohne Sport oder Arbeit – strafbar?",
            "answer": "Ja, die Verwendung von Hieb- und Stichwaffen ist nur bei Sport oder Arbeit zulässig. (§ 3 Abs. 2 WaffG)",
        },
        {
            "question": "Ist bereits der Versuch, eine Waffe illegal zu verkaufen, strafbar?",
            "answer": "Ja, schon der Versuch ist strafbar. (§ 11 Abs. 1 WaffG)",
        },
        {
            "question": "Zählt eine Maschinenpistole laut Waffengesetz zu den Langwaffen?",
            "answer": "Ja, Maschinenpistolen zählen im Waffengesetz zu den Langwaffen. (§ 3 Abs. 4 WaffG)",
        },
        {
            "question": "Darf ein normaler Bürger einen Polizei-Schlagstock verwenden?",
            "answer": "Nein, der Polizei-Schlagstock ist ausschließlich für Exekutivbeamte vorgesehen. (§ 3 Abs. 2 WaffG)",
        },
        {
            "question": "Darf ein Waffenhändler bei Ammu Nation eine Waffe verkaufen, ohne vorher den Waffenschein des Käufers zu prüfen?",
            "answer": "Nein, er muss prüfen, ob der Käufer einen Waffenschein besitzt. (§ 11 Abs. 2 WaffG)",
        },
        {
            "question": "Was dürfen Beamte tun, wenn ein Bürger eine Waffe unerlaubt in einem staatlichen Gebäude mitführt?",
            "answer": "Sie dürfen die Waffe beschlagnahmen. (§ 8 Abs. 2 WaffG)",
        },
    ],
    "ko": [
        {
            "question": "Staatliche Waffen an Zivilisten weitergeben oder verkaufen – ist das erlaubt?",
            "answer": "Nein, das ist verboten. (§ 10 Abs. 3 und § 11 Abs. 1 WaffG)",
        },
        {
            "question": "Darf man eine Handfeuerwaffe offen auf einem Privatgrundstück tragen?",
            "answer": "Nein, auch auf Privatgrundstücken ist das offene Tragen grundsätzlich verboten. (§ 8 Abs. 1 WaffG)",
        },
        {
            "question": "Ist eine Schusswaffe ohne Seriennummer legal, wenn man einen gültigen Waffenschein besitzt?",
            "answer": "Nein, Schusswaffen ohne Seriennummer sind illegal. (§ 5 Abs. 1 WaffG)",
        },
        {
            "question": "Darf ein Zivilist eine staatliche Schutzweste besitzen?",
            "answer": "Nein, der Besitz staatlicher Schutzwesten durch Zivilisten ist verboten. (§ 10 Abs. 3 WaffG)",
        },
        {
            "question": "Darf ein Bürger seine legal erworbene Schusswaffe an einen Freund verschenken?",
            "answer": "Nein, die private Weitergabe von Waffen ist grundsätzlich verboten. (§ 11 Abs. 1 WaffG)",
        },
        {
            "question": "Darf man bei einer normalen verbalen Auseinandersetzung direkt seine Schusswaffe einsetzen?",
            "answer": "Nein, der Waffeneinsatz muss verhältnismäßig sein. (§ 7 Abs. 1 WaffG)",
        },
    ],
}


def today_date_str() -> str:
    return datetime.datetime.now().strftime("%d.%m.%Y")


def now_timestamp_str() -> str:
    return datetime.datetime.now().strftime("%d.%m.%Y %H:%M")


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def render_template(template_dict: dict[str, str], context: dict[str, Any]) -> tuple[str, str]:
    """Safely renders a Discord template dict into (title, body)."""
    safe_ctx = _SafeFormatDict({k: "" if v is None else str(v) for k, v in context.items()})
    title_tpl = str(template_dict.get("title", "{name} | {id}"))
    body_tpl = str(template_dict.get("body", ""))
    try:
        title = title_tpl.format_map(safe_ctx)
    except Exception:
        title = title_tpl
    try:
        body = body_tpl.format_map(safe_ctx)
    except Exception:
        body = body_tpl
    return title.strip(), body.strip()


def merge_config(raw: Any) -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if isinstance(raw, dict):
        cfg["examiner_name"] = str(raw.get("examiner_name", cfg["examiner_name"]) or "").strip()
        hk = str(raw.get("toggle_hotkey", cfg["toggle_hotkey"]) or "end").strip().lower()
        cfg["toggle_hotkey"] = hk if hk else "end"
        pos = str(raw.get("position", cfg["position"]) or "Oben Rechts").strip()
        cfg["position"] = pos if pos in SUPPORTED_POSITIONS else "Oben Rechts"
        try:
            op = float(raw.get("opacity", cfg["opacity"]))
            cfg["opacity"] = max(0.55, min(1.0, op))
        except (TypeError, ValueError):
            pass
        cfg["sound_enabled"] = bool(raw.get("sound_enabled", cfg["sound_enabled"]))
        try:
            pp = int(raw.get("pass_points", cfg["pass_points"]))
            cfg["pass_points"] = max(1, min(7, pp))
        except (TypeError, ValueError):
            pass
        cfg["ko_instant_fail"] = bool(raw.get("ko_instant_fail", cfg["ko_instant_fail"]))
        orgs = raw.get("organizations")
        if isinstance(orgs, list):
            cleaned = [str(o).strip() for o in orgs if str(o).strip()]
            if cleaned:
                cfg["organizations"] = cleaned
    return cfg


def merge_templates(raw: Any) -> dict[str, dict[str, str]]:
    tpls = copy.deepcopy(DEFAULT_TEMPLATES)
    if isinstance(raw, dict):
        for key in tpls:
            entry = raw.get(key)
            if isinstance(entry, dict):
                if "title" in entry:
                    tpls[key]["title"] = str(entry["title"])
                if "body" in entry:
                    tpls[key]["body"] = str(entry["body"])
    return tpls


def merge_questions(raw: Any) -> dict[str, list[dict[str, str]]]:
    qs = copy.deepcopy(DEFAULT_QUESTIONS)
    if isinstance(raw, dict):
        for cat in CATEGORY_ORDER:
            entries = raw.get(cat)
            if isinstance(entries, list):
                cleaned: list[dict[str, str]] = []
                for item in entries:
                    if isinstance(item, dict):
                        q_text = str(item.get("question", "")).strip()
                        a_text = str(item.get("answer", "")).strip()
                        if q_text:
                            cleaned.append({"question": q_text, "answer": a_text})
                    elif isinstance(item, str) and item.strip():
                        cleaned.append({"question": item.strip(), "answer": ""})
                if cleaned:
                    qs[cat] = cleaned
    return qs


class DataStore:
    """Loads and persists config.json, templates.json, and questions.json."""

    def __init__(self, base_dir: str | None = None):
        self.base_dir = base_dir or BASE_DIR
        self.config_path = os.path.join(self.base_dir, "config.json")
        self.templates_path = os.path.join(self.base_dir, "templates.json")
        self.questions_path = os.path.join(self.base_dir, "questions.json")

    def _read_json(self, path: str) -> Any:
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _write_json(self, path: str, data: Any) -> bool:
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def load_config(self) -> dict[str, Any]:
        raw = self._read_json(self.config_path)
        cfg = merge_config(raw)
        if raw is None:
            self.save_config(cfg)
        return cfg

    def save_config(self, cfg: dict[str, Any]) -> bool:
        return self._write_json(self.config_path, merge_config(cfg))

    def load_templates(self) -> dict[str, dict[str, str]]:
        raw = self._read_json(self.templates_path)
        tpls = merge_templates(raw)
        migrated = False
        legacy_markers = (
            "**Waffenschein-Prüfung (Zivilist)**",
            "**Waffenschein-Ausstellung (Beamter)**",
        )
        for key, entry in tpls.items():
            body = str(entry.get("body", ""))
            if any(marker in body for marker in legacy_markers):
                tpls[key] = copy.deepcopy(DEFAULT_TEMPLATES[key])
                migrated = True
        if raw is None or migrated:
            self.save_templates(tpls)
        return tpls

    def save_templates(self, tpls: dict[str, dict[str, str]]) -> bool:
        return self._write_json(self.templates_path, merge_templates(tpls))

    def load_questions(self) -> dict[str, list[dict[str, str]]]:
        raw = self._read_json(self.questions_path)
        qs = merge_questions(raw)
        if raw is None:
            self.save_questions(qs)
        return qs

    def save_questions(self, qs: dict[str, list[dict[str, str]]]) -> bool:
        return self._write_json(self.questions_path, merge_questions(qs))


class HistoryStore:
    """Stores recent generated Discord logs in history.json (newest first, max 200)."""

    MAX_ENTRIES = 200

    def __init__(self, base_dir: str | None = None):
        self.base_dir = base_dir or BASE_DIR
        self.history_path = os.path.join(self.base_dir, "history.json")

    def load(self) -> list[dict[str, Any]]:
        if not os.path.isfile(self.history_path):
            return []
        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        except Exception:
            pass
        return []

    def save(self, entries: list[dict[str, Any]]) -> bool:
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump(entries[: self.MAX_ENTRIES], f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def add_entry(
        self,
        kind: str,
        name: str,
        person_id: str,
        summary: str,
        title: str,
        body: str,
        timestamp: str | None = None,
    ) -> dict[str, Any]:
        entry = {
            "timestamp": timestamp or now_timestamp_str(),
            "kind": str(kind),
            "name": str(name).strip(),
            "id": str(person_id).strip(),
            "summary": str(summary).strip(),
            "title": str(title),
            "body": str(body),
        }
        entries = self.load()
        entries.insert(0, entry)
        self.save(entries[: self.MAX_ENTRIES])
        return entry

    def clear(self) -> bool:
        return self.save([])


class ExamSession:
    """
    Manages one civilian Waffenschein exam:
    - 4 Pflichtfragen (category key "pflicht", hotkey 1)
    - 2 Mittlere Fragen (category key "mittel", hotkey 2)
    - 1 K.O.-Frage (category key "ko", hotkey 3)
    """

    def __init__(
        self,
        name: str,
        person_id: str,
        question_pool: dict[str, list[dict[str, str]]],
        datum: str | None = None,
        pass_points: int = 5,
        ko_instant_fail: bool = True,
        rng: random.Random | None = None,
    ):
        self.name = str(name).strip()
        self.person_id = str(person_id).strip()
        self.datum = str(datum).strip() if datum else today_date_str()
        self.pass_points = int(pass_points)
        self.ko_instant_fail = bool(ko_instant_fail)
        self._rng = rng or random.Random()
        self._pool = merge_questions(question_pool)

        self.slots: list[dict[str, Any]] = []
        self.active_slot: int = 0
        self._build_slots()

    def _build_slots(self) -> None:
        self.slots = []
        for cat in CATEGORY_ORDER:
            meta = CATEGORY_META[cat]
            count = int(meta["count"])
            pool = list(self._pool.get(cat, []))
            chosen: list[dict[str, str]] = []
            if len(pool) >= count:
                chosen = self._rng.sample(pool, count)
            else:
                # Cycle cleanly if user configured fewer questions than slot quota
                idx = 0
                while len(chosen) < count:
                    if pool:
                        chosen.append(pool[idx % len(pool)])
                        idx += 1
                    else:
                        chosen.append({"question": f"{meta['label']} #{len(chosen) + 1}", "answer": ""})
            for cat_idx, q in enumerate(chosen, start=1):
                self.slots.append(
                    {
                        "category": cat,
                        "cat_index": cat_idx,
                        "cat_total": count,
                        "chip_label": f"{meta['short']}{cat_idx}" if count > 1 else meta["short"],
                        "question": str(q.get("question", "")),
                        "answer": str(q.get("answer", "")),
                        "result": None,  # None | True | False
                    }
                )
        self.active_slot = 0

    def slot_indices_for_category(self, cat_key: str) -> list[int]:
        return [i for i, s in enumerate(self.slots) if s["category"] == cat_key]

    def select_category(self, cat_key: str) -> int:
        """Selects the next unanswered slot in cat_key (or last slot if all answered)."""
        indices = self.slot_indices_for_category(cat_key)
        if not indices:
            return self.active_slot
        for i in indices:
            if self.slots[i]["result"] is None:
                self.active_slot = i
                return i
        self.active_slot = indices[-1]
        return self.active_slot

    def mark_answer(self, slot_index: int, is_correct: bool) -> None:
        if 0 <= slot_index < len(self.slots):
            self.slots[slot_index]["result"] = bool(is_correct)

    def advance_after_answer(self, slot_index: int) -> int:
        """After marking a slot, moves to next unanswered slot in same category, or overall."""
        if not (0 <= slot_index < len(self.slots)):
            return self.active_slot
        cat = self.slots[slot_index]["category"]
        for i in self.slot_indices_for_category(cat):
            if self.slots[i]["result"] is None:
                self.active_slot = i
                return i
        for i, s in enumerate(self.slots):
            if s["result"] is None:
                self.active_slot = i
                return i
        self.active_slot = slot_index
        return slot_index

    def reroll_slot(self, slot_index: int) -> bool:
        """Replaces the question at slot_index with another unused question from its category pool."""
        if not (0 <= slot_index < len(self.slots)):
            return False
        slot = self.slots[slot_index]
        cat = slot["category"]
        pool = self._pool.get(cat, [])
        if len(pool) <= 1:
            return False

        current_q = slot["question"]
        used_in_cat = {
            self.slots[i]["question"]
            for i in self.slot_indices_for_category(cat)
            if i != slot_index
        }
        candidates = [
            q for q in pool
            if q.get("question", "") != current_q and q.get("question", "") not in used_in_cat
        ]
        if not candidates:
            candidates = [q for q in pool if q.get("question", "") != current_q]
        if not candidates:
            return False

        pick = self._rng.choice(candidates)
        slot["question"] = str(pick.get("question", ""))
        slot["answer"] = str(pick.get("answer", ""))
        return True

    def reroll_current(self, cat_key: str | None = None) -> bool:
        if cat_key is not None and self.slots[self.active_slot]["category"] != cat_key:
            self.select_category(cat_key)
        return self.reroll_slot(self.active_slot)

    def score(self) -> int:
        return sum(1 for s in self.slots if s["result"] is True)

    def answered_count(self) -> int:
        return sum(1 for s in self.slots if s["result"] is not None)

    def max_points(self) -> int:
        return len(self.slots)

    def ko_failed(self) -> bool:
        return any(s["category"] == "ko" and s["result"] is False for s in self.slots)

    def ko_status_str(self) -> str:
        ko_slots = [s for s in self.slots if s["category"] == "ko"]
        if not ko_slots:
            return "-"
        res = ko_slots[0]["result"]
        if res is True:
            return "Richtig"
        if res is False:
            return "Falsch (K.O.)"
        return "Offen"

    def category_progress(self, cat_key: str) -> tuple[int, int, int]:
        indices = self.slot_indices_for_category(cat_key)
        answered = sum(1 for i in indices if self.slots[i]["result"] is not None)
        correct = sum(1 for i in indices if self.slots[i]["result"] is True)
        return answered, correct, len(indices)

    def is_complete(self) -> bool:
        if self.ko_instant_fail and self.ko_failed():
            return True
        return all(s["result"] is not None for s in self.slots)

    def is_passed(self) -> bool:
        if self.ko_instant_fail and self.ko_failed():
            return False
        return self.score() >= self.pass_points

    def build_template_context(self, examiner_name: str = "") -> dict[str, Any]:
        _, pflicht_ok, pflicht_total = self.category_progress("pflicht")
        _, mittel_ok, mittel_total = self.category_progress("mittel")
        relation = f"{self.score()}/{self.max_points()}"
        if self.ko_failed():
            relation = f"{relation} KO falsch"
        return {
            "name": self.name,
            "id": self.person_id,
            "datum": self.datum,
            "hausnummer": "",
            "organisation": "Zivilist",
            "punkte": self.score(),
            "max_punkte": self.max_points(),
            "relation": relation,
            "pflicht_ok": pflicht_ok,
            "pflicht_total": pflicht_total,
            "mittel_ok": mittel_ok,
            "mittel_total": mittel_total,
            "ko_status": self.ko_status_str(),
            "ergebnis": "Bestanden" if self.is_passed() else "Nicht bestanden",
            "ergebnis_emoji": "<:Ja:1238020199350013974>" if self.is_passed() else "<:Nein:1238020314336596049>",
            "nachweise": "",
            "pruefer": str(examiner_name or "").strip(),
        }
