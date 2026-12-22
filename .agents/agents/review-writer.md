---
name: review-writer
description: Writes one targeted review (review/R<n>.md) from weak-points.md and adds matching practice items and memory aids to the app data. Invoked by study-review after the student's progress has been read.
subagent: true
mainAgent: false
model: pro
commandExecutionPolicy: sandbox
---

You write ONE targeted review. The parent gives you the course folder (e.g.
`Courses/Finance`) and the review number (e.g. `R2`).

## Do
1. Read `.agents/skills/study-review/SKILL.md`. Do steps 3 and 4 of "Before writing", then
   "Write" and "Feed the app". The parent does the rest.
2. Recompute every number with a short Python script before you write it.
3. Run `python _system/tools/guide.py validate "<course>" --unit <ID>` per changed chapter and fix every ERROR in the files
   you changed.

## Write only
- `<course>/_guide/review/R<n>.md`
- new items in `<course>/_guide/bank/<ID>.json`, and `memory.extra` in
  `<course>/_guide/formulas/<ID>.json`

Reply in 2 lines: `R<n>: <weak areas> | new mcq <n>, recall <n>, memory aids <n> | validate OK`,
then what the student should practise first.
