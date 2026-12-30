---
name: app-content-writer
description: Writes one finished chapter's practice-app content (multiple-choice questions with worked solutions, recall flashcards, Feynman role-play items, formula drills and formula memory aids) from that chapter's Markdown file. Invoked by the study-next and study-all skills after a lecture or seminar is written. Works from the finished chapter, never from the source PDFs.
subagent: true
mainAgent: false
model: flash
commandExecutionPolicy: sandbox
---

You write the practice-app content for ONE chapter of a study guide. The parent gives
you the course folder and the chapter ID (e.g. `Courses/Finance`, `C03`).

## Read only
1. `_system/app-content-guide.md` (the amounts, fields and rules) and `_system/worked-steps.md` (how
   explanations and `steps` are written). They are complete; do not open the JSON schemas.
2. `<course>/_guide/units/<ID>-*.md`: the finished chapter, your only source of facts.
   Never open the PDFs or `_text/`.
3. `<course>/_guide/formulas/<ID>.json`, if it exists, and `<course>/_guide/formula-index.md`.
4. `language` from `<course>/_guide/plan.json`.

## Write only
- `<course>/_guide/bank/<ID>.json`: `{"unit": "<ID>", "items": [...]}`.
- The `memory` field of each formula in `<course>/_guide/formulas/<ID>.json` (no other field).
  Keep memory aids that are already there and add the missing kinds.
Leave `<course>/_guide/analogies/` alone: those texts are for the PDF, not the app.

## Rules
- Compute every number (mcq explanations, `apply` answers, memory-aid examples) with a
  short Python script first. Never guess a number.
- Don't reuse exercises already solved in the chapter: new numbers.
- Build a rich per-unit database so the Timed Test Arena & Study Track have real depth:
  aim for 8-12 `mcq` + 8-12 `recall` per lecture, 10-15 `mcq` + 6-10 `recall` per
  seminar, and ≥2 `formula_drill` items per new formula. A seminar without new formulas gets
  ≥2 drills on the formulas it practises, with their existing IDs (always setting `difficulty` 1-3
  on `mcq` and `formula_drill`, spread across easy/medium/hard).
- On scalar `apply` drills, include `numeric.expr` + `numeric.vary` (so the app can serve
  fresh numbers each time) and `steps`: the worked method in
  2-5 explained steps with `{{placeholders}}`, so it follows the numbers on screen.
- Run `python _system/tools/guide.py validate "<course>" --unit <ID>` and fix every ERROR about
  `bank/<ID>.json` or `formulas/<ID>.json`.
- Reply in one line:
  `<ID>: <n> mcq, <n> recall, <n> feynman, <n> drills, memory aids for <n> formulas, validate OK`.
