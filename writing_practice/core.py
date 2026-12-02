"""Pure logic for the Writing Practice add-on (no Anki / Qt imports, so it is unit-testable)."""
from __future__ import annotations

import html
import json
import os
import re
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable

LANGUAGES = (
    "en", "cs", "fi", "it", "ja", "fr", "zh", "ko", "ru", "vi",
    "es", "de", "pt", "nl", "sv", "pl", "tr", "ar", "th", "id", "hi",
)
_COMBINING_BOUNDARY_LANGUAGES = frozenset({"ar", "hi"})


def is_custom_language(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"x[wc]-[0-9a-f]{8}", value) is not None


def is_language(value) -> bool:
    return isinstance(value, str) and (value in LANGUAGES or is_custom_language(value))


def writing_language(value) -> str:
    return value if is_language(value) else "en"


def counts_characters(language: str) -> bool:
    return language in ("ja", "zh", "th") or (is_custom_language(language) and language.startswith("xc-"))

# ---------------------------------------------------------------- text cleanup

_SOUND = re.compile(r"\[sound:[^\]]*\]")
_BREAK = re.compile(r"<\s*(?:br|/div|/p|/li)\s*/?\s*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

# Placeholder words in phrases like "give sb up" / "take sth for granted".
_PLACEHOLDERS = {
    "sb", "sth", "somebody", "something", "someone", "one", "ones", "oneself",
    "yourself", "o.s", "s.o", "s.t", "sbd",
}


_SLASH_PLACEHOLDER = re.compile(
    r"\b(?:sb|sth|somebody|something|someone)(?:\s*/\s*(?:sb|sth|somebody|something|someone))+",
    re.I,
)


def clean_html(raw: str) -> str:
    """Strip Anki markup (HTML, [sound:...], entities) and collapse whitespace."""
    s = _SOUND.sub(" ", raw or "")
    s = _BREAK.sub(" ", s)
    s = _TAG.sub("", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- stemming

_SUFFIXES = ("ies", "ied", "ing", "ed", "es", "s", "e", "y")
_VOWELS = set("aeiou")


_IRREGULAR = {
    "was": "be", "were": "be", "been": "be", "am": "be", "is": "be", "are": "be",
    "had": "have", "has": "have", "did": "do", "does": "do", "done": "do",
    "went": "go", "gone": "go", "goes": "go", "gave": "give", "given": "give",
    "took": "take", "taken": "take", "made": "make", "came": "come", "got": "get",
    "gotten": "get", "saw": "see", "seen": "see", "knew": "know", "known": "know",
    "thought": "think", "brought": "bring", "bought": "buy", "caught": "catch",
    "taught": "teach", "found": "find", "told": "tell", "said": "say", "felt": "feel",
    "left": "leave", "kept": "keep", "held": "hold", "ran": "run", "began": "begin",
    "begun": "begin", "wrote": "write", "written": "write", "spoke": "speak",
    "spoken": "speak", "broke": "break", "broken": "break", "chose": "choose",
    "chosen": "choose", "drew": "draw", "drawn": "draw", "grew": "grow", "grown": "grow",
    "led": "lead", "lost": "lose", "met": "meet", "paid": "pay", "put": "put",
    "rose": "rise", "risen": "rise", "sold": "sell", "sent": "send", "set": "set",
    "stood": "stand", "understood": "understand", "won": "win", "ate": "eat",
    "eaten": "eat", "fell": "fall", "fallen": "fall", "wore": "wear", "worn": "wear",
    "men": "man", "women": "woman", "children": "child", "people": "person",
}


def stem(word: str) -> str:
    """A tiny suffix stemmer. Only needs to map inflections of a word to the same key."""
    w = word.lower().strip("'")
    if w.endswith("'s"):
        w = w[:-2]
    w = _IRREGULAR.get(w, w)
    if len(w) <= 3:
        return w
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)] + ("i" if suf in ("ies", "ied", "y") else "")
            break
    # running -> runn -> run
    if len(w) >= 4 and w[-1] == w[-2] and w[-1] not in _VOWELS and w[-1] not in "lsz":
        w = w[:-1]
    return w


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _WORD.findall(text or "")]


# ---------------------------------------------------------------- vocabulary items


@dataclass
class VocabItem:
    nid: int
    deck: str
    front: str
    back: str
    variants: list[list[str]] = field(default_factory=list)  # each variant = list of stems

    @property
    def term(self) -> str:
        return self.front


def build_variants(front: str) -> list[list[str]]:
    """'analyse / analyze (v)' -> [['analys'], ['analyz']]; 'give sb up' -> [['giv', 'up']]."""
    text = _PAREN.sub(" ", clean_html(front))
    text = _SLASH_PLACEHOLDER.sub("sb", text)  # "give sb/sth up" must not be split on "/"
    parts = [p for p in re.split(r"\s*[/;,]\s*|\s+/\s+|\s+or\s+", text) if p.strip()]
    variants: list[list[str]] = []
    for part in parts:
        words = [w for w in _WORD.findall(part) if w.lower() not in _PLACEHOLDERS]
        stems = [stem(w) for w in words]
        if stems and stems not in variants:
            variants.append(stems)
    return variants


def make_item(nid: int, deck: str, front: str, back: str) -> VocabItem:
    return VocabItem(
        nid=nid,
        deck=deck,
        front=clean_html(front),
        back=clean_html(back),
        variants=build_variants(front),
    )


def _phrase_in(stems: list[str], tokens: list[str], gap: int = 3) -> bool:
    """True if `stems` appear in order in `tokens`, allowing up to `gap` words between each."""
    if not stems:
        return False
    if len(stems) == 1:
        return stems[0] in set(tokens)
    for i, tok in enumerate(tokens):
        if tok != stems[0]:
            continue
        pos, ok = i, True
        for nxt in stems[1:]:
            window = tokens[pos + 1 : pos + 2 + gap]
            if nxt not in window:
                ok = False
                break
            pos = pos + 1 + window.index(nxt)
        if ok:
            return True
    return False


CZECH_SUFFIXES = ("ách", "ami", "ích", "ého", "ému", "ou", "em", "ým", "a", "u", "y", "e", "i")


def czech_stem(token: str) -> str:
    for suffix in CZECH_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[:-len(suffix)]
    return token


_FI_A = "[aä]"
_FI_CLITIC = f"(?:kin|k{_FI_A}{_FI_A}n|k[oö]|h{_FI_A}n|p{_FI_A}s?)?"
_FI_CASE = f"n|t|{_FI_A}|ss{_FI_A}|st{_FI_A}|ll{_FI_A}|lt{_FI_A}|lle|ksi|n{_FI_A}|tt{_FI_A}"
_FI_OBLIQUE = f"ss{_FI_A}|st{_FI_A}|ll{_FI_A}|lt{_FI_A}|lle|ksi|n{_FI_A}"
_FI_TAIL = f"(?:ni|si|ns{_FI_A}|mme|nne|{_FI_A}n)?" + _FI_CLITIC
_FI_VOWELS = "aeiouyäö"


def finnish_pattern(word: str) -> str:
    if len(word) < 4:
        return re.escape(word)
    endings = [_FI_CASE]
    if word[-1] in _FI_VOWELS:
        endings.append(re.escape(word[-1]) + "n")
    endings.append(f"i(?:{_FI_OBLIQUE}|tt{_FI_A}|hin)")
    if word[-1] in "ouöy":
        endings.append(f"j(?:{_FI_A}|en)")
    forms = [re.escape(word) + "(?:" + "|".join(endings) + ")?" + _FI_TAIL]
    if len(word) >= 6 and word.endswith("nen"):
        forms.append(re.escape(word[:-3] + "s") + f"(?:t{_FI_A}|ten|e(?:{_FI_CASE}|en)|i(?:{_FI_A}|{_FI_OBLIQUE}|in))" + _FI_TAIL)
    if len(word) >= 5 and word[-1] in "aä" and word[-2] in _FI_VOWELS:
        s = word[:-1]
        verb = ["n", "t", "mme", "tte", f"v{_FI_A}t", re.escape(s[-1]), "n[uy]t"]
        if s[-1] in "ouöy":
            verb.append(f"i(?:n|t|mme|tte|v{_FI_A}t)?")
        forms.append(re.escape(s) + "(?:" + "|".join(verb) + ")" + _FI_CLITIC)
    return "(?:" + "|".join(forms) + ")"


def _casefold_for(text: str, language: str) -> str:
    s = unicodedata.normalize("NFC", text or "")
    if language == "tr":
        s = s.replace("İ", "i").replace("I", "ı")
    return s.casefold()


def _is_word_char(c: str) -> bool:
    return c.isalnum() or c == "_" or unicodedata.category(c).startswith("M") or c in "\u200c\u200d"


def _match_whole_word(pattern: str, text: str) -> bool:
    return any(
        (m.start() == 0 or not _is_word_char(text[m.start() - 1]))
        and (m.end() == len(text) or not _is_word_char(text[m.end()]))
        for m in re.finditer(pattern, text)
    )


def used_items(items: Iterable[VocabItem], text: str, language: str = "en") -> set[int]:
    """Return the nids of items whose headword (or a variant) appears in `text`."""
    if writing_language(language) != "en":
        text = _casefold_for(text, language)
        czech_tokens = re.findall(r"[^\W\d_]+", text) if language == "cs" else []
        result = set()
        for item in items:
            front = _casefold_for(clean_html(item.front), language)
            parts = [part.strip() for part in re.split(r"\s*[/;,]\s*", _PAREN.sub("", front)) if part.strip()]
            for part in parts:
                if language == "cs" and re.fullmatch(r"[^\W\d_]+", part):
                    part_stem = czech_stem(part)
                    if any(token == part or (len(part_stem) >= 4 and czech_stem(token) == part_stem)
                           for token in czech_tokens):
                        result.add(item.nid)
                        break
                    continue
                pattern = (finnish_pattern(part) if language == "fi" and re.fullmatch(r"[^\W\d_]+", part)
                           else re.escape(part).replace(r"\ ", r"\s+"))
                if (is_custom_language(language) or language in _COMBINING_BOUNDARY_LANGUAGES) and not counts_characters(language):
                    if _match_whole_word(pattern, text):
                        result.add(item.nid)
                        break
                    continue
                if not counts_characters(language):
                    pattern = r"(?<!\w)" + pattern + r"(?!\w)"
                if re.search(pattern, text):
                    result.add(item.nid)
                    break
        return result
    tokens = tokenize(text)
    if not tokens:
        return set()
    return {it.nid for it in items if any(_phrase_in(v, tokens) for v in it.variants)}


def count_words(text: str, language: str = "en") -> int:
    text = text or ""
    if counts_characters(language):
        ignore_marks = language == "th" or is_custom_language(language)
        return sum(
            not char.isspace() and (not ignore_marks or not unicodedata.category(char).startswith("M"))
            for char in text
        )
    if is_custom_language(language) or language in _COMBINING_BOUNDARY_LANGUAGES:
        return sum(any(c.isalnum() for c in chunk) for chunk in text.split())
    if writing_language(language) != "en":
        return len(re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text, re.UNICODE))
    return len(_WORD.findall(text))


# ---------------------------------------------------------------- selecting today's words


def dedupe_by_note(rows: Iterable[tuple[int, str, str, str]]) -> list[VocabItem]:
    """rows = (nid, deck, front, back). Keep the first card per note, drop empty fronts."""
    seen: set[int] = set()
    out: list[VocabItem] = []
    for nid, deck, front, back in rows:
        if nid in seen:
            continue
        seen.add(nid)
        item = make_item(nid, deck, front, back)
        if item.front:
            out.append(item)
    return out


_CLOZE = re.compile(r"\{\{c\d+::(.*?)(?:::.*?)?\}\}", re.S)
_NON_MEANING_FIELD_RE = re.compile(
    r"\bipa\b|phonetic|transcription|pronunciation|sound|audio|image|picture|hint|suggestion",
    re.I,
)
_IPA_VALUE_RE = re.compile(
    r"(?:(?:UK|US|BrE|NAmE)\s*)?(?:/[^/\n]+/|\[[^\]\n]+\])(?:[,;\s]+(?:(?:UK|US|BrE|NAmE)\s*)?(?:/[^/\n]+/|\[[^\]\n]+\]))*",
    re.I,
)
_MEANING_FIELD_RE = re.compile(
    r"meaning|definition|vietnamese|translation|gloss|nghĩa|nghia|back|explain|explanation",
    re.I,
)
_CLOZE_MEANING_FIELD_RE = re.compile(
    r"meaning|definition|vietnamese|translation|gloss|nghĩa|nghia",
    re.I,
)
_CONCISE_FIELD_RE = re.compile(r"\b(?:short|brief|concise)\b", re.I)
_VERBOSE_FIELD_RE = re.compile(r"\b(?:full|long|detail|detailed)\b", re.I)


def _is_non_meaning_field(name: str, raw: str) -> bool:
    cleaned = clean_html(raw)
    return not cleaned or bool(_NON_MEANING_FIELD_RE.search(name)) or bool(_IPA_VALUE_RE.fullmatch(cleaned))


def _best_meaning_field(
    fields: dict[str, str],
    candidates: Iterable[str],
    name_re: re.Pattern[str],
) -> str | None:
    scored: list[tuple[int, int, int, str]] = []
    for idx, name in enumerate(candidates):
        raw = fields.get(name, "")
        cleaned = clean_html(raw)
        if not cleaned or _NON_MEANING_FIELD_RE.search(name) or _IPA_VALUE_RE.fullmatch(cleaned):
            continue
        if not name_re.search(name):
            continue
        if _CONCISE_FIELD_RE.search(name):
            tier = 0
        elif _VERBOSE_FIELD_RE.search(name):
            tier = 2
        else:
            tier = 1
        scored.append((tier, len(cleaned), idx, name))
    if not scored:
        return None
    scored.sort()
    return scored[0][3]


def split_cloze(text: str) -> tuple[str, str]:
    """'The {{c1::cat}} sat' -> ('cat', 'The [...] sat'): answers become the word, the rest the context."""
    answers = [clean_html(a) for a in _CLOZE.findall(text or "")]
    context = _CLOZE.sub("[...]", text or "")
    return ", ".join(dict.fromkeys(a for a in answers if a)), context


def pick_fields(
    fields: dict[str, str], order: list[str], mapping: list[str] | None,
    *, cloze_fields: Iterable[str] | None = None,
) -> tuple[str, str]:
    """Choose (word, meaning) from a valid mapping, cloze fields, or smart field defaults."""
    if mapping and len(mapping) == 2 and all(m in fields for m in mapping):
        return fields[mapping[0]], fields[mapping[1]]
    if cloze_fields is not None:
        cloze_set = set(cloze_fields)
        for name in cloze_fields:
            word, context = split_cloze(fields[name])
            if word:
                other_fields = [n for n in order if n not in cloze_set]
                meaning_name = _best_meaning_field(fields, other_fields, _CLOZE_MEANING_FIELD_RE)
                return word, (fields[meaning_name] if meaning_name else context)
        return "", ""
    if not order:
        return "", ""
    if len(order) == 1:
        return fields[order[0]], ""
    word_field, second_field = order[0], order[1]
    if _is_non_meaning_field(second_field, fields[second_field]):
        rest = order[1:]
        meaning_name = _best_meaning_field(fields, rest, _MEANING_FIELD_RE)
        if meaning_name:
            return fields[word_field], fields[meaning_name]
        for name in rest:
            if not _is_non_meaning_field(name, fields[name]):
                return fields[word_field], fields[name]
    return fields[word_field], fields[second_field]


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(limit - 1, 1)].rstrip() + "…"


# ---------------------------------------------------------------- storage


def read_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json_atomic(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)  # atomic: a crash never leaves a half-written file
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class Store:
    """Entries + current draft, kept as one JSON file under the add-on's user_files/."""

    def __init__(self, path: str):
        self.path = path

    def _load(self) -> dict:
        data = read_json(self.path, None)
        if isinstance(data, dict):
            data.setdefault("entries", [])
            data.setdefault("draft", {})
            return data
        return {"entries": [], "draft": {}}

    def _save(self, data: dict) -> None:
        write_json_atomic(self.path, data)

    # drafts ---------------------------------------------------------
    def get_draft(self, day: str) -> dict:
        d = self._load()["draft"]
        return d if d.get("day") == day else {}

    def set_draft(self, day: str, topic: str, text: str, language: str = "en") -> None:
        data = self._load()
        data["draft"] = {"day": day, "topic": topic, "text": text, "language": writing_language(language)}
        self._save(data)

    def clear_draft(self) -> None:
        data = self._load()
        data["draft"] = {}
        self._save(data)

    # entries --------------------------------------------------------
    def add_entry(
        self, day: str, topic: str, text: str, used: list[str], total: int, feedback: dict | None = None,
        language: str = "en", graded_text: str | None = None,
    ) -> dict:
        data = self._load()
        entry = {
            "id": max([int(time.time() * 1000), *(e["id"] + 1 for e in data["entries"] if isinstance(e.get("id"), int))]),
            "day": day,
            "topic": topic,
            "text": text,
            "language": writing_language(language),
            "words": count_words(text, language),
            "used": used,
            "total": total,
        }
        if feedback:
            entry["feedback"] = feedback
        if graded_text is not None:
            entry["graded_text"] = graded_text
        data["entries"].append(entry)
        self._save(data)
        return entry

    def update_entry(self, entry_id: int, **fields) -> bool:
        """Change fields of a saved entry (e.g. after re-saving or re-grading). False if it is gone."""
        data = self._load()
        for e in data["entries"]:
            if e.get("id") == entry_id:
                e.update(fields)
                if "graded_text" in fields and fields["graded_text"] is None:
                    e.pop("graded_text", None)
                if "text" in fields:
                    e["words"] = count_words(fields["text"], fields.get("language", e.get("language", "en")))
                self._save(data)
                return True
        return False

    def entries(self) -> list[dict]:
        return sorted(self._load()["entries"], key=lambda e: e.get("id", 0), reverse=True)

    def delete_entry(self, entry_id: int) -> None:
        data = self._load()
        data["entries"] = [e for e in data["entries"] if e.get("id") != entry_id]
        self._save(data)
