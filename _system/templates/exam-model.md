# Template: exam model (kind = exam)

## How to write it
- Source: `python _system/tools/guide.py digest "Courses/<Course>" all` and, if one
  exists, the past exam's text in `_guide/_text/` (read it in full to copy its format).
  Do not open the units or the lecture PDFs.
- Format: `exam_format` (printed by `guide.py next`), else the past exam. Neither: default below, and
  say so at the top. Default: 120 minutes, 30% theory / 70% problems, closed book.
- Cover at least 80% of the units, weighted like the source exam and plan.json
  `exam_focus`. New numbers only.
- guide.py prints an "Exam traps" page (every common mistake in the guide) right before
  the exam model: no need to write one.
- Full worked solution, step by step (`_system/worked-steps.md`), and marking scheme for every question; verify every number.
- Headings are bilingual as shown; for an English guide keep only the English half.

## Done when
- Format matches; revision map filled; `validate` 0 errors.

---

# Exam model: <Course>

> Format: <duration> · <structure> · <exam_format.allowed_materials, or "closed book"> · Based on: <past exam file, or "default format">
> Take it once, timed, in one sitting 3-6 days before the exam. Two days later, redo
> only the questions where you lost points.

## Part I · <Theory> (<points>)
...

## Part II · <Problem> (<points>)
...

---

## Solutions and marking scheme
<One collapsed callout per question: full solution in the seminar format, marking like
"2p method, 2p calculation, 1p interpretation".>

> [!success]- Part II · solution
> ...

## Revision map
| Question | Units tested | Formulas (by name) |
|---|---|---|
