"""Renders the README screenshots from the real windows, with made-up sample data (offscreen Qt).

Run with Anki's Python (needs aqt):  python scripts/make_screenshots.py
The AI feedback shown is hand-written sample text, not the output of a real model.
"""
import os
import sys
import tempfile
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "docs", "images")
os.makedirs(OUT, exist_ok=True)

pkg = types.ModuleType("writing_practice")
pkg.__path__ = [os.path.join(ROOT, "writing_practice")]
sys.modules["writing_practice"] = pkg

from aqt.qt import QApplication  # noqa: E402

from writing_practice import ai, core, i18n, ui  # noqa: E402

i18n.set_language(os.environ.get("WP_LANG", "en"))
app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
from aqt.qt import QFont  # noqa: E402

app.setFont(QFont("Segoe UI", 10))  # a readable default; offscreen Qt otherwise picks a narrow bitmap font

tmp = tempfile.TemporaryDirectory()
store = core.Store(os.path.join(tmp.name, "data.json"))
settings = ai.AiSettings(os.path.join(tmp.name, "settings.json"))

WORDS = [
    ("emerge", "to appear or become known"), ("intricate", "having many small, complicated parts"),
    ("adopt", "to start using a new method or plan"), ("variation", "a difference or change in something"),
    ("status", "your position or rank in society"), ("initially", "at the beginning"),
    ("superiority", "the state of being better than others"), ("ceramics", "objects made of baked clay"),
    ("give sb/sth up", "to stop trying to do something"), ("tend to", "to usually do something"),
]
ITEMS = [core.make_item(i, "English::Vocabulary", w, m) for i, (w, m) in enumerate(WORDS, 1)]
ESSAY = (
    "Last year I decided to adopt a new study routine. Initially, it was hard to stay focused, and I almost "
    "gave it up. But a few weeks later a clear pattern began to emerge: I tend to learn best in the morning.\n\n"
    "Now I plan my day around that, and the variation in my results has become much smaller."
)
FEEDBACK = ai.normalize_feedback(
    {
        "overall": "A clear, well-organised text. You used your new words naturally; watch the tense in the second paragraph.",
        "vocab": [
            {"word": "adopt", "verdict": "correct", "note": "“adopt a routine” is a natural collocation."},
            {"word": "initially", "verdict": "correct", "note": "Good sentence-opening adverb."},
            {"word": "emerge", "verdict": "correct", "note": "Used in its abstract sense: a pattern emerges."},
            {"word": "variation", "verdict": "inaccurate", "note": "Prefer “the variation in my scores” (measurable quantity)."},
        ],
        "grammar": [
            {"original": "I almost gave it up", "fix": "I almost gave up", "why": "“give up” without an object needs no “it”."},
        ],
        "rewrite": "Last year I adopted a new study routine. At first it was hard to stay focused and I almost gave up, but a few weeks later a pattern began to emerge: I learn best in the morning.",
        "suggestions": [{"word": "intricate", "example": "Planning a perfect schedule is more intricate than it looks."}],
    }
)
FEEDBACK["model"] = "google/gemma-4-31b-it:free"
TOPICS = [
    {"title": "How has a new habit changed your life?", "angle": "Describe a habit you adopted and what changed.", "words": ["adopt", "initially", "emerge", "variation"]},
    {"title": "Is it better to give up or to keep trying?", "angle": "Give your opinion with one personal example.", "words": ["give sb/sth up", "tend to", "status"]},
    {"title": "Should schools teach traditional crafts such as ceramics?", "angle": "Weigh both sides of the argument.", "words": ["ceramics", "intricate", "superiority"]},
    {"title": "Describe an object with an intricate design.", "angle": "Describe what it looks like and why you like it.", "words": ["intricate", "ceramics", "variation"]},
]


def shot(widget, name, size):
    widget.resize(*size)
    widget.show()
    app.processEvents()
    path = os.path.join(OUT, name)
    widget.grab().save(path)
    print("saved", path)


dlg = ui.WritingDialog(None, lambda mode: ITEMS, store, {}, settings, grader=lambda *a: FEEDBACK, suggester=lambda *a: {"topics": TOPICS, "model": FEEDBACK["model"]})
dlg._on_preset_picked(dlg.preset_box.findData("daily"))
dlg._apply_topic(TOPICS[0])
dlg.editor.setPlainText(ESSAY)
dlg._on_text_settled()
dlg._on_graded(FEEDBACK, None)
shot(dlg, "window.png", (1180, 800))

settings.update(profile=ai.prompting.builtin_presets()["ielts"]["profile"], level="auto", exam="IELTS", preset="ielts")
sd = ui.AiSettingsDialog(None, settings, notetypes=lambda: {"Basic": ["Front", "Back"], "Sentence Vocab": ["Sentence", "Word", "Definition"], "Cloze": ["Text", "Back Extra"]})
sd.key.setText("sk-or-v1-…")
sd.tabs.setCurrentIndex(1)
shot(sd, "settings-grading.png", (760, 760))
sd.tabs.setCurrentIndex(2)
shot(sd, "settings-prompt.png", (760, 760))
sd.tabs.setCurrentIndex(3)
shot(sd, "settings-cards.png", (760, 520))

state = {"key": None, "hint": "", "topics": TOPICS, "seen": [], "model": FEEDBACK["model"]}
shot(ui.TopicDialog(None, lambda avoid: {"topics": TOPICS, "model": ""}, state), "topics.png", (680, 520))
