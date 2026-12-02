"""Localized string tables for Writing Practice."""
from __future__ import annotations

from . import de, en, es, fr, ja, vi, zh_CN

UI_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("vi", "Tiếng Việt"),
    ("es", "Español"),
    ("de", "Deutsch"),
    ("fr", "Français"),
    ("zh_CN", "简体中文"),
    ("ja", "日本語"),
)

LOCALES: dict[str, dict[str, str]] = {
    "en": en.STRINGS,
    "vi": vi.STRINGS,
    "es": es.STRINGS,
    "de": de.STRINGS,
    "fr": fr.STRINGS,
    "zh_CN": zh_CN.STRINGS,
    "ja": ja.STRINGS,
}

# Legacy v1 template only existed in English and Vietnamese.
LEGACY_ONLY_KEYS = frozenset({"p.template_v1"})

# Sample essays/topics stay in the target language (with English fallback) and do not need translation.
SAMPLE_KEYS = frozenset({
    "sample.topic",
    "sample.essay",
    "sample.topic_cs",
    "sample.essay_cs",
    "sample.topic_fi",
    "sample.essay_fi",
})
