# Template: lecture unit (kind = course)

## How to write it
- Sources: this item's `_guide/_text/` files only. Budget: the item's `pages`.
- Follow the sections below in order. `(optional)` sections may be dropped when the
  source has nothing for them. Text in <angle brackets> is instruction: replace it.
- Headings are in English as shown; for a guide in another language write
  "<guide language> · English".
- Every exercise in the lecture is re-solved in full, or (budget tight) one of each
  type in full plus a "Solved like" table (see the seminar template).
- New formulas go in `formulas/<ID>.json` before their ID is used in the text.
- For every new formula also write a simple breakdown and an analogy in `analogies/<ID>.json`
  (`_system/analogy-guide.md`). Only the PDF shows them; don't paste them into the chapter.
- Topics listed in plan.json `exam_focus` get more space, an exam-style worked example and
  ` ⭐` at the end of their heading, so the student sees what the exam tests.

## Done when
- Source line names file and slide range (a Word file: its heading or exercise number; a video: its times); nothing uncited or unlabelled `[Supplement]`.
- Each worked example has Given/Find/Method/Steps/Answer/Check, numbers recomputed in code.
- Pre-questions, a self-explanation prompt per worked example, and a "why" question in
  the self-check are present. Exercises to try differ from the solved ones.
- `guide.py validate` 0 errors; `guide.py pages` within +15% of budget.

---

# C03 · <Lecture title, in the guide's language>

> Source: <exact filename>, slides <a-b> · Practised in: S03

## Before you read
<2-3 questions the student tries to answer BEFORE reading, even by guessing. Pick the
questions the chapter's key takeaways answer. Guessing first makes the answer stick
better when it comes (pretesting effect).>
1. <question>
> [!success]- Answers (check after reading)
> 1. <one line + where in the chapter>

## Key takeaways
<3-6 bullets, one sentence each, that the student should be able to say from memory.>

## Theory
<Only what is needed to understand and solve problems, in the lecture's order. Under
each sub-heading: definition → intuition (why it works) → when it is used → formula IDs.
Short paragraphs; tables for comparisons; one concrete example per abstract idea. Cite
inline (slide 14). Outside material is [Supplement].>

### <Concept 1>

## Looks similar, different method   (optional)
<Include when the lecture has 2+ competing formulas or boundary conditions students confuse
(contrasting cases). 2-4 rows.>
| Signal in the problem | Use this method / formula | Why NOT the look-alike |
|---|---|---|
| <cue> | <method + F-ID> | <what fails if you pick the wrong one> |

## Formulas
| ID | Formula | In words | Source |
|---|---|---|---|
| F-C03-01 | $NPV = \sum_{t=0}^{n} \frac{CF_t}{(1+k)^t}$ | PV of all cash flows at cost of capital k | slide 9 |

## Worked examples   (optional)
<The lecture's own examples, re-solved. None in the lecture: write one exam-style
example labelled [Supplement].>

### Example 1 (slide 11)
**Given:** I₀ = 1,000; CF₁₋₃ = 400; k = 8%
**Find:** NPV; accept or reject?
**Method:** F-C03-01 (discount every cash flow, then add them up)

**Steps:**
$$NPV = -1000 + \frac{400}{1.08} + \frac{400}{1.08^2} + \frac{400}{1.08^3} = -1000 + 370.37 + 342.94 + 317.53 = 30.84$$

**Answer:** NPV = 30.84 > 0, so accept.
**Check:** annuity route, 400 × [1 − 1.08⁻³]/0.08 − 1,000 = 30.84 ✓
> [!question]- Explain it to yourself: why is the 1,000 not discounted?
> <one-line answer. Pick the step students most often do mechanically.>

> [!warning] Common mistake
> <the typical error here>

## Exercises to try
<3-5, easy → exam level, none repeating a solved example. If an earlier chapter exists,
make the last one need an earlier chapter's method too, without saying which
(interleaving).>

**E1** (easy) <statement>
> [!tip]- Hint
> <one line>

> [!success]- Answer
> <final numbers + one line of method>

## Feynman prompts
<2-4 one-line questions in a confused student's voice. The full items live in the app.>

## Self-check
**Brain dump:** close the guide and write the key takeaways and formulas from memory
(2 minutes), then compare.
<Then 4-5 questions: at least one "why", one "when does this NOT apply", two short
calculations.>
1. <question>
> [!success]- Answers
> 1. <answer>

## Re-read in the source
<2-3 pointers to slides worth re-reading, and why.>
