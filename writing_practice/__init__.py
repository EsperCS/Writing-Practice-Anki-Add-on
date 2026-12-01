"""Writing Practice: after a study session, review today's words and write with them.

Read-only with respect to the collection: it never edits cards or touches scheduling.
"""
from __future__ import annotations

import os
import time

import anki.lang
from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence, QTimer
from aqt.utils import askUser, showInfo, tooltip

from . import ai, collection, core, i18n
from .i18n import t

_ADDON = __name__.split(".")[0]
_USER_FILES = os.path.join(os.path.dirname(__file__), "user_files")
_STORE = core.Store(os.path.join(_USER_FILES, "data.json"))
_AI = ai.AiSettings(os.path.join(_USER_FILES, "ai_settings.json"))  # holds the user's own API key
_last_prompt = 0.0
_dialog = None


def _config() -> dict:
    return mw.addonManager.getConfig(_ADDON) or {}


def _apply_language() -> None:
    """'auto' follows Anki's own language (Vietnamese -> Vietnamese, everything else -> English)."""
    i18n.set_language(i18n.resolve(_AI.load()["ui_language"], anki.lang.current_lang))


def _field_map() -> dict:
    # settings dialog first; the add-on config is only a fallback for hand-edited setups
    return {**(_config().get("field_map") or {}), **_AI.load()["field_map"]}


def _load_items(mode: str = "reviewed") -> list[core.VocabItem]:
    return collection.load_items(mw.col, mode, _field_map())


def open_practice() -> None:
    global _dialog
    if mw.col is None:
        return
    if _dialog is not None and _dialog.isVisible():
        _dialog.refresh_items()
        _dialog.raise_()
        _dialog.activateWindow()
        return
    _apply_language()
    from .ui import WritingDialog  # imported lazily so startup stays fast

    try:
        _dialog = WritingDialog(mw, _load_items, _STORE, _config(), _AI, notetypes=lambda: collection.note_types(mw.col))
    except Exception as exc:  # never let the add-on break Anki
        showInfo(t("err.open", exc=exc))
        return
    _dialog.show()


def _maybe_prompt() -> None:
    """Offer the writing window after leaving the reviewer, if the user studied enough today."""
    global _last_prompt
    cfg = _config()
    if not cfg.get("prompt_on_exit", True) or mw.col is None:
        return
    cooldown = float(cfg.get("prompt_cooldown_minutes", 30)) * 60
    if time.time() - _last_prompt < cooldown:
        return
    count = collection.studied_today(mw.col)
    if count < int(cfg.get("min_cards", 5)):
        return
    _last_prompt = time.time()
    _apply_language()
    if askUser(t("ask.practice", count=count), parent=mw):
        open_practice()
    else:
        tooltip(t("tip.reopen"))


def _on_state_change(new_state: str, old_state: str) -> None:
    if old_state == "review" and new_state in ("overview", "deckBrowser"):
        # let the main window finish repainting before showing a prompt
        QTimer.singleShot(250, _maybe_prompt)


def _setup() -> None:
    _apply_language()
    action = QAction(t("menu.open"), mw)
    action.setShortcut(QKeySequence("Ctrl+Alt+W"))
    action.triggered.connect(open_practice)
    mw.form.menuTools.addAction(action)
    gui_hooks.state_did_change.append(_on_state_change)


_setup()
