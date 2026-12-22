---
name: study-check
description: Checks a course's study guide for problems — broken formula references, invalid app export files, page budget overruns, missing source citations and unverified numbers — and reports or fixes them. Use when the student says "check", "validate", "audit" or "/study-check", or before assembling the final guide.
---

# /study-check: audit one course's guide

**Who does the work:** you do steps 1, 4, 6 and 7. Give steps 2, 3 and 5 to the
`guide-auditor` subagent with the course folder and step 1's output: it did not write the
guide, so it sees more. No subagents: do them yourself (see "Team" in `AGENTS.md`).

1. Run these five commands on the course and collect their output:
   - `python _system/tools/guide.py status "Courses/<Course>"`
   - `python _system/tools/guide.py validate "Courses/<Course>"`
   - `python _system/tools/guide.py pages "Courses/<Course>"`
   - `python _system/tools/guide.py usage "Courses/<Course>"`: estimated tokens per
     chapter. Point out any chapter that read a PDF instead of the text cache.
   - `python _system/tools/guide.py coverage "Courses/<Course>"`: content pages no
     chapter cites.
   - For any chapter that `validate` lists under "blind check … not recorded", run the judge step from
     `.agents/skills/study-next/SKILL.md`.
2. Open each finished unit and check it against `_system/quality-checklist.md`. Look at
   the solved exercises first, since that is where errors cost the most.
3. Pick 3 numeric answers from across the guide and recompute them independently. If
   you can run code, use Python.
4. Report a table (file | problem | severity | fix). ERROR means a student would learn
   something wrong or something is broken; everything else is a WARNING. Fix ERROR rows right away, unless
   the fix means rewriting a whole unit. In that case, ask first.
5. Check the app content too. Pick 3 `mcq` items and confirm that exactly one option is
   right and that the explanation's numbers recompute. Pick 2 formulas and check that
   their memory aids are mathematically correct. Pick 3 entries in `_guide/analogies/`: the
   breakdown must match the formula and the picture must behave like it (`_system/analogy-guide.md`).
6. If anything changed, run `python _system/tools/guide.py export "Courses/<Course>"`
   so the PDF and the app match the fixed files, then
   `python _system/tools/guide.py commit "Courses/<Course>" check fixes`.
7. Do not change any item's status, and never edit the student's source files.
