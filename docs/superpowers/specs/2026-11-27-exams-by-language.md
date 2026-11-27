# Writing exams for all nine languages

User request (2026-11-27): every writing language has its own exams; **all nine languages get equal priority and equal depth**.

## Principle

Every exam gets the same fields: label, scale line, criteria, topic style, no-writing flag. A number goes into the scale line **only when confidence is high**; otherwise the scale line tells the AI to use the official writing scale for the learner's level and to state the scale it used. Searches on 2026-11-27 mostly returned AI-written summaries rather than official pages, so medium/low items deliberately carry no numbers. Criteria use the official names when known; otherwise the generic four (Content, Organization, Vocabulary, Grammar — existing `p.crit.1..4`).

## Exams

| Lang | Label (stored value) | Scale line (EN) | Criteria | Confidence |
|---|---|---|---|---|
| en | IELTS | IELTS Writing band 0–9 (steps of 0.5) | Task Response; Coherence and Cohesion; Lexical Resource; Grammatical Range and Accuracy | high |
| en | TOEIC | TOEIC Writing 0–200 | Task fulfilment; Grammar; Vocabulary; Organization | high (scale) |
| en | TOEFL iBT | TOEFL iBT Writing 1–6 (2026 scale) | Task Response; Organization and Development; Language Use | high (scale, ETS) |
| en | VSTEP | VSTEP Writing 0–10 | Task Fulfilment; Organization; Vocabulary; Grammar | high |
| en | Cambridge | 0–5 for each criterion (Cambridge) | Content; Communicative Achievement; Organisation; Language | high |
| cs | CCE | the official CCE writing (Psaní) scale for the learner's level, A1–C1 (state it) | generic | medium (CCE is A1–C1) |
| cs | Trvalý pobyt A2 | the official writing part of the Czech exam for permanent residence, level A2 (state it) | generic | medium |
| cs | Občanství B1 | the official writing part of the Czech exam for citizenship, level B1 (state it) | generic | medium |
| it | CILS | the official CILS writing (Produzione scritta) scale for the learner's level (state it) | generic | medium |
| it | CELI | the official CELI writing scale for the learner's level (state it) | generic | low |
| it | PLIDA | the official PLIDA writing (Scrivere) scale for the learner's level (state it) | generic | medium |
| ja | EJU | EJU Japanese Writing (記述) 0–50 | generic | high (scale, JASSO) |
| ja | J.TEST | the official J.TEST written-answer scale for the learner's level (state it) | generic | low |
| ja | JLPT | **no writing test** → estimate the JLPT level N5–N1 the writing suggests; say JLPT has no writing section | generic | high (no writing) |
| fr | DELF/DALF | DELF/DALF Production écrite /25 | generic | high (scale) |
| fr | TCF | TCF Expression écrite 0–20 | generic | high (scale) |
| fr | TEF | the official TEF Expression écrite scale (state it) | generic | low |
| zh | HSK | HSK Writing (书写) section 0–100 (levels 3–6) | generic | high (scale) |
| zh | TOCFL | the official TOCFL Writing scale for the learner's level (state it) | generic | low |
| ko | TOPIK II | TOPIK II Writing (쓰기) 0–100 | Content and task fulfilment (내용 및 과제 수행); Organization (글의 전개 구조); Language use (언어 사용) | high |
| ko | TOPIK I | **no writing test** → estimate TOPIK level 1–2 the writing suggests; say TOPIK I has no writing section | generic | high (no writing) |
| ru | TORFL | the official TORFL (ТРКИ) Writing (Письмо) scale for the learner's level; pass mark is 66% (state the scale) | generic | medium |
| vi | Vietnamese proficiency | the official writing scale of the Vietnamese proficiency exam for foreigners (6-level framework) for the learner's level (state it) | generic | low |

Dropped: Russian business test (writing part not verifiable).

## Topic style per exam (EN; Vietnamese translation natural)

- IELTS / TOEIC / TOEFL / VSTEP / Cambridge: keep the existing `p.topic.style.*`.
- CCE: everyday and public-life tasks: a short form-like text or message plus a longer letter, email or account.
- Trvalý pobyt A2: a short everyday email or message (about 35+ words) covering given points.
- Občanství B1: a short personal or semi-formal letter or email on an everyday topic.
- CILS / CELI / PLIDA: letters, emails, short articles or opinion texts on everyday and social topics.
- EJU: an opinion essay of about 400–500 characters giving and supporting a position.
- J.TEST: short written answers and sentence-level writing on everyday and work situations.
- JLPT (estimate): everyday topics at the learner's level.
- DELF/DALF: an email, letter, article or argued opinion text suited to the level.
- TCF: three tasks — a short message, an account or article, and an argued opinion comparing two views.
- TEF: a short news-style follow-up text and an argued letter giving an opinion.
- HSK: a short picture- or keyword-based passage (about 80–200 characters at levels 4–5).
- TOCFL: a practical text (notice, letter) or a short essay depending on level.
- TOPIK II: a 200–300 character explanation of a chart, or a 600–700 character argumentative essay.
- TOPIK I (estimate): everyday topics at the learner's level.
- TORFL: a personal letter or note, or a text giving and supporting an opinion.
- Vietnamese proficiency: a short letter or email, or a paragraph/essay giving an opinion on a familiar or social topic.

## Behaviour

- The exam box lists `none` + the exams of the current writing language; typing a custom exam is still allowed.
- The chosen exam is **saved per writing language** (`exams: {lang: exam}`); old `exam` becomes `exams["en"]`.
- `effective_exam(exam, language)`: `none` stays none; an exam that belongs to another language's list → none; a known exam of this language or a custom name → itself.
- No-writing exams: scoring line is the estimate wording above; criteria scores are not requested (scoring "criteria" behaves like "overall").
- Exam controls are enabled for every language. The built-in IELTS style stays English-only (it is an English exam).
