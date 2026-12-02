"""AI grading through OpenRouter. No Qt/Anki imports, so it can be tested with a fake `post`.

The user supplies their own OpenRouter API key. It lives only in user_files/ai_settings.json
and is only ever sent to openrouter.ai over HTTPS; it never appears in error messages.
"""
from __future__ import annotations

import html
import json
import re
import secrets
import socket
import unicodedata
import urllib.error
import urllib.request

from . import core, i18n, prompting
from .i18n import t

API = "https://openrouter.ai/api/v1"
KEYS_URL = "https://openrouter.ai/settings/keys"
DEFAULT_MODEL = "google/gemma-4-31b-it:free"
FALLBACK_MODELS = ["google/gemma-4-26b-a4b-it:free", "openrouter/free"]
MAX_ESSAY_CHARS = 6000
RETRYABLE = {"quota", "server", "model", "timeout"}


class AiError(Exception):
    """kind: nokey | auth | credit | quota | model | server | timeout | network | toolong | bad"""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


# ------------------------------------------------------------------ settings


_SETTING_KEYS = (
    "api_key", "model", "system_prompt", "profile", "level", "exam", "preset", "user_presets",
    "ui_language", "field_map", "writing_language", "exams", "custom_languages",
)


class LanguageError(ValueError):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(''.join(' ' if unicodedata.category(c).startswith('C') and c not in '\u200c\u200d' else c for c in value).split())[:limit].strip()


def _clean_custom(raw):
    out = {}
    for code, record in (raw if isinstance(raw, dict) else {}).items():
        if not core.is_custom_language(code) or not isinstance(record, dict):
            continue
        name = _clean_text(record.get('name'), 40)
        if name:
            out[code] = {'name': name, 'notes': _clean_text(record.get('notes'), 300),
                         'removed': record.get('removed') if isinstance(record.get('removed'), bool) else False}
    return out


def active_languages(custom):
    custom = _clean_custom(custom)
    return list(core.LANGUAGES) + sorted((k for k, v in custom.items() if not v['removed']), key=lambda k: custom[k]['name'].casefold())


def _name_key(name):
    return unicodedata.normalize('NFC', name).casefold()


def _builtin_names():
    return {_name_key(name) for code in core.LANGUAGES for name in i18n.all_values("language." + code)}


def _active_language(value, custom):
    return value if isinstance(value, str) and (value in core.LANGUAGES or (value in custom and not custom[value]['removed'])) else 'en'


def _clean_field_map(raw) -> dict:
    """{note type name: [word field, meaning field]}; anything malformed is dropped."""
    out = {}
    for name, pair in (raw if isinstance(raw, dict) else {}).items():
        if isinstance(name, str) and isinstance(pair, (list, tuple)) and len(pair) == 2 and all(
            isinstance(x, str) and x for x in pair
        ):
            out[name] = [pair[0], pair[1]]
    return out


class AiSettings:
    """Everything personal to the add-on, in user_files/ai_settings.json (kept out of Anki's config):
    api_key, model, prompt template, grading profile, level, exam, the user's own presets,
    the interface language and which note fields hold the word/meaning."""

    def __init__(self, path: str):
        self.path = path

    def _raw(self) -> dict:
        data = core.read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def load(self) -> dict:
        d = self._raw()
        base = prompting.builtin_presets()[prompting.DEFAULT_PRESET]
        raw_presets = d.get("user_presets") if isinstance(d.get("user_presets"), dict) else {}
        user_presets = {
            n: prompting.clean_preset(p) for n, p in raw_presets.items() if isinstance(n, str) and n.strip()
        }
        profile = prompting.clean_profile(d["profile"]) if "profile" in d else base["profile"]
        level = prompting.level_code(d.get("level") or base["level"])  # also migrates old Vietnamese labels
        raw_exams = d.get("exams") if isinstance(d.get("exams"), dict) else {}
        exams = {k: prompting.exam_code(v) for k, v in raw_exams.items() if core.is_language(k) and isinstance(v, str)}
        if "en" not in exams:
            exams["en"] = prompting.exam_code(d.get("exam") or base["exam"])
        custom = _clean_custom(d.get('custom_languages'))
        writing_language = _active_language(d.get("writing_language"), custom)
        exam = exams.get(writing_language, prompting.EXAM_NONE)
        ui_language = d.get("ui_language")
        return {
            "api_key": str(d.get("api_key", "")).strip(),
            "model": str(d.get("model", "")).strip() or DEFAULT_MODEL,
            "system_prompt": str(d.get("system_prompt", "")),
            "profile": profile,
            "level": level,
            "exam": exam,
            "exams": exams,
            "user_presets": user_presets,
            "preset": prompting.match_preset(profile, level, exam, user_presets, str(d.get("preset", ""))),
            "ui_language": ui_language if (ui_language == i18n.AUTO or ui_language in i18n.LANGUAGES) else i18n.AUTO,
            "writing_language": writing_language,
            "field_map": _clean_field_map(d.get("field_map")),
            "custom_languages": custom,
        }

    def update(self, **fields) -> None:
        """Change only the given settings; everything else in the file is kept."""
        unknown = set(fields) - set(_SETTING_KEYS)
        if unknown:
            raise ValueError(f"unknown settings: {sorted(unknown)}")
        data = self._raw()
        custom = _clean_custom(fields.get('custom_languages', data.get('custom_languages')))
        data['custom_languages'] = custom
        if 'custom_languages' in fields:
            fields['custom_languages'] = custom
        if "api_key" in fields:
            fields["api_key"] = str(fields["api_key"]).strip()
        if "model" in fields:
            fields["model"] = str(fields["model"]).strip() or DEFAULT_MODEL
        if "system_prompt" in fields:
            prompt = str(fields["system_prompt"]).strip()
            # store "" when untouched (in any language) so the default keeps following the interface language
            fields["system_prompt"] = "" if prompting.is_default_template(prompt) else prompt
        if "profile" in fields:
            fields["profile"] = prompting.clean_profile(fields["profile"])
        if "level" in fields:
            fields["level"] = prompting.level_code(fields["level"])
        if "exam" in fields or "exams" in fields:
            source = fields.pop("exams", self.load()["exams"])
            exams = {k: prompting.exam_code(v) for k, v in source.items() if core.is_language(k) and isinstance(v, str)} if isinstance(source, dict) else {}
            if "exam" in fields:
                exam = prompting.exam_code(fields.pop("exam"))
                language = _active_language(fields.get("writing_language", data.get("writing_language")), custom)
                exams[language] = exam
                if language == "en":
                    fields["exam"] = exam
            fields["exams"] = exams
        if "user_presets" in fields:
            fields["user_presets"] = {
                n: prompting.clean_preset(p)
                for n, p in (fields["user_presets"] if isinstance(fields["user_presets"], dict) else {}).items()
                if isinstance(n, str) and n.strip() and not prompting.is_reserved_name(n)
            }
        if "ui_language" in fields and fields["ui_language"] != i18n.AUTO and fields["ui_language"] not in i18n.LANGUAGES:
            fields["ui_language"] = i18n.AUTO
        if "field_map" in fields:
            fields["field_map"] = _clean_field_map(fields["field_map"])
        if "writing_language" in fields:
            fields["writing_language"] = _active_language(fields["writing_language"], custom)
        data.update(fields)
        core.write_json_atomic(self.path, data)

    def has_key(self) -> bool:
        return bool(self.load()["api_key"])

    def _check_name(self, name, custom, exclude=None):
        name = _clean_text(name, 40)
        if not name.strip('\u200c\u200d '):
            raise LanguageError('empty')
        key = _name_key(name)
        if key in _builtin_names() or any(k != exclude and not v['removed'] and _name_key(v['name']) == key for k, v in custom.items()):
            raise LanguageError('duplicate')
        return name

    def add_language(self, name, by_characters=False, notes=''):
        custom = self.load()['custom_languages']
        name = self._check_name(name, custom)
        if sum(not v['removed'] for v in custom.values()) >= 30:
            raise LanguageError('limit')
        prefix = 'xc-' if by_characters else 'xw-'
        code = next ( (k for k, v in custom.items() if v['removed'] and k.startswith(prefix) and _name_key(v['name']) == _name_key(name)), None)
        if code is None:
            code = prefix + secrets.token_hex(4)
            while code in custom:
                code = prefix + secrets.token_hex(4)
        custom[code] = {'name': name, 'notes': _clean_text(notes, 300), 'removed': False}
        self.update(custom_languages=custom)
        return code

    def edit_language(self, code, name, notes):
        custom = self.load()['custom_languages']
        if code not in custom:
            return
        custom[code].update(name=self._check_name(name, custom, code), notes=_clean_text(notes, 300))
        self.update(custom_languages=custom)

    def remove_language(self, code):
        custom = self.load()['custom_languages']
        if code in custom:
            custom[code]['removed'] = True
            self.update(custom_languages=custom)

    def restore_language(self, code, fallback_name):
        if not core.is_custom_language(code):
            return
        custom = self.load()['custom_languages']
        record = custom.get(code, {'name': _clean_text(fallback_name, 40) or 'Custom language', 'notes': '', 'removed': True})
        base = record['name']
        name = base
        i = 2
        while True:
            try:
                self._check_name(name, custom, code)
                break
            except LanguageError:
                suffix = ' ' + str(i)
                name = base[:40-len(suffix)].rstrip() + suffix
                i += 1
        record.update(name=name, removed=False)
        custom[code] = record
        self.update(custom_languages=custom)


# ------------------------------------------------------------------ prompt building


def build_messages(settings: dict, topic: str, text: str, items) -> list[dict]:
    return prompting.compose_messages(settings, topic, text, items, core.shorten)


def model_chain(preferred: str) -> list[str]:
    chain: list[str] = []
    for m in [preferred or DEFAULT_MODEL, *FALLBACK_MODELS]:
        if m and m not in chain:
            chain.append(m)
    return chain


# ------------------------------------------------------------------ parsing the model's reply

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def extract_json(raw: str) -> dict:
    s = _THINK.sub("", raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.S | re.I)
    if fence:
        s = fence.group(1).strip()
    candidates = [s]
    a, b = s.find("{"), s.rfind("}")
    if a != -1 and b > a:
        candidates.append(s[a : b + 1])
    for c in candidates:
        try:
            obj = json.loads(c)
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ValueError("no JSON object in reply")


def _s(v) -> str:
    return v.strip() if isinstance(v, str) else ""


_VERDICT_UNUSED = (
    "unused", "chưa dùng", "no usado", "no utilizada", "sin usar",
    "unbenutzt", "nicht verwendet", "non utilisé", "inutilisé", "未使用",
)
_VERDICT_CORRECT = (
    "correct", "đúng", "ok", "good", "tốt",
    "correcto", "correcta", "bien",
    "richtig", "korrekt", "gut",
    "correcte", "bon",
    "正确", "准确",
    "正しい", "適切",
)


def _verdict(v) -> str:
    s = _s(v).lower()  # models may answer in any interface language
    if any(token in s for token in _VERDICT_UNUSED):
        return "unused"
    if s in _VERDICT_CORRECT:
        return "correct"
    return "inaccurate"


def _score(v) -> str:
    if isinstance(v, bool):
        return ""
    if isinstance(v, (int, float)):
        return f"{v:g}"
    return _s(v)


def _band(v) -> dict:
    if not isinstance(v, dict):
        return {"overall": _score(v), "criteria": []}
    return {
        "overall": _score(v.get("overall")),
        "criteria": [
            {"name": _s(x.get("name")), "score": _score(x.get("score")), "note": _s(x.get("note"))}
            for x in (v.get("criteria") or [])
            if isinstance(x, dict) and _s(x.get("name"))
        ],
    }


def normalize_feedback(obj: dict, essay: str | None = None) -> dict:
    """Coerce whatever the model returned into the schema; raise ValueError if nothing usable."""
    band = _band(obj.get("band"))
    fb = {
        "band": band,
        "overall": _s(obj.get("overall")),
        "vocab": [
            {"word": _s(x.get("word")), "verdict": _verdict(x.get("verdict")), "note": _s(x.get("note"))}
            for x in (obj.get("vocab") or [])
            if isinstance(x, dict) and _s(x.get("word"))
        ],
        "grammar": [
            {"original": _s(x.get("original")), "fix": _s(x.get("fix")), "why": _s(x.get("why"))}
            for x in (obj.get("grammar") or [])
            if isinstance(x, dict) and (_s(x.get("original")) or _s(x.get("fix")))
        ],
        "rewrite": _s(obj.get("rewrite")),
        "suggestions": [
            {"word": _s(x.get("word")), "example": _s(x.get("example"))}
            for x in (obj.get("suggestions") or [])
            if isinstance(x, dict) and _s(x.get("word"))
        ],
    }
    if not (
        fb["overall"] or fb["vocab"] or fb["grammar"] or fb["rewrite"] or fb["suggestions"]
        or band["overall"] or band["criteria"]
    ):
        raise ValueError("empty feedback")
    if essay is not None:
        def normalized(s):
            return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()

        text = normalized(essay)
        grammar = fb["grammar"]
        fb["grammar"] = [row for row in grammar if normalized(row["original"]) and normalized(row["original"]) in text]
        dropped = len(grammar) - len(fb["grammar"])
        if dropped:
            fb["unverified"] = dropped
    return fb


# ------------------------------------------------------------------ rendering

_VERDICT_STYLE = {"correct": ("✓", "#2ea043"), "inaccurate": ("⚠", "#d29922"), "unused": ("–", "#888888")}


def verdict_label(verdict: str) -> str:
    return t(f"verdict.{verdict}")


def render_feedback_html(fb: dict) -> str:
    """HTML for the feedback panel, in the current interface language. All model text is escaped."""
    e = html.escape
    out: list[str] = []
    band = fb.get("band") or {}
    if band.get("overall") or band.get("criteria"):
        head = e(t("fb.score", score=band["overall"])) if band.get("overall") else e(t("fb.score_bare"))
        out.append(f"<p><b>{head}</b> <small style='color:#888888'>{e(t('fb.score_note'))}</small></p>")
        if band.get("criteria"):
            out.append("<ul>")
            for c in band["criteria"]:
                note = f" — {e(c['note'])}" if c.get("note") else ""
                score = f": <b>{e(c['score'])}</b>" if c.get("score") else ""
                out.append(f"<li>{e(c['name'])}{score}{note}</li>")
            out.append("</ul>")
    if fb.get("overall"):
        out.append(f"<p>{e(fb['overall'])}</p>")
    if fb.get("vocab"):
        out.append(f"<h4>{e(t('fb.vocab'))}</h4><ul>")
        for v in fb["vocab"]:
            icon, color = _VERDICT_STYLE[v["verdict"]]
            note = f" — {e(v['note'])}" if v.get("note") else ""
            out.append(
                f"<li><b>{e(v['word'])}</b> <span style='color:{color}'>{icon} {e(verdict_label(v['verdict']))}</span>{note}</li>"
            )
        out.append("</ul>")
    if fb.get("grammar"):
        out.append(f"<h4>{e(t('fb.grammar'))}</h4><ul>")
        for g in fb["grammar"]:
            why = f"<br><i>{e(g['why'])}</i>" if g.get("why") else ""
            out.append(
                f"<li><span style='color:#f85149'>{e(g['original'])}</span> → "
                f"<span style='color:#2ea043'>{e(g['fix'])}</span>{why}</li>"
            )
        out.append("</ul>")
    elif fb.get("unverified", 0) > 0:
        out.append(f"<h4>{e(t('fb.grammar'))}</h4><p>{e(t('fb.no_verified'))}</p>")
    if fb.get("rewrite"):
        out.append(f"<h4>{e(t('fb.rewrite'))}</h4><p>{e(fb['rewrite']).replace(chr(10), '<br>')}</p>")
    if fb.get("suggestions"):
        out.append(f"<h4>{e(t('fb.suggestions'))}</h4><ul>")
        for s in fb["suggestions"]:
            ex = f" — <i>{e(s['example'])}</i>" if s.get("example") else ""
            out.append(f"<li><b>{e(s['word'])}</b>{ex}</li>")
        out.append("</ul>")
    if fb.get("model"):
        out.append(f"<p style='color:#888888'><small>{e(t('fb.model', model=fb['model']))}</small></p>")
    return "".join(out)


def feedback_to_text(fb: dict) -> str:
    """Plain-text copy (used by tests and for copy/paste)."""
    lines = []
    if fb.get("overall"):
        lines.append(fb["overall"])
    for v in fb.get("vocab", []):
        lines.append(f"- {v['word']} [{verdict_label(v['verdict'])}] {v.get('note', '')}".rstrip())
    for g in fb.get("grammar", []):
        lines.append(f"- {g['original']} -> {g['fix']} ({g.get('why', '')})")
    if fb.get("rewrite"):
        lines.append(fb["rewrite"])
    return "\n".join(lines)


# ------------------------------------------------------------------ HTTP

_UA = "AnkiWritingPractice/1.0"


def _json_or_empty(body: bytes) -> dict:
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _http(method: str, url: str, key: str, payload: dict | None, timeout: float) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", _UA)
    req.add_header("X-Title", "Anki Writing Practice")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, _json_or_empty(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _json_or_empty(exc.read())
    except (socket.timeout, TimeoutError):
        raise AiError("timeout", t("err.timeout")) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (socket.timeout, TimeoutError)):
            raise AiError("timeout", t("err.timeout")) from None
        raise AiError("network", t("err.network")) from None


def _error_for(status: int, data: dict) -> AiError:
    detail = ""
    err = data.get("error")
    if isinstance(err, dict):
        detail = str(err.get("message", ""))[:200]
    if status == 401:
        return AiError("auth", t("err.auth"))
    if status == 402:
        return AiError("credit", t("err.credit"))
    if status == 403:
        return AiError("auth", t("err.forbidden"))
    if status == 429:
        return AiError("quota", t("err.quota"))
    if status in (400, 404):
        return AiError("model", t("err.model", detail=detail).strip())
    if status >= 500:
        return AiError("server", t("err.server"))
    return AiError("bad", t("err.http", status=status, detail=detail).strip())


# ------------------------------------------------------------------ public API


def check_key(key: str, get=None, timeout: float = 20) -> dict:
    """Validate a key without spending a completion. Returns {'used','limit','remaining'} when known."""
    key = (key or "").strip()
    if not key:
        raise AiError("nokey", t("err.key_empty"))
    status, data = (get or (lambda *a: _http("GET", *a)))(f"{API}/key", key, None, timeout)
    if status != 200:
        raise _error_for(status, data)
    quota = (data.get("data") or {}).get("free_model_daily_requests") or {}
    return {k: quota.get(k) for k in ("used", "limit", "remaining")}


def _complete(post, key: str, model: str, messages: list[dict], timeout: float) -> str:
    payload = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": 2500}
    status, data = post(f"{API}/chat/completions", key, payload, timeout)
    if status == 200 and isinstance(data.get("error"), dict):  # errors can arrive inside a 200
        raw_code = data["error"].get("code")
        status = raw_code if isinstance(raw_code, int) and raw_code >= 400 else 502
    if status != 200:
        raise _error_for(status, data)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None
    if not isinstance(content, str) or not content.strip():
        raise AiError("model", t("err.empty"))
    return content


def _grade_with(post, key: str, model: str, messages: list[dict], timeout: float, essay: str) -> dict:
    raw = _complete(post, key, model, messages, timeout)
    try:
        fb = normalize_feedback(extract_json(raw), essay)
    except ValueError:
        retry = messages + [
            {"role": "assistant", "content": raw[:4000]},
            {"role": "user", "content": "Your reply was not valid JSON. Reply again with ONLY the JSON object."},
        ]
        raw = _complete(post, key, model, retry, timeout)
        try:
            fb = normalize_feedback(extract_json(raw), essay)
        except ValueError:
            # still unusable: show the model's text as-is rather than losing the answer
            fb = {
                "band": {"overall": "", "criteria": []},
                "overall": _THINK.sub("", raw).strip()[:4000],
                "vocab": [], "grammar": [], "rewrite": "", "suggestions": [],
            }
    fb["model"] = model
    return fb


def grade(settings: dict, topic: str, text: str, items, post=None, timeout: float = 90) -> dict:
    """Grade `text`. settings = AiSettings.load(). Raises AiError with a Vietnamese message."""
    key = (settings.get("api_key") or "").strip()
    if not key:
        raise AiError("nokey", t("err.nokey"))
    if len(text) > MAX_ESSAY_CHARS:
        raise AiError("toolong", t("err.toolong", n=MAX_ESSAY_CHARS))
    post = post or (lambda *a: _http("POST", *a))
    messages = build_messages(settings, topic, text, items)
    essay = prompting._scrub(text).strip()
    return _run_chain(settings, lambda model: _grade_with(post, key, model, messages, timeout, essay))


def _run_chain(settings: dict, one):
    """Try the user's model, then the fallbacks, as long as the failure is about the model (not the key)."""
    last: AiError | None = None
    for model in model_chain(settings.get("model", "")):
        try:
            return one(model)
        except AiError as exc:
            last = exc
            if exc.kind not in RETRYABLE:
                raise
    assert last is not None
    raise last


# ------------------------------------------------------------------ topic suggestions


def normalize_topics(obj, items) -> list[dict]:
    """Keep only well-formed topics, and only words that really are in the user's table."""
    lookup = {it.front.casefold(): it.front for it in items}
    raw = obj.get("topics") if isinstance(obj, dict) else None
    out = []
    for topic in raw if isinstance(raw, list) else []:
        if not isinstance(topic, dict) or not _s(topic.get("title")):
            continue
        words: list[str] = []
        for w in topic.get("words") if isinstance(topic.get("words"), list) else []:
            canon = lookup.get(w.strip().casefold()) if isinstance(w, str) else None
            if canon and canon not in words:
                words.append(canon)
        out.append({"title": _s(topic["title"])[:120], "angle": _s(topic.get("angle"))[:300], "words": words[:6]})
    if not out:
        raise ValueError("no topics")
    return out[:5]


def _topics_with(post, key: str, model: str, messages: list[dict], items, timeout: float) -> dict:
    raw = _complete(post, key, model, messages, timeout)
    try:
        topics = normalize_topics(extract_json(raw), items)
    except ValueError:
        retry = messages + [
            {"role": "assistant", "content": raw[:4000]},
            {"role": "user", "content": "Your reply was not valid or not in the requested shape. Reply again with ONLY the JSON object."},
        ]
        raw = _complete(post, key, model, retry, timeout)
        try:
            topics = normalize_topics(extract_json(raw), items)
        except ValueError:
            raise AiError("model", t("err.topics_shape")) from None
    return {"topics": topics, "model": model}


def suggest_topics(settings: dict, items, hint: str = "", avoid=(), post=None, timeout: float = 60) -> dict:
    """Suggest writing topics from the vocabulary table with the user's own model.
    Returns {'topics': [{'title','angle','words'}], 'model': str}. Raises AiError (Vietnamese message)."""
    key = (settings.get("api_key") or "").strip()
    if not key:
        raise AiError("nokey", t("err.nokey"))
    items = list(items)
    if not items:
        raise AiError("bad", t("err.no_words"))
    post = post or (lambda *a: _http("POST", *a))
    messages = prompting.compose_topic_messages(settings, items, hint, list(avoid), core.shorten)
    return _run_chain(settings, lambda model: _topics_with(post, key, model, messages, items, timeout))
