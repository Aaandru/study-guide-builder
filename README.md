# Study Guide Builder

![Study Guide Builder: your lecture files in, a study guide and a practice app out](docs/images/cover.png)

> **Keep course files out of this repository.** Slides, textbooks, exams, and the guides made from them belong to your
> professors and publishers. Everything in `Courses/` stays on your computer: Git ignores it, and a
> [leak check](CONTRIBUTING.md#the-leak-check) blocks it if it slips through.

This workspace turns your lecture and seminar files, recordings and video links into three things for each course
(Finance, Statistics and so on):

1. **A study guide PDF** as long as the course needs: a full semester often takes more than 100 pages, and there is no
   limit unless you [set one](#how-long-a-guide-gets). It contains every lecture and seminar as a chapter. Every exercise is solved
   step by step: what the step does, why, the formula, the numbers and the result. Every formula is shown in colour, with its
   letters explained, and in simple words with an everyday analogy. There are also checkpoint tests (each with a formula sheet
   for its chapters printed just before it), a full formula sheet and a mock exam. Answers are printed at the end of each chapter, so you can test yourself first.
2. **A practice app** that opens in your browser and works offline:
   - **Feynman mode:** an AI student asks you questions, you explain as the professor,
     and you get graded.
   - **Multiple-choice tests:** each question comes with an AI-written worked solution.
   - **Active recall:** flashcards scheduled with spaced repetition.
   - **Levels and a pet:** a level path, a daily streak and a hamster that eats what you earn by studying.
   - **Formula memory:** each formula has several memory aids, and the app learns which
     kind works for you.
3. **The chapters as Markdown** for Obsidian, which you can edit.

## What it looks like

**The study guide PDF:** the formulas of a chapter, an exercise solved step by step, a seminar, and the answers at the end.

![Four pages of a study guide PDF: formulas in colour, a worked example with a box for each step, a solved seminar and a test's answers](docs/images/pdf.png)

**The practice app,** on a computer and at phone size, in light and dark.

![The practice app's dashboard with a hamster, a streak and a readiness score, and a solved question at phone size](docs/images/app.png)

**Levels and the study pet:** a path of short levels for every chapter, a daily streak, and a hamster to look after.

![The level path of a chapter with a hamster next to the next level, and the pet page at phone size](docs/images/levels.png)

| | |
|---|---|
| **Read a chapter and practise it** ![Study Track page with the chapter list and notes](docs/images/chapters.png) | **Timed tests** ![A timed test question with four options](docs/images/test.png) |
| **Flashcards with spaced repetition** ![A flashcard with its answer shown](docs/images/flashcards.png) | **Formulas with memory aids** ![The page of one formula](docs/images/formulas.png) |

The pictures show the sample course that comes with the kit, with example progress. No real course is in them.

## How to download

1. At the top of this GitHub page, click the green **Code** button, then **Download ZIP**.
2. Unzip it (on Windows: right-click the file, then **Extract All**) and move the folder to where you keep your study material.
3. Install [Python](https://www.python.org/downloads/) 3.10 or newer if you don't have it. On Windows, tick **Add Python to PATH** in the installer.
4. Open a terminal in the unzipped folder and run these two lines, one at a time:
   ```
   python -m pip install pypdf
   python _system/tools/guide.py desktop-build
   ```
   The second one builds the **Study Hub** app. It takes 2-5 minutes and needs the internet.
5. Open the folder in your AI agent (Claude Code, Codex, Cursor and others) and [add your first course](#add-a-course).

On a Mac or Linux, or if a step doesn't work, see the [full setup](#one-time-setup).

## Which AI agents it works with

It works with any AI agent that can read a project folder, and with chat apps:

| Agent | Rules file it reads | Skills it uses | How to run a step | Its own agents, models picked for you |
|---|---|---|---|---|
| **Claude Code** | `CLAUDE.md` (imports `AGENTS.md`) | `.claude/skills/` (pointers to `.agents/skills/`) | `/study-next` | yes: `.claude/agents/`, Opus, Sonnet and Haiku |
| **Codex** (CLI, IDE, ChatGPT desktop app) | `AGENTS.md` | `.agents/skills/` | pick it in the skill list (`$study-next`) or ask "run study-next" | yes: `.codex/agents/`, your model with more or less reasoning |
| **Antigravity** (app, IDE, `agy` CLI) | `AGENTS.md` | `.agents/skills/` | `/study-next` | yes: `.agents/agents/`, Pro and Flash |
| **Cursor** | `AGENTS.md` | `.agents/skills/` | type `/` and pick it, or ask by name | it reads `.claude/agents/`; which model it uses is up to Cursor |
| **GitHub Copilot** (VS Code agent mode, CLI) | `AGENTS.md` | `.agents/skills/` | type `/` and pick it, or ask by name | does the work itself |
| **ChatGPT, Claude.ai or Gemini in the browser** | see [CHAT-MODE.md](CHAT-MODE.md) | | | |

There is one source of truth: `AGENTS.md` and `.agents/`. The Claude Code files are
generated from them, and so are the Codex agents in `.codex/agents/`. If you edit a skill,
run `python _system/tools/guide.py sync-agents` to refresh them.

### The agents choose themselves

You only type the command. The kit starts the right agent for each job, on a model that
suits it:

| Job | Agent | Claude Code | Antigravity | Codex reasoning |
|---|---|---|---|---|
| Plan the course | `course-planner` | Opus, high effort | Pro | high |
| Write each chapter, test and exam | `chapter-writer` | Opus, high effort | Pro | high |
| Write the app's questions | `app-content-writer` | Sonnet, medium effort | Flash | medium |
| Answer them without the key | `question-checker` | Haiku | Flash | low |
| Audit the finished guide | `guide-auditor` | Opus, high effort | Pro | high |
| Write a targeted review | `review-writer` | Opus, high effort | Pro | high |

If your plan or tool lacks a model, the kit moves to the next one down, then to the model of
your chat. Without agents, the chat does every job itself and skips only the blind check.
To change a model (for example, to use less of your quota), edit `_system/agent-team.json`
and run `python _system/tools/guide.py sync-agents`.

## One-time setup

1. Get the kit: **Code → Download ZIP** on GitHub, or `git clone` if you want to help improve it. Put it where you
   keep your study material.
2. If you downloaded the ZIP, open a terminal in the folder and run `git init`. Antigravity only recognises a folder
   as a workspace if it is a Git repository. Other agents don't need it.
3. Check that Python works: `python --version` (on Windows also `py --version`, on Mac and Linux `python3 --version`).
   You need **Python 3.10 or newer**; older versions stop with an error. The Python that comes with a Mac is often 3.9,
   so get a newer one from [python.org](https://www.python.org/downloads/) if needed.
   Then install the PDF text reader once:

   **Windows:**
   ```
   pip install pypdf
   ```
   **Ubuntu, Debian and Mac.** These often have no `python` command, or refuse `pip install` with
   `externally-managed-environment`. A virtual environment solves both. In the kit's folder:
   ```
   sudo apt install python3-venv git fonts-noto-color-emoji fonts-dejavu-core   # Ubuntu and Debian only
   python3 -m venv .venv
   source .venv/bin/activate
   pip install pypdf
   ```
   Run `source .venv/bin/activate` again in each new terminal, before you start your agent from it.
   The two fonts print the ⭐ and ✓ marks in the PDF; without them they come out as empty boxes or disappear.

   Optionally, also run `pip install pymupdf`. It saves image-only slides as pictures the
   agent can look at, and works better than the fallbacks.
4. The PDF is printed with **Microsoft Edge** (built into Windows), Google Chrome or Chromium. On a Mac or Linux,
   install one of them. Without one you still get the app, and can print the PDF by hand.
5. Install the app once. In the kit's folder:
   ```
   python _system/tools/guide.py desktop-build
   ```
   It takes 2-5 minutes, needs the internet, and puts everything inside this folder (about 100 MB on Windows and Mac).
   You get `Study Hub.exe` on Windows, `Study Hub.app` on a Mac, or Study Hub in the app menu on Linux (there it needs
   Chrome, Edge or Chromium). If you skip this, the first export does it.
6. Open the folder in your agent: Claude Code (`claude` in that folder), Codex (`codex`),
   Antigravity, Cursor or VS Code with Copilot. Type `/` (or `$` in Codex) and check that `/study-plan`, `/study-next`,
   `/study-all`, `/study-export` and `/study-check` appear. If they don't, run
   `/skills reload`.

## Add a course

```
Courses/
  Finance/                     <- one folder per course
    Lecture 1.pdf
    Seminar 1.pdf
    Lecture 2.pdf
    ...
    Exam 2025.pdf           <- optional, but it makes the mock exam match the real one
```

PDFs work best, though `guide.py extract` also reads `.pptx`, `.docx`, `.xlsx` and `.xls` directly, equations included (export older `.ppt` and `.doc` files to PDF first). The agent writes only
into `Courses/<course>/_guide/` and never changes your files.

### Videos

Lectures on video work too, as files or as links:

- **Files:** put the recording (`.mp4`, `.mkv`, `.webm`, `.mov`, `.mp3`, `.m4a`…) in the course folder. If you have its
  captions (`.srt` or `.vtt`) under the same name, they are used.
- **Links:** give the agent the link, or put it in a text file with "video" in its name (such as `videos.txt`) in the course folder, one link on each line, with a title
  after it if you like. YouTube videos and playlists work, and so do most other public video sites.

`extract` writes down what is said, with times, and saves a picture of each slide or board. The guide then cites the minute,
and for YouTube the citation opens the video there. Captions are used when the video has them. Without captions, the speech
is written down on your own computer, for free: this can take as long as the video itself, and it can be stopped and
continued. Names and formulas can be misheard, so the agent checks them against the pictures.

The first time, `extract` installs what it needs inside the kit's folder (about 500 MB, once). The speech model, up to
about 1.6 GB, is downloaded when it's first needed. Video links need Python 3.11 or newer. A video behind a login (Moodle, Teams, Zoom) can't be opened from its
link: download the recording and put it in the folder. Only use videos you are allowed to download.

## Two ways to build a guide

First run `/study-plan Finance` (once per course). The agent lists the files, proposes the
order (Lecture 1 → Seminar 1 → Lecture 2 …), estimates the pages, and asks you up to 4
questions. Reply `approved`.

| | Step by step | All at once |
|---|---|---|
| Command | `/study-next` | `/study-all Finance` (or `/study-all all courses`) |
| What it does | Writes ONE chapter (one lecture or one seminar), then stops so you can read it | Writes every chapter without stopping |
| When to use | Your first course, or when you want to follow each chapter | Once you trust the output |
| At the end | The PDF and the app are built automatically after the last chapter | The same |

For a very long run, wrap it in goal mode so the agent doesn't stop early:

```
/goal Run /study-all Finance. Done when guide.py status shows every item done and
guide.py export finishes with 0 errors.
```

To rebuild the PDF and the app after you edit something, run `/study-export Finance`.

## What you get (in `Courses/<course>/_guide/`)

| File | What it is |
|---|---|
| `Finance - Study Guide.pdf` | The full guide: cover, every chapter, before each test a formula sheet for the chapters it covers, the test itself, the full formula sheet, the exam model |
| `Finance - Practice App` | Double-click it to open the app on this course |
| `Finance - Practice App (one file).html` | The same app in one file, for a phone or to open without installing anything |
| `units/`, `tests/`, `exam_model.md`, `cheatsheet.md` | The chapters as Markdown, for Obsidian |
| `formulas/C01.json`, `bank/C01.json` … | Per-chapter data behind the app and the formula sheets (merged into `formulas.json` and `question_bank.json`, which you shouldn't edit) |
| `analogies/C01.json` … | A simple breakdown and an everyday analogy for every formula, printed in the PDF only |
| `_text/` | The text cache of your files and videos (`_text/img/` holds images of image-only or garbled pages, and the slides and boards shown in videos) |
| `review/R1.md`, `<Course> - Review R1.pdf` | Targeted reviews from `/study-review` |
| `usage.md` | Estimated tokens per chapter |

## The practice app

- **Dashboard:** Dashboard with a **Readiness Score**
  (30% chapters read · 45% practice mastered · 25% test accuracy), 5-card KPI strip,
  **Target Exam Date & Daily Study Planner** (deterministic workload & min/day target),
  **Unit Mastery** bars with weakest-focus actions, and a **Recent Timed Test Trend** chart.
- **Study Track:** sidebar chapter list + built-in **Chapter Notes & Worked Examples**
  reader (with collapsible callouts for hidden answers) side-by-side with the unit's full
  filterable practice bank (MCQs + randomized numeric drills + Socratic AI hints).
- **Timed Test Arena:** 4 session modes (**Quick Sprint**, **Calculation Sprint**,
  **Mixed Mock**, **Custom Drill**), difficulty/type/chapter filters, one-question-at-a-time
  runner with sticky countdown timer, question navigator pills, keyboard shortcuts (`1–4` /
  `A–D`, `Enter`, `Alt+←/→`), optional **Cover choices first** mode, test history table,
  and full question-by-question walkthroughs + **Retry missed (Relearn)**.
  Tick "I'm sure" on answers you're confident about: confident errors are flagged first.
- **Worked solutions:** after an answer, right or wrong, you see the formula in colour and every step with its reason. When a
  drill draws new numbers, the steps use those numbers. **Remind me of the formula** shows it before you answer.
- **Feynman:** an AI student asks a question, and you explain without notes. Without a
  key, you check your explanation against the key points and the student's typical
  misconceptions. With a key (below), the AI checks every key point for you (covered,
  partly or missing, each with a comment), lists what you said wrong and gives one next
  step. You can also keep talking to the student, who argues back and slips in a
  misconception to see if you catch it. If the AI can't be reached, nothing is saved and
  you can tick the points yourself.
- **Levels, streak and pet:** each chapter is a path of short levels with a crown test at the end. You get XP, daily
  quests, a streak, badges, and a hamster to feed and dress; other pets join at higher levels. You can jump to any level,
  and switch all of it off in Settings.
- **Active recall:** flashcards, including one "write the formula" card per formula.
  Rate each card Again, Hard, Good or Easy. The **FSRS-6** scheduler (the algorithm Anki
  25.07+ uses, with same-day review tuning) picks the next review, and each button shows the gap it will set (for example
  "Good · 4d"). You can set your target retention in Settings. Reviews are never scheduled
  after your exam date, intervals get a small random spread so cards don't pile up on one
  day, and a card you keep forgetting (4+ lapses) tells you to change how you learn it.
- **Exam-day readiness:** Today and the Study Hub show your predicted recall on exam day
  (the FSRS forgetting curve of every card, with unstarted cards counted as 0%), and how
  often you were right when you ticked "I'm sure".
- **Mock exam:** a **timed written mock exam** in your real exam's format and duration.
  When you finish or time runs out, the solutions and marking scheme appear and you enter
  your points per question. There's also a timed multiple-choice exam. Your attempts are
  kept so you can watch the score rise.
- **Formulas:** each formula has up to five kinds of memory aid: intuition, mnemonic,
  derivation, chunks and a tiny example. There are self-tests too: write it from memory,
  name each symbol, and numeric drills.

**How the formula memory adapts to you.** The app records which aid you opened before
each recall and whether you then got the formula right. It then ranks the kinds of aid
by your own results. Research doesn't support teaching to a "learning style", so the
app goes by what actually works for you.

**Live AI (optional).** In Settings, choose a provider (Google Gemini, OpenAI or
Anthropic Claude) and paste that provider's API key. It is sent only to that provider. The desktop app
keeps it encrypted for your Windows account, in the Mac's keychain or in the Linux keyring; without a keyring it forgets
the key when you close it. In a browser the key is forgotten with the tab, unless you tick **Remember the key in this
browser**, which saves it there unencrypted. Give the key a spending limit at the provider. Default models: `gemini-3.8-flash`, `gpt-6-luna`, `claude-haiku-5-5`. Model
names change, so edit the field if a call fails, and use the Test button to check.

Progress is saved in `_hub/study_guides.db` in this folder, the same for the Study Hub and every course. Use
Settings → Export progress to back it up or move it to another computer. The one-file version keeps its own progress,
in the browser that opens it. On the computer that has Study Hub, open both. Press **Link to Study Hub** in the browser,
then **Settings → Link a browser copy** in Study Hub, compare the number and press **Allow**: from then on progress goes both ways whenever both are open. One link covers every course in
that browser. On a phone, use Export there and Import in the app.

## Study Hub: one app for every course

**Study Hub**, in the workspace root, is one desktop app for all your courses: `Study Hub.exe` on Windows, `Study Hub.app`
on a Mac, `Study Hub` in the app menu on Linux. Export builds it and keeps it up to date.
- The **All courses** view shows each course's exam countdown, cards due, test accuracy
  and weakest chapter, plus today's block from your study plan.
- The **mixed daily session** interleaves due cards from every course, then gives a
  10-question test weighted toward your nearest exam and your weakest chapters. Mixing
  subjects like this helps you remember them longer.
- Pick a single course in the menu at the top to use Feynman, Formulas or Mock exam for
  that course.
- The hub and the course launchers are the same app, so they share all progress.
- **If the app can't be built** (no internet, for example), export says why and makes `Study Hub.html` and
  `<Course> - Practice App.html` for your browser instead. Fix the reason, run `guide.py desktop-build`, then export again.
- **If you move the folder,** run export again: the course launchers point to its old place.

## Targeted review: `/study-review`

After a week or so of practice:
1. In the app or hub, open Settings → **Export progress**.
2. Save the file in `Courses/<course>/_guide/progress/`.
3. Run `/study-review <course>`.

The agent sees exactly what you get wrong: which questions, which wrong option you
chose, the formulas you forget, which memory aids failed you, and Feynman topics under
70%. It writes `<Course> - Review R1.pdf`, a short PDF covering only those areas:
- the misconception behind each wrong answer;
- new exercises with hidden answers;
- a new kind of memory aid for each forgotten formula.

It also adds the new questions and aids to the app. Repeat whenever you like (R2, R3 …).

## Study plan around your exam dates: `/study-schedule`

Tell the agent your exam dates, minutes per day and days off. It writes
`planner/exams.json` (example: `planner/exams.example.json`) and runs
`guide.py schedule`, which produces:
- `planner/study-plan.md`: a day-by-day plan. Each day has a 30-minute hub review, then
  chapters from several courses interleaved, giving the most time to the most urgent
  exam. Checkpoint tests come after their chapters. A timed mock exam is 2-6 days before
  each exam, and a final review the day before.
- `planner/study-plan.ics`: import it into Google Calendar, Outlook or iPhone Calendar.
- Warnings when a course doesn't fit before its exam, with what to change.

Re-run it whenever things change. Import the new calendar file into a separate
"Study plan" calendar, so you can delete the old version in one go.

## Save points and undo (Git)

After every chapter, plan approval and review, the agent runs
`guide.py commit "Courses/<course>" C03 done`, which saves a checkpoint in a separate Git repository, `Courses/.savepoints`.
It exists only on your computer and is created the first time.
- **To undo the last chapter:** `git --git-dir=Courses/.savepoints revert HEAD`, or ask the agent to "undo the last chapter".
- **To see the history:** `git --git-dir=Courses/.savepoints log --oneline`.
- Your guides are made from your professors' material, so never push that repository anywhere public.
- If Git has no name set on your computer, the kit signs these save points as "Study Guides".

## Saving tokens (and your usage limits)

The kit is built to spend tokens on thinking, not on re-reading:

| What | How it saves |
|---|---|
| **Text cache** | `guide.py extract` turns each PDF into page-numbered text once. A PDF page read directly costs about 2,500 tokens; as text it's usually 300-500. The agent opens a PDF page only when its formulas or tables come out garbled. |
| **Cleaned text** | Extract also drops running headers and footers (university name, "slide 7/40") and folds slide build-ups: when slide 4 only adds a bullet to slide 3, slide 3 becomes a one-line pointer `= p. 4`. On animated lecture decks this often removes a third or more of the text. |
| **Short, read-once instructions** | `AGENTS.md` (always loaded) is half its old size. Each template carries its own "How to write it" and "Done when" lists, so an item needs only the skill, the style guide and one template, each read once per session. About 45% fewer instruction tokens per chapter than before. |
| **Formula index** | The agent reads a one-line-per-formula index, not the full formula registry. |
| **Small files** | App data is stored per chapter (`bank/C03.json`, `formulas/C03.json`). Many agents read at most about 45 KB per read, and these files stay well under that. |
| **Lighter models for lighter jobs** | App questions and the blind check run on lighter models than the chapters (Sonnet and Haiku in Claude Code, Flash in Antigravity), and work from the finished chapter, not the PDFs. |
| **Tests and exam from a digest** | `guide.py digest` prints each finished chapter's key takeaways, formula IDs, solved-exercise answers and the app questions already used. Tests, the exam model and `/study-review` read that instead of whole chapters (typically 3-6x fewer tokens). |
| **Single-item commands** | `guide.py next`, `set-status` and `finish` return just the next item's ~200-token manifest, flip status, and bundle scoped `validate` + `coverage` + `pages` + `commit` so agents never re-read `plan.json` (~5K+ tokens) twice per chapter. |
| **Isolated chapter writer** | The `chapter-writer` subagent writes each chapter in a fresh context instead of accumulating every chapter's PDF text in one growing thread ($O(N)$ instead of $O(N^2)$). |
| **Self-contained subagent** | The app-content writer reads one compact guide instead of the guide plus two JSON schemas. |
| **Python does the mechanical work** | Validation, page counts, formula sheets, the PDF and the app cost zero tokens. |
| **Progress on disk** | `plan.json` holds the state, so starting a fresh chat loses nothing. Do it whenever a chat gets long. |

**Which model to use in the main chat:**

| Work | Model |
|---|---|
| Claude Code, Antigravity | A mid-size model is enough: it only coordinates, and each agent brings its own model |
| Codex | The model you want the chapters written with, because its agents use the same one |
| Tools without agents | The strongest model, or high reasoning effort, because this is where exercises get solved |

**Usage log:** `guide.py usage "Courses/Finance"` (also run by export) writes
`_guide/usage.md`, an estimate of the tokens each chapter read and wrote. For your real
quota, use your agent's usage view (for example `/usage` in Claude Code or the Antigravity CLI).

## How long a guide gets

As long as its explanations need. `extract` suggests a number of pages from your files: about one guide page per 700 tokens
of lecture and seminar text, and at least 6 pages per chapter, plus the cheatsheet, tests and exam. `/study-plan` starts from
that number.

- A full semester often takes 200-400 pages: about 15-20 for each lecture or seminar.
- Most of the length is worked solutions. Nothing is added to fill pages.
- A longer guide uses more of your AI allowance, because the agent writes every page. Try one chapter with `/study-next` first
  and look at `usage.md`.

**For a shorter guide,** tell the agent when it shows you the plan, or add a limit to the course's `plan.json`, for example
`"page_limit": 100`. A guide that is a little over its limit is printed in slightly smaller text, and `export` tells you when it
still doesn't fit.

## The learning science behind it

Every technique in the kit is one that controlled studies with students support. The
two rated most useful in the big review by Dunlosky et al. (2013) are the backbone:

| Technique | Evidence | Where it is in the kit |
|---|---|---|
| **Retrieval practice** (testing yourself) | Highest utility in Dunlosky et al. 2013; Roediger & Karpicke 2006 | Hidden answers, self-checks, brain dump, flashcards, checkpoint tests, mock exam |
| **Spaced practice** | Highest utility in Dunlosky et al. 2013; Cepeda et al. 2006 | FSRS flashcards, tests spread through the course, `/study-schedule`, "redo the misses 2-3 days later" |
| **Interleaving** | Rohrer & Taylor 2007; moderate utility in Dunlosky | Mixed variants in seminars, mixed tests, "which method fits?" questions, mixed Study Hub sessions |
| **Pretesting** (guess before you learn) | Meta-analyses of the prequestion effect (2023) | "Before you read" questions at the start of every lecture |
| **Worked and faded examples** | Worked-example effect (Sweller); backward fading (Renkl & Atkinson) | Full step-by-step solutions, then a completion variant where you finish the steps |
| **Self-explanation** | Chi et al.; moderate utility in Dunlosky | "Explain it to yourself" prompt in every worked example |
| **Confidence + feedback** (hypercorrection) | Butterfield & Metcalfe 2001: errors made with high confidence are corrected best once you see the answer | "I'm sure" tick in app tests, S/U marks on paper tests; `/study-review` fixes sure-but-wrong answers first |
| **Successive relearning** | Rawson & Dunlosky | Review PDFs and missed questions are redone a few days later |
| **Explanation feedback** | Butler et al. 2013: explaining *why* beats showing the right answer, especially for transfer | Every mcq explanation is a worked solution plus one line per wrong option |
| **Varied practice** | Variability-of-practice studies (e.g. Likourezos & Kalyuga): the same skill with changing numbers transfers better than repeating one item | Numeric drills with `vary`: fresh numbers on every attempt, answer computed by the app |
| **Spacing tied to the exam date** | Cepeda et al. 2008: the best gap between reviews depends on how far away the test is | Flashcards are never scheduled past your exam date; each gets a last look before it |
| **What the exam actually asks** | Transfer-appropriate processing: practise in the form you'll be tested | `exam_focus` from past exams and problem sets gets more pages and a ⭐ |
| **Relearning to criterion** | Rawson & Dunlosky (successive relearning); Butler & Roediger 2008: feedback removes the false "lures" a wrong MCQ answer can plant | "Retry the ones I missed" after every test, until each is right once |
| **Calibration** | Judgement-of-learning research: students overestimate what they know; feedback on confidence vs accuracy improves study choices | "Right when you were sure" and exam-day readiness on Today and in the hub |
| **Clean questions** | Item-writing-flaw research (Haladyna; Moore et al. 2023 on rule-based and GPT-4 checks of MCQs) | `validate` warns on guessing cues; a second model answers every question blind (`guide.py judge`) |
| **Teaching it** (Feynman) | Learning-by-teaching studies | Feynman role-play in the app |
| **FSRS-6 same-day scheduling** | Open Spaced Repetition FSRS-6 (21 parameters, Anki 25.07+) | Same-day review stability & adaptive forgetting curve in Active Recall |
| **Erroneous worked examples** | Cognitive Load Theory & Productive Failure meta-analyses | "Spot the mistake" variant (`V2`) in seminars and `/study-review` |
| **Generative retrieval before recognition** | Langers et al. 2024; Pan & Rickard transfer reviews | "Cover choices first" toggle on app MCQs |
| **Socratic AI tutoring** | Kestin, Miller et al., *Scientific Reports* 2025 (RCT, $n=194$) | "Socratic hint (AI)" button on numeric drills (one guiding step at a time, never the final number) |
| **Contrasting cases** | STEM concept-mapping & contrasting-cases meta-analyses | "Looks similar, different method" comparison table in lectures |

What the kit avoids: re-reading and highlighting (low utility in Dunlosky et al.), and
"learning styles", which the evidence doesn't support. Mnemonics are offered only where a
formula's structure is arbitrary; derivations and intuitions come first.

## Ideas borrowed from similar projects

| Project | Idea | In the kit as |
|---|---|---|
| [tutor-skills](https://github.com/bevibing/tutor-skills) (Claude Code skill → Obsidian vault) | An "Exam Traps" page on the dashboard | An auto-built **Exam traps** page before the exam model, from every "Common mistake" and formula pitfall |
| [anki-llm-prompt-engineering](https://github.com/frederik-hoeft/anki-llm-prompt-engineering) | A page-coverage gate, and past exams as evidence of what matters | `guide.py coverage` and `exam_focus` in the plan; lists on flashcards state their count |
| [Etude](https://github.com/Zibhelina/etude) (FSRS app) | Exam deadlines in the scheduler; numeric cards with generated numbers; a "recall readiness" target | The exam-date cap, `vary` drills and the exam-day readiness figure |
| [FSRS Helper](https://github.com/open-spaced-repetition/fsrs4anki-helper) (Anki add-on) | Load balancing; leech handling | Interval spread so reviews don't pile up; leech notice on cards forgotten 4+ times |
| [Loom](https://github.com/Polaris-Aeterna/loom-notes) (fill-in notes) | Notes you fill in, not only read | The completion (faded) variant in every seminar |

## Things to know

- **`[!warning] Check`** means the agent's answer disagrees with your slides. Look at the
  slide and decide, because slides contain typos too.
- **`[Supplement]`** marks content that isn't in your files.
- **Language:** the guide uses your files' language. In any language other than English, it gives the
  English term in parentheses on first use.
- **Running it by hand:** `python _system/tools/guide.py export "Courses/Finance"`. The other
  commands are status, validate, pages, cheatsheet, assemble, pdf and app.
- **No Edge or Chrome found?** Open `_guide/_build/pdf/print.html` in any browser and
  print it to PDF (Ctrl+P → Save as PDF).
- **Example:** `_system/example/Corporate Finance (sample)/` is a finished mini-course.
  Run
  `python _system/tools/guide.py export "_system/example/Corporate Finance (sample)"` to build its PDF and Practice App.
  It was written for this kit, not taken from a real course.
- **Older tools:** if your Gemini tool only reads `GEMINI.md`, copy `AGENTS.md` to
  `GEMINI.md`.

## Folder map

```
Study Guides/
  AGENTS.md                         always-on rules every agent follows
  CLAUDE.md                         imports AGENTS.md for Claude Code
  CHAT-MODE.md                      how to use the kit in ChatGPT, Claude.ai or Gemini chats
  .claude/                          Claude Code copies (generated by guide.py sync-agents)
  .agents/skills/
    study-plan/  study-next/  study-all/  study-export/  study-check/  study-review/  study-schedule/
  .agents/agents/
    course-planner.md               drafts the plan
    chapter-writer.md               writes one chapter, test or exam
    app-content-writer.md           writes each chapter's app content
    question-checker.md             answers each chapter's questions blind
    guide-auditor.md                audits the finished guide
    review-writer.md                writes a targeted review
  .codex/agents/                    Codex copies of the agents (generated by guide.py sync-agents)
  _system/
    agent-team.json                 which model each agent runs on
    app/                            the practice-app engine (same for every course)
    ui/                             source of the app's interface (Libraries.dev, Bencho, shadcn/ui)
    pdf/                            PDF print template
    lib/  vendor/                   Markdown + math rendering (KaTeX, marked; MIT licensed)
    templates/  schemas/            chapter layouts, data formats
    style-guide.md  quality-checklist.md  app-content-guide.md  analogy-guide.md
    tools/video.py                  reads recordings and video links
    tools/guide.py                  status, validate, pages, cheatsheet, assemble, pdf, app, export,
                                    merge, extract, add-video, digest, coverage, judge, usage, sync-agents,
                                    commit, weak, review-pdf, hub, schedule  (run with --help)
    example/                        a finished sample course
    share/                          the leak check and the list of files allowed in this repository
  planner/                          exams.json -> study-plan.md / .ics (from /study-schedule)
  Study Hub.exe / .app / .desktop   the app for all courses (generated)
  Courses/                          your course folders go here
```

## Help improve it

Bug reports, fixes and new ideas are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). To report a leak or a security
problem, see [SECURITY.md](SECURITY.md).

The kit is under the [MIT licence](LICENSE). The bundled libraries keep their own licences: see
[THIRD_PARTY.md](THIRD_PARTY.md).
