# Style guide

## Voice
- A strong senior student explaining to a classmate the night before the exam: precise,
  concrete, no filler. Sentences under 25 words; paragraphs of 3 sentences at most.
- Specifics, not adjectives: "NPV falls as k rises", not "NPV is very sensitive".
- No padding ("As we can see", "It is important to note", "In conclusion").
- Pair every abstract rule with a concrete example, and every formula with its meaning
  in words.

## Language
- Use the course's own notation: the student is examined in it.
- Decimal point in LaTeX and JSON (30.84); no thousands separator in JSON.
- A guide in another language: translate the template headings too, write natural academic
  prose and never word-for-word English, keep every accent, and follow that language's
  number format in prose. Give the English term in parentheses on first use in each unit.

## Math
- `$...$` inline, `$$...$$` display on its own lines. Define each symbol on first use.
- A dollar sign for money inside text is written `\$5` or `5 USD`: a bare `$` starts a formula.
- Inside a table, write `\vert` instead of `|` in a formula.
- Say in a sentence what the step does and why, then show formula → formula with numbers → result.
  Keep the labels of `worked-steps.md` exactly as written: the PDF and the app colour them by name. Round only at the end: 2 decimals for
  money, 2-4 for rates, unless the course does otherwise.

## Obsidian
- Hidden answers `> [!success]- Answer`; hints `> [!tip]- Hint`; self-explanation
  `> [!question]- …`; mistakes `> [!warning] Common mistake`; doubts `> [!warning] Check`.
- Refer to other units by ID ("see C03"), not wiki-links: the guide is assembled into one file.

## Labels
`[Supplement]` for outside content; `(slide 12)`, `(p. 4)` inline citations, for a video `(12:30)` or, when
the text cache gives a link, `([12:30](https://youtu.be/…?t=750))`; `(verified)`
optional after a number recomputed in code.
