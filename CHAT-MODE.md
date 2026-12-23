# Using the kit in a chat app (ChatGPT, Claude.ai, Gemini)

Chat apps can't see the folders on your computer. There are two ways to use the kit with
them anyway.

## A. Chats that can run code (best option)

This works in ChatGPT and Claude.ai when the assistant can run Python and handle uploaded
files (ChatGPT's data analysis, Claude's code execution and file creation). It also works
in the Gemini app when code execution is on.

**Start a course.** Upload the kit (on GitHub: Code → Download ZIP, saved as
`Study Guides kit.zip`) and your course files (or a zip of the
course folder), then paste:

```
I uploaded "Study Guides kit.zip" and the files of my course Finance.
1. Unzip the kit in your working directory and put my course files in
   "Study Guides/Courses/Finance/".
2. Read "Study Guides/AGENTS.md" and treat it as your standing rules for this whole chat.
   Run the helper as: python "Study Guides/_system/tools/guide.py" <command> "Study Guides/Courses/Finance"
3. Follow "Study Guides/.agents/skills/study-plan/SKILL.md" and stop for my approval.
After that: when I write "next", follow study-next (one chapter per reply); when I write
"all", follow study-all. You have no subagents here, so write the app content yourself,
from the finished chapter.
After EVERY chapter, zip "Study Guides/Courses/Finance/_guide" and give me the download link,
because your sandbox can be reset.
```

**Continue in a new chat** (sandboxes are wiped after a while, and long chats get slow).
Upload the kit plus your latest `_guide.zip`, then paste:

```
Unzip "Study Guides kit.zip", then unzip my _guide.zip into "Study Guides/Courses/Finance/_guide".
Re-upload note: my course files are attached too; put them in "Study Guides/Courses/Finance/".
Read AGENTS.md, run guide.py status, and continue with study-next.
```

**At the end**, ask for `guide.py export` and the zip of `_guide`. Chat sandboxes usually
have no Chrome or Edge, so the PDF step leaves `_guide/_build/pdf/print.html`. On your
computer, open that file and press Ctrl+P → Save as PDF. Or run
`python _system/tools/guide.py export "Courses/Finance"` locally, which prints the PDF
directly. The app in `_guide/app/` works as it is: double-click `index.html` in it. For the
desktop app, run `python _system/tools/guide.py app "Courses/Finance"` in the kit on your own computer.

**Review, plan and hub in a chat.**
- *Targeted review:* upload your exported `progress - Finance.json` with the kit and
  `_guide.zip`, and ask: *"Put the progress file in Courses/Finance/_guide/progress/, then
  follow .agents/skills/study-review/SKILL.md."*
- *Study plan:* `/study-schedule` needs no course files, so any code-running chat can do
  it. Give it your exam dates and download `planner/study-plan.ics`.
- *Videos:* run `guide.py extract` on your own computer, because chats usually can't open video links or listen to
  recordings. Then upload `_guide.zip`, which holds the text and the pictures.
- *Study Hub:* build it on your own computer with `python _system/tools/guide.py hub`,
  because it combines all your courses.
- *Save points (Git):* use them only on your computer. In a chat, the `_guide.zip` you
  download is your save point.

## B. Chats without code execution

The AI writes the content and you run the helper on your own computer.

1. On your PC, put the course in `Courses/Finance/` and run
   `python _system/tools/guide.py extract "Courses/Finance"`.
2. In the chat, upload `AGENTS.md`, `_system/templates/course-unit.md`,
   `_system/templates/seminar-unit.md`, `_system/app-content-guide.md` and
   `_system/analogy-guide.md`, then the PDF
   for ONE lecture or seminar. Ask:

```
Follow AGENTS.md. Write chapter C01 from the attached lecture using course-unit.md.
Then give me, as four separate code blocks:
(1) the chapter Markdown for units/C01-<short-name>.md,
(2) formulas/C01.json as {"unit": "C01", "formulas": [...]},
(3) bank/C01.json as {"unit": "C01", "items": [...]} following app-content-guide.md,
(4) analogies/C01.json following analogy-guide.md.
```

3. Save the four blocks into `Courses/Finance/_guide/` under those names. Then run
   `python _system/tools/guide.py validate "Courses/Finance"` and paste any errors back into
   the chat for fixing.
4. Repeat for each lecture and seminar, with one chat per chapter to keep them short.
   For a test or the exam, run `python _system/tools/guide.py digest "Courses/Finance" C01 S01 …`
   (or `all` for the exam) and upload `_guide/_build/digest.md` instead of the PDFs or chapters.
5. Finish with `python _system/tools/guide.py export "Courses/Finance"`.

For step 3 you also need a `plan.json`. Ask the chat for it first ("Follow study-plan
and give me plan.json"), or copy and edit the one in `_system/example/`.
