---
name: study-next
description: Writes the next pending chapter of an approved study-guide plan (one lecture, one seminar, one checkpoint test, the formula cheatsheet or the exam model), plus that chapter's practice-app content, validates it and stops. Use when the student says "next", "continue", "do the next lecture/seminar" or "/study-next", optionally with a count such as "next 3". To do all chapters without stopping, use study-all instead.
---

# /study-next: write the next plan item

One item per run, so the student can read it before the next. `/study-all` runs these
same steps without stopping.

**Who does the work:** do steps 1 and 2 below. Then, except for the cheatsheet, give the
item to the `chapter-writer` subagent with the course folder and ID; it covers steps 3 and
4 and the chapter with its formulas. Carry on from "app content" when it replies. No
subagents: do every step yourself (see "Team" in `AGENTS.md`).

## Before writing
1. Course: the one named, else the only course with pending items (several: ask).
2. `python _system/tools/guide.py next "Courses/<Course>"` (compact manifest for the next
   item — do not read `plan.json`). If it prints `NOT APPROVED`, stop and ask for approval.
   If `ALL DONE`, run `guide.py export`. Otherwise run
   `python _system/tools/guide.py set-status "Courses/<Course>" <ID> in_progress`.
3. Read, once per session: `_system/style-guide.md` and the template for this kind. Each
   template starts with "How to write it", which is the only instruction you need for
   that kind.

   | kind | template | read as source |
   |---|---|---|
   | course | `templates/course-unit.md` | `_guide/_text/` of its sources |
   | seminar | `templates/seminar-unit.md` | `_guide/_text/` of its sources |
   | test | `templates/checkpoint-test.md` | `guide.py digest "<course>" <covers…>` |
   | exam | `templates/exam-model.md` | `guide.py digest "<course>" all` + past exam text |
   | cheatsheet | none | see below |

4. Course and seminar: read the item's cache files completely (in parts if long). Cite
   pages from the `## p. N` headings. Lines like `## p. 4 = p. 5` are slide build-ups
   whose text is all on the later page. A video's
   headings are times (`## 12:30-15:10`): cite those, and open its `SCREEN` pictures where the speech
   explains a formula, number, table or graph. Read `_guide/formula-index.md` for existing IDs.
   If `_text/` is missing or stale, run `guide.py extract` first.

## Write
Follow the template. Course and seminar: always write per-chapter files
`_guide/formulas/<ID>.json` (`{"unit": "<ID>", "formulas": [...]}`; fields in
`_system/app-content-guide.md`) and `_guide/bank/<ID>.json` (`{"unit": "<ID>", "items": [...]}`)
before citing IDs; reuse existing IDs, never duplicate. Never write directly to the merged
`formulas.json` / `question_bank.json` or invent other folders like `_fragments/`.
For every new formula also write a simple breakdown and an analogy in `_guide/analogies/<ID>.json`
(rules: `_system/analogy-guide.md`). `guide.py` prints them in the PDF; the app never gets them.
Then hand the app content to the `app-content-writer` subagent with the course folder and
the item ID (no subagents: do it yourself from the finished chapter, following
`_system/app-content-guide.md`).

**Blind check (course and seminar).** Run `guide.py judge "Courses/<Course>" <ID>`, give
the sheet to the `question-checker` subagent (it answers without the key, on a different
model where the tool allows it), then run the same command again. Fix every `CHECK` line: the key, the question
or the chapter is wrong, or the question is ambiguous. The result is recorded in
`_guide/judge-log.json`, and `validate` lists the chapters that were never checked. `guide.py judge`
auto-deletes `_build/judge-<ID>.answers.json` when all items pass; if you fixed `CHECK` lines,
delete it once done. Without subagents, skip this step and say so
in the report: a model checking its own questions misses most of its own errors.

**cheatsheet:** search every unit for its formulas heading (don't read whole units),
add anything missing to the right `formulas/<ID>.json` (and its analogy to `analogies/<ID>.json`), then run
`guide.py cheatsheet "Courses/<Course>"`. Never write the cheatsheet by hand.

## After writing
1. `python _system/tools/guide.py finish "Courses/<Course>" <ID>` (runs scoped `validate`,
   `coverage`, `pages`, sets `<ID>` to `done`, and commits in one call). It refuses a missing or
   empty chapter, validation errors and a page overrun above 15%. Fix them (cut repetition,
   never solved steps), also any important uncited pages in `_text/`, and run it again. Only
   when nothing is left to cut, accept the length with `finish … <ID> --over` and say so.
2. Check the template's "Done when" list and fix what fails.
3. All items done → `guide.py export "Courses/<Course>"` (PDF + app; over 100 pages →
   shorten the longest units, export again).
4. Report in ≤5 lines: what you wrote, pages vs budget, app items, `Check` flags, next
   item. Then STOP unless the student asked for more.
