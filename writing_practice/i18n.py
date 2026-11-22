"""Tiny translation layer: t("key", name=value) -> text in the current language ("en" or "vi")."""
from __future__ import annotations

from .strings import STRINGS

LANGUAGES = ("en", "vi")
AUTO = "auto"
_lang = "en"


def resolve(setting: str, anki_language: str = "en") -> str:
    """Setting 'auto' follows Anki's own language; anything unknown falls back to English."""
    if setting in LANGUAGES:
        return setting
    return "vi" if str(anki_language or "").lower().startswith("vi") else "en"


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in LANGUAGES else "en"


def lang() -> str:
    return _lang


def t(key: str, **kw) -> str:
    pair = STRINGS.get(key)
    if pair is None:
        return key  # a missing key is visible rather than a crash
    text = pair[1] if _lang == "vi" and pair[1] else pair[0]
    return text.format(**kw) if kw else text
