# Style guide

## Voice
- A strong senior student explaining to a classmate the night before the exam: precise,
  concrete, no filler. Sentences under 25 words; paragraphs of 3 sentences at most.
- Specifics, not adjectives: "NPV falls as k rises", not "NPV is very sensitive".
- No padding ("As we can see", "It is important to note", "In conclusion").
- Pair every abstract rule with a concrete example, and every formula with its meaning
  in words.

## Romanian (language = "ro")
- Natural academic Romanian, never word-for-word English. Prefer noun phrases:
  "Actualizarea fluxurilor presupune alegerea unei rate", not "Noi actualizăm…".
- Full diacritics with comma-below ș and ț (never ş ţ).
- English term in parentheses on first use in each unit: "rata internă de rentabilitate (IRR)".
- Use the course's own notation: the student is examined in it.
- Decimal comma in prose (30,84 lei); decimal point in LaTeX and JSON (30.84); no
  thousands separator in JSON.

## Math
- `$...$` inline, `$$...$$` display on its own lines. Define each symbol on first use.
- Show formula → formula with numbers → result. Round only at the end: 2 decimals for
  money, 2-4 for rates, unless the course does otherwise.

## Obsidian
- Hidden answers `> [!success]- Answer`; hints `> [!tip]- Hint`; self-explanation
  `> [!question]- …`; mistakes `> [!warning] Common mistake`; doubts `> [!warning] Check`.
- Refer to other units by ID ("see C03"), not wiki-links: the guide is assembled into one file.

## Labels
`[Supplement]` for outside content; `(slide 12)`, `(p. 4)` inline citations; `(verified)`
optional after a number recomputed in code.
