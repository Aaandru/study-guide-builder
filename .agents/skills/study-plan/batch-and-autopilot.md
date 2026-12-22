# /study-plan: batch mode, autopilot, and applying answers

## Batch mode (several courses in one run)

Use batch mode when the student asks you to plan several or all courses in one go, for
example inside an autonomous or goal mode (Antigravity `/goal`, `/teamwork`, or an
agent told to keep going until done). Do steps 1-7 of `SKILL.md` for each course (one
`course-planner` subagent per course; they may run in parallel), but do not stop at step 8:
- Leave `"approved": false`.
- Write that course's questions to `_guide/plan-questions.md`. Under each question,
  give your recommended answer and an empty `Answer:` line.
- Add a section for the course to `_review/PLANS.md` at the workspace root. Include
  the status table, the "Could not read" list and a link to its plan-questions file.
  Only one agent may write to this file. When several agents plan in parallel, each
  one writes only its own course's files and a coordinator builds `_review/PLANS.md`
  at the end.
- A course is finished when `guide.py validate` on it reports 0 errors.

## Autopilot (no human review)

Use autopilot when the student explicitly says "autopilot" or "don't ask me". In that
case, batch mode applies with these changes:
- Answer every question yourself with your recommended answer.
  - Order: follow file numbering and content.
  - Exam format: use the past exam or the syllabus if one exists. Otherwise use the
    default in `_system/templates/exam-model.md`.
  - Language: the language of the source files.
- Record each choice as one line in `_review/DECISIONS.md`:
  `<course> | question | what you chose | why`.
  Add a `[!warning]` line for any choice you were unsure about.
- Set `"approved": true` once `guide.py validate` reports 0 errors.
- Do not wait for the student. They read the decisions log afterwards.
- List files you could not read in DECISIONS.md, then carry on without them.

## Applying answers (after batch mode)

When the student asks you to apply their answers, do the following for each course.
Read `_guide/plan-questions.md`. An empty `Answer:` line accepts your recommendation.
Update `plan.json` to match the answers, then run `guide.py validate`. Set
`"approved": true` only when the student has written "APPROVED" at the bottom of that
course's plan-questions file.
