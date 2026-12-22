---
name: study-schedule
description: Builds a day-by-day study plan across all courses around the student's exam dates and daily study time. Each day mixes new chapters, a daily app review, checkpoint tests, a timed mock exam and a final review. Exports the plan as Markdown and as a calendar file (.ics). Use when the student says "schedule", "study plan", "plan my exam session", "exam dates", "calendar" or "/study-schedule".
---

# /study-schedule: a study plan around your exam dates

1. **Collect the settings.** If `planner/exams.json` exists, show its content and ask
   what changed. Otherwise ask in ONE message (offering the defaults in brackets):
   - each course's exam date and time (course names must match the folders in `Courses/`);
   - the start date [tomorrow];
   - minutes per day [180], plus any different weekend amounts;
   - days off;
   - the usual start time [10:00];
   - chapters already studied, if any.
2. **Write `planner/exams.json`** in the format of `planner/exams.example.json`. Leave
   `minutes_per_page` (12) and `review_minutes` (30) as they are unless the student asks.
   Dates are `YYYY-MM-DD` (`10.01.2027`, day first, also works) and times `HH:MM`.
   Use `completed` for chapters already studied: `{"Finance": ["C01", "S01"]}`.
3. Run `python _system/tools/guide.py schedule`. It writes:
   - `planner/study-plan.md`: a day-by-day plan;
   - `planner/study-plan.ics`: calendar events;
   - `planner/study-plan.json`: the plan shown on the Study Hub's Today screen.
   Each course's mock exam and final review are placed first, then the chapters. Past days
   and exam hours stay free.
4. If it prints WARNINGs (not enough time before an exam), explain the shortfall in one
   line per course and offer three fixes: start earlier, add minutes, or mark chapters
   as known. Apply the one the student chooses and run the command again.
5. Run `python _system/tools/guide.py hub` so the Study Hub shows today's plan and the
   exam countdowns.
6. Nothing to commit: `planner/` holds personal exam dates, so `.gitignore` keeps it out
   of Git.
7. Show the first 3 days of the plan and the exam table. Tell the student how to import
   the calendar file:
   - Google Calendar: Settings → Import & export → Import;
   - Outlook: File → Open & Export → Import/Export;
   - iPhone: open the .ics file from Files or Mail → Add all.

   Mention that re-running the schedule after changes and re-importing the file creates
   duplicate events, unless they first delete the old imported events (or import into a
   separate "Study plan" calendar they can delete).
