# Practice-app content (one chapter)

Write it from the FINISHED chapter `units/<ID>-*.md`, never from the PDFs. All text in
the guide's language, math in `$...$`. Verify every number in code. Never write a formula ID in
a text the student reads: the app shows the formula itself. Two files per chapter
(guide.py merges them; never edit `question_bank.json` or `formulas.json`):

## `_guide/bank/<ID>.json` · `{"unit": "<ID>", "items": [...]}`
Every item has `id` (`Q-<ID>-<letter><nn>`: M mcq, R recall, F feynman, D drill),
`kind`, `unit`, `source` (file + page), and `difficulty` 1-3 (always set on `mcq` and
`formula_drill` so the Timed Test Arena's Difficulty filter works richly).

| kind | lecture | seminar | fields |
|---|---|---|---|
| `mcq` | 8-12 (spread across diff 1/2/3) | 10-15, mostly calculation + twists | `question`, `options` (exactly 4), `correct` (0-3), `explanation`, `formula_ids`, `difficulty` |
| `recall` | 8-12 | 6-10 | `front`, `back` |
| `feynman` | 3-5 | 0-2 (only a new idea) | `concept`, `persona`, `student_prompt`, `must_cover` (3-5), `misconceptions` [{`claim`,`correction`}], `follow_ups` (2-3) |
| `formula_drill` | ≥2 per new formula | same | `formula_id`, `drill_type` (state, variables, when_to_use, intuition, derive, apply), `student_prompt`, `difficulty`, `expected_answer`; for `apply` also `numeric` {`inputs`, `answer`, `tolerance`, `expr`, `vary`} and `steps` |

- **mcq:** one idea per question, new numbers. `options` are 4 texts: write numbers in quotes. The 3 wrong options are real mistakes
  (undiscounted sum, wrong sign, year-0 discounted, rate/period mixed up), never jokes
  or "all of the above". Vary `correct`. `explanation` = a full solution: Method, titled steps (formula → numbers → result), Answer,
  then why each wrong option is wrong. Layout: "In the app" in `_system/worked-steps.md`.
  At least one mcq per chapter asks *which method fits a situation* rather than to
  compute (students must learn to recognise the problem type).
  No guessing cues (`validate` warns): the right option no longer than the others, no
  "all/none of the above", absolute words (always/never) not only in wrong options,
  a negative stem written in bold (**NOT**).
- **recall:** one atomic fact; front is a question, back ≤25 words or a formula. A list
  says how many items it has ("the 3 conditions…") and numbers them on the back. Prefer
  "why", "when" and "when not" cards over definitions. No "write formula X" cards: the
  app makes those itself.
- **feynman:** the AI plays a specific confused student (`persona`), the user explains
  as the professor. Each `must_cover` point must be checkable.
- **apply drill:** one for every formula that takes numbers; `answer` computed in code;
  `tolerance` 0.01 for money, 0.02 for percentages written like 11.55; name the unit in
  `student_prompt`. Where the formula has scalar inputs, also give `expr` (the formula in
  input names, with + - * / ** ( ) and exp, log, sqrt, abs, pow, min, max, round, sum([...])) and `vary`
  (`{"k": [0.04, 0.14, 0.01]}` = min, max, step): the app then serves fresh numbers each
  time, displays **all** inputs (both varied and fixed), lets the student draw new numbers,
  and shows `steps` after checking, worked out with the numbers on screen.
  `steps` = 2-5 explained steps with `{{placeholders}}` (rules and example in `_system/worked-steps.md`). `validate` checks that
  `expr` reproduces `answer` and stays finite across `vary` corners.
  A number that is in `vary` changes on screen, so `student_prompt` must not repeat it: write
  "a project costs i0 and pays cf a year, as shown". Other numbers in the text ("over 3 years",
  "monthly") are fine if they never change; then set `"free_text": true` inside `numeric` to
  confirm it, or `validate` warns. Example:
  `"numeric": {"inputs": {"i0": 1000, "cf": 400, "k": 0.08}, "answer": 30.84,
  "expr": "-i0 + cf/(1+k) + cf/(1+k)**2 + cf/(1+k)**3", "vary": {"cf": [300, 550, 10], "k": [0.04, 0.14, 0.01]}}`

## `memory` in `_guide/formulas/<ID>.json`
Formula fields: `id`, `name`, `latex` (no `$`), `variables` [{`symbol`,`meaning`,`unit`}],
`when_to_use`, `unit`, `source`, optional `assumptions`, `common_mistakes`, `topic`,
`related`, `supplement`. Give every formula at least 3 memory aids, best first:
- `derivation`: a list `["step 1", "step 2", …]` of 3-6 short steps rebuilding it from something
  simpler (a list, not one long text);
- `intuition`: why it has this shape, 1-3 sentences;
- `example`: a tiny worked example with round numbers, 2-3 lines;
- `chunks`: [{`part` (LaTeX), `meaning`}];
- `mnemonic`: only where the structure is arbitrary (signs, order of terms) and it is
  exactly right. A catchy wrong mnemonic is worse than none.
The app tracks which kind works for the user and reorders them.

## Review items (study-review only)
New items continue the chapter's numbering with `"review": "R<n>"`. New aids go in
`memory.extra` (list of Markdown strings), shown as "Review aid".
