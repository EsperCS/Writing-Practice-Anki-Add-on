# Changelog

## 2.0.0

- Added 11 built-in writing languages (21 total): Spanish (`DELE`, `SIELE`), German (`Goethe-Zertifikat`, `TestDaF`, `telc`, `ÖSD`), Portuguese (`CELPE-Bras`, `CAPLE`), Dutch (`Staatsexamen NT2`, `CNaVT`), Swedish (`Swedex`, `TISUS`, and accepts `YKI`), Polish (`Certyfikat polski`), Turkish (`TÖMER`), Arabic (`ALPT`), Thai (`CU-TFL`), Indonesian (`UKBI`), and Hindi. Built-in languages are now sorted alphabetically in the dropdown.
- Added script-aware matching, counting, and editing: Turkish `I`/`ı` and `İ`/`i` casefolding, German `ß`/`ss` folding, Thai character counting (excluding combining marks), Arabic/Hindi combining-mark word boundaries and whitespace word counting, and automatic right-to-left direction in the editor and topic fields for Arabic.
- Added 5 full interface and prompt languages — Spanish, German, French, Simplified Chinese (`zh_CN`), and Japanese (7 total with English and Vietnamese) — with automatic Anki locale detection (`resolve`) and localized AI verdict fallback parsing.
- Expanded Feedback language: defaults to `Follow interface language` (`auto`), adds `Same as writing language` (`target`), supports choosing any of the 21 built-in writing languages, and adapts `Bilingual` (`both`) to the active interface/writing language while staying compatible with previously saved settings.

## 1.2.2

- Added parent deck filtering (selecting a parent deck includes all nested `::` subdecks) and preserved the selected deck across reloads.
- Added study-period filters (`Last 3 days`, `Last 7 days`, `Learning`), a Refresh button, and automatic reload when reopening an already-open Writing Practice window.
- Improved default meaning field selection to avoid phonetic/IPA/media fields and prefer concise meaning fields when no explicit Cards-tab mapping is set.
- Streamlined the Writing language row and widened the vocabulary table for better readability.

## 1.2.1

- Fixed missing vocabulary from Cloze decks such as 4000 Essential English Words when the cloze field is not the first field. Explicit word and meaning field mappings now override the Cloze default.

## 1.2.0

- Added Finnish writing practice, including YKI and limited matching of common endings.
- Add, edit and remove your own writing languages, with a choice of counting unit and optional AI notes.
- Fixed writings saved in the same millisecond sharing an ID, which caused deleting one to delete both.
- Student text can no longer rebuild the data-fence markers.

## 1.1.0

- Choose from nine writing languages: English, Czech, Italian, Japanese, French, Chinese, Korean, Russian and Vietnamese. Writing, feedback and English/Vietnamese interface languages are independent.
- Each writing language remembers its exam: English — IELTS, TOEIC, TOEFL iBT, VSTEP, Cambridge; Czech — CCE, Trvalý pobyt A2, Občanství B1; Italian — CILS, CELI, PLIDA; Japanese — EJU, J.TEST, JLPT; French — DELF/DALF, TCF, TEF; Chinese — HSK, TOCFL; Korean — TOPIK II, TOPIK I; Russian — TORFL; Vietnamese — Vietnamese proficiency. Scores are estimates; JLPT and TOPIK I have no writing section, so only a level estimate is given. The built-in IELTS style remains English-only.
- English uses stemmed word matching; other languages use case-insensitive exact Unicode forms, with limited Czech ending matching. Czech matching can tick unrelated words and miss stem changes; Japanese and Chinese count characters. A tick does not judge correct usage.
- Corrections not verified against the writing are hidden. Results are discarded if the text changes during grading. Feedback is saved with your writing; if you edited after grading, the graded version is kept with it and shown in Past writings.
- Custom prompts remain unchanged. Use the new `<language>` variable or Reset for prompts hard-coded to English.

## 1.0.0

First public release.

- After a study session (or any time via **Tools → Write with today's words…** / `Ctrl+Alt+W`), shows the words you reviewed today and a writing box. Words you use are ticked live, including inflected forms (`analyzed`, `gave it up`).
- **AI feedback** through your own OpenRouter API key: vocabulary usage, grammar, a rewrite and suggestions, with an optional estimated score (IELTS, TOEIC, TOEFL iBT, VSTEP, Cambridge, or CEFR).
- **Topic suggestions** built from the words in the table, with the target words marked 🎯.
- **Grading options** (strictness, scoring, detail, language, parts shown, custom instructions), built-in and personal styles, and an editable prompt template with `<vocabs> <essay> <topic> <level> <exam> <rules>`.
- **Copy prompt**: copy a ready-made prompt to use in any chatbot, no API key needed.
- **Cards tab**: choose which note fields hold the word and the meaning for each note type; cloze notes work out of the box.
- English and Vietnamese interface and prompts; follows Anki's language by default.
- Read-only with respect to your collection: never edits cards or scheduling.
