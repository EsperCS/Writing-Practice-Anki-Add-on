# Finnish + Add-your-own Language Implementation Plan

> **For agentic workers:** Execute task by task (superpowers:executing-plans if available; otherwise follow the steps in order). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add Finnish as the tenth built-in writing language, and let users add, edit and remove their own writing languages from the writing window.

**Architecture:** Finnish follows the Czech pattern (code `fi`, checklist string, exam, limited ending matching). A custom language is a record in `ai_settings.json` under `custom_languages`, with a stable generated code that also encodes how it is counted, so `core.py` needs no access to settings. Prompt functions receive custom records explicitly from the settings snapshot; there is no global registry.

**Tech Stack:** Python 3 stdlib, PyQt6 through `aqt.qt`, unittest. No new dependency.

**Spec:** the Design section below (user request: "add Finnish, and an Add language feature so users can add their own language").

## Design

### Approaches considered

1. **Code carries the counting unit (chosen).** `xw-1a2b3c4d` counts words, `xc-1a2b3c4d` counts characters. Old entries stay countable even if settings are lost. Cost: the unit cannot be changed later, so the edit dialog locks it.
2. Global registry loaded at startup: smaller signatures, but mutable state shared with the grading thread.
3. A free-text language name instead of a code: renaming would orphan history and exam choices.

### Decisions

- A custom language has `name` (required, max 40 chars), a counting unit (words, or characters for scripts without spaces), and optional `notes` (max 300 chars) sent to the AI as grading notes. Nothing more.
- Removing is soft: the record stays with `removed: true`. Saved writings keep the name, and nothing is deleted from the data file.
- Opening a saved writing or today's draft in a removed language re-activates that language. It is never silently changed to English.
- Adding a name equal to a removed language with the same unit re-activates that code, so its history and exam come back.
- Names are unique (NFC + casefold, whitespace collapsed) among active custom languages and all built-in names in both interface languages.
- Max 30 active custom languages.
- Custom languages have no exam list: only "none" plus anything typed in the editable exam box. The choice is remembered per language like the built-ins.
- Custom matching: exact form, case-insensitive, NFC, no stemming. Combining marks, ZWJ and ZWNJ count as part of a word (Hindi, Thai, Persian, vocalised Arabic/Hebrew).
- YKI is also held in other languages, so a custom language may use it. Every other built-in exam stays bound to its own language.

## Global Constraints

- Read `AGENTS.md` first. Anki collection access stays read-only. `core.py`, `prompting.py` and `ai.py` import neither Qt nor Anki.
- Every user-facing string is an (English, Vietnamese) pair in `strings.py` with matching placeholders, read through `t()`. English strings must not contain Vietnamese letters.
- `user_files/` is never touched, read or packaged. No real API call, no API key.
- Settings and data files from 1.1.0 load unchanged. A malformed or hand-edited file must never raise.
- Behaviour of the nine existing languages does not change.
- Names and notes are escaped (or plain text) wherever they reach HTML or rich text, and `_scrub`bed before entering a prompt.
- Work on branch `feat/custom-languages`. Do not push, open a PR, merge, or edit another worktree. Do not commit `AGENTS.md`, `docs/ankiweb-description.md` or `docs/superpowers/plans/2026-11-25-multilingual-writing.md` (untracked user files). Stage files by name, never `git add -A`.
- Python for all checks (PowerShell): `$py = "$env:LOCALAPPDATA\AnkiProgramFiles\.venv\Scripts\python.exe"` (Anki 25.09.2, has `aqt`). Do not install anything into it.
  - Units: `& $py -m unittest discover -s tests`. Baseline before work: 179 tests, OK, no skips.
  - UI: `& $py tests/smoke_ui.py`. Baseline: `UI SMOKE OK`.
- TDD: run each new test and see it fail for the expected reason before implementing. Files are UTF-8; edit with a UTF-8-safe tool.

## Review Focus

1. Draft or history in a removed or unknown custom language: must keep its language, never become English or give `currentData() == None` (Tasks 2, 4).
2. Hindi/Thai/Persian text: counting and word boundaries must not split at combining marks (Task 2).
3. Name or notes containing `<b>`, `{x}`, `<essay>` or `«««`: must not inject HTML, crash formatting, substitute variables or forge a fence (Tasks 3, 4).
4. Corrupt `custom_languages` (a list, missing name, bad code, wrong types): dropped entry by entry; everything else loads (Task 2).
5. Removing or editing a language while a grading request is running: a late answer must not attach to another language (Task 4).

---

### Task 1: Finnish

**Files:** Modify `writing_practice/core.py`, `prompting.py`, `strings.py`, `ui.py` (samples). Test `tests/test_multilingual.py`, `tests/test_prompting.py`, `tests/test_i18n.py`, `tests/smoke_ui.py`.

**Interfaces — Produces:** `core.finnish_pattern(word: str) -> str` (regex body without anchors, for a casefolded NFC single word).

- [ ] **Step 1: Failing tests.** Class `FinnishMatching` in `test_multilingual.py`, through `core.used_items(..., "fi")`, one subTest per form:

| headword | must tick | must not tick |
|---|---|---|
| talo | talo taloa talon talossa talossani taloissa talojen talokin talossakin taloon TALOSSA | talous talonpoika talouden |
| kirja | kirjan kirjaa kirjassa kirjaan kirjat kirjallakin | kirjasto kirjain kirjailija kirjoittaa |
| koulu | koulussa kouluun kouluja kouluihin | koulutus koululainen |
| ihminen | ihmisen ihmiset ihmistä ihmisten ihmisiä ihmiseen ihmisille | ihmetys ihmisyys |
| puhua | puhun puhut puhuu puhumme puhuvat puhui puhuin puhunut | puhe puhelin puhuja |
| sanoa | sanon sanoo sanoi sanovat | sana sanoma |
| kylä | kylässä kylään | kylmä kyla |
| asia | asian asiat asiassa | asiakas asiaton |
| työ | työ | työtä |
| katu | katua katuja | kadun katukivi |

  Also: decomposed `kylässä` ticks `kylä`; `talo / koti` ticks on either; phrase `hyvää päivää` is exact and in order; `count_words("Hyvää päivää!", "fi") == 2`; settings round-trip `fi`.
  `test_prompting.py`: `exam_choices("fi") == ["none", "YKI perustaso", "YKI keskitaso", "YKI ylin taso"]`; `effective_exam("YKI keskitaso", "fi")` is kept and for `"en"` is `"none"`; `effective_exam("Nayki", "fi") == "Nayki"` (whole word only); criteria scoring for YKI includes the scale text and a `"band"` with criteria. `test_i18n.py`: skip `sample.*_fi` where `_cs` is skipped. Extend any existing language/exam table that is meant to be exhaustive.
- [ ] **Step 2:** run the units; expect failures about `fi` only.
- [ ] **Step 3: Implement `finnish_pattern`.** This algorithm is already probed against the table. Keep the exact rules:

```python
_FI_A = "[aä]"
_FI_CLITIC = f"(?:kin|k{_FI_A}{_FI_A}n|k[oö]|h{_FI_A}n|p{_FI_A}s?)?"
_FI_CASE = f"n|t|{_FI_A}|ss{_FI_A}|st{_FI_A}|ll{_FI_A}|lt{_FI_A}|lle|ksi|n{_FI_A}|tt{_FI_A}"
_FI_OBLIQUE = f"ss{_FI_A}|st{_FI_A}|ll{_FI_A}|lt{_FI_A}|lle|ksi|n{_FI_A}"
_FI_TAIL = f"(?:ni|si|ns{_FI_A}|mme|nne|{_FI_A}n)?" + _FI_CLITIC
_FI_VOWELS = "aeiouyäö"
# finnish_pattern(word):
# len < 4 -> re.escape(word)
# 1. word + (CASE | last vowel + "n" | i(OBLIQUE|tt A|hin) | j(A|en) if word ends in o/u/ö/y)? + TAIL
# 2. word ends in "nen" and len >= 6: base = word[:-3] + "s"
#    base + (t A | ten | e(CASE|en) | i(A|OBLIQUE|in)) + TAIL
# 3. len >= 5 and word ends in a/ä preceded by a vowel (verb): s = word[:-1]
#    s + (n|t|mme|tte|v A t|last letter of s|n[uy]t| i(n|t|mme|tte|v A t)? if s ends in o/u/ö/y) + CLITIC
# return "(?:" + "|".join(forms) + ")"
```

  In `used_items`, a single-word `fi` part uses it inside the existing `(?<!\w)...(?!\w)` guards; phrases keep the exact path. Add `fi` after `cs` in `core.LANGUAGES` and `LANGUAGE_NAMES`.
- [ ] **Step 4: Strings and exam.** Values:
  - `language.fi`: "Finnish" / "Tiếng Phần Lan".
  - `p.lang.fi`: "Check case endings, consonant gradation, vowel harmony, verb person agreement and object case (partitive/accusative); accept flexible word order, omitted ni/sinä-type subject pronouns and spoken forms where the context is informal." Vietnamese: "Kiểm tra đuôi cách, biến đổi phụ âm (astevaihtelu), hòa hợp nguyên âm, chia động từ theo ngôi và cách của tân ngữ (partitiivi/akkusatiivi); chấp nhận trật tự từ linh hoạt, lược đại từ chủ ngữ và dạng khẩu ngữ khi ngữ cảnh thân mật." In the English half write "omitted first/second-person subject pronouns" so it stays pure ASCII.
  - `EXAMS_BY_LANGUAGE["fi"]` as tested. `_EXAMS["yki"] = ("fi", "yki", None, False)`, matched as whole word `\byki\b` (like `tef`).
  - `p.exam.yki`: "YKI writing (Kirjoittaminen) grades 1-6: perustaso 1-2 = A1-A2, keskitaso 3-4 = B1-B2, ylin taso 5-6 = C1-C2" / "thang viết YKI (Kirjoittaminen) bậc 1-6: perustaso 1-2 = A1-A2, keskitaso 3-4 = B1-B2, ylin taso 5-6 = C1-C2". Source: oph.fi, "Selecting the right YKI test".
  - `p.topic.style.yki`: "a short message, an email or formal notice, or an opinion text on everyday, work and social topics, matching the YKI level." / "tin nhắn ngắn, email hoặc văn bản trang trọng, hay bài nêu ý kiến về đời sống, công việc và xã hội, phù hợp cấp YKI."
  - `sample.topic_fi` "Viime viikonloppuni"; `sample.essay_fi`: three or four simple sentences of correct Finnish, same text in both halves. Generalise the two `cs` sample checks in `ui.py` to `("cs", "fi")`.
- [ ] **Step 5:** units and smoke pass. Add a smoke check that choosing Finnish lists the YKI exams and previews the Finnish sample. Commit `feat: add Finnish writing language with YKI`.

---

### Task 2: Custom language codes, counting, matching, settings

**Files:** Modify `writing_practice/core.py`, `writing_practice/ai.py`. Create `tests/test_custom_languages.py` (same package stub header as `test_multilingual.py`).

**Interfaces — Produces:**
- `core.is_custom_language(value) -> bool`: `re.fullmatch(r"x[wc]-[0-9a-f]{8}", value)`; False for non-str.
- `core.is_language(value) -> bool`: built-in or custom shape.
- `core.writing_language(value) -> str`: value if `is_language`, else `"en"`.
- `core.counts_characters(language: str) -> bool`: `ja`, `zh`, or `xc-` custom.
- `ai.LanguageError(ValueError)` with `.kind` in `"empty" | "duplicate" | "limit"`.
- `AiSettings.load()["custom_languages"] -> dict[str, dict]`: `{code: {"name": str, "notes": str, "removed": bool}}`, including removed records.
- `AiSettings.add_language(name, by_characters=False, notes="") -> str`, `edit_language(code, name, notes) -> None`, `remove_language(code) -> None`, `restore_language(code, fallback_name) -> None`.
- `ai.active_languages(custom: dict) -> list[str]`: built-ins in order, then active customs sorted by casefolded name.

- [ ] **Step 1: Failing tests.** At least:
  - shapes: `"xw-1a2b3c4d"` and `"xc-1a2b3c4d"` valid; `"xw-"`, `"xz-1a2b3c4d"`, `"xw-1A2B3C4D"`, `"xw-1a2b3c4d\n"`, `None`, `5`, `[]` invalid.
  - `Store.add_entry` / `set_draft` with an unregistered `xw-` code keep it.
  - counting with `xw-`: Hindi `"मैं हिन्दी सीखता हूँ।"` == 4; Persian `"می‌خواهم بروم"` == 2; `"- — !"` == 0; `"l'home i la dona"` == 4. With `xc-`: Thai `"สวัสดี ครับ"` counts non-space, non-mark characters (Unicode category not starting with `M`).
  - matching with `xw-`: `"कर"` does not tick in `"करि"` written with a following vowel sign, ticks in `"कर दो"`; `"casa"` ticks in `"La CASA."`, not `"casas"`; Persian `"می"` does not tick in `"می‌خواهم"`; card alternatives split on `/ ; ,`. A headword that is a prefix of one occurrence but stands alone later in the text still ticks. `xc-` matches as a substring, like `ja`.
  - `add_language("  Svenska ")` stores "Svenska"; round-trips; `update(writing_language=code)` sticks; exams for that code survive `update(exam=...)`, switching away and back.
  - duplicates, each raising `duplicate`: `"svenska"` again, `"FINNISH"`, `"tiếng phần lan"`, and its decomposed form. Empty or whitespace: `empty`. The 31st active: `limit`. Restoring a removed one through add also respects `limit`.
  - name truncated at 40, notes at 300; internal whitespace and control characters in the name collapse to one space; notes keep line breaks collapsed to spaces.
  - remove: `load()["writing_language"]` becomes `"en"` if it was active; the record stays with `removed: True`; add with same name and unit returns the same code with new notes; same name, other unit returns a new code.
  - `edit_language` to its own name with different case is allowed; to another's name raises `duplicate`.
  - `restore_language(unknown_code, "Custom language")` creates an active record and bypasses the limit; if that name is taken, appends `" 2"`, `" 3"`…; a removed record whose name has since been reused gets the same suffix treatment; restoring a built-in or malformed code does nothing.
  - corrupt `custom_languages` values `[]`, `"x"`, `{"en": {...}}`, `{"xw-1a2b3c4d": "no"}`, `{"xw-1a2b3c4d": {"name": 5}}`, one good plus one bad: no exception, only good entries kept. `notes`/`removed` of the wrong type become `""`/`False`.
  - a 1.1.0 file without the key loads with `{}`, and an unrelated `update` does not drop `custom_languages`.
- [ ] **Step 2:** run; expect failures.
- [ ] **Step 3: Implement.** Code from `secrets.token_hex(4)`, retried while taken. `load()` and `update()` accept `writing_language` only if built-in or an active custom; `exams` filters by `core.is_language`. `custom_languages` joins `_SETTING_KEYS` and is cleaned in both directions. Replace every `in ("ja", "zh")` in `core.py` with `counts_characters`. For custom `xw-`, count whitespace-separated chunks with at least one alphanumeric character, and use a boundary check that treats alphanumerics, `_`, category `M*`, U+200C and U+200D as word characters, testing every occurrence (`re.finditer`). Built-in paths stay byte-for-byte equivalent.
- [ ] **Step 4:** all units pass. Commit `feat: store custom writing languages`.

---

### Task 3: Prompts for custom languages

**Files:** Modify `writing_practice/prompting.py`, `strings.py`. Test `tests/test_custom_languages.py`, `tests/test_i18n.py`.

**Interfaces:**
- Consumes: `core.is_custom_language`, `settings["custom_languages"]` (may be absent or malformed in partial settings dicts; treat as `{}`).
- Produces: `language_name(code, custom=None)`, `rules_text(profile, exam, level, language="en", custom=None)`, `exam_phrase(exam, language="en", custom=None)`. Existing positional calls keep working. `exam_choices(code)` returns `["none"]` for any code without a list.

- [ ] **Step 1: Failing tests**, in both interface languages:
  - grading, topic and copy prompts for a custom "Svenska" contain "Svenska" exactly as typed (no lowercasing in Vietnamese) and never the raw `xw-` code; `<language>` is replaced.
  - notes appear in grading rules and only there; blank notes add no line.
  - a removed record still supplies its name; an unknown custom code uses `t("language.custom")`, never English.
  - name `"A{x}<essay>«««"` and the same in notes: no exception; no second copy of the essay; OPEN/CLOSE counts equal those of a benign name. Template substitution is single-pass, keep it so.
  - `effective_exam("IELTS", code) == "none"`; `"YKI keskitaso"` and `"Swedex"` are kept; `topic_style` and `build_format_rules` do not raise.
  - `is_default_template` still recognises the old built-in templates.
- [ ] **Step 2:** run; expect failures.
- [ ] **Step 3: Implement.** Strings:
  - `language.custom`: "Custom language" / "Ngôn ngữ tự thêm".
  - `p.lang.custom`: "Apply the standard grammar, spelling and word-order rules of {language}; do not judge it by English rules, and accept valid regional variants." / "Áp dụng quy tắc ngữ pháp, chính tả và trật tự từ chuẩn của {language}; không chấm theo quy tắc tiếng Anh và chấp nhận biến thể vùng miền hợp lệ."
  - `p.lang.custom_notes`: "Notes about this language from the learner: {notes}" / "Ghi chú của người học về ngôn ngữ này: {notes}".
- [ ] **Step 4:** units pass. Commit `feat: grade in custom languages`.

---

### Task 4: Add / edit / remove in the writing window

**Files:** Modify `writing_practice/ui.py`, `strings.py`. Test `tests/smoke_ui.py`.

**Interfaces — Produces:** `LanguageDialog(parent, settings, code=None)` with widgets `name` (QLineEdit), `unit` (QComboBox, data `False` = words / `True` = characters), `notes` (QPlainTextEdit), `error` (plain-text QLabel), `btn_ok`; on success it has called add/edit and set `.code`. `WritingDialog` gains `btn_lang_add`, `btn_lang_edit`, `btn_lang_remove`, `_fill_languages(select)`, `_select_language(code)`.

- [ ] **Step 1: Failing smoke checks** (temporary files and fake grader, as in existing ones; patch `exec` / `QMessageBox.question` the way the file already does):
  - the box lists ten built-ins; edit/remove are disabled on a built-in and enabled on a custom.
  - adding "Svenska" selects it, saves `writing_language`, keeps the editor text and resets the exam list to "none".
  - empty and duplicate names keep the dialog open, show the message, store nothing; Cancel stores nothing.
  - editing preselects name and notes with `unit` disabled; a rename updates the box, keeps the code and feedback, and clears cached topic suggestions.
  - removing asks first. "No" changes nothing. "Yes" goes to English, keeps the editor text, drops the item; the history view still shows "Svenska".
  - opening that entry from history puts "Svenska" back in the box as current with the same code. Same for an entry with an unknown `xw-` code (shown as `language.custom`) and for today's draft at startup.
  - history and progress use characters for an `xc-` language.
  - a name of `<b>x</b>` appears literally in the history view, and the removal question does not render it as rich text.
  - grading in flight, then language removed: the late answer is discarded. Grading in flight, then renamed: the answer is kept.
  - the settings preview uses the custom name.
  - both interface languages: no missing key, and the existing `assert_english` sweep covers the new dialog.
- [ ] **Step 2:** run the smoke; expect failure at the first new check.
- [ ] **Step 3: Implement.**
  - Buttons sit beside the language box, before the stretch. `language_box` items come from `ai.active_languages`; refill with signals blocked, then apply the change once through `_on_language_changed` only if the selected code really changed.
  - `_select_language(code)`: if a custom code is not active, `restore_language(code, t("language.custom"))` and refill; then select. Use it for the draft at startup and in `_load_history_entry` (which keeps its current signal blocking). `restore_language` must run before `update(writing_language=...)`.
  - `preview_messages` passes `custom_languages`. Replace the remaining `("ja", "zh")` checks with `core.counts_characters`, and `t(f"language.{...}")` in history with `prompting.language_name` capitalised as today for built-ins (history currently shows "Tiếng Séc", not "tiếng Séc": keep that). `HistoryDialog(parent, store, custom=None)`.
  - The removal question uses a QMessageBox with `Qt.TextFormat.PlainText`, or an `html.escape`d name.
  - Strings (en / vi): `lang.add` "Add language…" / "Thêm ngôn ngữ…"; `lang.edit` "Edit…" / "Sửa…"; `lang.remove` "Remove" / "Xóa"; `lang.title_add` "Add a writing language" / "Thêm ngôn ngữ viết"; `lang.title_edit` "Edit writing language" / "Sửa ngôn ngữ viết"; `lang.name` "Language name" / "Tên ngôn ngữ"; `lang.unit` "Length counted in" / "Đếm độ dài theo"; `lang.unit_words` "Words (separated by spaces)" / "Từ (cách nhau bằng dấu cách)"; `lang.unit_chars` "Characters (no spaces, e.g. Thai)" / "Ký tự (không có dấu cách, ví dụ tiếng Thái)"; `lang.notes` "Notes for the AI (optional)" / "Ghi chú cho AI (tùy chọn)"; `lang.notes_ph` "e.g. check gender agreement; accept the southern dialect" / "ví dụ: kiểm tra hợp giống; chấp nhận phương ngữ miền nam"; `lang.ok` "Save" / "Lưu"; `lang.note` "Words are ticked only when the exact form appears. Grading quality depends on how well the AI model knows the language." / "Từ chỉ được đánh dấu khi xuất hiện đúng nguyên dạng. Chất lượng chấm phụ thuộc vào mức độ mô hình AI biết ngôn ngữ này."; `lang.err.empty` "Enter a language name." / "Hãy nhập tên ngôn ngữ."; `lang.err.duplicate` "This language is already in the list." / "Ngôn ngữ này đã có trong danh sách."; `lang.err.limit` "You can add up to 30 languages." / "Bạn có thể thêm tối đa 30 ngôn ngữ."; `lang.remove_title` "Remove language" / "Xóa ngôn ngữ"; `lang.remove_q` "Remove {name} from the list? Saved writings are kept." / "Xóa {name} khỏi danh sách? Các bài đã lưu vẫn được giữ."
- [ ] **Step 4:** units and smoke pass. Commit `feat: add, edit and remove writing languages`.

---

### Task 5: Docs, version, package

**Files:** Modify `README.md`, `CHANGELOG.md`, `VERSION`, and `writing_practice/config.md` / `manifest.json` only if they list languages or the version. `docs/ankiweb-description.md`: update in place, leave untracked.

- [ ] `VERSION` = `1.2.0`; a CHANGELOG 1.2.0 section in the existing style; leave the 1.1.0 section alone.
- [ ] README: ten languages, YKI, a short "Add your own language" section. State the limits: Finnish matching covers common endings, can tick homographs and misses stem changes such as `katu` → `kadun`, `vesi` → `veden`; custom languages match exact forms only; Turkish dotted/dotless i is not handled; the counting unit cannot be changed later; removing keeps writings.
- [ ] `& $py build.py`; list the archive with `zipfile`: files at root, no `user_files/`, no `__pycache__`. `dist/` stays uncommitted.
- [ ] Final gate: units, smoke, `git diff --check main...HEAD`, `git status --short` shows only the untracked user files. Commit `docs: Finnish and custom languages 1.2.0`.
