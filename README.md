# Writing Practice for Anki

**Turn the words you just reviewed into a short piece of writing.** After a study session, Writing Practice shows the vocabulary you reviewed today next to a writing box. Pick any topic you like, write about it using those words, and (optionally) get feedback from an AI model you connect yourself.

Reviewing a card proves you *recognise* a word. Using it in a sentence is what makes it stick.

![The writing window](docs/images/window.png)

*Sample data. The feedback shown is hand-written example text, not real model output.*

## Features

- **Today's words, one click away.** When you leave the review screen (or any time with **Tools → Write with today's words…** / `Ctrl+Alt+W`), you get a table of the notes you reviewed today. Filter by deck, or show only cards you saw for the first time today.
- **Live word tracking.** Words you use are ticked as you type. English matching includes inflected forms (`analyze` → `analyzed`) and separable phrases (`give sb up` → `gave it up`); other languages use exact forms, with limited Czech and Finnish ending matching.
- **Topic ideas.** Not sure what to write about? **Suggest topic** proposes four topics built around your words, shaped by your level and exam. Choosing one marks 4–6 target words with 🎯.
- **AI feedback (optional, bring your own key).** Vocabulary used correctly or wrongly, grammar corrections quoted from your text, a natural rewrite, and words worth trying next. Optionally an *estimated* exam score or CEFR level.
- **Fully customisable.** Strictness, scoring, level of detail, which parts to show, custom instructions, built-in and personal grading styles, and an editable prompt with variables.
- **No API key? No problem.** **Copy prompt** copies a ready-to-paste prompt (your words, topic and writing included) for ChatGPT, Gemini, Claude or any other chatbot.
- **Your history.** Save your writings and read them again, with the AI feedback, under **Past writings**.
- **Read-only.** It never edits your cards or touches your review schedule.
- **21 writing languages.** Choose English, Arabic, Chinese, Czech, Dutch, Finnish, French, German, Hindi, Indonesian, Italian, Japanese, Korean, Polish, Portuguese, Russian, Spanish, Swedish, Thai, Turkish, or Vietnamese in the writing window, or add your own. Interface (7 languages), feedback, and writing languages are independent.

## Install

1. Download `writing-practice-<version>.ankiaddon` from the [latest release](https://github.com/EsperCS/Writing-Practice-Anki-Add-on/releases/latest).
2. In Anki: **Tools → Add-ons → Install from file…** and choose the file.
3. Restart Anki.

Or copy the `writing_practice` folder from this repository into your Anki `addons21` folder.

**Requirements:** Anki 25.09 or newer (desktop). Built against Anki 25.09.2 on Windows 11: the tests run against that version's real collection engine and build every window offscreen. Other versions and platforms are untested. AnkiMobile and AnkiDroid are not supported.

## Using it

1. Study some cards as usual. When you leave the review screen, Anki asks whether you want to practise writing with the words you studied (only if you studied at least 5 notes today, and not again within 30 minutes; both are configurable). You can also open the window from **Tools → Write with today's words…**. Choose the language you are learning in the writing window; filter by deck independently.
2. Type a topic, or click **Suggest topic**.
3. Write. The table ticks off the words you use and counts your words.
4. Click **AI feedback** (needs an API key, see below) or **Copy prompt** (needs nothing). If you edit the text while grading, the result is discarded.
5. **Save** keeps the writing with its feedback; if you edited after grading, the graded version is kept with it and shown in **Past writings**. If you close the window without saving, your text is kept as a draft and comes back the next time you open it the same day.

![Topic ideas](docs/images/topics.png)

## Set up AI feedback

AI features use your own [OpenRouter](https://openrouter.ai) account. OpenRouter offers several free models (names ending in `:free`), which at the time of writing allow roughly 50 requests per day without adding credit. The default model is `google/gemma-4-31b-it:free`. Free models change over time, so you can type any other model name in the settings.

1. Create an account at openrouter.ai and make a key at [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys).
2. In the writing window click **AI settings**, paste the key under **Connection**, and click **Test key**. It tells you how many free requests you have left today.
3. Click **Save**.

If the model you chose is overloaded or unavailable, the add-on automatically tries a fallback model and tells you which one answered.

### Privacy: what is sent, and when

Nothing is sent unless you click a button.

| Button | What is sent to openrouter.ai | 
|---|---|
| **AI feedback** | your writing, its topic, the list of today's words with their meanings, your writing language (with your notes about it), your level, your exam, and your grading options |
| **Suggest topic** | the list of today's words with their meanings, your writing language, your level, your exam, the text in the topic box (if any), and the titles of your last 10 saved topics |
| **Test key** | only the key, to check it |
| **Copy prompt** | nothing; it only copies text to your clipboard |

- There is no telemetry and no other server. The add-on never uploads your collection.
- **Free models may keep your text or use it to train AI.** Don't write personal information in anything you send. Paid models on OpenRouter have different terms; see OpenRouter's privacy settings.
- Your key is stored **unencrypted** in `user_files/ai_settings.json` inside the add-on's folder. Anyone with access to your computer account can read it, and so can anyone you send that folder to. If it leaks, revoke the key on OpenRouter. **Delete key** in the settings removes it from your computer.

## Grading options

Under **AI settings → Grading options** you can set:

| Option | Choices |
|---|---|
| Scoring | none · overall estimate · overall + per-criterion |
| Strictness | gentle · balanced · strict, like an examiner |
| Feedback language | follow interface language · same as writing language · bilingual · any of the 21 built-in languages |
| Level of detail | short · medium · thorough |
| Max grammar errors | 3 · 5 · 10 · all |
| Rewrite style | fix errors only · more natural · one level up |
| Parts shown | overall comment · vocabulary · grammar · rewrite · suggested words |
| Level / exam | A1–C2 or anything you type; choose an exam for your writing language or type your own |
| Custom instructions | free text, e.g. *check articles closely*, *address me as a coach*, *reply in Spanish* |

Four styles are built in (Daily practice, IELTS exam, Quick check, Gentle coach); IELTS exam is hidden outside English. Each language remembers its own exam. Adjust the options and **Save as new style…** to keep your own.

Available exams: English — IELTS, TOEIC, TOEFL iBT, VSTEP, Cambridge; Spanish — DELE, SIELE; German — Goethe-Zertifikat, TestDaF, telc, ÖSD; Portuguese — CELPE-Bras, CAPLE; Dutch — Staatsexamen NT2, CNaVT; Swedish — Swedex, TISUS (and YKI); Polish — Certyfikat polski; Turkish — TÖMER; Arabic — ALPT; Thai — CU-TFL; Indonesian — UKBI; Czech — CCE, Trvalý pobyt A2, Občanství B1; Italian — CILS, CELI, PLIDA; Japanese — EJU, J.TEST, JLPT; French — DELF/DALF, TCF, TEF; Chinese — HSK, TOCFL; Korean — TOPIK II, TOPIK I; Russian — TORFL; Vietnamese — Vietnamese proficiency; Finnish — YKI. JLPT and TOPIK I have no writing section, so only a level estimate is given.

![Grading options](docs/images/settings-grading.png)

> **About scores.** Scores from free AI models are *estimates*. They are handy for comparing your progress between texts, but they are not real exam scores, and short texts make them less reliable.

### Edit the prompt

**AI settings → Advanced prompt** shows the full prompt as a template. Click a button to insert a variable at the cursor:

| Variable | Replaced with |
|---|---|
| `<vocabs>` | the words in the table, with meanings |
| `<essay>` | your writing |
| `<topic>` | your topic |
| `<level>` / `<exam>` | your level / exam |
| `<rules>` | everything set in **Grading options** |
| `<language>` | the selected writing language |

**Preview** shows exactly what will be sent, without using a request. The output format is added by the add-on separately, so any prompt you write still produces results the window can display. Your writing is fenced off as data and the model is told not to follow instructions found inside it.

Custom prompts are never changed automatically. A custom prompt hard-coded for English will not grade other languages; use `<language>` instead, or click **Reset** to restore the default prompt.

![Advanced prompt](docs/images/settings-prompt.png)

### Which field is the word?

By default the first field of a note is the word and the second is its meaning. Cloze notes instead use the hidden text from the card template's cloze field. To override either default, open **AI settings → Cards** and choose the word and meaning fields for that note type.

![Cards tab](docs/images/settings-cards.png)

## Language

Choose from 21 built-in writing languages in the writing window (English, Arabic, Chinese, Czech, Dutch, Finnish, French, German, Hindi, Indonesian, Italian, Japanese, Korean, Polish, Portuguese, Russian, Spanish, Swedish, Thai, Turkish, or Vietnamese), or add your own. Selecting Arabic automatically switches the topic and writing boxes to right-to-left input. The writing, feedback, and interface languages are independent. The interface and prompts follow Anki's language (English, Vietnamese, Spanish, German, French, Simplified Chinese, or Japanese), or whatever you choose under **AI settings → Connection → Language**.

### Add your own language

Use the buttons next to the writing-language box to add, edit or remove a language. Enter its name, choose a counting unit and optionally add notes for the AI. You can type any exam name. You can add up to 30 languages. The counting unit cannot be changed later. Removing a language keeps its writings.

## Limitations

- English word matching uses a small built-in stemmer and a list of common irregular verbs; unusual forms may not be recognised. Other languages match exact Unicode forms without regard to case, except for the limited Czech and Finnish endings below, German `ß`/`ss` folding, and Turkish `I`/`ı` and `İ`/`i` folding. Arabic, Hindi, and word-based custom languages treat combining marks and joiners as part of word boundaries. Custom languages match exact forms only. Japanese, Chinese, and Thai matches may occur inside longer words.
- Czech also tolerates one common ending (`hrad` → `hradu`, `kniha` → `knihu`), but can tick unrelated words (`park` / `parka`) and misses stem changes (`kniha` → `knize`, `psát` → `píšu`, `dům` → `domu`). A tick only means the word appears, not that it was used correctly.
- Finnish matching covers common endings, but can tick homographs and misses stem changes such as `katu` → `kadun` and `vesi` → `veden`.
- Japanese and Chinese writing progress is measured in non-whitespace characters rather than words; Thai (and character-based custom languages) measure non-whitespace characters excluding combining marks.
- Corrections that do not quote your text are hidden (Unicode and whitespace differences are tolerated). If none can be verified, the feedback shows **No verified corrections**.
- Free AI models can be slow, unavailable, or wrong. Read the feedback critically.
- Desktop Anki only.

## Troubleshooting

- **The table is empty.** It lists notes you *reviewed today*. Study some cards first, or check the **Words** and **Deck** boxes.
- **The word column shows a whole sentence.** Your note type keeps the word in another field. Choose it in **AI settings → Cards**.
- **"API key is invalid".** Re-paste the key (no spaces) and use **Test key**.
- **"Free requests used up" or "model overloaded".** Wait, or change the model in **AI settings → Connection**.

## Development

The code is plain Python with no third-party dependencies. The tests need the `anki` and `aqt` packages (`pip install anki aqt`, or run them with Anki's own Python).

```text
python -m unittest discover -s tests                 # unit tests, incl. a real headless Anki collection
QT_QPA_PLATFORM=offscreen python tests/smoke_ui.py   # builds every window offscreen, across all 7 UI languages
python build.py                                      # writes dist/writing-practice-<version>.ankiaddon
```

(On Windows PowerShell, set the variable first: `$env:QT_QPA_PLATFORM = "offscreen"`.)

```text
writing_practice/
  __init__.py     Anki integration: menu item, review-exit hook
  collection.py   reads today's notes from a collection (read-only)
  core.py         text cleanup, word matching, storage
  ai.py           OpenRouter client, settings, parsing and rendering feedback
  prompting.py    prompt template, grading options, styles
  i18n.py         t("key") translation and locale resolution helper
  strings.py      compatibility shim over locales/
  locales/        per-language UI + prompt string catalogs (en, vi, es, de, fr, zh_CN, ja)
  ui.py           Qt windows
tests/            unit tests and offscreen UI smoke test
scripts/          make_screenshots.py
```

Interface and prompt translations live under `writing_practice/locales/` (`en.py`, `vi.py`, `es.py`, `de.py`, `fr.py`, `zh_CN.py`, `ja.py`), with `strings.py` retained as a compatibility shim. `tests/test_i18n.py` checks that every locale defines all required keys with matching placeholders and prompt variables, that English strings contain no Vietnamese, and that every key used in the code exists. Adding another interface language only requires adding a locale module and registering it in `writing_practice/locales/__init__.py`; contributions are welcome.

## License

[AGPL-3.0](LICENSE).

Writing Practice is an independent project. It is not affiliated with or endorsed by Anki, OpenRouter, or any model provider.
