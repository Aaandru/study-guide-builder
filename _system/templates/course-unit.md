# Template: lecture unit (kind = course)

## How to write it
- Sources: this item's `_guide/_text/` files only. Budget: the item's `pages`.
- Follow the sections below in order. `(optional)` sections may be dropped when the
  source has nothing for them. Text in <angle brackets> is instruction: replace it.
- Headings are in English as shown; for a guide in another language write
  "<guide language> · English".
- Every exercise in the lecture is re-solved in full, step by step (`_system/worked-steps.md`).
- New formulas go in `formulas/<ID>.json` before their ID is used in the text.
- For every new formula also write a simple breakdown and an analogy in `analogies/<ID>.json`
  (`_system/analogy-guide.md`). Only the PDF shows them; don't paste them into the chapter.
- Topics listed in plan.json `exam_focus` get more space, an exam-style worked example and
  ` ⭐` at the end of their heading, so the student sees what the exam tests.

## Done when
- Source line names file and slide range (a Word file: its heading or exercise number; a video: its times); nothing uncited or unlabelled `[Supplement]`.
- Each worked example has Given/Find/Method/titled steps/Answer/Check, numbers recomputed in code.
- Pre-questions, a self-explanation prompt per worked example, and a "why" question in
  the self-check are present. Exercises to try differ from the solved ones.
- `guide.py validate` 0 errors and every `calculation to look at` warning checked. Far over budget is fine when
  it is explanation, not repetition.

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
each sub-heading: definition → what it means in plain words → why it works → a small example with
numbers → when it is used → the formula. Explain every "so" and every arrow. Short paragraphs; tables for comparisons. Cite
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
**Given:**
- $I_0 = 1000$ EUR: paid today
- $CF = 400$ EUR at the end of years 1, 2 and 3
- $k = 8\%$ a year: the cost of capital

**Find:** the NPV, and whether to accept.

**Method:** Money comes in at different dates, so the amounts can't be added as they are. Bring each one to today's
value, add them and subtract the price. Uses F-C03-01.

**Step 1 · Turn each cash flow into today's money.** A euro received later is worth less, so divide by $1+k$ once for
every year of waiting.
$$PV_t = \frac{CF_t}{(1+k)^t}$$
$$PV_1 = \frac{400}{1.08} = 370.37 \qquad PV_2 = \frac{400}{1.08^2} = \frac{400}{1.1664} = 342.94 \qquad PV_3 = \frac{400}{1.08^3} = \frac{400}{1.2597} = 317.53$$

**Step 2 · Add them and subtract the investment.** The 1,000 is paid today, so it is not discounted.
$$NPV = -I_0 + PV_1 + PV_2 + PV_3$$
$$NPV = -1000 + 370.37 + 342.94 + 317.53 = 30.84 \text{ EUR}$$

**Answer:** **NPV = 30.84 EUR, so accept.** The project pays back its cost, earns 8% a year and leaves 30.84 EUR extra in today's money.

**Check:** annuity route, 400 × [1 − 1.08⁻³]/0.08 − 1,000 = 30.84 ✓
> [!question]- Explain it to yourself: why is the 1,000 not discounted?
> <2-4 sentences with the reason. Pick the step students most often do mechanically.>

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
> **Step 1 · <what>.** <why, formula → numbers → result>
>
> **Answer:** **<result>**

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
