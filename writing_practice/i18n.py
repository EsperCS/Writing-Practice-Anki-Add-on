"""Translation layer: t("key", name=value) -> text in the current interface language."""
from __future__ import annotations

from .locales import LOCALES, UI_LANGUAGES

LANGUAGES: tuple[str, ...] = tuple(code for code, _ in UI_LANGUAGES)
LOWERCASE_IN_SENTENCE = frozenset({"vi", "es", "fr"})
AUTO = "auto"
_lang = "en"


def resolve(setting: str, anki_language: str = "en") -> str:
    """Setting 'auto' follows Anki's own language; anything unknown falls back to English."""
    if setting in LANGUAGES:
        return setting
    raw = str(anki_language or "").strip().replace("-", "_").lower()
    if not raw:
        return "en"
    if raw == "zh" or raw.startswith(("zh_cn", "zh_sg", "zh_hans")):
        return "zh_CN" if "zh_CN" in LANGUAGES else "en"
    if raw.startswith(("zh_tw", "zh_hk", "zh_mo", "zh_hant")):
        return "en"
    primary = raw.split("_", 1)[0]
    by_lower = {code.lower(): code for code in LANGUAGES}
    return by_lower.get(primary, "en")


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in LANGUAGES else "en"


def lang() -> str:
    return _lang


def get_for(code: str, key: str) -> str | None:
    return LOCALES.get(code, {}).get(key)


def has_key(key: str) -> bool:
    return key in LOCALES.get(_lang, {}) or key in LOCALES["en"]


def all_values(key: str) -> set[str]:
    return {loc[key] for loc in LOCALES.values() if loc.get(key)}


def t(key: str, **kw) -> str:
    text = LOCALES.get(_lang, {}).get(key) or LOCALES["en"].get(key)
    if text is None:
        return key  # a missing key is visible rather than a crash
    return text.format(**kw) if kw else text
