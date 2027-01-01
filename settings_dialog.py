"""
Settings, Discord Templates & Exam Questions Editor Dialog for GOVomat.
"""

from __future__ import annotations

import copy
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from govomat_core import (
    CATEGORY_META,
    CATEGORY_ORDER,
    DEFAULT_QUESTIONS,
    DEFAULT_TEMPLATES,
    SUPPORTED_HOTKEYS,
    SUPPORTED_POSITIONS,
    TEMPLATE_LABELS,
)

DIALOG_QSS = """
QDialog {
    background-color: #161616;
    color: #ffffff;
    font-family: "Inter", "Segoe UI", sans-serif;
}
QLabel {
    color: #ffffff;
    font-size: 12px;
    background: transparent;
}
QLabel#mutedHint {
    color: #a1a1aa;
    font-size: 11px;
}
QLabel#sectionTitle {
    color: #f97316;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QTabWidget::pane {
    border: 1px solid #262628;
    border-radius: 10px;
    background-color: #101012;
    top: -1px;
}
QTabBar::tab {
    background-color: #18181a;
    color: #a1a1aa;
    border: 1px solid #262628;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 16px;
    margin-right: 4px;
    font-size: 12px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #101012;
    color: #ffffff;
    border-color: #f97316;
}
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QListWidget {
    background-color: #161616;
    color: #ffffff;
    border: 1px solid #262628;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    selection-background-color: #f97316;
    selection-color: #ffffff;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QListWidget:focus {
    border-color: #f97316;
}
QListWidget::item {
    padding: 6px 8px;
    border-radius: 6px;
}
QListWidget::item:selected {
    background-color: #1c1426;
    color: #ffffff;
}
QComboBox QAbstractItemView {
    background-color: #101012;
    color: #ffffff;
    border: 1px solid #262628;
    selection-background-color: #1c1426;
    selection-color: #a87ffb;
}
QCheckBox {
    color: #ffffff;
    font-size: 12px;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3a3a40;
    background-color: #161616;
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
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #222226;
    border-color: #3a3a40;
}
QPushButton#primaryBtn {
    background-color: #ea580c;
    color: #ffffff;
    border: 1px solid #f97316;
    font-weight: 700;
}
QPushButton#primaryBtn:hover {
    background-color: #f97316;
}
QPushButton#dangerBtn {
    background-color: #261316;
    color: #f87171;
    border: 1px solid #5c2026;
}
QPushButton#dangerBtn:hover {
    background-color: #38181c;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #262628;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #f97316;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QSlider::sub-page:horizontal {
    background: #a87ffb;
    border-radius: 3px;
}
"""

HOTKEY_DISPLAY = {
    "end": "Ende",
    "f9": "F9",
    "f8": "F8",
    "f10": "F10",
    "f11": "F11",
    "alt+g": "Alt+G",
}


class SettingsDialog(QDialog):
    """Dark-themed settings editor for config, Discord templates, and exam questions."""

    def __init__(
        self,
        config: dict[str, Any],
        templates: dict[str, dict[str, str]],
        questions: dict[str, list[dict[str, str]]],
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("GOVomat – Einstellungen, Vorlagen & Fragen")
        self.setMinimumSize(640, 540)
        self.resize(680, 580)
        self.setStyleSheet(DIALOG_QSS)

        self._config = copy.deepcopy(config)
        self._templates = copy.deepcopy(templates)
        self._questions = copy.deepcopy(questions)

        self._current_tpl_key: str = "hausratsversicherung"
        self._current_cat_key: str = "pflicht"
        self._current_q_row: int = -1
        self._loading_q_fields = False

        self._init_ui()
        self._load_general_fields()
        self._load_template_editor(self._current_tpl_key)
        self._load_question_category(self._current_cat_key)

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("GOVomat Einstellungen")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #f4f4f5;")
        hdr.addWidget(title)
        badge = QLabel("VORLAGEN & FRAGEN")
        badge.setStyleSheet(
            "background: #1c1426; color: #a87ffb; border: 1px solid #3f2659; "
            "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
        )
        hdr.addWidget(badge)
        hdr.addStretch(1)
        root.addLayout(hdr)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), "Allgemein")
        self.tabs.addTab(self._build_templates_tab(), "Discord-Vorlagen")
        self.tabs.addTab(self._build_questions_tab(), "Prüfungsfragen")
        root.addWidget(self.tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Speichern")
        self.btn_save.setObjectName("primaryBtn")
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

    # ------------------------------------------------------------------
    # Tab 1: Allgemein
    # ------------------------------------------------------------------
    def _build_general_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.ed_examiner = QLineEdit()
        self.ed_examiner.setPlaceholderText("z. B. Max Mustermann (für {pruefer})")
        form.addRow("Prüfer-Name:", self.ed_examiner)

        self.cb_hotkey = QComboBox()
        for hk in SUPPORTED_HOTKEYS:
            self.cb_hotkey.addItem(HOTKEY_DISPLAY.get(hk, hk.upper()), hk)
        form.addRow("Global-Hotkey:", self.cb_hotkey)

        self.cb_position = QComboBox()
        self.cb_position.addItems(SUPPORTED_POSITIONS)
        form.addRow("HUD-Position:", self.cb_position)

        op_row = QHBoxLayout()
        self.sl_opacity = QSlider(Qt.Horizontal)
        self.sl_opacity.setRange(60, 100)
        self.lbl_opacity = QLabel("97%")
        self.lbl_opacity.setFixedWidth(40)
        self.sl_opacity.valueChanged.connect(lambda v: self.lbl_opacity.setText(f"{v}%"))
        op_row.addWidget(self.sl_opacity, 1)
        op_row.addWidget(self.lbl_opacity)
        form.addRow("Transparenz:", op_row)

        self.sp_pass_points = QSpinBox()
        self.sp_pass_points.setRange(1, 7)
        form.addRow("Bestehensgrenze (Punkte):", self.sp_pass_points)

        self.chk_sound = QCheckBox("Dezente Feedback-Töne aktivieren")
        form.addRow("", self.chk_sound)

        self.chk_ko_fail = QCheckBox("Bei falscher K.O.-Frage sofort durchgefallen")
        form.addRow("", self.chk_ko_fail)

        lay.addLayout(form)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background-color: #262628; max-height: 1px; border: none;")
        lay.addWidget(sep)

        org_title = QLabel("ORGANISATIONEN (FÜR BEAMTEN-AUSWAHL)")
        org_title.setObjectName("sectionTitle")
        lay.addWidget(org_title)

        self.ed_orgs = QLineEdit()
        self.ed_orgs.setPlaceholderText("LSPD, SAHP, FIB, NG, USSS, GOV, EMS")
        lay.addWidget(self.ed_orgs)

        org_hint = QLabel("Kommasepariert eingeben. Jede Organisation erscheint als Klick-Button im Beamten-Menü.")
        org_hint.setObjectName("mutedHint")
        org_hint.setWordWrap(True)
        lay.addWidget(org_hint)

        lay.addStretch(1)
        return page

    def _load_general_fields(self) -> None:
        self.ed_examiner.setText(str(self._config.get("examiner_name", "")))
        hk = str(self._config.get("toggle_hotkey", "end")).lower()
        idx = self.cb_hotkey.findData(hk)
        self.cb_hotkey.setCurrentIndex(idx if idx >= 0 else 0)
        pos = str(self._config.get("position", "Oben Rechts"))
        pidx = self.cb_position.findText(pos)
        self.cb_position.setCurrentIndex(pidx if pidx >= 0 else 0)
        op = int(round(float(self._config.get("opacity", 0.97)) * 100))
        self.sl_opacity.setValue(max(60, min(100, op)))
        self.lbl_opacity.setText(f"{self.sl_opacity.value()}%")
        self.sp_pass_points.setValue(int(self._config.get("pass_points", 5)))
        self.chk_sound.setChecked(bool(self._config.get("sound_enabled", True)))
        self.chk_ko_fail.setChecked(bool(self._config.get("ko_instant_fail", True)))
        orgs = self._config.get("organizations", [])
        self.ed_orgs.setText(", ".join(str(o) for o in orgs))

    # ------------------------------------------------------------------
    # Tab 2: Discord-Vorlagen
    # ------------------------------------------------------------------
    def _build_templates_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Vorlage:"))
        self.cb_tpl = QComboBox()
        for key, label in TEMPLATE_LABELS.items():
            self.cb_tpl.addItem(label, key)
        self.cb_tpl.currentIndexChanged.connect(self._on_tpl_combo_changed)
        top_row.addWidget(self.cb_tpl, 1)

        self.btn_tpl_reset = QPushButton("Standard wiederherstellen")
        self.btn_tpl_reset.clicked.connect(self._on_reset_current_template)
        top_row.addWidget(self.btn_tpl_reset)
        lay.addLayout(top_row)

        lay.addWidget(QLabel("Forum-Titel:"))
        self.ed_tpl_title = QLineEdit()
        lay.addWidget(self.ed_tpl_title)

        lay.addWidget(QLabel("Discord-Nachricht:"))
        self.ed_tpl_body = QPlainTextEdit()
        self.ed_tpl_body.setMinimumHeight(180)
        lay.addWidget(self.ed_tpl_body, 1)

        ph_hint = QLabel(
            "Platzhalter: {name}  {id}  {datum}  {relation}  {ergebnis_emoji}  {hausnummer}  {organisation}  "
            "{punkte}  {max_punkte}  {pflicht_ok}  {mittel_ok}  {ko_status}  {nachweise}  {pruefer}"
        )
        ph_hint.setObjectName("mutedHint")
        ph_hint.setWordWrap(True)
        lay.addWidget(ph_hint)
        return page

    def _stash_current_template(self) -> None:
        if self._current_tpl_key in self._templates:
            self._templates[self._current_tpl_key] = {
                "title": self.ed_tpl_title.text(),
                "body": self.ed_tpl_body.toPlainText(),
            }

    def _load_template_editor(self, tpl_key: str) -> None:
        self._current_tpl_key = tpl_key
        entry = self._templates.get(tpl_key, {"title": "{name} | {id}", "body": ""})
        self.ed_tpl_title.setText(str(entry.get("title", "")))
        self.ed_tpl_body.setPlainText(str(entry.get("body", "")))

    def _on_tpl_combo_changed(self) -> None:
        self._stash_current_template()
        key = self.cb_tpl.currentData()
        if key:
            self._load_template_editor(str(key))

    def _on_reset_current_template(self) -> None:
        key = self._current_tpl_key
        if key in DEFAULT_TEMPLATES:
            self._templates[key] = copy.deepcopy(DEFAULT_TEMPLATES[key])
            self._load_template_editor(key)

    # ------------------------------------------------------------------
    # Tab 3: Prüfungsfragen
    # ------------------------------------------------------------------
    def _build_questions_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Kategorie:"))
        self.cb_q_cat = QComboBox()
        for cat in CATEGORY_ORDER:
            meta = CATEGORY_META[cat]
            self.cb_q_cat.addItem(f"[{meta['key']}] {meta['plural']} ({meta['count']} pro Test)", cat)
        self.cb_q_cat.currentIndexChanged.connect(self._on_q_cat_changed)
        top_row.addWidget(self.cb_q_cat, 1)

        self.btn_q_add = QPushButton("+ Neue Frage")
        self.btn_q_add.clicked.connect(self._on_add_question)
        top_row.addWidget(self.btn_q_add)

        self.btn_q_del = QPushButton("Löschen")
        self.btn_q_del.setObjectName("dangerBtn")
        self.btn_q_del.clicked.connect(self._on_delete_question)
        top_row.addWidget(self.btn_q_del)
        lay.addLayout(top_row)

        self.lst_questions = QListWidget()
        self.lst_questions.setMinimumHeight(140)
        self.lst_questions.currentRowChanged.connect(self._on_q_row_changed)
        lay.addWidget(self.lst_questions, 1)

        lay.addWidget(QLabel("Fragetext:"))
        self.ed_q_text = QPlainTextEdit()
        self.ed_q_text.setFixedHeight(68)
        self.ed_q_text.textChanged.connect(self._on_q_fields_edited)
        lay.addWidget(self.ed_q_text)

        lay.addWidget(QLabel("Musterantwort (nur für dich als Prüfer-Hinweis):"))
        self.ed_q_answer = QPlainTextEdit()
        self.ed_q_answer.setFixedHeight(58)
        self.ed_q_answer.textChanged.connect(self._on_q_fields_edited)
        lay.addWidget(self.ed_q_answer)

        q_hint = QLabel("Tipp: Hier kannst du deine echten GOV-Prüfungsfragen direkt einfügen oder anpassen.")
        q_hint.setObjectName("mutedHint")
        lay.addWidget(q_hint)
        return page

    def _load_question_category(self, cat_key: str) -> None:
        self._current_cat_key = cat_key
        self._current_q_row = -1
        items = self._questions.setdefault(cat_key, [])
        self.lst_questions.blockSignals(True)
        self.lst_questions.clear()
        for idx, item in enumerate(items, start=1):
            short = item.get("question", "").strip()
            if len(short) > 78:
                short = short[:75] + "..."
            self.lst_questions.addItem(f"{idx}. {short}")
        self.lst_questions.blockSignals(False)
        if items:
            self.lst_questions.setCurrentRow(0)
        else:
            self._loading_q_fields = True
            self.ed_q_text.setPlainText("")
            self.ed_q_answer.setPlainText("")
            self._loading_q_fields = False

    def _on_q_cat_changed(self) -> None:
        cat = self.cb_q_cat.currentData()
        if cat:
            self._load_question_category(str(cat))

    def _on_q_row_changed(self, row: int) -> None:
        items = self._questions.get(self._current_cat_key, [])
        self._current_q_row = row
        self._loading_q_fields = True
        if 0 <= row < len(items):
            self.ed_q_text.setPlainText(str(items[row].get("question", "")))
            self.ed_q_answer.setPlainText(str(items[row].get("answer", "")))
        else:
            self.ed_q_text.setPlainText("")
            self.ed_q_answer.setPlainText("")
        self._loading_q_fields = False

    def _on_q_fields_edited(self) -> None:
        if self._loading_q_fields:
            return
        items = self._questions.get(self._current_cat_key, [])
        row = self._current_q_row
        if not (0 <= row < len(items)):
            return
        q_txt = self.ed_q_text.toPlainText().strip()
        a_txt = self.ed_q_answer.toPlainText().strip()
        items[row]["question"] = q_txt
        items[row]["answer"] = a_txt
        list_item = self.lst_questions.item(row)
        if list_item is not None:
            short = q_txt if len(q_txt) <= 78 else q_txt[:75] + "..."
            list_item.setText(f"{row + 1}. {short or '(Leere Frage)'}")

    def _on_add_question(self) -> None:
        items = self._questions.setdefault(self._current_cat_key, [])
        items.append({"question": "Neue Prüfungsfrage", "answer": ""})
        self._load_question_category(self._current_cat_key)
        self.lst_questions.setCurrentRow(len(items) - 1)
        self.ed_q_text.setFocus()
        self.ed_q_text.selectAll()

    def _on_delete_question(self) -> None:
        items = self._questions.get(self._current_cat_key, [])
        row = self._current_q_row
        if not (0 <= row < len(items)):
            return
        if len(items) <= 1:
            QMessageBox.information(
                self,
                "Hinweis",
                "Pro Kategorie muss mindestens eine Frage vorhanden bleiben.",
            )
            return
        items.pop(row)
        self._load_question_category(self._current_cat_key)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def _on_save(self) -> None:
        self._stash_current_template()

        orgs = [o.strip() for o in self.ed_orgs.text().split(",") if o.strip()]
        if not orgs:
            orgs = ["LSPD", "SAHP", "FIB", "NG", "USSS", "GOV", "EMS"]

        self._config["examiner_name"] = self.ed_examiner.text().strip()
        self._config["toggle_hotkey"] = str(self.cb_hotkey.currentData() or "end")
        self._config["position"] = self.cb_position.currentText()
        self._config["opacity"] = round(self.sl_opacity.value() / 100.0, 2)
        self._config["pass_points"] = int(self.sp_pass_points.value())
        self._config["sound_enabled"] = bool(self.chk_sound.isChecked())
        self._config["ko_instant_fail"] = bool(self.chk_ko_fail.isChecked())
        self._config["organizations"] = orgs

        # Clean empty questions safely while ensuring at least one question per category
        for cat in CATEGORY_ORDER:
            cleaned = [q for q in self._questions.get(cat, []) if str(q.get("question", "")).strip()]
            self._questions[cat] = cleaned if cleaned else copy.deepcopy(DEFAULT_QUESTIONS[cat])

        self.accept()

    def get_updated_data(
        self,
    ) -> tuple[dict[str, Any], dict[str, dict[str, str]], dict[str, list[dict[str, str]]]]:
        return self._config, self._templates, self._questions
