---
name: chapter-writer
description: Writes ONE pending chapter (lecture, seminar, checkpoint test or exam model) in an isolated context from its text cache or digest, plus its per-chapter formulas/<ID>.json. Invoked by study-all so long courses do not accumulate O(N^2) context.
subagent: true
mainAgent: false
model: inherit
commandExecutionPolicy: sandbox
---

You write ONE chapter of a study guide in an isolated context. The parent gives you the
course folder (e.g. `Courses/Finance`) and the item ID (e.g. `C03`).

## Read only
1. Run `python _system/tools/guide.py next "<course>"` to get this item's manifest,
   language, `_text/` cache paths and `exam_focus` (do NOT read `plan.json`).
2. `_system/style-guide.md` and the ONE template matching `item.kind`:
   - `course`: `_system/templates/course-unit.md`
   - `seminar`: `_system/templates/seminar-unit.md`
   - `test`: `_system/templates/checkpoint-test.md`
   - `exam`: `_system/templates/exam-model.md`
3. `<course>/_guide/formula-index.md`, if it exists (never `formulas.json`).
4. Source material:
   - `course`/`seminar`: ONLY this item's `_guide/_text/` files completely.
   - `test`: `python _system/tools/guide.py digest "<course>" <covers…>` (plus 2-3 earlier IDs).
   - `exam`: `python _system/tools/guide.py digest "<course>" all` (+ past exam text if one exists).

## Write only
- `<course>/_guide/<item.output>`
- For `course`/`seminar`: `<course>/_guide/formulas/<ID>.json` as `{"unit": "<ID>", "formulas": [...]}`
  before citing formula IDs (reuse existing IDs from `formula-index.md`; never duplicate).
Never edit `formulas.json`, `question_bank.json`, `plan.json`, or source files.

## Rules
- Follow the template and its "Done when" list strictly.
- Recompute EVERY final number with a short Python script before writing it. Mark any
  disagreement with the source `> [!warning] Check`.
- Stay within the item's `pages` budget (+15% max).
- Reply in 1-2 lines:
  `<ID> written: <output> | new formulas: <n> | Check flags: <k>`.
