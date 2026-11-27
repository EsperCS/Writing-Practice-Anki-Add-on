# Multilingual Grading Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Czech as a writing language and replace the thin non-English prompt with one strong, language-neutral grading prompt for all nine languages, with grounded corrections and stale-safe feedback.

**Architecture:** Builds on commit `d39f8b9` (eight-language base). Language codes live in `core.LANGUAGES`; matching in `core.py`; all prompt text in `strings.py` via `prompting.py`; parsing/grounding in `ai.py`; Qt wiring in `ui.py`.

**Tech Stack:** Python, Anki 25.09.2 / aqt / PyQt6, unittest.

**Spec:** `docs/superpowers/specs/2026-11-27-multilingual-grading-design.md` — read it first; its tables and decisions are binding.

## Global Constraints

- Work only in `C:/Users/Esper/.local/share/opencode/worktree/840ef4/multilingual-writing`, branch `feature/multilingual-grading`.
- Python for tests: `C:\Users\Esper\AppData\Local\AnkiProgramFiles\.venv\Scripts\python.exe` (Anki 25.09.2). Below it is written `$PY`.
- Unit tests: `& $PY -m unittest discover -s tests` → `OK`. UI: `$env:QT_QPA_PLATFORM="offscreen"; & $PY tests/smoke_ui.py` → `UI SMOKE OK`. Baseline before Task 1: 157 tests OK, smoke OK.
- No new dependencies. Collection access read-only. Never touch `user_files/`.
- Every user-facing string goes in `strings.py` as an (English, Vietnamese) pair with identical placeholders, retrieved with `i18n.t()`.
- System message = JSON output contract only (always English). Learner data stays fenced in the user message.
- Custom templates (`system_prompt` non-empty and not a recognised default) are never modified or appended to.
- Missing/invalid language code → `"en"`. Do not rewrite legacy files on load.
- One commit per task, message prefix `feat:`/`fix:`/`docs:`. Do not push.

## Review Focus

1. A user who saved the 1.0.0 default template text verbatim (not `""`) must still get the new default — `is_default_template` must recognise the old EN and VI 1.0.0 templates and the removed `p.template_multilingual` renderings. Test in Task 2.
2. Interface language VI + writing language non-English: the generated prompt must contain no "English quotes"/"English example" wording. Test in Task 2.
3. Model returns only grammar rows that all fail grounding and nothing else: must not raise "empty feedback" (that would trigger a paid retry); shows "No verified corrections". Test in Task 3.
4. User edits the essay while grading is in flight, then the reply arrives: reply is ignored for display and never written to the saved entry. Test in Task 4.
5. Czech short words (< 4 letters, e.g. `já`, `dům`) only tick on exact form. Test in Task 1.

---

### Task 1: Czech language and Czech matching

**Files:**
- Modify: `writing_practice/core.py` (`LANGUAGES`, `used_items`, `count_words`), `writing_practice/strings.py` (`language.cs`), `writing_practice/prompting.py` (`LANGUAGE_NAMES`)
- Test: `tests/test_multilingual.py`

**Interfaces:**
- Produces: `core.LANGUAGES = ("en", "cs", "it", "ja", "fr", "zh", "ko", "ru", "vi")`; `core.czech_stem(token: str) -> str` (strip zero or one longest suffix from `CZECH_SUFFIXES`, only if ≥ 4 letters remain); `used_items(items, text, language="en")` unchanged signature.

- [ ] **Step 1: Write failing tests** in `tests/test_multilingual.py`, class `CzechMatching`:
  - `test_inflected_forms_tick`: card `kniha` ticks for text `Čtu knihu.`; card `hrad` ticks for `Byl jsem u hradu.` and `před hradem`; card `kniha` ticks for `KNIHY` (casefold).
  - `test_false_friends_do_not_tick`: card `hrad` does NOT tick for `hradba`; card `kniha` does NOT tick for `knihovna`.
  - `test_short_words_exact_only`: card `dům` ticks for `dům`, not for `domu` or `důmy`.
  - `test_diacritics_kept_and_nfc`: card `stát` ticks for `sta\u0301tu` (decomposed accent); card `stat` does NOT tick for `stát`.
  - `test_phrase_exact_in_order`: card `mít rád` ticks for `chci mít rád hudbu`, not for `rád mít`.
  - `test_settings_accept_cs`: `AiSettings.update(writing_language="cs")` round-trips; `count_words("Čtu knihu.", "cs") == 2`.
- [ ] **Step 2: Run** `& $PY -m unittest tests.test_multilingual -k Czech` → FAIL.
- [ ] **Step 3: Implement.** Add `"cs"` to `LANGUAGES` (second position), `language.cs` = ("Czech", "Tiếng Séc"), `LANGUAGE_NAMES["cs"] = "Czech"`. In `used_items` non-English branch, for `language == "cs"` and single-token card parts: tokenize the NFC-casefolded text with `re.findall(r"[^\W\d_]+", text)`, match when token == part or `czech_stem(token) == czech_stem(part)` and that stem has ≥ 4 letters. Multi-token parts keep the existing exact regex. Suffix set exactly: `a, u, y, e, i, ou, em, ách, ami, ích, ým, ého, ému`.
- [ ] **Step 4: Run** full unit suite → OK; smoke → `UI SMOKE OK` (the language combo now lists Czech).
- [ ] **Step 5: Commit** `feat: add Czech writing language with suffix-tolerant matching`.

### Task 2: One language-neutral grading prompt, checklists, effective exam, topics

**Files:**
- Modify: `writing_practice/prompting.py` (`VARIABLES`, `default_template`, `is_default_template`, `rules_text`, `compose_messages`, `compose_topic_messages`, `compose_copy_prompt`, new `effective_exam`), `writing_practice/strings.py` (`p.template`, remove `p.template_multilingual`, add `p.template_v1`, `p.lang.<code>`, `var.language`, language-aware `p.rules.lang.*`, `p.rules.suggest`, `p.exam_none`, `p.topic.body`)
- Test: `tests/test_prompting.py`, `tests/test_multilingual.py`, `tests/test_i18n.py`

**Interfaces:**
- Consumes: `core.LANGUAGES`, `prompting.LANGUAGE_NAMES` (Task 1).
- Produces: `VARIABLES = ("vocabs", "essay", "topic", "level", "exam", "rules", "language")`; `effective_exam(exam: str, language: str) -> str` (returns `exam` if `language == "en"`, else `EXAM_NONE`); `rules_text(profile, exam, level, language="en") -> str`; `default_template() -> str` (no language argument; language comes via `<language>`); `is_default_template(text) -> bool`.

- [ ] **Step 1: Write failing tests:**
  - `test_default_template_uses_all_variables` (existing test, now includes `language`).
  - `test_every_language_gets_its_checklist`: for each code in `core.LANGUAGES` and each UI language `en`/`vi`, `rules_text({}, "", "", code)` contains `t(f"p.lang.{code}")`; the `en` checklist line mentions `articles`, the `cs` one mentions `case` (EN UI).
  - `test_language_variable_filled`: `user_msg({"writing_language": "cs"})` contains the localized name of Czech and no leftover `<language>`.
  - `test_non_english_has_no_english_only_wording`: with UI `vi`, writing `cs`, all options combinations from `OPTIONS` → user message contains no `English quotes`, `tiếng Anh khi trích`, `ví dụ tiếng Anh`, `English example`.
  - `test_effective_exam`: `effective_exam("IELTS","en")=="IELTS"`, `effective_exam("IELTS","cs")==EXAM_NONE`; `rules_text({"scoring":"overall"}, "IELTS", "", "cs")` contains `CEFR` and not `IELTS`; scoring is not forced to none for non-English (`band` key present in `build_format_rules` when `scoring="overall"` and writing `cs`).
  - `test_old_defaults_recognised`: both strings of `p.template_v1` and the old multilingual rendering `"You are an experienced Czech teacher..."`-style text (copy the exact removed `p.template_multilingual` EN/VI strings formatted for `Italian`) → `is_default_template(...) is True`.
  - `test_custom_template_untouched`: settings `{"system_prompt": "Grade <essay> please", "writing_language": "ja"}` → user message equals the rendered template exactly (nothing appended).
  - `test_rewrite_modes_consistent`: default template no longer contains "polish the rewrite only very lightly"; `p.rules.rewrite.fix` says correct text stays unchanged; `natural`/`upgrade` say "without changing meaning or adding ideas".
  - `test_topic_prompt_follows_languages`: `compose_topic_messages({"writing_language":"cs","profile":{"language":"vi"}}, ...)` user content contains Czech name for titles and `tiếng Việt` for angles, and is fully in the UI language (no hard-coded English f-string).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
  - Move the current 1.0.0 `p.template` pair verbatim to `p.template_v1` (kept only for recognition). Write the new `p.template` EN + VI: same structure (role, general rules, vocabulary judgement, special cases, `<rules>`, data) but "teacher of `<language>`", "Not written in `<language>` → say only that", separates **errors** (grammar list) from **optional style advice** (overall comment only), drops the "polish lightly" contradiction, states quotes/fixes/rewrite/examples are in `<language>`, explanations follow `<rules>`.
  - `p.lang.<code>`: the nine lines from the spec table (EN) with Vietnamese translations.
  - `rules_text(..., language)`: append `t(f"p.lang.{language}")`; use `effective_exam`; `p.rules.lang.vi/both` and `p.rules.suggest` take `{language}` instead of saying English.
  - `compose_messages`: delete the `str.replace` hacks, the forced `scoring="none"`, and the appended English paragraph; fill `language` with `t(f"language.{code}")`; `exam` value via `exam_phrase(effective_exam(...))`; `p.exam_none` becomes "general {language}". Template choice: `default_template()` when `system_prompt` empty or `is_default_template`, else custom as-is.
  - `compose_topic_messages`: one localized `p.topic.body` with `{language}`; remove the English f-string branch; style via `topic_style(effective_exam(...))`.
  - Remove `p.template_multilingual`; keep its EN/VI strings as a module constant tuple `_OLD_MULTILINGUAL` in `prompting.py` for `is_default_template` only.
- [ ] **Step 4: Run** full unit suite and smoke → OK. Update any existing test asserting old wording, keeping its intent.
- [ ] **Step 5: Commit** `feat: language-neutral grading prompt with per-language checklists`.

### Task 3: Grounded corrections

**Files:**
- Modify: `writing_practice/ai.py` (`normalize_feedback`, `_grade_with`, `grade`, `render_feedback_html`), `writing_practice/strings.py` (`fb.no_verified`)
- Test: `tests/test_ai.py`

**Interfaces:**
- Produces: `normalize_feedback(obj: dict, essay: str | None = None) -> dict`; feedback dict may contain `"unverified": int` (number of dropped rows) — rendering shows `t("fb.no_verified")` under the grammar heading when grammar is empty and `unverified > 0`.

- [ ] **Step 1: Write failing tests:**
  - `test_ungrounded_rows_dropped`: essay `"I has a cat."`, rows `{"original":"I has","fix":"I have"}` and `{"original":"She go","fix":"She goes"}` → only the first kept, `unverified == 1`.
  - `test_whitespace_and_nfc_tolerated_but_not_case`: essay with `"I  has\na cat"`; row `"I has a"` kept; row `"i has"` dropped; decomposed `é` in the row matches composed in essay.
  - `test_blank_original_dropped`: row with only `fix` → dropped.
  - `test_all_dropped_is_not_empty_feedback`: reply with only two ungrounded grammar rows → no `ValueError`, exactly **one** fake POST, rendered HTML contains `fb.no_verified` text and not a "no errors" claim.
  - `test_without_essay_behaves_as_before`: `normalize_feedback(obj)` keeps rows (history rendering of old entries).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.** Normalise both sides with `unicodedata.normalize("NFC", s)` and `re.sub(r"\s+", " ", s).strip()`; substring test. Decide "usable" on the parsed object **before** filtering so grounding can't cause the retry. `grade()` passes the scrubbed essay actually sent (`prompting._scrub(text)`) into `_grade_with` → `normalize_feedback`.
- [ ] **Step 4: Run** full suite + smoke → OK.
- [ ] **Step 5: Commit** `feat: drop corrections that do not quote the essay`.

### Task 4: Writing window — exams, presets, preview, topics, stale feedback

**Files:**
- Modify: `writing_practice/ui.py` (`WritingDialog`, `AiSettingsDialog`), `writing_practice/strings.py` (Czech `sample.*` only if a new key is needed: `sample.essay_cs`, `sample.topic_cs`)
- Test: `tests/smoke_ui.py`

**Interfaces:**
- Consumes: `prompting.effective_exam`, `core.used_items(..., language)`, `normalize_feedback` (Tasks 1–3).
- Produces: `WritingDialog._submission() -> tuple[str, str, str]` = (stripped text, topic, writing language), used to bind requests.

- [ ] **Step 1: Write failing smoke checks** (add to `tests/smoke_ui.py`, same style as existing ones):
  - non-English (`cs`): exam box disabled, preset combo has no `ielts` entry, saved settings `exam` still `"IELTS"` after switching to `cs` and back to `en`; scoring control stays enabled.
  - edit during grading: start grading with fake grader held, change editor text, release → feedback view not updated, `store` entry feedback unchanged.
  - save while a stale `self.feedback` exists for different text → saved entry has no feedback.
  - switching language clears `targets`, keeps editor text and topic.
  - topic cache: changing writing language or feedback language produces a new fetch.
  - preview in `cs` with empty editor uses the Czech sample text.
  - save immediately after typing (before debounce) records the right `used` words.
- [ ] **Step 2: Run** smoke → FAIL.
- [ ] **Step 3: Implement.** Replace the revision/language-only guard with a comparison of `_submission()` at request time vs reply time; on mismatch ignore the reply. Store `self.feedback_for = submission` with feedback; `_save_entry` attaches feedback only if `feedback_for == _submission()`; `update_entry(feedback=...)` only if the saved entry's text/topic/language equal the submission. Remove the code that forces the scoring control disabled outside English. Hide the `ielts` built-in preset outside English (both dialogs). Topic cache key adds writing language, feedback language and effective exam. `_save_entry` recomputes `self.used` before saving.
- [ ] **Step 4: Run** full unit suite + smoke → OK.
- [ ] **Step 5: Commit** `fix: bind feedback to its submission; language-aware exam and presets`.

### Task 5: Docs and final verification

**Files:**
- Modify: `README.md` (Language section, Limitations, grading options), `CHANGELOG.md` (new `## 1.1.0` entry), `VERSION` → `1.1.0`

- [ ] **Step 1:** README: list the nine writing languages; feedback/interface independent; exams English-only, CEFR estimate elsewhere; Czech matching rule with the documented false ticks and misses; custom prompts are never changed and an English-hard-coded custom prompt will not grade other languages; ticks ≠ correct usage.
- [ ] **Step 2:** Run full unit suite, smoke, and `& $PY build.py` → `dist/writing-practice-1.1.0.ankiaddon` exists and contains no `user_files/`.
- [ ] **Step 3: Commit** `docs: multilingual grading 1.1.0`.
