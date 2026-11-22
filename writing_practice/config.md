## Writing Practice

Most settings live in the add-on itself: open the writing window and click **AI settings**
(API key, grading style, prompt, which note fields hold the word and its meaning, language).
This page only covers the options below.

- `prompt_on_exit`: when `true`, after you leave the review screen Anki asks whether you want to practise writing.
- `min_cards`: only ask when you have studied at least this many notes today.
- `prompt_cooldown_minutes`: don't ask again within this many minutes.
- `max_meaning_chars`: maximum characters of the meaning column in the word table (double-click a row to read it all).
- `field_map`: optional, `"Note type name": ["Word field", "Meaning field"]`. The **Cards** tab in AI settings is the easier way to set this.

Open the window any time with **Tools → Write with today's words…** or `Ctrl+Alt+W`.

The add-on only reads your cards; it never edits them or changes your review schedule.
Your API key, writings and styles are stored in this add-on's `user_files` folder and are never uploaded anywhere except
the text you choose to send to OpenRouter (see the README for details).
