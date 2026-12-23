---
name: study-all
description: Writes EVERY remaining chapter of an approved study-guide plan in one run, without stopping between lectures and seminars, then exports the full PDF and the practice app. Use when the student says "do all", "the whole course", "all chapters", "don't stop", "/study-all", or names a course and asks to finish it. Also accepts "all courses".
---

# /study-all: finish a whole course in one run

Same output and quality as repeating `/study-next`, without stopping between items.

## Scope
- One course: the one named (`/study-all Finance`).
- `all courses`: every `Courses/*/_guide/plan.json` with `"approved": true` and pending
  items, alphabetically, one course finished before the next.
- No approved plan: stop and ask for `/study-plan` (autopilot: run study-plan in
  autopilot for it, then continue).

## Loop, per course
1. `guide.py status "Courses/<Course>"` and `guide.py extract "Courses/<Course>"` (cached: only new or changed files).
2. Keep the coordinator context small — do NOT load every chapter's PDF text into this chat:
   - **With subagents (preferred, avoids O(N²) context growth):** loop while
     `guide.py next "Courses/<Course>"` returns a pending item:
     1. Run `guide.py set-status "Courses/<Course>" <ID> in_progress`.
     2. For `cheatsheet`, run `guide.py cheatsheet "Courses/<Course>"` directly.
        Otherwise invoke a fresh **`chapter-writer`** subagent with `<course>` and `<ID>`.
     3. For `course`/`seminar`, invoke **`app-content-writer`** with `<course>`
        and `<ID>`, then run `guide.py judge "Courses/<Course>" <ID>` → invoke
        **`question-checker`** → run `guide.py judge` again and fix `CHECK` lines.
        *(Pipelining: `app-content-writer` for `N` may run in parallel with `chapter-writer`
        for `N+1`.)*
     4. Run `guide.py finish "Courses/<Course>" <ID>` (scoped validate + coverage + pages +
        mark done + commit; it refuses an item over budget, see study-next) and append one line to `_guide/run-log.md`:
        `<ID> | pages used/budget | flags | done`.
   - **Without subagents:** read `.agents/skills/study-next/SKILL.md`, the style guide and
     each template ONCE, then run `study-next` for every item using `guide.py next`,
     `set-status`, and `finish`. Compact or summarise the context every 3-4 items.
3. When all items are done: `guide.py export "Courses/<Course>"` (validate, cheatsheet,
   PDF, app, `usage.md`). A guide a little over 100 pages is printed at
   95-85% text size by itself. Still over → shorten the longest units first (repeated
   theory, never solved steps), export again.
4. Follow `.agents/skills/study-check/SKILL.md` (it uses the `guide-auditor` subagent) and
   fix every ERROR row.

## Stop early only if
- a source can't be read and the item depends on it (log it, skip, continue);
- `validate` fails on the same error after 2 fixes;
- the student says stop.

## Final report
One table: course | chapters | PDF pages | app items (mcq, recall, feynman, formulas) |
`Check` flags | skipped. Then the paths of each `<Course> - Study Guide.pdf`,
`<Course> - Practice App`, and the Study Hub (endings as export printed them).

## Tip for the student
For long runs give an explicit finish line, e.g. *"Run study-all for Finance. Keep going
until guide.py status shows every item done and guide.py export finishes with 0 errors
and a PDF under 100 pages."* (Antigravity: start it with `/goal`.)
