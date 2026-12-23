---
name: study-plan
description: Plans a study guide for ONE course folder. Takes stock of the lecture and seminar files, sets the reading order, pairs lectures with seminars, splits the 100-page budget, schedules checkpoint tests and asks the student to approve. Use when the student says "plan", "start a course", "new course" or names a course folder that has no _guide/plan.json yet.
---

# /study-plan: plan one course

## Goal
Produce `Courses/<Course>/_guide/plan.json` and a short readable summary, then STOP and
wait for the student to approve. You write no study content in this step.

**Who does the work:** you do steps 1 and 8. Give steps 2 to 7 to the `course-planner`
subagent, with the course folder and anything the student said about order, exam or
language (no subagents: do them yourself; see "Team" in `AGENTS.md`). Then ask the student
its questions in step 8, and make small changes to `plan.json` yourself.

## Steps

1. **Pick the course.** Use the course the student named. (Students can also create a
   course folder and drop lecture/seminar files directly from inside `Study Hub.exe` via
   **+ New Course & Upload Materials**.) If none was named, list the
   folders in `Courses/` that have no `_guide/plan.json`, ask which one to plan, and stop.
   If `plan.json` already exists, show the current plan and ask before replacing it.

2. **Take stock of every file** in the course folder, `_guide/` excepted. First run
   `python _system/tools/guide.py extract "Courses/<Course>"`. It converts every PDF,
   `.pptx`, `.docx`, `.xlsx`, and `.xls` (plus `.md`/`.txt`) to page-numbered text in `_guide/_text/`, once, and prints each file's pages, its token
   size and a suggested page budget for the whole course. If it says pypdf is missing, run `pip install pypdf` and run it again.
   **Videos:** `extract` also reads recordings in the folder (`.mp4`, `.mkv`, `.mp3`…) and the links in
   the course's `videos.txt`. When the student gives a link, add it with
   `python _system/tools/guide.py add-video "Courses/<Course>" <link> [title]`, then run `extract`. It
   writes what is said, with times, and saves a picture of each slide or board. The
   first time, it installs what it needs by itself. A recording without captions can take as long as the recording itself: tell the student, run
   `extract` in the background, and if it is cut off run it again (it goes on where it stopped).
   Then,
   for each file, record the name, its type (lecture, seminar, past exam or model,
   syllabus, other), its number if it has one, and its pages. Confirm the type and topic
   by reading only the first page or two of its text in `_guide/_text/`. Do not trust
   the filename alone, and do not read whole lectures at this stage (step 6 names the
   few files to read in full).
   - Use the token sizes from extract when you split the page budget in step 5:
     bigger sources usually need more pages.
   - Signals for lectures: "Lecture", "L1", "Chapter", "Slides", or the same in the course's language.
   - Signals for seminars: "Seminar", "S1", "Tutorial", "Exercises", "Problem set", "Lab".
   - Signals for the exam: "Exam", "Past paper", "Model", "Test", "Syllabus".
   - A video is a lecture or seminar like any other file. If it covers the same topic as a slide
     file, put both in the same item's `sources`. In `sources`, write a link exactly as extract
     lists it: `<title> (video link)`.
   - A video behind a login (Moodle, Teams, Zoom) can't be opened from its link: ask the student to
     download the recording, if they are allowed to, and put it in the course folder.
   - A file you cannot read (a scan without text, `.ppt`, `.doc`): list it under
     "Could not read" and ask the student to export it as a PDF.

3. **Set the order.** Lecture 1, then Seminar 1, then Lecture 2, then Seminar 2, and so
   on. Use a different pairing when a seminar clearly practises an earlier lecture's
   topic, and say why. Unpaired files keep their own place in the chronological order.

4. **Schedule checkpoint tests.** Put a test after each block of 4 to 6 items, ending at
   a natural topic boundary: none for 3 lectures/seminars or fewer, 1 for up to 6, then
   one per block, at most 5. Each test covers the block it closes, plus 20-30% of its
   questions from earlier blocks (spaced, mixed retrieval).

5. **Split the page budget.** Start from extract's suggested budget: it scales with the
   material, so a big course gets 90-95 pages and a single lecture gets 10-15. Never
   pad a small course to fill pages. The total must be 95 pages or fewer, which leaves
   room under the 100-page limit.
   - Cheatsheet: 2 pages for a small course, 4-6 for a full one.
   - Exam model with solutions: 3 pages for a small course, 5-8 for a full one, plus
     about 1 page for the "Exam traps" list that guide.py prints before it.
   - Each test with its answer key: 2-4 pages, plus about 1 page for the formula sheet
     that is printed automatically before it.
   - The remaining pages go to lectures and seminars in proportion to how dense their
     sources are, with at least 3 pages each: a chapter with solved exercises, prompts and
     answers does not fit in less. If that breaks the 95-page total, merge short, related files
     into one item. A seminar full of exercises usually earns more pages than its lecture.

6. **Find the exam format and what the exam actually asks.** Use a past exam, an exam
   model or the syllabus if one exists. Otherwise leave `exam_format` empty and ask the
   student in step 8. If there are past exams, assignments or seminar problem sets, read
   those in full and list in `exam_focus` (plan.json) the 5-15 topics or problem types they test,
   each as `"<topic> (<file>)"`. Give the chapters that teach them more pages. Past
   exams show what is examined far better than the lecture's own emphasis.

7. **Write `plan.json`** following `_system/schemas/plan.schema.json`. Item IDs are
   `C01`, `S01`, `T1`, `CHEATSHEET`, `EXAM`. Outputs go in `units/`, `tests/`,
   `cheatsheet.md` and `exam_model.md`. Every item starts with status `"pending"`.
   CHEATSHEET and EXAM come last. Then run:
   `python _system/tools/guide.py status "Courses/<Course>"`
   and fix anything it reports.

8. **Show the plan and stop.** Show the status table, the "Could not read" list and at
   most 4 questions, for example:
   - Is this order right?
   - What is the exam format (duration, theory/problem split, is a formula sheet
     allowed)?
   - Which language should the guide use? (The default is the language of the sources.)
   - Are any topics weak spots that deserve extra pages?

   End with: "Reply 'approved' (or tell me what to change). Then run /study-next to go
   chapter by chapter, or /study-all to write every chapter in one run."
   When the student approves, set `"approved": true` in `plan.json` and save a checkpoint:
   `python _system/tools/guide.py commit "Courses/<Course>" plan approved`.

## Batch mode & autopilot
Only when planning several courses at once, running in autopilot ("autopilot" / "don't ask me"),
or applying batch answers, read `.agents/skills/study-plan/batch-and-autopilot.md` and follow it.
