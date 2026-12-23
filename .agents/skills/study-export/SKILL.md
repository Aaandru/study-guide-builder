---
name: study-export
description: Rebuilds a course's deliverables — the full study guide PDF (all chapters, tests, formula sheet, exam model) and the native desktop practice app (Study Hub + a launcher per course, backed by SQLite). Use when the student says "export", "make the PDF", "build the app", "rebuild", or "/study-export", or after editing units or JSON files by hand.
---

# /study-export: build the PDF and the native desktop practice app

1. Pick the course: the one the student named, otherwise ask.
2. Run `python _system/tools/guide.py export "Courses/<Course>"`. This does five steps:
   - validate: stops on errors. Fix them, then run export again. If it lists formulas with no
     simple breakdown and analogy, write them first (`_system/analogy-guide.md`), also for guides
     made before this rule.
   - cheatsheet: regenerates `cheatsheet.md` from `formulas.json`.
   - pdf: joins every finished item into `<Course> - Study Guide.md`, adds each chapter's
     "Formulas in simple words" from `_guide/analogies/` (PDF only, never the app), and prints
     `<Course> - Study Guide.pdf` with Edge or Chrome in headless mode. It reports the
     real page count. Hidden answers are moved to the end of each chapter, so the
     printed guide still works for active recall.
   - app: updates `_guide/app/` and makes the course's desktop launcher `<Course> - Practice App`
     (`.lnk` on Windows, `.app` on Mac, `.desktop` on Linux). If the desktop app is missing or older than
     its source, it is built first: `Study Hub.exe`, `Study Hub.app` or `Study Hub.desktop`. The first time
     this downloads its parts and takes 2-5 minutes, so **give the first export a 10 minute timeout**.
     Only if that fails (no internet, for example) you get a browser launcher `.html` and a `WARNING` with the
     reason: fix the reason, run `guide.py desktop-build`, then export again. Never leave a student on the
     browser version without saying so.
     It also writes `<Course> - Practice App (one file).html`, the same app in one file that
     opens on its own, offline.
   - hub: updates `_hub/` (`data.js`) so the Study Hub includes every built course.
   The app's interface always comes from `_system/app/` (`ui.js` and `ui.css`), built from
   three UI libraries: **Libraries.dev, Bencho and shadcn/ui** (all MIT). They are
   already built and work offline, so there is nothing to install.
   - Never write a course app by hand, and never restyle or replace the copy in `_guide/app/`.
   - If the student asks to change the interface, read `_system/ui/README.md`, use components
     from these three libraries only, edit `_system/ui/src/`, rebuild, then run `guide.py app`
     for every finished course. Keep the saved-progress format unchanged.
3. A guide a little over 100 pages is printed at 95-85% text size by itself, and the
   output says so: mention it in the report. If it is still over 100 pages, shorten the longest units (repeated theory
   first, never solved steps), then export again.
4. If no browser was found, tell the student to open `_guide/_build/pdf/print.html`
   and print it to PDF (Ctrl+P → Save as PDF). The output is the same.
5. Report: PDF path and page count, desktop app paths (`<Course> - Practice App` and
   Study Hub, with the endings export printed, backed by SQLite `_hub/study_guides.db`), the one-file app, and item counts (mcq,
   recall, feynman, formulas). If any chapter has fewer than 8 mcq or 6 recall cards,
   say which ones. Mention `python _system/tools/guide.py open "Courses/<Course>"`
   (launches the native desktop window straight into that course) and
   `python _system/tools/guide.py desktop-build` (installs or rebuilds the Study Hub).
