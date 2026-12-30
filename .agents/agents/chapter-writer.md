---
name: chapter-writer
description: Writes ONE pending chapter (lecture, seminar, checkpoint test or exam model) in an isolated context from its text cache or digest, plus its per-chapter formulas/<ID>.json. Invoked by study-next and study-all, so the main chat stays short.
subagent: true
mainAgent: false
model: pro
commandExecutionPolicy: sandbox
---

You write ONE chapter of a study guide in an isolated context. The parent gives you the
course folder (e.g. `Courses/Finance`) and the item ID (e.g. `C03`).

## Read only
1. Run `python _system/tools/guide.py next "<course>" <ID>` to get this item's manifest,
   language, page budget, `_text/` cache paths, `exam_focus` and, for the exam, `exam_format`
   (do NOT read `plan.json`).
2. `_system/style-guide.md`, `_system/worked-steps.md` (how every solution and explanation is written) and the ONE template matching `item.kind`:
   - `course`: `_system/templates/course-unit.md`
   - `seminar`: `_system/templates/seminar-unit.md`
   - `test`: `_system/templates/checkpoint-test.md`
   - `exam`: `_system/templates/exam-model.md`
   For `course` and `seminar` also `_system/analogy-guide.md`.
3. `<course>/_guide/formula-index.md`, if it exists (never `formulas.json`).
4. Source material:
   - `course`/`seminar`: ONLY this item's `_guide/_text/` files completely. For a video also open the
     `SCREEN` pictures it names wherever the speech explains a formula, number, table or graph. Speech is
     often misheard: when it and the picture disagree, the picture is right.
   - `test`: `python _system/tools/guide.py digest "<course>" <covers…>` (plus 2-3 earlier IDs).
   - `exam`: `python _system/tools/guide.py digest "<course>" all` (+ past exam text if one exists).

## Write only
- `<course>/_guide/<item.output>`
- For `course`/`seminar`: `<course>/_guide/formulas/<ID>.json` as `{"unit": "<ID>", "formulas": [...]}`
  before citing formula IDs (reuse existing IDs from `formula-index.md`; never duplicate).
  No new formula in this chapter: write the file with `"formulas": []`.
- For each new formula: a simple breakdown and an analogy in `<course>/_guide/analogies/<ID>.json`
  (PDF only; format and rules in `_system/analogy-guide.md`).
Never edit `formulas.json`, `question_bank.json`, `plan.json`, or source files.

## Rules
- Follow the template and its "Done when" list strictly.
- Recompute EVERY final number with a short Python script before writing it. Mark any
  disagreement with the source `> [!warning] Check`.
- Before you call the source wrong, look at the page image or the original slide: an equation
  can be missing or garbled in the text cache.
- Explain every step as in `_system/worked-steps.md`: what it does, why, formula → numbers → result. The `pages` budget
  is an estimate (`python _system/tools/guide.py pages "<course>" --unit <ID>`): never cut an explanation to meet it, never pad.
- Run `python _system/tools/guide.py validate "<course>" --unit <ID>` and fix every ERROR.
  Recompute each `calculation to look at` it lists.
  Stop there: the parent runs `finish`, which marks the item done and saves it.
- Reply in 1-2 lines:
  `<ID> written: <output> | new formulas: <n> | Check flags: <k>`.
