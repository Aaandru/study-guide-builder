---
name: study-review
description: Writes a short targeted review for one course from the practice app's exported progress, covering only what the student keeps getting wrong. It explains each misconception, adds new worked and practice exercises, gives a new kind of memory aid for formulas they keep missing, adds new app questions, and produces a review PDF. Use when the student says "review", "what am I weak at", "targeted review", "study-review", or after exporting progress from the app.
---

# /study-review: targeted review from your app results

**Who does the work:** you do steps 1 and 2 and "Finish". Give the rest to the
`review-writer` subagent with the course folder and the next free review number. No
subagents: do it yourself (see "Team" in `AGENTS.md`).

## Before writing
1. Pick the course the student named. If none was named, ask which one.
2. Run `python _system/tools/guide.py weak "Courses/<Course>"`.
   - It reads live progress directly from the desktop app's SQLite database
     (`_hub/study_guides.db`) automatically — no manual JSON export needed if the
     student practices in `Study Hub.exe`. If there is also an exported file in
     `_guide/progress/`, it uses the newer of the two and says which.
   - If it says no progress was found, tell the student:
     *Practice in `Study Hub.exe` (auto-saved to SQLite), or open Settings → Export
     progress, save the file in `Courses/<Course>/_guide/progress/`, then run
     study-review again.* Then stop.
3. Read `_guide/review/weak-points.md`. It lists the weak chapters, the multiple-choice
   questions answered wrong (with the wrong option chosen; those marked **sure but
   wrong** first, because they are the misconceptions worth fixing most), the formulas being forgotten
   (with which memory-aid kinds were tried and how well each worked), the forgotten
   flashcards and the weak Feynman topics.
4. For the chapters in **Focus on**, run `guide.py digest "Courses/<Course>" <IDs>`. Open
   a unit file only to search for one specific heading. Do not re-read the source PDFs.

## Write `_guide/review/R<n>.md`
Use the next free number (R1, R2, …). Keep it to 6 pages or fewer. Write it in the
guide's language and style (`_system/style-guide.md`), with one `##` section per weak
area:

- **Wrong MCQs:** name the misconception behind the wrong option in one or two
  sentences ("you treated a positive IRR as value creation"). Then give one short worked
  example that shows the correct idea. Include at least one short "Spot the mistake"
  erroneous worked example built directly from the student's highest-confidence wrong
  answer (`sure but wrong`), asking them to identify the invalid step, explain why it
  fails, and fix the calculation (answer collapsed).
- **Weak chapters:** 3 new exercises in exam style, with new numbers, mixed across the
  weak chapters rather than grouped (interleaving). Put each answer
  in a collapsed `> [!success]- Answer` callout with full steps. Verify every number in
  code.
- **Forgotten formulas:** one NEW memory aid of a kind that was never tried or scored
  worst, as shown in weak-points.md. If derivation was never tried, write a derivation.
  Add the formula's ID and LaTeX.
- **Forgotten flashcards:** rephrase each card's idea in a different way and connect it
  to something the student already knows.
- **Weak Feynman topics:** a 5-line outline of a complete explanation that covers every
  `must_cover` point, followed by the typical misconception and its correction.

## Feed the app
- Add 2-4 new `mcq` and 2-4 `recall` items per weak chapter to `_guide/bank/<ID>.json`.
  Continue that file's numbering (for example Q-C03-M09) and give each new item
  `"review": "R<n>"`. Follow `_system/app-content-guide.md`.
- For each forgotten formula, append the new aid to `memory.extra` (a list of strings) in
  `_guide/formulas/<ID>.json`. The app shows it as "Review aid".

## Finish
1. Run `python _system/tools/guide.py validate "Courses/<Course>"` and fix every ERROR.
2. Run `python _system/tools/guide.py review-pdf "Courses/<Course>"`. This writes
   `<Course> - Review R<n>.pdf`.
3. Run `python _system/tools/guide.py app "Courses/<Course>"` and
   `python _system/tools/guide.py hub` so both apps include the new items.
4. Run `python _system/tools/guide.py commit "Courses/<Course>" review R<n>`.
5. Report in 5 lines or fewer: the weak areas covered, the PDF path, the number of new
   app items, and what to practise first. Suggest redoing R<n>'s exercises once more
   2-3 days later without looking at the answers (successive relearning).
