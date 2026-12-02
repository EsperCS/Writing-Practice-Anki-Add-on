"""Offscreen smoke test for the dialogs (needs Anki's Python env: aqt + PyQt6).

Run: QT_QPA_PLATFORM=offscreen <anki-venv>/python tests/smoke_ui.py
"""
import json
import os
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# Load the package without running its __init__ (which needs a live Anki main window).
pkg = types.ModuleType("writing_practice")
pkg.__path__ = [os.path.join(root, "writing_practice")]
sys.modules["writing_practice"] = pkg

from aqt.qt import QApplication  # noqa: E402

from writing_practice import ai, core, i18n, prompting, ui  # noqa: E402

i18n.set_language("vi")  # the first (long) pass checks the Vietnamese interface; an English pass follows at the end
CUSTOM = i18n.t("main.custom_preset")

app = QApplication.instance() or QApplication([])
tmp = tempfile.TemporaryDirectory()
store = core.Store(os.path.join(tmp.name, "user_files", "data.json"))
settings = ai.AiSettings(os.path.join(tmp.name, "user_files", "ai_settings.json"))


def wait_until(cond, secs=5):
    end = time.time() + secs
    while not cond() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert cond(), "timed out waiting for background work"


def loader(mode):
    rows = [
        (1, "A::B", "analyze", "phân tích " * 30),
        (2, "A::B", "give sb/sth up", "từ bỏ"),
        (3, "C", "brief", "ngắn gọn"),
    ]
    return core.dedupe_by_note(rows[:2] if mode == "new" else rows)


FB = {
    "overall": "Bài rất ổn.",
    "vocab": [{"word": "analyze", "verdict": "correct", "note": "ok"}],
    "grammar": [],
    "rewrite": "Better.",
    "suggestions": [],
    "model": "fake/model:free",
}
calls = []


def grader(s, topic, text, items):
    calls.append((s["api_key"], topic, text, [i.front for i in items]))
    if text.startswith("RAISE"):
        raise ai.AiError("quota", "Đã hết lượt miễn phí")
    return dict(FB)


dlg = ui.WritingDialog(None, loader, store, {"max_meaning_chars": 40}, settings, grader=grader)
assert dlg.table.rowCount() == 3, dlg.table.rowCount()
assert dlg.table.item(0, 2).text().endswith("…")  # long meaning is shortened

dlg.editor.setPlainText("Yesterday I analyzed my notes and gave it up.")
dlg._on_text_settled()
assert dlg.used == {1, 2}, dlg.used
assert dlg.table.item(0, 0).text() == "✓" and dlg.table.item(2, 0).text() == ""
assert "2/3" in dlg.progress.text(), dlg.progress.text()

dlg.deck.setCurrentText("C")  # deck filter
assert dlg.table.rowCount() == 1
dlg.deck.setCurrentIndex(0)

# --- AI: no key -> opens settings; if the user cancels nothing is sent
opened = []
dlg._open_settings = lambda: (opened.append(1), False)[1]
dlg._grade()
assert opened and not calls and not dlg.grading

# --- style bar: defaults, picking a preset, typing a custom level/exam
assert dlg.preset_box.currentText() == "Luyện hằng ngày"
AUTO_LABEL, NONE_LABEL = prompting.level_label("auto"), prompting.exam_label("none")
assert (dlg.level_box.currentText(), dlg.exam_box.currentText()) == (AUTO_LABEL, NONE_LABEL) == ("Tự nhận diện", "Không thi")
assert settings.load()["level"] == "auto" and settings.load()["exam"] == "none"  # stored as codes, not labels
dlg._on_preset_picked(dlg.preset_box.findData("ielts"))
s = settings.load()
assert s["preset"] == "ielts" and s["exam"] == "IELTS" and s["profile"]["scoring"] == "criteria"
assert dlg.exam_box.currentText() == "IELTS" and dlg.preset_box.currentText() == "Thi IELTS"
dlg.level_box.setCurrentText("B2")
dlg._on_level_exam()
assert settings.load()["level"] == "B2" and dlg.preset_box.currentText() == CUSTOM  # now customised
dlg._on_preset_picked(dlg.preset_box.findData("daily"))
assert dlg.level_box.currentText() == AUTO_LABEL and settings.load()["profile"]["scoring"] == "none"

# --- Copy prompt: works without a key, copies the filled-in prompt, needs an essay
from aqt.qt import QApplication as _QApp  # noqa: E402

assert not settings.has_key()
_QApp.clipboard().setText("untouched")
dlg.btn_copy.click()
clip = _QApp.clipboard().text()
assert "Yesterday I analyzed my notes" in clip and "- analyze:" in clip and "không dùng JSON" in clip
assert dlg.btn_copy.text() == "Đã copy ✔"
dlg2_empty = ui.WritingDialog(None, loader, core.Store(os.path.join(tmp.name, "other", "d.json")), {}, settings, grader=grader)
_QApp.clipboard().setText("untouched")
orig_info = ui.QMessageBox.information
ui.QMessageBox.information = staticmethod(lambda *a, **k: None)  # no modal box in tests
dlg2_empty.btn_copy.click()
ui.QMessageBox.information = orig_info
assert _QApp.clipboard().text() == "untouched"  # empty essay: nothing copied

# --- topic suggestions
topic_calls = []
TOPICS = [
    {"title": "A skill I gave up too early", "angle": "Kể về kỹ năng bỏ dở", "words": ["analyze", "give sb/sth up"]},
    {"title": "Why details matter", "angle": "Quan điểm", "words": ["brief"]},
]


def suggester(s, items, hint, avoid):
    topic_calls.append((s["api_key"], hint, list(avoid), [i.front for i in items]))
    if hint == "BOOM":
        raise ai.AiError("quota", i18n.t("err.quota"))  # the add-on's own message, in the current language
    return {"topics": [dict(t) for t in TOPICS], "model": "fake/model:free"}


dlg.suggester = suggester
# no key: opens settings and nothing is requested if the user cancels
opened.clear()
dlg._suggest_topic()
assert opened and not topic_calls

settings.update(api_key="sk-test")
# TopicDialog on its own: loads on open, lists topics + target words, choosing works
state = {"key": None, "hint": "", "topics": [], "seen": [], "model": ""}
td = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "", avoid), state)
assert td.loading and not td.btn_use.isEnabled()
wait_until(lambda: not td.loading)
assert td.listing.count() == 2 and "Từ nên dùng: analyze, give sb/sth up" in td.listing.item(0).text()
assert "fake/model:free" in td.source.text() and td.btn_use.isEnabled()
td.listing.setCurrentRow(1)
td._use()
assert td.chosen["title"] == "Why details matter"
assert state["seen"] == ["A skill I gave up too early", "Why details matter"]
# "Gợi ý khác" sends the titles already shown so the AI avoids repeating them
td2 = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "", avoid), state)
assert not td2.loading and td2.listing.count() == 2  # cached: reopening is free
td2._more()
wait_until(lambda: not td2.loading)
assert topic_calls[-1][2] == ["A skill I gave up too early", "Why details matter"]
# errors are shown inside the dialog, not raised
bad_state = {"key": None, "hint": "", "topics": [], "seen": [], "model": ""}
td3 = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "BOOM", avoid), bad_state)
wait_until(lambda: not td3.loading)
assert "hết lượt miễn phí" in td3.status.text() and td3.listing.count() == 0 and td3.btn_more.isEnabled()


class FakeTopicDialog:
    """Stands in for the modal TopicDialog: picks the first suggestion without blocking the test."""

    shown = []

    def __init__(self, parent, fetch, st):
        self.st, self.fetch, self.chosen = st, fetch, None
        FakeTopicDialog.shown.append(st)

    def exec(self):
        if not self.st["topics"]:
            self.st["topics"] = self.fetch([])["topics"]
        self.chosen = self.st["topics"][0]
        return ui.QDialog.DialogCode.Accepted


RealTopicDialog = ui.TopicDialog
ui.TopicDialog = FakeTopicDialog
dlg.editor.setPlainText("")  # nothing written yet, so target words show 🎯 rather than ✓
dlg._on_text_settled()
dlg.topic.setText("travel")
topic_calls.clear()
dlg._suggest_topic()
assert topic_calls and topic_calls[0][1] == "travel" and topic_calls[0][3] == ["analyze", "give sb/sth up", "brief"]
assert dlg.topic.text() == "A skill I gave up too early"
assert dlg.targets == {1, 2} and dlg.table.item(0, 0).text() == "🎯" and dlg.table.item(2, 0).text() == ""
assert "🎯 0/2" in dlg.progress.text() or "🎯 1/2" in dlg.progress.text() or "🎯 2/2" in dlg.progress.text()
# reopening after picking keeps the cached batch (the picked title must not become the new hint)
n = len(topic_calls)
dlg._suggest_topic()
assert len(topic_calls) == n and FakeTopicDialog.shown[-1]["hint"] == "travel"
# a word typed in the essay turns its 🎯 into ✓
dlg.editor.setPlainText("I analyzed it.")
dlg._on_text_settled()
assert dlg.table.item(0, 0).text() == "✓" and dlg.table.item(1, 0).text() == "🎯"
assert "🎯 1/2" in dlg.progress.text()
# recent topics from saved essays are sent, newest first
old = store.add_entry("2026-11-20", "Old saved topic", "text", [], 3)
dlg.topic.setText("")
dlg._applied_topic = ""
topic_calls.clear()
dlg._suggest_topic()
assert topic_calls and "Old saved topic" in topic_calls[0][2]
store.delete_entry(old["id"])  # keep the store clean for the checks below
# changing the deck filter drops targets that are no longer visible
dlg.deck.setCurrentText("C")
assert dlg.targets == set()
dlg.deck.setCurrentIndex(0)
ui.TopicDialog = RealTopicDialog
dlg.editor.setPlainText("Yesterday I analyzed my notes and gave it up.")
dlg._on_text_settled()
dlg.topic.setText("")

# --- AI: success (key saved first)
settings.update(api_key="sk-test")
dlg._grade()
assert dlg.grading and not dlg.btn_ai.isEnabled()
wait_until(lambda: not dlg.grading)
assert calls[0][0] == "sk-test" and calls[0][3] == ["analyze", "give sb/sth up", "brief"]
assert dlg.feedback["overall"] == "Bài rất ổn."
assert "Bài rất ổn." in dlg.feedback_view.toPlainText() and "fake/model:free" in dlg.feedback_view.toPlainText()
assert dlg.btn_ai.isEnabled() and dlg.btn_ai.text() == "Chấm lại"

# --- save carries the feedback; saving again updates instead of duplicating
dlg._save_entry()
assert len(store.entries()) == 1 and store.entries()[0]["feedback"]["overall"] == "Bài rất ổn."
assert "graded_text" not in store.entries()[0]
assert store.entries()[0]["used"] == ["analyze", "give sb/sth up"]
assert store.get_draft(ui.today()) == {}
dlg.editor.setPlainText("Yesterday I analyzed my notes.")
dlg._save_entry()
assert len(store.entries()) == 1 and "Yesterday" in store.entries()[0]["text"]
assert store.entries()[0]["feedback"]["overall"] == "Bài rất ổn."
assert store.entries()[0]["graded_text"] == "Yesterday I analyzed my notes and gave it up."

# --- AI error is shown, not raised; key problems reopen settings
dlg.editor.setPlainText("RAISE quota")
dlg._grade()
wait_until(lambda: not dlg.grading)
assert "hết lượt" in dlg.feedback_view.toPlainText()
assert dlg.feedback["overall"] == "Bài rất ổn."  # a failed re-grade keeps the previous feedback

# --- history shows text + AI feedback
dlg.editor.setPlainText("Yesterday I analyzed my notes.")
dlg._grade()
wait_until(lambda: not dlg.grading)
hist = ui.HistoryDialog(None, store)
shown = hist.view.toPlainText()
assert hist.listing.count() == 1 and "Yesterday" in shown and "Nhận xét của AI" in shown and "Bài rất ổn." in shown

# --- unsaved work is kept as a draft on close; saved work is not
dlg2 = ui.WritingDialog(None, loader, store, {}, settings, grader=grader)
dlg2.editor.setPlainText("unsaved text")
dlg2.close()
assert store.get_draft(ui.today())["text"] == "unsaved text"
dlg3 = ui.WritingDialog(None, loader, store, {}, settings, grader=grader)
assert dlg3.editor.toPlainText() == "unsaved text"  # restored
dlg3.close()

# --- settings dialog: connection tab
sd = ui.AiSettingsDialog(None, settings, tester=lambda k: {"used": 3, "limit": 50, "remaining": 47})
assert [sd.tabs.tabText(i) for i in range(3)] == ["Kết nối", "Tùy chỉnh chấm bài", "Prompt nâng cao"]
assert sd.key.text() == "sk-test"
from aqt.qt import QLineEdit  # noqa: E402

assert sd.key.echoMode() == QLineEdit.EchoMode.Password  # hidden by default
assert sd.template.toPlainText() == prompting.default_template()  # default shown when nothing custom
sd.btn_test.click()
wait_until(lambda: sd.btn_test.isEnabled())
assert "47/50" in sd.test_result.text(), sd.test_result.text()

# --- prompt tab: variable buttons insert at the cursor, warnings, preview
sd.template.setPlainText("Hello ")
cursor = sd.template.textCursor()
cursor.movePosition(cursor.MoveOperation.End)
sd.template.setTextCursor(cursor)
sd.var_buttons["vocabs"].click()
sd.var_buttons["topic"].click()
assert sd.template.toPlainText() == "Hello <vocabs><topic>"
assert "Thiếu <essay>" in sd.warnings.text()
sd.var_buttons["essay"].click()
sd.var_buttons["rules"].click()
assert sd.warnings.text() == ""
assert set(sd.var_buttons) == set(prompting.VARIABLES)
msgs = sd.preview_messages()  # sample data because no preview provider was given
assert msgs[1]["content"].startswith("Hello ") and "give sb up" in msgs[1]["content"]
assert not prompting.VAR_RE.findall(msgs[1]["content"])
sd.btn_reset.click()
assert sd.template.toPlainText() == prompting.default_template()

# --- options tab: widgets <-> profile, presets
assert sd.fields["scoring"].currentData() == "none"
sd.fields["scoring"].setCurrentIndex(sd.fields["scoring"].findData("criteria"))
sd.fields["max_errors"].setCurrentIndex(sd.fields["max_errors"].findData(0))
sd.fields["sections"]["rewrite"].setChecked(False)
sd.fields["extra"].setPlainText("soi kỹ mạo từ")
sd.fields["level"].setCurrentText("C1")
sd.fields["exam"].setCurrentText("IELTS")
profile, level, exam = sd.collect()
assert profile["scoring"] == "criteria" and profile["max_errors"] == 0 and profile["sections"]["rewrite"] is False
assert (level, exam) == ("C1", "IELTS")
rules = sd.preview_messages()[1]["content"]
assert "Lexical Resource" in rules and "soi kỹ mạo từ" in rules and "tất cả các lỗi" in rules

assert not sd.btn_p_delete.isEnabled()  # built-ins are read-only
sd._preset_save_new("Của tôi")
assert sd.preset_combo.currentText() == "Của tôi (của bạn)" and sd.btn_p_delete.isEnabled()
assert settings.load()["user_presets"]["Của tôi"]["exam"] == "IELTS"
sd.fields["exam"].setCurrentText("TOEIC")
sd._preset_update()
assert settings.load()["user_presets"]["Của tôi"]["exam"] == "TOEIC"
sd._preset_rename("Tên mới")
assert list(settings.load()["user_presets"]) == ["Tên mới"]
sd._preset_delete(confirmed=True)
assert settings.load()["user_presets"] == {} and sd.preset_combo.currentText() == "Luyện hằng ngày"
assert sd.fields["scoring"].currentData() == "none"  # fell back to the default preset's values

# customised options are labelled as such instead of naming a style that doesn't apply
settings.update(level="C1")
custom_dialog = ui.AiSettingsDialog(None, settings)
assert custom_dialog.preset_combo.currentText() == CUSTOM and not custom_dialog.btn_p_delete.isEnabled()
assert custom_dialog.fields["level"].currentText() == "C1"
custom_dialog._load_selected_preset()  # picking "(Custom)" again must not wipe the options
assert custom_dialog.fields["level"].currentText() == "C1"
settings.update(level="auto")

# --- save everything
sd.key.setText("sk-new")
sd.template.setPlainText("Be strict. <essay>")
sd.fields["scoring"].setCurrentIndex(sd.fields["scoring"].findData("overall"))
sd._save()
saved = settings.load()
assert saved["api_key"] == "sk-new" and saved["system_prompt"] == "Be strict. <essay>"
assert saved["profile"]["scoring"] == "overall" and saved["preset"] == ""

# the writing window reflects the saved settings and sends them to the grader
dlg._sync_style_bar()
assert dlg.preset_box.currentText() == CUSTOM
dlg.editor.setPlainText("An essay.")
calls.clear()
dlg._grade()
wait_until(lambda: not dlg.grading)
assert calls and calls[0][0] == "sk-new"

bad = ui.AiSettingsDialog(None, settings, tester=lambda k: (_ for _ in ()).throw(ai.AiError("auth", "Key sai")))
bad.btn_test.click()
wait_until(lambda: bad.btn_test.isEnabled())
assert "Key sai" in bad.test_result.text()
bad.btn_clear.click()
bad._save()
assert settings.load()["api_key"] == "" and not settings.has_key()
assert settings.load()["profile"]["scoring"] == "overall"  # other settings survive deleting the key

# =====================================================================================================
# English pass: fresh profile, English interface. Every piece of text a user can see must be English.
# =====================================================================================================
import re  # noqa: E402

from aqt.qt import (  # noqa: E402
    QAbstractButton, QComboBox, QDialog, QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QTableWidget, QTextBrowser, QWidget, Qt,
)

VIET = re.compile("[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]", re.I)


def visible_texts(root, skip=()):
    """Every UI string of a window: labels, buttons, tooltips, placeholders, tabs, combo entries, headers."""
    out = [root.windowTitle()]
    for w in [root, *root.findChildren(QWidget)]:
        if any(w is s for s in skip):
            continue
        out.append(w.toolTip())
        if isinstance(w, (QLabel, QAbstractButton)):
            out.append(w.text())
        if isinstance(w, (QLineEdit, QPlainTextEdit, QTextBrowser)):
            out.append(w.placeholderText())
        if isinstance(w, QComboBox):
            out += [w.itemText(i) for i in range(w.count())]
        if isinstance(w, QTabWidget):
            out += [w.tabText(i) for i in range(w.count())]
        if isinstance(w, QTableWidget):
            out += [w.horizontalHeaderItem(i).text() for i in range(w.columnCount()) if w.horizontalHeaderItem(i)]
    return [x for x in out if x]


def assert_english(name, root, skip=()):
    bad = [x for x in visible_texts(root, skip) if VIET.search(x)]
    assert not bad, f"{name} still shows non-English text: {bad[:3]}"


i18n.set_language("en")
tmp_en = tempfile.TemporaryDirectory()
store_en = core.Store(os.path.join(tmp_en.name, "user_files", "data.json"))
settings_en = ai.AiSettings(os.path.join(tmp_en.name, "user_files", "ai_settings.json"))
loads = []


def loader_en(mode):
    loads.append(mode)
    return [core.make_item(1, "Deck", "analyze", "to examine"), core.make_item(2, "Deck", "adopt", "take up")]


NOTETYPES = {"Sentence Vocab": ["Sentence", "Word", "Definition"], "Basic": ["Front", "Back"]}
en = ui.WritingDialog(None, loader_en, store_en, {}, settings_en, grader=grader, suggester=suggester, notetypes=lambda: NOTETYPES)
assert loads == ["reviewed"]
assert en.windowTitle() == "Writing Practice"
assert en.preset_box.currentText() == "Daily practice"
assert (en.level_box.currentText(), en.exam_box.currentText()) == ("Auto-detect", "No exam")
assert settings_en.load()["profile"]["language"] == prompting.FEEDBACK_AUTO
assert prompting.resolve_feedback_language(settings_en.load()["profile"]["language"], "en") == "en"
assert en.progress.text() == "Used 0/2 words  ·  0 words", en.progress.text()
assert en.btn_ai.text() == "AI feedback" and en.btn_copy.text() == "Copy prompt" and en.btn_topic.text() == "Suggest topic"
assert [en.mode.itemText(i) for i in range(2)] == ["Reviewed today", "New cards today"]
assert en.deck.itemText(0) == "(All decks)"
assert_english("main window", en)

# Target language is independent of UI/feedback language and persists with the draft.
en.editor.setPlainText("学校に行く")
en.topic.setText("旅行")
en.language_box.setCurrentIndex(en.language_box.findData("ja"))
en._on_text_settled()
assert en.editor.toPlainText() == "学校に行く" and en.topic.text() == "旅行"
assert settings_en.load()["writing_language"] == "ja"
assert store_en.get_draft(ui.today())["language"] == "ja"
assert "5 characters" in en.progress.text()
assert en.exam_box.isEnabled()
assert "Japanese" in en.copy_text()
language_settings = ui.AiSettingsDialog(None, settings_en)
assert "<language>" in language_settings.template.toPlainText()
assert "English teacher" not in language_settings.template.toPlainText()
language_settings._save()
assert settings_en.load()["system_prompt"] == ""
restored_draft = ui.WritingDialog(None, loader_en, store_en, {}, settings_en, grader=grader)
assert restored_draft.language_box.currentData() == "ja"
assert restored_draft.editor.toPlainText() == "学校に行く"
en.language_box.setCurrentIndex(en.language_box.findData("en"))
assert en.exam_box.isEnabled()
en.feedback = {"overall": "Old feedback"}
en.feedback_view.setPlainText("Old feedback")
en._grading_language = "en"
en.grading = True
en.language_box.setCurrentIndex(en.language_box.findData("ja"))
en._on_graded({"overall": "Late feedback"}, None)
assert en.feedback is None and "Late feedback" not in en.feedback_view.toPlainText()
en.language_box.setCurrentIndex(en.language_box.findData("en"))

en.editor.setPlainText("I adopted a plan.")
en._on_text_settled()
assert en.progress.text() == "Used 1/2 words  ·  4 words", en.progress.text()

# the AI settings dialog: 4 tabs (Cards appears because note types are known)
sde = ui.AiSettingsDialog(None, settings_en, notetypes=lambda: NOTETYPES)
assert [sde.tabs.tabText(i) for i in range(4)] == ["Connection", "Grading options", "Advanced prompt", "Cards"]
assert sde.template.toPlainText() == prompting.default_template() and not VIET.search(sde.template.toPlainText())
assert sde.preset_combo.currentText() == "Daily practice"
assert_english("settings dialog", sde, skip=[sde.language])
assert [sde.language.itemText(i) for i in range(sde.language.count())] == [
    "Auto (follow Anki)", *(name for _, name in i18n.UI_LANGUAGES)
]  # own-language names
assert not VIET.search(" ".join(m["content"] for m in sde.preview_messages()))  # even the preview is English
sde._preset_save_new("My style")
assert sde.preset_combo.currentText() == "My style (yours)"
for name in ("daily", "Daily practice", "Luyện hằng ngày"):
    assert prompting.is_reserved_name(name)

# Cards tab: choose the word/meaning fields per note type
assert set(sde.card_boxes) == set(NOTETYPES)
word_box, meaning_box = sde.card_boxes["Sentence Vocab"]
assert word_box.currentData() is None and word_box.itemText(0) == "Default (first two fields)"
word_box.setCurrentIndex(word_box.findData("Word"))
meaning_box.setCurrentIndex(meaning_box.findData("Definition"))
sde.card_boxes["Basic"][0].setCurrentIndex(sde.card_boxes["Basic"][0].findData("Front"))  # half-chosen: ignored
assert sde.collect_field_map() == {"Sentence Vocab": ["Word", "Definition"]}
sde.language.setCurrentIndex(sde.language.findData("vi"))
sde._save()
saved = settings_en.load()
assert saved["field_map"] == {"Sentence Vocab": ["Word", "Definition"]} and saved["ui_language"] == "vi"
sde2 = ui.AiSettingsDialog(None, settings_en, notetypes=lambda: NOTETYPES)  # reopening restores the choices
assert sde2.card_boxes["Sentence Vocab"][0].currentData() == "Word" and sde2.language.currentData() == "vi"
settings_en.update(ui_language="auto")

# choosing different fields makes the main window re-read the cards
real_dialog = ui.AiSettingsDialog


class StubSettings:
    def __init__(self, *a, **k):
        pass

    def exec(self):
        settings_en.update(field_map={"Sentence Vocab": ["Sentence", "Word"]})
        return QDialog.DialogCode.Accepted


ui.AiSettingsDialog = StubSettings
loads.clear()
en._open_settings()
ui.AiSettingsDialog = real_dialog
assert loads == ["reviewed"], loads

# topic dialog, history (with AI feedback and a score) and prompt preview, all in English
topic_state = {"key": None, "hint": "", "topics": [dict(t_) for t_ in TOPICS], "seen": [], "model": "fake/model:free"}
tde = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "", avoid), topic_state)
assert "Words to use: analyze, give sb/sth up" in tde.listing.item(0).text() and tde.source.text() == "Suggested by fake/model:free"
assert_english("topic dialog", tde)
tde.listing.setCurrentRow(0)
fb_en = ai.normalize_feedback({"band": {"overall": "6.5", "criteria": [{"name": "Lexical Resource", "score": "7"}]},
                               "overall": "Good.", "vocab": [{"word": "adopt", "verdict": "inaccurate", "note": "n"}],
                               "grammar": [{"original": "I has", "fix": "I have", "why": "agreement"}], "rewrite": "Better.",
                               "suggestions": [{"word": "analyze", "example": "I analyze."}]})
fb_en["model"] = "fake/model:free"
store_en.add_entry("2026-11-22", "", "I adopted a plan.", ["adopt"], 2, fb_en)
he = ui.HistoryDialog(None, store_en)
shown = he.view.toPlainText()
assert he.windowTitle() == "Past writings" and he.listing.item(0).text().endswith("(no topic)")
for fragment in ("Words used: 1/2", "AI feedback", "Estimated score: 6.5", "Vocabulary", "inaccurate", "Grammar", "Rewrite", "Try using", "Graded by fake/model:free"):
    assert fragment in shown, (fragment, shown)
assert_english("history dialog", he)
assert_english("preview dialog", ui.PreviewDialog(None, sde.preview_messages()))

# English errors reach the user in English
settings_en.update(api_key="sk-en")
en.editor.setPlainText("RAISE quota")
en._on_graded(None, ai.AiError("quota", i18n.t("err.quota")))
assert "free requests" in en.feedback_view.toPlainText() and not VIET.search(en.feedback_view.toPlainText())
en._on_graded(None, ValueError("boom"))
assert "unexpected" in en.feedback_view.toPlainText() and "boom" not in en.feedback_view.toPlainText()  # internals stay hidden
td_err = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "BOOM", avoid),
                        {"key": None, "hint": "", "topics": [], "seen": [], "model": ""})
wait_until(lambda: not td_err.loading)
assert td_err.status.text().startswith("✗ ") and not VIET.search(td_err.status.text())

# the Vietnamese interface keeps working after the English pass (switching is global and reversible)
i18n.set_language("vi")
vi_again = ui.WritingDialog(None, loader_en, core.Store(os.path.join(tmp_en.name, "v", "d.json")), {}, settings_en, grader=grader)
assert vi_again.btn_ai.text() == "AI chấm bài"
assert vi_again.preset_box.findText("Luyện hằng ngày") >= 0 and vi_again.preset_box.findText("Daily practice") < 0
assert vi_again.preset_box.currentText() == "My style"  # the user's own style with identical options was the active one
assert vi_again.progress.text() == "Đã dùng 0/2 từ  ·  0 chữ", vi_again.progress.text()

# A saved entry restores its own target language without changing its text.
entry = store_en.add_entry("2026-11-22", "旅行", "学校に行く", [], 0, language="ja")
hist_jp = ui.HistoryDialog(None, store_en)
assert "0/0" in hist_jp.view.toPlainText()
assert "5" in hist_jp.view.toPlainText()
restored = ui.WritingDialog(None, loader_en, core.Store(os.path.join(tmp_en.name, "restore", "d.json")),
                            {}, settings_en, grader=grader)
restored._load_history_entry(entry)
assert restored.language_box.currentData() == "ja"
assert restored.editor.toPlainText() == "学校に行く" and restored.topic.text() == "旅行"
assert restored.entry_id == entry["id"]
restored.dirty = False
restored.language_box.setCurrentIndex(restored.language_box.findData("fr"))
assert restored.dirty and restored.store.get_draft(ui.today())["language"] == "fr"
old_revision = restored._language_revision
restored._grading_language = "fr"
restored.language_box.setCurrentIndex(restored.language_box.findData("ja"))
restored.language_box.setCurrentIndex(restored.language_box.findData("fr"))
restored._on_graded({"overall": "Old result"}, None, old_revision)
assert restored.feedback is None
settings_en.update(writing_language="en", exam="IELTS")
settings_en.update(profile={"scoring": "criteria"})
exam_dialog = ui.WritingDialog(None, loader_en, core.Store(os.path.join(tmp_en.name, "exam", "d.json")),
                               {}, settings_en, grader=grader)
exam_dialog.language_box.setCurrentIndex(exam_dialog.language_box.findData("ja"))
assert exam_dialog.exam_box.currentText() == prompting.exam_label("none")
exam_dialog._on_preset_picked(exam_dialog.preset_box.findData("daily"))
exam_dialog.language_box.setCurrentIndex(exam_dialog.language_box.findData("en"))
assert exam_dialog.exam_box.currentText() == "IELTS"
assert settings_en.load()["profile"]["scoring"] == "none"
exam_dialog.editor.setPlainText("already saved English text")
exam_dialog._save_entry()
exam_dialog._load_history_entry({"id": 999, "language": "ja", "topic": "trip", "text": "学校"})
assert exam_dialog.store.get_draft(ui.today()) == {}

# One flow exercises editor, preview, copy, grading and topic transport without network.
integration_settings = ai.AiSettings(os.path.join(tmp_en.name, "integration", "settings.json"))
integration_settings.update(api_key="fake", exam="IELTS", profile={"language": "en", "scoring": "criteria"})
payloads = []


def fake_transport(_url, _key, payload, _timeout):
    payloads.append(payload)
    response = ({"topics": [{"title": "学校", "angle": "school", "words": ["学校"]}]}
                if "topics" in payload["messages"][0]["content"] else {"overall": "ok"})
    return 200, {"choices": [{"message": {"content": json.dumps(response, ensure_ascii=False)}}]}


def grade_for_test(s, topic, text, items):
    return ai.grade(s, topic, text, items, post=fake_transport)


def topics_for_test(s, items, hint, avoid):
    return ai.suggest_topics(s, items, hint, avoid, post=fake_transport)


integration = ui.WritingDialog(None, lambda _mode: [core.make_item(10, "Japanese", "学校", "school")],
                               core.Store(os.path.join(tmp_en.name, "integration", "data.json")), {},
                               integration_settings, grader=grade_for_test, suggester=topics_for_test)
integration.language_box.setCurrentIndex(integration.language_box.findData("ja"))
integration.editor.setPlainText("学校に行く")
integration._on_text_settled()
integration_dialog = ui.AiSettingsDialog(None, integration_settings, preview_data=integration._preview_data)
assert "<language>" in integration_dialog.template.toPlainText()
assert integration_dialog.fields["exam"].isEnabled()
assert integration_dialog.fields["exam"].currentText() == prompting.exam_label("none")
assert integration_dialog.fields["scoring"].isEnabled()
assert integration_dialog.fields["scoring"].currentData() == "criteria"
assert prompting.language_name("ja") in integration_dialog.preview_messages()[1]["content"]
assert prompting.language_name("ja") in integration.copy_text()
integration._grade()
wait_until(lambda: not integration.grading)
assert integration.feedback and integration.feedback["overall"] == "ok"
ui.TopicDialog = FakeTopicDialog
try:
    integration._suggest_topic()
finally:
    ui.TopicDialog = RealTopicDialog
assert len(payloads) == 2
assert "bản viết lại và ví dụ phải bằng tiếng Nhật" in payloads[0]["messages"][1]["content"]
assert prompting.language_name("ja") in payloads[1]["messages"][1]["content"]
assert "IELTS" not in str(payloads)

# Task 4: stale feedback, language-aware settings, topics, preview, and immediate save.
import threading

task_settings = ai.AiSettings(os.path.join(tmp_en.name, "task4", "settings.json"))
task_settings.update(api_key="fake")
task_store = core.Store(os.path.join(tmp_en.name, "task4", "data.json"))
started, release = threading.Event(), threading.Event()


def held_grader(_settings, _topic, _text, _items):
    started.set()
    assert release.wait(5)
    return {"overall": "stale result"}


task = ui.WritingDialog(None, loader_en, task_store, {}, task_settings, grader=held_grader, suggester=suggester)
task._on_preset_picked(task.preset_box.findData("ielts"))
task.editor.setPlainText("I analyze.")
task.topic.setText("Topic")
task.targets = {1}
task.language_box.setCurrentIndex(task.language_box.findData("cs"))
assert task.editor.toPlainText() == "I analyze." and task.topic.text() == "Topic" and not task.targets
assert task.exam_box.isEnabled() and task.preset_box.findData("ielts") == -1
assert task_settings.load()["exam"] == "none"
assert [task.exam_box.itemText(i) for i in range(task.exam_box.count())] == [prompting.exam_label("none"), "CCE", "Trvalý pobyt A2", "Občanství B1"]
task.exam_box.setCurrentText("CCE")
task._on_level_exam()
assert task_settings.load()["exam"] == "CCE"
cs_settings = ui.AiSettingsDialog(None, task_settings, preview_data=task._preview_data)
assert cs_settings.preset_combo.findData("ielts") == -1 and cs_settings.fields["scoring"].isEnabled()
assert cs_settings.fields["exam"].isEnabled() and cs_settings.fields["exam"].currentText() == "CCE"
task_settings.update(user_presets={"English exam": {"exam": "IELTS"}})
task._sync_style_bar()
task._on_preset_picked(task.preset_box.findData("English exam"))
assert task_settings.load()["exam"] == "CCE"
task.language_box.setCurrentIndex(task.language_box.findData("en"))
assert task_settings.load()["exam"] == "IELTS"
task.language_box.setCurrentIndex(task.language_box.findData("cs"))
assert task.exam_box.currentText() == "CCE"
task.editor.clear()
assert i18n.t("sample.essay_cs") in cs_settings.preview_messages()[1]["content"]
task.language_box.setCurrentIndex(task.language_box.findData("fi"))
assert [task.exam_box.itemText(i) for i in range(task.exam_box.count())] == [prompting.exam_label("none"), "YKI perustaso", "YKI keskitaso", "YKI ylin taso"]
fi_settings = ui.AiSettingsDialog(None, task_settings, preview_data=task._preview_data)
assert i18n.t("sample.essay_fi") in fi_settings.preview_messages()[1]["content"]
task.language_box.setCurrentIndex(task.language_box.findData("cs"))
task.editor.setPlainText("I analyze.")
task._save_entry()
assert task_store.entries()[0]["used"] == ["analyze"]
task._grade()
assert started.wait(5)
task.editor.setPlainText("I adopt.")
release.set()
wait_until(lambda: not task.grading)
assert "stale result" not in task.feedback_view.toPlainText()
assert task_store.entries()[0].get("feedback") is None
task._on_graded({"overall": "new text result"}, None, submission=task._submission())
assert task_store.entries()[0].get("feedback") is None
task.feedback = {"overall": "old"}
task.feedback_for = ("I analyze.", "Topic", "cs")
task._save_entry()
assert task_store.entries()[0]["feedback"] == {"overall": "old"} and task_store.entries()[0]["used"] == ["adopt"]
assert task_store.entries()[0]["graded_text"] == "I analyze."
task._load_history_entry(task_store.entries()[0])
old_revision = task._language_revision
same_submission = task._submission()
task._load_history_entry(task_store.entries()[0])
task._on_graded({"overall": "old history result"}, None, old_revision, same_submission)
assert task.feedback == {"overall": "old"} and "old history result" not in task.feedback_view.toPlainText()

# Graded feedback remains associated with the exact version that was graded.
graded_store = core.Store(os.path.join(tmp_en.name, "graded", "data.json"))
graded = ui.WritingDialog(None, loader_en, graded_store, {}, task_settings, grader=grader)
graded.language_box.setCurrentIndex(graded.language_box.findData("cs"))
graded.topic.setText("Topic")
graded.editor.setPlainText("A <original>\nsecond line")
graded._on_graded({"overall": "feedback A"}, None, submission=graded._submission())
graded.editor.setPlainText("B edited")
graded._save_entry()
saved = graded_store.entries()[0]
assert saved["text"] == "B edited" and saved["feedback"] == {"overall": "feedback A"}
assert saved["graded_text"] == "A <original>\nsecond line"
history = ui.HistoryDialog(None, graded_store)
assert i18n.t("hist.graded_version") in history.view.toPlainText()
assert "A <original>\nsecond line" in history.view.toPlainText()
graded._load_history_entry(saved)
graded.editor.setPlainText("C edited again")
graded._save_entry()
saved = graded_store.entries()[0]
assert saved["text"] == "C edited again" and saved["feedback"] == {"overall": "feedback A"}
assert saved["graded_text"] == "A <original>\nsecond line"
graded._on_graded({"overall": "feedback C"}, None, submission=graded._submission())
assert graded_store.entries()[0]["feedback"] == {"overall": "feedback C"}
assert "graded_text" not in graded_store.entries()[0]
graded._load_history_entry(saved)
graded.editor.setPlainText("A <original>\nsecond line")
graded._save_entry()
assert "graded_text" not in graded_store.entries()[0]
graded._on_graded({"overall": "feedback A again"}, None, submission=graded._submission())
assert "graded_text" not in graded_store.entries()[0]
graded.language_box.setCurrentIndex(graded.language_box.findData("en"))
graded.feedback = {"overall": "feedback A again"}
graded.feedback_for = ("A <original>\nsecond line", "Topic", "cs")
graded._save_entry()
assert not graded_store.entries()[0].get("feedback") and "graded_text" not in graded_store.entries()[0]

ui.TopicDialog = FakeTopicDialog
try:
    task.topic.setText("")
    topic_calls.clear()
    task._suggest_topic()
    count = len(topic_calls)
    task_settings.update(profile={**task_settings.load()["profile"], "language": "both"})
    task._suggest_topic()
    assert len(topic_calls) == count + 1
    task.language_box.setCurrentIndex(task.language_box.findData("en"))
    task._suggest_topic()
    assert len(topic_calls) == count + 2
finally:
    ui.TopicDialog = RealTopicDialog

# Custom language dialog validation and persistence.
lang_tmp = tempfile.TemporaryDirectory()
lang_settings = ai.AiSettings(os.path.join(lang_tmp.name, "settings.json"))
dlg = ui.LanguageDialog(None, lang_settings)
dlg.btn_ok.click()
assert dlg.result() != QDialog.DialogCode.Accepted
assert dlg.error.text() == i18n.t("lang.err.empty")
assert lang_settings.load()["custom_languages"] == {}
assert dlg.error.textFormat() == Qt.TextFormat.PlainText
dlg.name.setText("Svenska")
dlg.unit.setCurrentIndex(dlg.unit.findData(True))
dlg.notes.setPlainText("n")
dlg.btn_ok.click()
assert dlg.result() == QDialog.DialogCode.Accepted and dlg.code.startswith("xc-")
code = dlg.code
assert lang_settings.load()["custom_languages"][code] == {"name": "Svenska", "notes": "n", "removed": False}
duplicate = ui.LanguageDialog(None, lang_settings)
duplicate.name.setText("svenska")
duplicate.btn_ok.click()
assert duplicate.error.text() == i18n.t("lang.err.duplicate")
assert len(lang_settings.load()["custom_languages"]) == 1
duplicate.name.setText("Other")
duplicate.btn_ok.click()
assert duplicate.result() == QDialog.DialogCode.Accepted
edit = ui.LanguageDialog(None, lang_settings, code)
assert edit.name.text() == "Svenska" and edit.notes.toPlainText() == "n"
assert edit.unit.currentData() is True and not edit.unit.isEnabled()
edit.name.setText("SVENSKA")
edit.btn_ok.click()
assert edit.result() == QDialog.DialogCode.Accepted and edit.code == code
before = lang_settings.load()["custom_languages"]
edit_duplicate = ui.LanguageDialog(None, lang_settings, code)
edit_duplicate.name.setText("Other")
edit_duplicate.btn_ok.click()
assert edit_duplicate.error.text() == i18n.t("lang.err.duplicate")
assert lang_settings.load()["custom_languages"] == before
rejected = ui.LanguageDialog(None, lang_settings)
rejected.name.setText("Discarded")
rejected.reject()
assert lang_settings.load()["custom_languages"] == before
for n in range(28):
    lang_settings.add_language(f"Language {n}", False, "")
limit = ui.LanguageDialog(None, lang_settings)
limit.name.setText("One too many")
limit.btn_ok.click()
assert limit.error.text() == i18n.t("lang.err.limit")
i18n.set_language("en")
assert_english("language dialog", ui.LanguageDialog(None, lang_settings))
i18n.set_language("vi")

# Language controls, history restoration and persistence.
custom_tmp = tempfile.TemporaryDirectory()
custom_store = core.Store(os.path.join(custom_tmp.name, "data.json"))
custom_settings = ai.AiSettings(os.path.join(custom_tmp.name, "settings.json"))
custom_dialog = ui.WritingDialog(None, loader_en, custom_store, {}, custom_settings, grader=grader)
assert [custom_dialog.language_box.itemData(i) for i in range(custom_dialog.language_box.count())] == sorted(
    core.LANGUAGES, key=lambda c: i18n.t(f"language.{c}").casefold()
)
assert not custom_dialog.btn_lang_edit.isEnabled() and not custom_dialog.btn_lang_remove.isEnabled()
custom_dialog.editor.setPlainText("Draft text")
real_language_dialog = ui.LanguageDialog
class FakeLanguageDialog:
    accepted = True
    def __init__(self, parent, settings, code=None):
        self.settings, self.code = settings, code
    def exec(self):
        if not self.accepted:
            return QDialog.DialogCode.Rejected
        if self.code is None:
            self.code = self.settings.add_language("<b>x</b>", True, "")
        else:
            self.settings.edit_language(self.code, "Renamed", "")
        return QDialog.DialogCode.Accepted
try:
    ui.LanguageDialog = FakeLanguageDialog
    rev = custom_dialog._language_revision
    custom_dialog._add_language()
    custom_code = custom_dialog.language_box.currentData()
    for picked, enabled in (("en", False), (custom_code, True)):  # picking in the box updates the buttons too
        custom_dialog.language_box.setCurrentIndex(custom_dialog.language_box.findData(picked))
        assert custom_dialog.btn_lang_edit.isEnabled() is enabled and custom_dialog.btn_lang_remove.isEnabled() is enabled
    custom_dialog._language_revision = rev + 1
    assert custom_dialog.btn_lang_edit.isEnabled() and custom_dialog.btn_lang_remove.isEnabled()
    assert custom_settings.load()["writing_language"] == custom_code and custom_dialog.editor.toPlainText() == "Draft text"
    assert [custom_dialog.exam_box.itemText(i) for i in range(custom_dialog.exam_box.count())] == [prompting.exam_label("none")]
    assert custom_dialog._language_revision == rev + 1
    FakeLanguageDialog.accepted = False
    custom_dialog._add_language()
    assert custom_dialog._language_revision == rev + 1 and custom_dialog.language_box.currentData() == custom_code
    FakeLanguageDialog.accepted = True
    custom_dialog.feedback = {"overall": "kept"}
    custom_dialog._topic_state = {"x": 1}
    rename_submission = custom_dialog._submission()
    custom_dialog._edit_language()
    assert custom_dialog.language_box.currentText() == "Renamed" and custom_dialog.language_box.currentData() == custom_code
    assert custom_dialog._language_revision == rev + 1 and custom_dialog.feedback == {"overall": "kept"} and custom_dialog._topic_state == {}
    custom_dialog._on_graded({"overall": "renamed result"}, None, rev + 1, rename_submission)
    assert custom_dialog.feedback == {"overall": "renamed result"}
    assert "Renamed" in ui.AiSettingsDialog(None, custom_settings).preview_messages()[1]["content"]
    custom_dialog._confirm_remove = lambda name: False
    custom_dialog._remove_language()
    assert custom_dialog.language_box.currentData() == custom_code and custom_dialog._language_revision == rev + 1
    old_submission = custom_dialog._submission()
    custom_dialog._confirm_remove = lambda name: True
    custom_dialog._remove_language()
    assert custom_dialog.language_box.currentData() == "en" and custom_settings.load()["writing_language"] == "en"
    assert custom_dialog.language_box.findData(custom_code) == -1 and custom_dialog.editor.toPlainText() == "Draft text"
    assert custom_store.get_draft(ui.today())["language"] == "en" and custom_dialog._language_revision == rev + 2
    saved = custom_store.add_entry(ui.today(), "", "abc", [], 0, language=custom_code)
    history = ui.HistoryDialog(None, custom_store, custom_settings.load()["custom_languages"])
    assert "Renamed" in history.view.toPlainText()
    assert " ".join(i18n.t("hist.chars", used=0, total=0, count=3).split()) in " ".join(history.view.toPlainText().split())
    custom_settings.edit_language(custom_code, "<b>x</b>", "")
    history = ui.HistoryDialog(None, custom_store, custom_settings.load()["custom_languages"])
    assert "<b>x</b>" in history.view.toPlainText()
    custom_store.set_draft(ui.today(), "", "removed draft", custom_code)
    reopened = ui.WritingDialog(None, loader_en, custom_store, {}, custom_settings, grader=grader)
    assert reopened.language_box.currentData() == custom_code and reopened.editor.toPlainText() == "removed draft"
    assert custom_store.get_draft(ui.today())["language"] == custom_code
    reopened._refresh_progress()
    assert reopened.progress.text() == i18n.t("main.progress_chars", used=len(reopened.used), total=len(reopened.visible), goal="", words=core.count_words("removed draft", custom_code))
    reopened_again = ui.WritingDialog(None, loader_en, custom_store, {}, custom_settings, grader=grader)
    assert reopened_again.language_box.currentData() == custom_code
    custom_store.add_entry(ui.today(), "", "abc", [], 0, language="cs")
    history = ui.HistoryDialog(None, custom_store, custom_settings.load()["custom_languages"])
    history.listing.setCurrentRow(next(i for i, e in enumerate(history.entries) if e["language"] == "cs"))
    assert i18n.t("hist.language", language=i18n.t("language.cs")) in history.view.toPlainText()
    custom_dialog._on_graded({"overall": "late"}, None, rev + 1, old_submission)
    assert custom_dialog.feedback is None
    entry = {"id": 1, "language": custom_code, "text": "Draft text", "topic": ""}
    custom_dialog._load_history_entry(entry)
    assert custom_dialog.language_box.currentData() == custom_code and not custom_settings.load()["custom_languages"][custom_code]["removed"]
    assert custom_settings.load()["writing_language"] == custom_code
    custom_dialog._load_history_entry(dict(entry, language="xw-0badc0de"))
    assert custom_dialog.language_box.currentText() == i18n.t("language.custom")
finally:
    ui.LanguageDialog = real_language_dialog

# --- Priority 1 & 2 UI checks: parent+subdeck filter, refresh button, modes, no QTabWidget
dynamic_rows = [
    (1, "A::B", "analyze", "phân tích"),
    (2, "A::B", "give up", "từ bỏ"),
    (3, "C", "brief", "ngắn gọn"),
]
ui_dlg = ui.WritingDialog(
    None,
    lambda mode: core.dedupe_by_note(dynamic_rows[:2] if mode == "new" else dynamic_rows),
    core.Store(os.path.join(tmp.name, "ui_p12", "d.json")),
    {},
    settings,
    grader=grader,
)
assert not ui_dlg.findChildren(QTabWidget), "WritingDialog should not wrap language in QTabWidget"
assert [ui_dlg.mode.itemData(i) for i in range(ui_dlg.mode.count())] == [
    "reviewed", "new", "recent_3", "recent_7", "learning"
]
assert [ui_dlg.deck.itemData(i) for i in range(ui_dlg.deck.count())] == [None, "A", "A::B", "C"]
ui_dlg.deck.setCurrentIndex(ui_dlg.deck.findData("A"))
assert ui_dlg.table.rowCount() == 2  # parent deck "A" matches "A::B"
ui_dlg.topic.setText("My topic")
ui_dlg.editor.setPlainText("I analyzed it.")
ui_dlg.feedback_view.setPlainText("Keep going")
dynamic_rows.append((4, "A::D", "vivid", "sống động"))
ui_dlg.btn_refresh.click()
assert ui_dlg.deck.currentData() == "A" and ui_dlg.table.rowCount() == 3
assert ui_dlg.topic.text() == "My topic"
assert ui_dlg.editor.toPlainText() == "I analyzed it."
assert ui_dlg.feedback_view.toPlainText() == "Keep going"
ui_dlg.deck.setCurrentIndex(ui_dlg.deck.findData("C"))
assert ui_dlg.table.rowCount() == 1
dynamic_rows[:] = dynamic_rows[:2]  # remove deck "C"
ui_dlg.refresh_items()
assert ui_dlg.deck.currentData() is None and ui_dlg.table.rowCount() == 2

# --- RTL direction for Arabic & offscreen sweep across all 7 UI languages
rtl_settings = ai.AiSettings(os.path.join(tmp.name, "rtl", "settings.json"))
rtl_store = core.Store(os.path.join(tmp.name, "rtl", "data.json"))
rtl_dlg = ui.WritingDialog(None, loader_en, rtl_store, {}, rtl_settings, grader=grader)
assert rtl_dlg.editor.layoutDirection() == Qt.LayoutDirection.LeftToRight
rtl_dlg.language_box.setCurrentIndex(rtl_dlg.language_box.findData("ar"))
assert rtl_dlg.editor.layoutDirection() == Qt.LayoutDirection.RightToLeft
assert rtl_dlg.topic.layoutDirection() == Qt.LayoutDirection.RightToLeft
rtl_dlg.language_box.setCurrentIndex(rtl_dlg.language_box.findData("en"))
assert rtl_dlg.editor.layoutDirection() == Qt.LayoutDirection.LeftToRight
assert rtl_dlg.topic.layoutDirection() == Qt.LayoutDirection.LeftToRight

for ui_code in i18n.LANGUAGES:
    i18n.set_language(ui_code)
    sweep_dir = os.path.join(tmp.name, f"sweep_{ui_code}")
    sweep_store = core.Store(os.path.join(sweep_dir, "data.json"))
    sweep_settings = ai.AiSettings(os.path.join(sweep_dir, "settings.json"))
    sweep_store.add_entry(ui.today(), "Sample", "Text", ["analyze"], 1, language="es")
    w_dlg = ui.WritingDialog(None, loader_en, sweep_store, {}, sweep_settings, grader=grader, suggester=suggester, notetypes=lambda: NOTETYPES)
    expected_langs = sorted(core.LANGUAGES, key=lambda c: i18n.t(f"language.{c}").casefold())
    assert [w_dlg.language_box.itemData(i) for i in range(w_dlg.language_box.count())] == expected_langs
    assert w_dlg.windowTitle() == i18n.t("main.title")
    s_dlg = ui.AiSettingsDialog(None, sweep_settings, preview_data=w_dlg._preview_data, notetypes=lambda: NOTETYPES)
    fb_box = s_dlg.fields["language"]
    assert [fb_box.itemData(i) for i in range(fb_box.count())] == [
        prompting.FEEDBACK_AUTO, prompting.FEEDBACK_TARGET, prompting.FEEDBACK_BOTH, *expected_langs
    ]
    preview = s_dlg.preview_messages()
    assert len(preview) == 2 and not prompting.VAR_RE.findall(preview[1]["content"])
    t_dlg = ui.TopicDialog(None, lambda avoid: suggester({"api_key": "k"}, [], "", avoid), {"key": None, "hint": "", "topics": [dict(t_) for t_ in TOPICS], "seen": [], "model": "m"})
    assert t_dlg.listing.count() == 2
    h_dlg = ui.HistoryDialog(None, sweep_store)
    assert h_dlg.listing.count() == 1
    l_dlg = ui.LanguageDialog(None, sweep_settings)
    assert l_dlg.windowTitle() == i18n.t("lang.title_add")
i18n.set_language("en")

print("UI SMOKE OK")
