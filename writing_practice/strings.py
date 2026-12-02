"""Compatibility layer exposing English/Vietnamese string pairs and locale tables."""
from __future__ import annotations

from .locales import LEGACY_ONLY_KEYS, LOCALES, SAMPLE_KEYS, UI_LANGUAGES

STRINGS: dict[str, tuple[str, str]] = {
    key: (text, LOCALES["vi"].get(key, text))
    for key, text in LOCALES["en"].items()
}

__all__ = ["UI_LANGUAGES", "LOCALES", "LEGACY_ONLY_KEYS", "SAMPLE_KEYS", "STRINGS"]
