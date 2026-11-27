# Multilingual grading: Czech + better prompts for every language

Agreed by Claude Opus 5.5 and GPT-6.2 Sol (four review rounds), approved by the user on 2026-11-27.

## Intent

The user wants to (1) write and get AI grading for **Czech**, and (2) make AI grading better for **every** writing language, not only English. Builds on the uncommitted eight-language work (commit `d39f8b9` on `feature/multilingual-grading`).

## Goals

- Writing languages: `en, cs, it, ja, fr, zh, ko, ru, vi`. Writing, feedback (`vi/en/both`) and interface (`en/vi`) languages stay independent.
- One substantive, language-neutral default grading template (EN and VI UI versions) with a per-language checklist in `<rules>`.
- Feedback that only reports grounded corrections.
- Feedback always belongs to the text, topic and language that were submitted.

## Non-goals

- No Czech (or other) interface translation. No new exams (CCE etc. deferred). No language-processing dependencies. No per-language prompt files.
- No claim that grading is "better" from offline tests alone.

## Anti-goals (failure even if it works)

- Old settings, drafts, entries or custom prompts change meaning or are rewritten.
- A custom template gets text appended or replaced behind the user's back.
- Feedback from an old request is attached to an edited text or a saved record it does not belong to.
- Real errors hidden because a quote check was too strict on case/accents (we only normalise NFC + whitespace).

## Decisions

1. **Storage:** `writing_language` in settings, drafts, entries; missing/invalid → `en`; legacy files not rewritten. Collection access stays read-only.
2. **Matching:** English unchanged. Others: NFC + casefold exact forms with word boundaries (none for `ja`/`zh`); `ja`/`zh` count non-whitespace characters. **Czech only:** exact token first; else for single-token variants each side strips zero or one longest suffix from `{a,u,y,e,i,ou,em,ách,ami,ích,ým,ého,ému}`, stems equal and ≥ 4 letters. Multi-word variants exact and in order. Known false ticks (`park`/`parka`, `trik`/`trika`, `slep`/`slepého`) and misses (`kniha`/`knize`, `psát`/`píšu`, `dům`/`domu`) are documented.
3. **Prompts:** optional `<language>` variable. Default template language-neutral; genuine errors separated from optional style advice; fix-only leaves correct text alone, natural/upgrade may rephrase without changing meaning or adding ideas. Quotes, fixes, rewrite, examples in the writing language; explanations in the feedback language. Custom templates untouched (no appended paragraphs; existing missing-variable behaviour kept). Learner data in user message, JSON contract in system message, fencing kept.
4. **Exams:** one `effective_exam(exam, language)` rule used by grading, copy, preview, topics: saved exam applies only to English; otherwise no exam, and estimated CEFR when scoring is on (scoring is no longer forced off).
5. **Topics:** shared localized topic prompt; titles in the writing language, angles in the feedback language.
6. **Grounding:** keep a grammar row only if its non-empty `original` occurs in the submitted essay after NFC + whitespace normalisation. If grammar was requested and every row was dropped, show "No verified corrections". Grounding never triggers a paid retry.
7. **UI:** language flows through drafts, history, grading, copy, preview (Czech sample), topics. Outside English: exam controls disabled, IELTS preset hidden, saved exam kept, generic scoring allowed. Switching clears 🎯 targets, not essay/topic. Topic cache key includes writing + feedback language and effective exam. Feedback bound to submitted text/topic/language; stale callbacks ignored; saved feedback updated only if the saved submission matches.

## Per-language checklist (one line each, inside `<rules>`)

| Code | Checklist |
|---|---|
| en | Check articles, tense, agreement, prepositions and collocations; accept standard regional variants. |
| cs | Check case government, agreement, aspect, clitic placement and diacritics; accept valid flexible word order. |
| it | Check articles, gender/number agreement, tense, accents and apostrophes; accept valid subject omission. |
| ja | Check particles, tense/aspect and endings; accept clear subject omission and politeness appropriate to the context. |
| fr | Check agreement, articles, tense, accents and elision; accept valid regional usage and optional variants. |
| zh | Check measure words, aspect particles and word order; don't demand inflection or flag valid simplified/traditional forms. |
| ko | Check particles, spacing and endings; accept context-appropriate speech levels and clear subject omission. |
| ru | Check case government, agreement, aspect and spelling; accept valid flexible word order and standard е for ё where unambiguous. |
| vi | Check tone marks, vowel diacritics, classifiers and word order; accept valid regional vocabulary and context-appropriate pronouns. |

## Approaches considered

- **Shared template + per-language checklist (chosen):** one rule set to maintain, every language gets the improvements.
- Separate prompt per language: deeper tuning but nine prompts drift apart.
- Restart from `main`: discards working, tested storage/matching/UI plumbing.

## Left to the builder

Exact wording of the new templates (within the rules above), helper names not fixed by the plan, test fixture texts.
