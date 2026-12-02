"""Qt windows: writing practice, AI settings (connection / grading options / prompt / cards), history."""
from __future__ import annotations

import datetime
import html
import threading

from aqt.qt import (
    QApplication,
    QBrush,
    QCheckBox,
    QColor,
    QComboBox,
    QDialog,
    QFont,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QObject,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QSyntaxHighlighter,
    Qt,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextCharFormat,
    QTimer,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
    pyqtSlot,
)

from . import ai, core, i18n, prompting
from .i18n import t


def _language_label(code, custom):
    if code in core.LANGUAGES:
        return t(f"language.{code}")
    return custom.get(code, {}).get("name") or t("language.custom")

USED_COLOR = QColor(46, 160, 67)  # readable on both light and dark themes
VAR_COLOR = QColor(86, 156, 214)
LANGUAGE_CHOICES = [(i18n.AUTO, None), *i18n.UI_LANGUAGES]  # languages are shown in their own name


def today() -> str:
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------- background work


class _Worker(QObject):
    """Runs `fn` on a thread and delivers (result, error) to `callback` on the GUI thread."""

    done = pyqtSignal(object, object)

    def __init__(self, owner, fn, callback):
        super().__init__(owner)
        self._callback = callback
        self.done.connect(self._deliver)  # receiver lives in the GUI thread => queued delivery

        def target():
            try:
                res, err = fn(), None
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                res, err = None, exc
            try:
                self.done.emit(res, err)
            except RuntimeError:  # window closed while waiting
                pass

        threading.Thread(target=target, daemon=True).start()

    @pyqtSlot(object, object)
    def _deliver(self, res, err) -> None:
        self._callback(res, err)


def run_async(owner, fn, callback) -> _Worker:
    return _Worker(owner, fn, callback)


def friendly(err: Exception) -> str:
    if isinstance(err, ai.AiError):
        return err.message
    return t("main.unexpected")


# ---------------------------------------------------------------- AI settings


class VarHighlighter(QSyntaxHighlighter):
    """Colours <vocabs>, <essay>, ... inside the prompt editor."""

    def __init__(self, doc):
        super().__init__(doc)
        self.fmt = QTextCharFormat()
        self.fmt.setForeground(VAR_COLOR)
        self.fmt.setFontWeight(QFont.Weight.Bold)

    def highlightBlock(self, text: str) -> None:
        for m in prompting.VAR_RE.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self.fmt)


class PreviewDialog(QDialog):
    def __init__(self, parent, messages: list[dict]):
        super().__init__(parent)
        self.setWindowTitle(t("pr.preview_title"))
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setPlainText("\n\n".join(f"===== {m['role'].upper()} =====\n{m['content']}" for m in messages))
        lay.addWidget(self.view)
        close = QPushButton(t("common.close"))
        close.clicked.connect(self.accept)
        lay.addWidget(close)


class AiSettingsDialog(QDialog):
    def __init__(self, parent, settings: ai.AiSettings, tester=None, preview_data=None, notetypes=None):
        super().__init__(parent)
        self.settings = settings
        self.tester = tester or ai.check_key
        self.preview_data = preview_data  # callable -> (topic, essay, items), or None for sample data
        self.notetypes = notetypes() if notetypes else {}  # {note type: [field names]}
        self.cur = settings.load()
        self.user_presets = dict(self.cur["user_presets"])
        self.fields: dict = {}
        self.card_boxes: dict[str, tuple[QComboBox, QComboBox]] = {}
        self.setWindowTitle(t("set.title"))
        self.resize(740, 720)

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_connection(), t("set.tab_conn"))
        self.tabs.addTab(self._tab_style(), t("set.tab_style"))
        self.tabs.addTab(self._tab_prompt(), t("set.tab_prompt"))
        if self.notetypes:
            self.tabs.addTab(self._tab_cards(), t("set.tab_cards"))
        root.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.btn_save = QPushButton(t("set.save"))
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton(t("set.cancel"))
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(btn_cancel)
        root.addLayout(buttons)

        self._fill_presets(self.cur["preset"])
        self._apply_values(self.cur["profile"], self.cur["level"], self.cur["exam"])

    # ----- tab 1: connection
    def _tab_connection(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        help_ = QLabel(t("set.help", url=ai.KEYS_URL))
        help_.setTextFormat(Qt.TextFormat.RichText)
        help_.setOpenExternalLinks(True)
        help_.setWordWrap(True)
        lay.addWidget(help_)

        lay.addWidget(QLabel(t("set.key")))
        row = QHBoxLayout()
        self.key = QLineEdit(self.cur["api_key"])
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(t("set.key_ph"))
        self.show_key = QCheckBox(t("set.show"))
        self.show_key.toggled.connect(
            lambda on: self.key.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        )
        self.btn_test = QPushButton(t("set.test"))
        self.btn_test.clicked.connect(self._test)
        self.btn_clear = QPushButton(t("set.clear"))
        self.btn_clear.clicked.connect(self._clear_key)
        row.addWidget(self.key, 1)
        row.addWidget(self.show_key)
        row.addWidget(self.btn_test)
        row.addWidget(self.btn_clear)
        lay.addLayout(row)
        self.test_result = QLabel("")
        self.test_result.setWordWrap(True)
        lay.addWidget(self.test_result)

        lay.addWidget(QLabel(t("set.model")))
        self.model = QLineEdit(self.cur["model"])
        lay.addWidget(self.model)

        lay.addWidget(QLabel(t("set.language")))
        self.language = QComboBox()
        for code, own_name in LANGUAGE_CHOICES:
            self.language.addItem(own_name or t("set.language_auto"), code)
        self.language.setCurrentIndex(max(self.language.findData(self.cur["ui_language"]), 0))
        lay.addWidget(self.language)
        note = QLabel(t("set.language_note"))
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return w

    def _test(self) -> None:
        key = self.key.text().strip()
        self.btn_test.setEnabled(False)
        self.test_result.setText(t("set.testing"))

        def done(res, err):
            self.btn_test.setEnabled(True)
            if err is not None:
                self.test_result.setText(t("set.test_fail", msg=friendly(err)))
                return
            left = res.get("remaining")
            extra = t("set.test_quota", left=left, limit=res.get("limit")) if left is not None else ""
            self.test_result.setText(t("set.test_ok", extra=extra))

        self._worker = run_async(self, lambda: self.tester(key), done)

    def _clear_key(self) -> None:
        self.key.clear()
        self.test_result.setText(t("set.clear_hint"))

    # ----- tab 2: grading options
    def _option_combo(self, key: str) -> QComboBox:
        box = QComboBox()
        values = (
            [prompting.FEEDBACK_AUTO, prompting.FEEDBACK_TARGET, prompting.FEEDBACK_BOTH]
            + sorted(core.LANGUAGES, key=lambda c: t(f"language.{c}").casefold())
            if key == "language" else prompting.OPTIONS[key]
        )
        for value in values:
            box.addItem(prompting.option_label(key, value), value)
        self.fields[key] = box
        return box

    def _tab_style(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(t("st.preset")))
        self.preset_combo = QComboBox()
        self.preset_combo.activated.connect(self._load_selected_preset)
        bar.addWidget(self.preset_combo, 1)
        self.btn_p_new = QPushButton(t("st.save_new"))
        self.btn_p_new.clicked.connect(self._preset_save_new)
        self.btn_p_update = QPushButton(t("st.update"))
        self.btn_p_update.clicked.connect(self._preset_update)
        self.btn_p_rename = QPushButton(t("st.rename"))
        self.btn_p_rename.clicked.connect(self._preset_rename)
        self.btn_p_delete = QPushButton(t("st.delete"))
        self.btn_p_delete.clicked.connect(self._preset_delete)
        for b in (self.btn_p_new, self.btn_p_update, self.btn_p_rename, self.btn_p_delete):
            bar.addWidget(b)
        lay.addLayout(bar)
        hint = QLabel(t("st.hint"))
        hint.setWordWrap(True)
        lay.addWidget(hint)

        form = QFormLayout()
        for key in prompting.OPTIONS:
            form.addRow(t(f"opt.{key}"), self._option_combo(key))
        self.fields["suggestions"] = QSpinBox()
        self.fields["suggestions"].setRange(0, 5)
        form.addRow(t("st.suggestions"), self.fields["suggestions"])

        secs = QHBoxLayout()
        self.fields["sections"] = {}
        for key in prompting.SECTION_KEYS:
            cb = QCheckBox(prompting.section_label(key))
            self.fields["sections"][key] = cb
            secs.addWidget(cb)
        form.addRow(t("st.sections"), secs)

        self.fields["level"] = QComboBox()
        self.fields["level"].setEditable(True)
        self.fields["level"].addItems([prompting.level_label(c) for c in prompting.LEVELS])
        form.addRow(t("st.level"), self.fields["level"])
        self.fields["exam"] = QComboBox()
        self.fields["exam"].setEditable(True)
        self.fields["exam"].addItems([prompting.exam_label(c) for c in prompting.exam_choices(self.cur["writing_language"])])
        form.addRow(t("st.exam"), self.fields["exam"])

        self.fields["extra"] = QPlainTextEdit()
        self.fields["extra"].setMaximumHeight(80)
        self.fields["extra"].setPlaceholderText(t("st.extra_ph"))
        form.addRow(t("st.extra"), self.fields["extra"])
        lay.addLayout(form)

        note = QLabel(t("st.note"))
        note.setTextFormat(Qt.TextFormat.RichText)
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return w

    def _apply_values(self, profile: dict, level: str, exam: str) -> None:
        p = prompting.clean_profile(profile)
        for key in prompting.OPTIONS:
            box = self.fields[key]
            box.setCurrentIndex(max(box.findData(p[key]), 0))
        self.fields["suggestions"].setValue(p["suggestions"])
        for key, cb in self.fields["sections"].items():
            cb.setChecked(p["sections"][key])
        self.fields["extra"].setPlainText(p["extra"])
        self.fields["level"].setCurrentText(prompting.level_label(level))
        self.fields["exam"].setCurrentText(prompting.exam_label(exam))

    def collect(self) -> tuple[dict, str, str]:
        p = {key: self.fields[key].currentData() for key in prompting.OPTIONS}
        p["suggestions"] = self.fields["suggestions"].value()
        p["sections"] = {k: cb.isChecked() for k, cb in self.fields["sections"].items()}
        p["extra"] = self.fields["extra"].toPlainText()
        level = prompting.level_code(self.fields["level"].currentText())
        exam = prompting.exam_code(self.fields["exam"].currentText())
        return prompting.clean_profile(p), level, exam

    # ----- presets
    def _fill_presets(self, select: str) -> None:
        self.preset_combo.clear()
        for key in prompting.all_presets(self.user_presets):
            if key == "ielts" and self.cur["writing_language"] != "en":
                continue
            label = prompting.preset_label(key) if key in prompting.BUILTIN_IDS else t("st.mine", name=key)
            self.preset_combo.addItem(label, key)
        if select == "ielts" and self.cur["writing_language"] != "en":
            select = ""
        if not select:  # the saved options match no style: say so instead of naming a style that doesn't apply
            self.preset_combo.addItem(t("main.custom_preset"), "")
        self.preset_combo.setCurrentIndex(max(self.preset_combo.findData(select), 0))
        self._update_preset_buttons()

    def _selected_preset(self) -> str:
        return self.preset_combo.currentData() or ""

    def _is_user_preset(self) -> bool:
        return self._selected_preset() in self.user_presets

    def _update_preset_buttons(self) -> None:
        mine = self._is_user_preset()
        for b in (self.btn_p_update, self.btn_p_rename, self.btn_p_delete):
            b.setEnabled(mine)

    def _load_selected_preset(self, _index: int = 0) -> None:
        p = prompting.all_presets(self.user_presets).get(self._selected_preset())
        if p:
            exam = p["exam"] if prompting.effective_exam(p["exam"], self.cur["writing_language"]) == p["exam"] else self.collect()[2]
            self._apply_values(p["profile"], p["level"], exam)
        self._update_preset_buttons()

    def _persist_presets(self) -> None:
        self.settings.update(user_presets=self.user_presets)

    def _current_preset_dict(self) -> dict:
        profile, level, exam = self.collect()
        return {"profile": profile, "level": level, "exam": exam}

    def _ask_name(self, title: str, default: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, t("st.name_prompt"), text=default)
        name = name.strip()[:40]
        if not ok or not name:
            return None
        if prompting.is_reserved_name(name):
            QMessageBox.warning(self, title, t("st.name_builtin"))
            return None
        return name

    def _preset_save_new(self, name: str | None = None) -> None:
        name = name if isinstance(name, str) else self._ask_name(t("st.title_new"))
        if not name:
            return
        if name in self.user_presets and QMessageBox.question(
            self, t("st.title_new"), t("st.overwrite", name=name)
        ) != QMessageBox.StandardButton.Yes:
            return
        self.user_presets[name] = self._current_preset_dict()
        self._persist_presets()
        self._fill_presets(name)

    def _preset_update(self) -> None:
        if self._is_user_preset():
            self.user_presets[self._selected_preset()] = self._current_preset_dict()
            self._persist_presets()

    def _preset_rename(self, new: str | None = None) -> None:
        old = self._selected_preset()
        if old not in self.user_presets:
            return
        new = new if isinstance(new, str) else self._ask_name(t("st.title_rename"), old)
        if not new or new == old:
            return
        if new in self.user_presets:
            QMessageBox.warning(self, t("st.title_rename"), t("st.rename_exists"))
            return
        self.user_presets = {(new if n == old else n): p for n, p in self.user_presets.items()}
        self._persist_presets()
        self._fill_presets(new)

    def _preset_delete(self, confirmed: bool = False) -> None:
        name = self._selected_preset()
        if name not in self.user_presets:
            return
        if confirmed is not True and QMessageBox.question(
            self, t("st.delete_title"), t("st.delete_q", name=name)
        ) != QMessageBox.StandardButton.Yes:
            return
        del self.user_presets[name]
        self._persist_presets()
        self._fill_presets(prompting.DEFAULT_PRESET)
        self._load_selected_preset()

    # ----- tab 3: prompt
    def _tab_prompt(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(t("pr.intro"))
        intro.setWordWrap(True)
        lay.addWidget(intro)

        row = QHBoxLayout()
        self.var_buttons: dict[str, QPushButton] = {}
        for var in prompting.VARIABLES:
            btn = QPushButton(f"<{var}>")
            btn.setToolTip(prompting.var_help(var))
            btn.clicked.connect(lambda _checked=False, v=var: self.template.insertPlainText(f"<{v}>"))
            self.var_buttons[var] = btn
            row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)

        self.template = QPlainTextEdit()
        self.template.setPlainText(self.cur["system_prompt"] or prompting.default_template())
        self.highlighter = VarHighlighter(self.template.document())
        self.template.textChanged.connect(self._refresh_warnings)
        lay.addWidget(self.template, 1)
        self.warnings = QLabel("")
        self.warnings.setWordWrap(True)
        lay.addWidget(self.warnings)

        row2 = QHBoxLayout()
        self.btn_preview = QPushButton(t("pr.preview"))
        self.btn_preview.clicked.connect(self._preview)
        self.btn_reset = QPushButton(t("pr.reset"))
        self.btn_reset.clicked.connect(
            lambda: self.template.setPlainText(prompting.default_template())
        )
        row2.addWidget(self.btn_preview)
        row2.addWidget(self.btn_reset)
        row2.addStretch(1)
        lay.addLayout(row2)
        self._refresh_warnings()
        return w

    def _refresh_warnings(self) -> None:
        self.warnings.setText("\n".join(prompting.template_warnings(
            self.template.toPlainText(), self.cur["writing_language"]
        )))

    def preview_messages(self) -> list[dict]:
        profile, level, exam = self.collect()
        settings = {"system_prompt": self.template.toPlainText(), "profile": profile, "level": level, "exam": exam,
                    "writing_language": self.settings.load()["writing_language"],
                    "custom_languages": self.settings.load()["custom_languages"]}
        if self.preview_data is not None:
            topic, essay, items = self.preview_data()
        else:
            lang_code = settings["writing_language"]
            suffix = "_" + lang_code if i18n.has_key(f"sample.essay_{lang_code}") else ""
            topic, essay = t("sample.topic" + suffix), t("sample.essay" + suffix)
            items = [core.make_item(1, "", "analyze", "analysis"), core.make_item(2, "", "give sb up", "stop")]
        return ai.build_messages(settings, topic, essay, items)

    def _preview(self) -> None:
        PreviewDialog(self, self.preview_messages()).exec()

    # ----- tab 4: cards (which fields hold the word and the meaning)
    def _tab_cards(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(t("cards.intro"))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        saved = self.cur["field_map"]
        for name in sorted(self.notetypes, key=str.casefold):
            fields = self.notetypes[name]
            pair = []
            for index in (0, 1):
                box = QComboBox()
                box.addItem(t("cards.default"), None)
                for f in fields:
                    box.addItem(f, f)
                if name in saved and saved[name][index] in fields:
                    box.setCurrentIndex(box.findData(saved[name][index]))
                pair.append(box)
            self.card_boxes[name] = (pair[0], pair[1])
            row = QHBoxLayout()
            row.addWidget(QLabel(t("cards.word")))
            row.addWidget(pair[0], 1)
            row.addWidget(QLabel(t("cards.meaning")))
            row.addWidget(pair[1], 1)
            form.addRow(name, row)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        return w

    def collect_field_map(self) -> dict:
        """Only note types where both fields were chosen; the rest keep using the first two fields."""
        out = {}
        for name, (word_box, meaning_box) in self.card_boxes.items():
            word, meaning = word_box.currentData(), meaning_box.currentData()
            if word and meaning:
                out[name] = [word, meaning]
        return out

    # ----- save
    def _save(self) -> None:
        profile, level, exam = self.collect()
        changes = dict(
            api_key=self.key.text(),
            model=self.model.text(),
            system_prompt=self.template.toPlainText(),
            profile=profile,
            level=level,
            exam=exam,
            preset=self._selected_preset(),
            ui_language=self.language.currentData(),
        )
        if self.notetypes:  # without the Cards tab, keep whatever mapping is already saved
            changes["field_map"] = self.collect_field_map()
        self.settings.update(**changes)
        self.accept()


# ---------------------------------------------------------------- topic suggestions


class TopicDialog(QDialog):
    """Shows AI-suggested topics. `state` is owned by the caller so reopening costs no new request."""

    def __init__(self, parent, fetch, state: dict):
        super().__init__(parent)
        self.fetch = fetch  # callable(avoid_titles) -> {'topics': [...], 'model': str}; runs on a worker thread
        self.state = state
        self.chosen: dict | None = None
        self.loading = False
        self.setWindowTitle(t("topic.title"))
        self.resize(640, 540)

        lay = QVBoxLayout(self)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.listing = QListWidget()
        self.listing.setWordWrap(True)
        self.listing.setSpacing(4)
        self.listing.itemDoubleClicked.connect(lambda _item: self._use())
        self.listing.currentRowChanged.connect(lambda _row: self._update_buttons())
        lay.addWidget(self.listing, 1)
        self.source = QLabel("")
        lay.addWidget(self.source)

        row = QHBoxLayout()
        self.btn_use = QPushButton(t("topic.use"))
        self.btn_use.setDefault(True)
        self.btn_use.clicked.connect(self._use)
        self.btn_more = QPushButton(t("topic.more"))
        self.btn_more.setToolTip(t("topic.more_tip"))
        self.btn_more.clicked.connect(self._more)
        btn_close = QPushButton(t("common.close"))
        btn_close.clicked.connect(self.reject)
        row.addWidget(self.btn_more)
        row.addStretch(1)
        row.addWidget(self.btn_use)
        row.addWidget(btn_close)
        lay.addLayout(row)

        self._render()
        if not self.state["topics"]:
            self._more()

    def _render(self) -> None:
        self.listing.clear()
        for topic in self.state["topics"]:
            words = ", ".join(topic["words"]) or "—"
            self.listing.addItem(QListWidgetItem(f"{topic['title']}\n{topic['angle']}\n{t('topic.words', words=words)}"))
        if self.state["topics"]:
            self.listing.setCurrentRow(0)
        model = self.state.get("model")
        self.source.setText(t("topic.source", model=model) if model else "")
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.btn_more.setEnabled(not self.loading)
        self.btn_use.setEnabled(not self.loading and self.listing.currentRow() >= 0)

    def _more(self) -> None:
        if self.loading:
            return
        self.loading = True
        self.status.setText(t("topic.loading"))
        self._update_buttons()
        self._worker = run_async(self, lambda: self.fetch(list(self.state["seen"])), self._on_result)

    def _on_result(self, res, err) -> None:
        self.loading = False
        if err is not None:
            self.status.setText(t("topic.fail", msg=friendly(err)))
        else:
            self.status.setText("")
            self.state["topics"] = res["topics"]
            self.state["model"] = res.get("model", "")
            self.state["seen"] = (self.state["seen"] + [x["title"] for x in res["topics"]])[-20:]
            self._render()
        self._update_buttons()

    def _use(self) -> None:
        row = self.listing.currentRow()
        if not self.loading and 0 <= row < len(self.state["topics"]):
            self.chosen = self.state["topics"][row]
            self.accept()


# ---------------------------------------------------------------- main dialog


class LanguageDialog(QDialog):
    def __init__(self, parent, settings, code=None):
        super().__init__(parent)
        self.settings = settings
        self.code = code
        self.setWindowTitle(t("lang.title_edit") if code else t("lang.title_add"))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.unit = QComboBox()
        self.unit.addItem(t("lang.unit_words"), False)
        self.unit.addItem(t("lang.unit_chars"), True)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText(t("lang.notes_ph"))
        if code is not None:
            record = settings.load()["custom_languages"][code]
            self.name.setText(record["name"])
            self.notes.setPlainText(record["notes"])
            self.unit.setCurrentIndex(self.unit.findData(code.startswith("xc-")))
            self.unit.setEnabled(False)
        form.addRow(t("lang.name"), self.name)
        form.addRow(t("lang.unit"), self.unit)
        form.addRow(t("lang.notes"), self.notes)
        layout.addLayout(form)
        note = QLabel(t("lang.note"))
        note.setWordWrap(True)
        layout.addWidget(note)
        self.error = QLabel()
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton(t("set.cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.btn_ok = QPushButton(t("lang.ok"))
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._submit)
        buttons.addWidget(self.btn_ok)
        layout.addLayout(buttons)

    def _submit(self):
        try:
            if self.code is None:
                self.code = self.settings.add_language(self.name.text(), self.unit.currentData(), self.notes.toPlainText())
            else:
                self.settings.edit_language(self.code, self.name.text(), self.notes.toPlainText())
        except ai.LanguageError as exc:
            self.error.setText(t(f"lang.err.{exc.kind}"))
            return
        self.accept()


class WritingDialog(QDialog):
    """Left: today's vocabulary table. Right: topic + writing box with live word tracking + AI feedback."""

    def __init__(self, parent, loader, store, config, ai_settings, grader=None, suggester=None, notetypes=None):
        super().__init__(parent)
        self.loader = loader  # callable(mode) -> list[VocabItem]
        self.store = store
        self.cfg = config
        self.ai_settings = ai_settings
        self.notetypes = notetypes  # callable -> {note type: [fields]}, or None
        self.grader = grader or ai.grade  # callable(settings, topic, text, items) -> feedback dict
        self.suggester = suggester or ai.suggest_topics  # callable(settings, items, hint, avoid) -> dict
        self.items: list[core.VocabItem] = []
        self.visible: list[core.VocabItem] = []
        self.used: set[int] = set()
        self.targets: set[int] = set()  # words picked by a suggested topic
        self._topic_state: dict = {}
        self._applied_topic = ""
        self.dirty = False
        self.entry_id: int | None = None
        self.feedback: dict | None = None
        self.feedback_for = None
        self.grading = False
        self._language_revision = 0
        self._grading_language = None

        self.setWindowTitle(t("main.title"))
        self.resize(1100, 740)
        self._build()

        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(350)
        self.debounce.timeout.connect(self._on_text_settled)

        self._sync_style_bar()
        self._reload_items()
        draft = self.store.get_draft(today())
        if draft:
            self._select_language(core.writing_language(draft.get("language")))
            self._apply_editor_direction(self.language_box.currentData())
            self.editor.blockSignals(True)
            self.topic.blockSignals(True)
            self.topic.setText(draft.get("topic", ""))
            self.editor.setPlainText(draft.get("text", ""))
            self.editor.blockSignals(False)
            self.topic.blockSignals(False)
            self.dirty = True
            self.used = core.used_items(self.visible, self.editor.toPlainText(), self.language_box.currentData())
            self._fill_table()
        self._refresh_progress()

    # ------------------------------------------------------------- layout
    def _build(self) -> None:
        root = QVBoxLayout(self)

        filters = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem(t("main.mode_reviewed"), "reviewed")
        self.mode.addItem(t("main.mode_new"), "new")
        self.mode.addItem(t("main.mode_recent_3"), "recent_3")
        self.mode.addItem(t("main.mode_recent_7"), "recent_7")
        self.mode.addItem(t("main.mode_learning"), "learning")
        self.mode.currentIndexChanged.connect(self._reload_items)
        self.deck = QComboBox()
        self.deck.currentIndexChanged.connect(self._apply_deck_filter)
        self.btn_refresh = QPushButton(t("main.refresh"))
        self.btn_refresh.setAutoDefault(False)
        self.btn_refresh.setToolTip(t("main.refresh_tip"))
        self.btn_refresh.clicked.connect(self.refresh_items)
        filters.addWidget(QLabel(t("main.words")))
        filters.addWidget(self.mode)
        filters.addWidget(QLabel(t("main.deck")))
        filters.addWidget(self.deck, 1)
        filters.addWidget(self.btn_refresh)
        root.addLayout(filters)

        language_layout = QHBoxLayout()
        self.language_box = QComboBox()
        self.language_box.setAccessibleName(t("main.language"))
        self.btn_lang_add = QPushButton(t("lang.add"))
        self.btn_lang_edit = QPushButton(t("lang.edit"))
        self.btn_lang_remove = QPushButton(t("lang.remove"))
        for button, callback in ((self.btn_lang_add, self._add_language), (self.btn_lang_edit, self._edit_language), (self.btn_lang_remove, self._remove_language)):
            button.setAutoDefault(False)
            button.clicked.connect(callback)
        self._fill_languages(self.ai_settings.load()["writing_language"])
        self.language_box.currentIndexChanged.connect(self._on_language_changed)
        language_layout.addWidget(QLabel(t("main.language")))
        language_layout.addWidget(self.language_box)
        for button in (self.btn_lang_add, self.btn_lang_edit, self.btn_lang_remove):
            language_layout.addWidget(button)
        language_layout.addStretch(1)
        root.addLayout(language_layout)

        style = QHBoxLayout()
        self.preset_box = QComboBox()
        self.preset_box.activated.connect(self._on_preset_picked)
        self.level_box = QComboBox()
        self.level_box.setEditable(True)
        self.level_box.addItems([prompting.level_label(c) for c in prompting.LEVELS])
        self.exam_box = QComboBox()
        self.exam_box.setEditable(True)
        self.exam_box.addItems([prompting.exam_label(c) for c in prompting.exam_choices(self.language_box.currentData())])
        for box in (self.level_box, self.exam_box):
            box.activated.connect(self._on_level_exam)
            box.lineEdit().editingFinished.connect(self._on_level_exam)
        style.addWidget(QLabel(t("main.style")))
        style.addWidget(self.preset_box, 1)
        style.addWidget(QLabel(t("main.level")))
        style.addWidget(self.level_box)
        style.addWidget(QLabel(t("main.exam")))
        style.addWidget(self.exam_box)
        root.addLayout(style)

        split = QSplitter(Qt.Orientation.Horizontal)

        self.table = QTableWidget(0, 3)
        self.table.setMinimumWidth(340)
        self.table.setHorizontalHeaderLabels(["", t("main.col_word"), t("main.col_meaning")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setWordWrap(True)
        hdr = self.table.horizontalHeader()
        hdr.setMinimumSectionSize(28)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(self._show_full_meaning)
        split.addWidget(self.table)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        topic_row = QHBoxLayout()
        self.topic = QLineEdit()
        self.topic.setPlaceholderText(t("main.topic_ph"))
        self.topic.textChanged.connect(self._on_edit)
        self.btn_topic = QPushButton(t("main.topic_btn"))
        self.btn_topic.setToolTip(t("main.topic_tip"))
        self.btn_topic.clicked.connect(self._suggest_topic)
        topic_row.addWidget(self.topic, 1)
        topic_row.addWidget(self.btn_topic)
        rl.addLayout(topic_row)

        vsplit = QSplitter(Qt.Orientation.Vertical)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(t("main.editor_ph"))
        self.editor.textChanged.connect(self._on_edit)
        vsplit.addWidget(self.editor)
        self.feedback_view = QTextBrowser()
        self.feedback_view.setOpenExternalLinks(False)
        self.feedback_view.setPlaceholderText(t("main.feedback_ph"))
        vsplit.addWidget(self.feedback_view)
        vsplit.setStretchFactor(0, 3)
        vsplit.setStretchFactor(1, 2)
        rl.addWidget(vsplit, 1)

        self.progress = QLabel()
        rl.addWidget(self.progress)

        buttons = QHBoxLayout()
        self.btn_history = QPushButton(t("main.history"))
        self.btn_history.clicked.connect(self._open_history)
        self.btn_settings = QPushButton(t("main.settings"))
        self.btn_settings.clicked.connect(self._open_settings)
        self.btn_copy = QPushButton(t("main.copy"))
        self.btn_copy.setToolTip(t("main.copy_tip"))
        self.btn_copy.clicked.connect(self._copy_prompt)
        self.btn_ai = QPushButton(t("main.ai"))
        self.btn_ai.clicked.connect(self._grade)
        self.btn_save = QPushButton(t("main.save"))
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save_entry)
        self.btn_close = QPushButton(t("main.close"))
        self.btn_close.clicked.connect(self.close)
        buttons.addWidget(self.btn_history)
        buttons.addWidget(self.btn_settings)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_copy)
        buttons.addWidget(self.btn_ai)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(self.btn_close)
        rl.addLayout(buttons)

        split.addWidget(right)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([460, 640])
        root.addWidget(split, 1)
        self._apply_editor_direction(self.language_box.currentData())

    # ------------------------------------------------------------- grading style bar
    def _sync_style_bar(self) -> None:
        s = self.ai_settings.load()
        widgets = (self.preset_box, self.level_box, self.exam_box)
        for w in widgets:
            w.blockSignals(True)
        self.preset_box.clear()
        for key in prompting.all_presets(s["user_presets"]):
            if key == "ielts" and self.language_box.currentData() != "en":
                continue
            self.preset_box.addItem(prompting.preset_label(key), key)
        selected = s["preset"] if self.preset_box.findData(s["preset"]) >= 0 else ""
        if not selected:
            self.preset_box.addItem(t("main.custom_preset"), "")
        self.preset_box.setCurrentIndex(max(self.preset_box.findData(selected), 0))
        self.level_box.setCurrentText(prompting.level_label(s["level"]))
        self.exam_box.clear()
        self.exam_box.addItems([prompting.exam_label(c) for c in prompting.exam_choices(self.language_box.currentData())])
        self.exam_box.setCurrentText(prompting.exam_label(s["exam"]))
        for w in widgets:
            w.blockSignals(False)

    def _fill_languages(self, select):
        blocked = self.language_box.blockSignals(True)
        self.language_box.clear()
        custom = self.ai_settings.load()["custom_languages"]
        builtins = sorted(core.LANGUAGES, key=lambda c: t(f"language.{c}").casefold())
        custom_codes = [c for c in ai.active_languages(custom) if c not in core.LANGUAGES]
        for code in [*builtins, *custom_codes]:
            self.language_box.addItem(_language_label(code, custom), code)
        self.language_box.setCurrentIndex(self.language_box.findData(select))
        self.language_box.blockSignals(blocked)
        self._language_buttons()

    def _apply_editor_direction(self, language: str | None) -> None:
        if language == "ar":
            self.editor.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            self.topic.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        else:
            self.editor.unsetLayoutDirection()
            self.topic.unsetLayoutDirection()

    def _language_buttons(self):
        enabled = core.is_custom_language(self.language_box.currentData())
        self.btn_lang_edit.setEnabled(enabled)
        self.btn_lang_remove.setEnabled(enabled)

    def _select_language(self, code):
        custom = self.ai_settings.load()["custom_languages"]
        if core.is_custom_language(code) and code not in ai.active_languages(custom):
            self.ai_settings.restore_language(code, t("language.custom"))
        if self.language_box.findData(code) < 0:
            self._fill_languages(self.language_box.currentData())
        self.language_box.setCurrentIndex(self.language_box.findData(code))

    def _add_language(self):
        dialog = LanguageDialog(self, self.ai_settings)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._fill_languages(dialog.code)
            self._on_language_changed()

    def _edit_language(self):
        code = self.language_box.currentData()
        dialog = LanguageDialog(self, self.ai_settings, code)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._fill_languages(code)
            self._topic_state = {}

    def _confirm_remove(self, name):
        box = QMessageBox(self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setWindowTitle(t("lang.remove_title"))
        box.setText(t("lang.remove_q", name=name))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        return box.exec() == QMessageBox.StandardButton.Yes

    def _remove_language(self):
        code = self.language_box.currentData()
        if self._confirm_remove(_language_label(code, self.ai_settings.load()["custom_languages"])):
            self.ai_settings.remove_language(code)
            self._fill_languages("en")
            self._on_language_changed()

    def _on_language_changed(self, *_args) -> None:
        language = self.language_box.currentData()
        self._language_buttons()
        self._apply_editor_direction(language)
        self._language_revision += 1
        self.ai_settings.update(writing_language=language)
        self._topic_state = {}
        self._applied_topic = ""
        self.targets.clear()
        self.feedback = None
        self.feedback_for = None
        self.feedback_view.clear()
        self._sync_style_bar()
        self.used = core.used_items(self.visible, self.editor.toPlainText(), language)
        self._refresh_rows()
        self._refresh_progress()
        if self.editor.toPlainText().strip():
            self.dirty = True
            self.store.set_draft(today(), self.topic.text(), self.editor.toPlainText(), language)

    def _on_preset_picked(self, index: int) -> None:
        key = self.preset_box.itemData(index)
        settings = self.ai_settings.load()
        preset = prompting.all_presets(settings["user_presets"]).get(key)
        if preset:
            profile = dict(preset["profile"])
            self.ai_settings.update(
                profile=profile, level=preset["level"],
                exam=preset["exam"] if prompting.effective_exam(preset["exam"], self.language_box.currentData()) == preset["exam"] else settings["exam"], preset=key
            )
        self._sync_style_bar()

    def _on_level_exam(self, *_args) -> None:
        level = prompting.level_code(self.level_box.currentText())
        cur = self.ai_settings.load()
        exam = prompting.exam_code(self.exam_box.currentText())
        if (level, exam) != (cur["level"], cur["exam"]):
            self.ai_settings.update(level=level, exam=exam)
        self._sync_style_bar()

    # ------------------------------------------------------------- data
    def refresh_items(self) -> None:
        self._reload_items()

    def _reload_items(self) -> None:
        prev_deck = self.deck.currentData()
        self.items = self.loader(self.mode.currentData() or "reviewed")
        deck_set: set[str] = set()
        for item in self.items:
            if not item.deck:
                continue
            parts = item.deck.split("::")
            for idx in range(1, len(parts) + 1):
                deck_set.add("::".join(parts[:idx]))
        decks = sorted(deck_set, key=str.casefold)
        self.deck.blockSignals(True)
        self.deck.clear()
        self.deck.addItem(t("main.all_decks"), None)
        for d in decks:
            self.deck.addItem(d, d)
        idx = self.deck.findData(prev_deck) if prev_deck is not None else 0
        self.deck.setCurrentIndex(idx if idx >= 0 else 0)
        self.deck.blockSignals(False)
        self._apply_deck_filter()

    def _apply_deck_filter(self) -> None:
        chosen = self.deck.currentData()  # None = all decks
        self.visible = [
            i for i in self.items
            if chosen is None or i.deck == chosen or i.deck.startswith(chosen + "::")
        ]
        self.used = core.used_items(self.visible, self.editor.toPlainText(), self.language_box.currentData())
        self.targets &= {i.nid for i in self.visible}
        self._fill_table()
        self._refresh_progress()

    def _fill_table(self) -> None:
        limit = int(self.cfg.get("max_meaning_chars", 90))
        self.table.setRowCount(len(self.visible))
        for row, it in enumerate(self.visible):
            mark = QTableWidgetItem("")
            mark.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            word = QTableWidgetItem(it.front)
            meaning = QTableWidgetItem(core.shorten(it.back, limit))
            meaning.setToolTip(it.back)
            word.setToolTip(it.deck)
            for col, cell in enumerate((mark, word, meaning)):
                self.table.setItem(row, col, cell)
            self._style_row(row, it.nid in self.used, it.nid in self.targets)
        if self.visible:
            self.table.resizeColumnToContents(1)
            self.table.setColumnWidth(1, min(max(self.table.columnWidth(1), 90), 180))
        self.table.resizeRowsToContents()

    def _refresh_rows(self) -> None:
        for row, it in enumerate(self.visible):
            self._style_row(row, it.nid in self.used, it.nid in self.targets)

    def _style_row(self, row: int, used: bool, target: bool = False) -> None:
        self.table.item(row, 0).setText("✓" if used else ("🎯" if target else ""))
        for col in range(3):
            cell = self.table.item(row, col)
            font = cell.font()
            font.setBold(used and col == 1)
            cell.setFont(font)
            if used:
                cell.setForeground(QBrush(USED_COLOR))
            else:
                cell.setData(Qt.ItemDataRole.ForegroundRole, None)

    # ------------------------------------------------------------- live tracking
    def _on_edit(self, *_args) -> None:
        self.dirty = True
        self.debounce.start()

    def _on_text_settled(self) -> None:
        self.used = core.used_items(self.visible, self.editor.toPlainText(), self.language_box.currentData())
        self._refresh_rows()
        self._refresh_progress()
        if self.dirty:
            self.store.set_draft(today(), self.topic.text(), self.editor.toPlainText(), self.language_box.currentData())

    def _refresh_progress(self) -> None:
        language = self.language_box.currentData()
        words = core.count_words(self.editor.toPlainText(), language)
        goal = t("main.goal", done=len(self.targets & self.used), total=len(self.targets)) if self.targets else ""
        key = "main.progress_chars" if core.counts_characters(language) else "main.progress"
        self.progress.setText(t(key, used=len(self.used), total=len(self.visible), goal=goal, words=words))

    def _show_full_meaning(self, row: int, _col: int) -> None:
        if 0 <= row < len(self.visible):
            it = self.visible[row]
            QMessageBox.information(self, it.front, it.back or t("main.empty_meaning"))

    # ------------------------------------------------------------- AI
    def _preview_data(self):
        essay = self.editor.toPlainText().strip()
        lang_code = self.language_box.currentData()
        if not essay and i18n.has_key(f"sample.essay_{lang_code}"):
            return self.topic.text() or t(f"sample.topic_{lang_code}"), t(f"sample.essay_{lang_code}"), list(self.visible)
        return self.topic.text(), essay or t("sample.essay"), list(self.visible)

    def _open_settings(self) -> bool:
        before = self.ai_settings.load()["field_map"]
        dialog = AiSettingsDialog(self, self.ai_settings, preview_data=self._preview_data, notetypes=self.notetypes)
        ok = dialog.exec() == QDialog.DialogCode.Accepted
        self._sync_style_bar()
        if ok and self.ai_settings.load()["field_map"] != before:  # a different word/meaning field was chosen
            self._reload_items()
        return ok

    def _suggest_topic(self) -> None:
        if not self.visible:
            QMessageBox.information(self, t("main.title_topic"), t("main.no_words"))
            return
        if not self.ai_settings.has_key():
            if not self._open_settings() or not self.ai_settings.has_key():
                return
        settings = self.ai_settings.load()
        items = list(self.visible)
        hint = self.topic.text().strip()
        if hint and hint == self._applied_topic:  # text came from a suggestion: keep the user's original hint
            hint = self._topic_state.get("hint", "")
        recent = [e["topic"] for e in self.store.entries() if e.get("topic")][:10]
        key = (tuple(i.nid for i in items), settings["level"],
               prompting.effective_exam(settings["exam"], settings["writing_language"]), settings["model"],
               settings["writing_language"], settings["profile"]["language"], hint)
        if self._topic_state.get("key") != key:  # words, level, exam, model or hint changed: start over
            self._topic_state = {"key": key, "hint": hint, "topics": [], "seen": [], "model": ""}
        fetch = lambda avoid: self.suggester(settings, items, hint, recent + avoid)  # noqa: E731
        dlg = TopicDialog(self, fetch, self._topic_state)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.chosen:
            self._apply_topic(dlg.chosen)

    def _apply_topic(self, chosen: dict) -> None:
        self.topic.setText(chosen["title"])
        self._applied_topic = chosen["title"]
        self.targets = {i.nid for i in self.visible if i.front in chosen["words"]}
        self._refresh_rows()
        self._refresh_progress()

    def copy_text(self) -> str:
        return prompting.compose_copy_prompt(
            self.ai_settings.load(), self.topic.text(), self.editor.toPlainText(), list(self.visible), core.shorten
        )

    def _copy_prompt(self) -> None:
        if not self.editor.toPlainText().strip():
            QMessageBox.information(self, t("main.title_copy"), t("main.nothing_to_grade"))
            return
        QApplication.clipboard().setText(self.copy_text())
        self.btn_copy.setText(t("main.copied"))
        QTimer.singleShot(2000, lambda: self.btn_copy.setText(t("main.copy")))

    def _submission(self) -> tuple[str, str, str]:
        return self.editor.toPlainText().strip(), self.topic.text().strip(), self.language_box.currentData()

    def _grade(self) -> None:
        if self.grading:
            return
        text = self.editor.toPlainText().strip()
        if not text:
            QMessageBox.information(self, t("main.title_ai"), t("main.nothing_to_grade"))
            return
        if not self.ai_settings.has_key():
            if not self._open_settings() or not self.ai_settings.has_key():
                return
        settings = self.ai_settings.load()
        submission = self._submission()
        text, topic, _language = submission
        items = list(self.visible)
        self.grading = True
        self.btn_ai.setEnabled(False)
        self.btn_ai.setText(t("main.ai_busy"))
        self.feedback_view.setHtml(t("main.grading"))
        self._grading_language = settings["writing_language"]
        revision = self._language_revision
        self._worker = run_async(self, lambda: self.grader(settings, topic, text, items),
                                 lambda fb, err: self._on_graded(fb, err, revision, submission))

    def _on_graded(self, fb, err, revision=None, submission=None) -> None:
        self.grading = False
        self.btn_ai.setEnabled(True)
        self.btn_ai.setText(t("main.ai_again"))
        stale = (revision is not None and revision != self._language_revision) or (
            self._grading_language is not None and self._grading_language != self.language_box.currentData()) or (
            submission is not None and submission != self._submission())
        self._grading_language = None
        if stale:
            if submission is not None and self.feedback_view.toPlainText() == t("main.grading"):
                self.feedback_view.clear()
            return
        if err is not None:
            self.feedback_view.setHtml(f"<p style='color:#f85149'>✗ {html.escape(friendly(err))}</p>")
            if isinstance(err, ai.AiError) and err.kind in ("nokey", "auth"):
                self._open_settings()
            return
        self.feedback = fb
        self.feedback_for = submission if submission is not None else self._submission()
        self.feedback_view.setHtml(ai.render_feedback_html(fb))
        if self.entry_id is not None:  # already saved: keep the saved entry's feedback in sync
            entry = next((e for e in self.store.entries() if e["id"] == self.entry_id), None)
            if entry and (entry.get("text", "").strip(), entry.get("topic", "").strip(),
                          core.writing_language(entry.get("language"))) == self.feedback_for:
                self.store.update_entry(self.entry_id, feedback=fb, graded_text=None)

    # ------------------------------------------------------------- actions
    def _save_entry(self) -> None:
        text = self.editor.toPlainText().strip()
        if not text:
            QMessageBox.information(self, t("main.title_save"), t("main.nothing_to_save"))
            return
        self.used = core.used_items(self.visible, text, self.language_box.currentData())
        used_words = [i.front for i in self.visible if i.nid in self.used]
        topic = self.topic.text().strip()
        feedback = self.feedback if self.feedback_for and self.feedback_for[2] == self.language_box.currentData() else None
        graded_text = self.feedback_for[0] if feedback and self.feedback_for[0] != text else None
        updated = self.entry_id is not None and self.store.update_entry(
            self.entry_id, topic=topic, text=text, used=used_words, total=len(self.visible), feedback=feedback,
            language=self.language_box.currentData(), graded_text=graded_text
        )
        if not updated:
            entry = self.store.add_entry(today(), topic, text, used_words, len(self.visible), feedback,
                                         language=self.language_box.currentData(), graded_text=graded_text)
            self.entry_id = entry["id"]
        self.store.clear_draft()
        self.dirty = False
        self.progress.setText(self.progress.text() + t("main.saved"))

    def _open_history(self) -> None:
        dialog = HistoryDialog(self, self.store, self.ai_settings.load()["custom_languages"])
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.chosen:
            if self.dirty and self.editor.toPlainText().strip():
                if QMessageBox.question(self, t("main.history"), t("main.replace_draft")) != QMessageBox.StandardButton.Yes:
                    return
            self._load_history_entry(dialog.chosen)

    def _load_history_entry(self, entry: dict) -> None:
        self._language_revision += 1
        language = core.writing_language(entry.get("language"))
        blocked = self.language_box.blockSignals(True)
        self._select_language(language)
        self.language_box.blockSignals(blocked)
        self._language_buttons()
        self._apply_editor_direction(language)
        self.ai_settings.update(writing_language=language)
        self._sync_style_bar()
        self.topic.setText(entry.get("topic", ""))
        self.editor.setPlainText(entry.get("text", ""))
        self.entry_id = entry.get("id")
        self.feedback = entry.get("feedback")
        self.feedback_for = (entry.get("graded_text") or entry.get("text", "").strip(),
                             entry.get("topic", "").strip(), language) if self.feedback else None
        self.feedback_view.setHtml(ai.render_feedback_html(self.feedback) if self.feedback else "")
        self._topic_state = {}
        self._applied_topic = ""
        self.targets.clear()
        self.dirty = False
        self._apply_deck_filter()

    def closeEvent(self, event) -> None:
        if self.dirty and self.editor.toPlainText().strip():  # keep unsaved work so nothing is lost
            self.store.set_draft(today(), self.topic.text(), self.editor.toPlainText(), self.language_box.currentData())
        super().closeEvent(event)


# ---------------------------------------------------------------- history


class HistoryDialog(QDialog):
    def __init__(self, parent, store, custom=None):
        super().__init__(parent)
        self.store = store
        self.custom = custom or {}
        self.chosen = None
        self.setWindowTitle(t("hist.title"))
        self.resize(820, 560)
        root = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.listing = QListWidget()
        self.view = QTextBrowser()
        split.addWidget(self.listing)
        split.addWidget(self.view)
        split.setStretchFactor(1, 2)
        root.addWidget(split, 1)
        row = QHBoxLayout()
        self.btn_delete = QPushButton(t("hist.delete"))
        self.btn_delete.clicked.connect(self._delete)
        self.btn_open = QPushButton(t("hist.open"))
        self.btn_open.clicked.connect(self._open)
        close = QPushButton(t("common.close"))
        close.clicked.connect(self.accept)
        row.addWidget(self.btn_delete)
        row.addWidget(self.btn_open)
        row.addStretch(1)
        row.addWidget(close)
        root.addLayout(row)
        self.listing.currentRowChanged.connect(self._show)
        self._fill()

    def _fill(self) -> None:
        self.entries = self.store.entries()
        self.listing.clear()
        for e in self.entries:
            title = e.get("topic") or t("hist.no_topic")
            self.listing.addItem(QListWidgetItem(f"{e.get('day', '')}  ·  {title}"))
        self.btn_delete.setEnabled(bool(self.entries))
        self.btn_open.setEnabled(bool(self.entries))
        if self.entries:
            self.listing.setCurrentRow(0)
        else:
            self.view.setPlainText(t("hist.empty"))

    def _show(self, row: int) -> None:
        if not (0 <= row < len(self.entries)):
            return
        e = self.entries[row]
        esc = html.escape
        head = t("hist.head", used=len(e.get("used", [])), total=e.get("total", 0), words=e.get("words", 0))
        language = core.writing_language(e.get("language"))
        if core.counts_characters(language):
            head = t("hist.chars", used=len(e.get("used", [])), total=e.get("total", 0),
                     count=core.count_words(e.get("text", ""), language))
        head += " · " + t("hist.language", language=_language_label(language, self.custom))
        used = esc(", ".join(e.get("used", [])))
        body = esc(e.get("text", "")).replace("\n", "<br>")
        out = f"<p><small>{esc(head)}<br>{used}</small></p><p>{body}</p>"
        if e.get("feedback"):
            out += f"<hr><h3>{esc(t('hist.feedback'))}</h3>" + ai.render_feedback_html(e["feedback"])
        if e.get("graded_text"):
            graded_text = esc(e["graded_text"]).replace("\n", "<br>")
            out += f"<h3>{esc(t('hist.graded_version'))}</h3><p>{graded_text}</p>"
        self.view.setHtml(out)

    def _open(self) -> None:
        row = self.listing.currentRow()
        if 0 <= row < len(self.entries):
            self.chosen = self.entries[row]
            self.accept()

    def _delete(self) -> None:
        row = self.listing.currentRow()
        if not (0 <= row < len(self.entries)):
            return
        if QMessageBox.question(self, t("hist.delete_title"), t("hist.delete_q")) == QMessageBox.StandardButton.Yes:
            self.store.delete_entry(self.entries[row]["id"])
            self._fill()
