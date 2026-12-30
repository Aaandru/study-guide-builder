# Changes

## 2.0: every step explained, and no page limit
After updating, run `python _system/tools/guide.py desktop-build`, then export each course again. Guides you already have keep
their text: the new export shows their formulas in colour, and only new or rewritten chapters get the longer solutions.
- **The PDF has no page limit any more.** Every exercise is explained, so a full semester often takes 200-400 pages. For a shorter
  guide, set `page_limit` in the course's `plan.json`.
- **Every step is explained.** Exercises, examples, hidden answers, tests and exam solutions say what each step does and why, then
  show the formula, the same formula with the numbers, and the result. The rules are in `_system/worked-steps.md`.
- **Formulas instead of codes.** The PDF and the app no longer print codes such as F-C04-01. The formula itself is shown in a
  coloured box, each letter in its own colour with its meaning, and it comes back in every exercise that uses it.
- **Fixed colours** for given, find, method, steps, answer, check, why and mistakes, in the PDF and in the app.
- **The app explains every answer** in steps, right or wrong. When a drill draws new numbers, the steps use those numbers. "Remind me
  of the formula" shows the formula before you answer.
- `validate` works out the printed calculations again and lists the ones to look at. It never runs them as code.
- The sample course is rewritten in the new style.

## 1.9: security fixes
After updating, run `python _system/tools/guide.py desktop-build`, then export each course again so its app and PDF get the fixes.
- **Linking a browser copy starts in Study Hub.** A page can ask only in the 3 minutes after you press "Link a browser copy" in
  Settings, once each time. Before, a web site could make Study Hub show requests. Existing links go on working. If you have
  never linked a copy, Study Hub no longer listens for them at all.
- **Other programs on the computer** can no longer open Study Hub's page or read its data without the window's own secret address.
- **`guide.py serve`** gives out only the built apps, never your course files, the database or a list of files.
- **Course texts and AI answers are cleaned** before the app, the PDF or the check shows them: scripts, unsafe links, drawings in
  raw HTML and styles are taken out, and a picture from the internet becomes a link. The app and the one-file version also carry
  a rule for the browser that lets only their own scripts run.
- **The AI key** is encrypted by the system in the desktop app, and one saved by an older version is moved there. Browser copies
  forget it with the tab unless you ask them to keep it.
- **Formulas of the drills** are worked out by the kit's own calculator, in Python and in the app, and never run as code. The app now
  rounds the way `validate` does.
- **Video links** that lead into your computer or home network are refused, also when a public page points there. The parts that
  read videos have tested versions, except yt-dlp, which has to follow the video sites.
- A course named "." no longer stands for the whole `Courses` folder, and a line break in a course's name can't add to its Linux launcher.

## 1.8: the kit learns from videos
- Put a recording in the course folder, or give the agent a video link (YouTube, a playlist and most public video sites;
  `guide.py add-video`, or a text file with "video" in its name in the course folder). `extract` turns it into text with times and a picture of
  each slide or board, and the guide cites the minute. YouTube citations open the video there.
- Captions are used when there are any. Otherwise the speech is written down on your own computer; a run that is cut off
  goes on where it stopped, and when the internet drops it waits for it.
- `coverage` lists the parts of a video no chapter cites, and `validate` finds times past its end.
- The parts that read videos install themselves inside the kit's folder the first time a course has a video.

## 1.7: every app is linked to the Study Hub
- An open Study Hub window follows the other windows: what you answer in a course's app shows there within a few seconds.
- A practice app opened in the browser (the one-file version) can send its progress to Study Hub. Press "Link to Study Hub"
  there and "Allow" in Study Hub, once per browser. It covers all courses, works both ways, and brings the levels and the pet along.
- With Study Hub closed, answers stay in the browser and are sent the next time both are open. Nothing is counted twice.
- An import or a reset in a linked copy changes Study Hub too, so it needs Study Hub open. It can be undone in Settings.
- The link works only on the same computer. Web sites can't use it, and an AI key is never sent over it.

## 1.6.2: pet purchases with two windows open
- Two open windows no longer overwrite each other's pet purchases: both items are kept and every seed is charged once.
- What the pet wears and how full it is still follow the window used last.

## 1.6.1: fixes from stress-testing the levels and the pet
- Leaving a level after an answer and coming back no longer asks the same question again (a score could pass 100%).
- Double clicks and a held Enter key no longer skip the explanation, or put a hat on and take it off again.
- Damaged settings or progress no longer leave the app blank: only the damaged part starts from its default.
- The first points of a new student no longer show a "Level 1" message. Two level-ups in a row name every new pet.
- "Continue" skips flashcards when today's new cards are used up. After a reset, a half-finished level starts again.
- From the fourth timed test of a day on, a test gives 5 bonus XP, so tiny tests are no shortcut.
- A computer clock that was set back no longer overfeeds the pet. The pages fit very small phones.

## 1.6: the desktop app installs itself on every computer
- Windows, Mac and Linux now all get the desktop app, not the browser version. `guide.py desktop-build`, or the first export,
  installs what it needs inside the kit's folder and builds `Study Hub.exe`, `Study Hub.app` or, on Linux, an app menu entry.
- Every course gets a launcher that opens the app on that course. The browser version is only used when the app can't be
  built, and the reason is shown.
- Fixed: on Windows, a course with a letter such as ț, ł or 中 in its name got no shortcut.

## 1.5: levels, a streak and a study pet
- New "Levels" page: every chapter is a path of short levels (read, warm-up, practice, formulas, cards, explain it) with a
  crown test at the end. Only the content the course has makes levels, and nothing you could open before is locked.
- XP, a study level, a daily goal, three daily quests, a streak with streak freezes, and 12 badges. Answering the same
  question again on the same day gives little or no XP, so clicking through doesn't pay.
- A study pet: a hamster first; an owl, a cat, an axolotl and a dragon join at higher levels. Studying earns seeds for
  food, hats and room things. The pet never gets sick or leaves when you are away.
- Progress made before this version counts: days, XP and streak are worked out from the saved answers.
- Switch it all off in Settings → "Levels, streak and pet". Studying and scores are the same with or without it.
- New app icon. Rebuild `Study Hub.exe` once (`guide.py desktop-build`) to get it.
- Fixed: Study Hub.exe did not load its saved settings when it started.

## 1.4.3: the AI checks every Feynman point
- With an AI key, "Check my explanation" marks each key point covered, partly or missing, with a comment, and lists
  wrong statements and one next step. The app works out the score from those marks.
- If the AI can't be reached or its reply can't be read, the reason is shown, nothing is saved (before: 0%), and you
  can tick the points yourself.
- New default models: `gemini-3.8-flash`, `gpt-6-luna`, `claude-haiku-5-5`. The old Gemini one is closed to new users
  and the old OpenAI one stops on 14 January 2027. A model name you typed yourself is kept.

## 1.4.2: whole fractions and undo points that are always saved
- The tops of displayed fractions are no longer slightly cut off in the PDF. Run export again to fix older guides.
- A chapter gets its undo point even when Git has no name set. If one can't be saved, `finish` and `commit` say so.

## 1.4.1: setup steps that work on a clean computer
- The kit needs Python 3.10 or newer. The README said 3.8, but older versions stop with an error.
- The README has setup steps for Ubuntu, Debian and Mac, where `python` or `pip install` often fails. Git ignores the
  `.venv/` folder they create.

## 1.4: formulas in simple words
- The study guide PDF has a "Formulas in simple words" section in each chapter that introduces formulas: a plain breakdown
  and an everyday analogy for each one. The practice app does not show them.
- They are written with each chapter in `_guide/analogies/<ID>.json`; the rules are in `_system/analogy-guide.md`.
  `validate` lists formulas that have none, so older guides can be completed too.

## 1.3: fixes from a stress test

### Practice app and Study Hub
- Two open windows no longer overwrite each other's progress: every answer is merged, not replaced.
- Importing a wrong file is refused, an import can be undone, and the desktop app keeps backups.
- A running test survives a reload. Numbers such as `550,000`, `1.234,56` or `12%` are read correctly.
- Study Hub no longer opens with a blank page now and then on Windows.
- Drills with fresh numbers no longer show the old numbers in their text.
- Rebuild `Study Hub.exe` once (`guide.py desktop-build`) to get its part of the fixes. An older .exe still works.

### Study guide PDF
- Wide formulas are made smaller instead of being cut off at the edge. Questions with a formula in their title are
  shown whole. Long tables continue on the next page.
- A guide a little over 100 pages is printed at 95-85% text size.

### guide.py
- `extract` reads equations in Word and PowerPoint files, and no longer drops short lines such as `4712 = 442`.
- `validate` draws every formula and text the way the PDF and app do, and reports what would look broken. It also finds
  cited pages that don't exist and drills whose text repeats a changing number.
- `finish` refuses missing chapters and chapters over budget (`--over` accepts one on purpose).
- `schedule` puts the mock exam and final review first, never plans over an exam or past 23:00, and explains bad dates.
- `weak` works with progress from Study Hub and from exported files. `judge` keeps a record of checked chapters.

## 1.2: English by default
- The sample course, the templates and the examples are now in English. Guides are still written in your files' language.

## 1.1: the kit picks its own agents
- Every study skill starts the right agent for each job, each on a model that suits it. You only type the command.
  New agents: `course-planner`, `guide-auditor` and `review-writer`. `/study-next` now uses `chapter-writer` too.
- `_system/agent-team.json` says which model each agent uses in Claude Code, Codex and Antigravity. `sync-agents` applies
  it and now also writes `.codex/agents/`.
- In Claude Code, Sonnet writes the app questions and Haiku checks them, so the check is done by a different model.
- If a model or agents are missing, the kit moves to the next model down, or does the job in the main chat.
- `guide.py next "<course>" <ID>` returns the item you name, so two agents can work at once.

## 1.0: first public version
- Study guide, practice app and Study Hub builder for any AI agent that reads `AGENTS.md`.
- Save points for your guides live in a separate local repository inside `Courses/`.
- A leak check keeps course files, progress and keys out of this repository.
