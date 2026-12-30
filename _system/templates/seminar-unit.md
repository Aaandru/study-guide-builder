# Template: seminar unit (kind = seminar)

## How to write it
- Seminars are where the marks are: spend the budget on solved exercises, not theory.
- Sources: this item's `_guide/_text/` files. Theory lives in the paired lecture: link
  to it ("see C03"), don't repeat it.
- Solve EVERY exercise in full, in the seminar's order and numbering, as in `_system/worked-steps.md`.
  Only near-identical repeats go in the "Solved like" table, with every intermediate column (verified in code).
- For every new formula also write a simple breakdown and an analogy in `analogies/<ID>.json`
  (`_system/analogy-guide.md`). Only the PDF shows them; don't paste them into the chapter.
- Headings are in English as shown; for a guide in another language write
  "<guide language> · English".
- Exercise types listed in plan.json `exam_focus` get ` ⭐` in their heading.

## Done when
- Every exercise solved or in the table; every final number recomputed in code; any
  disagreement with the source marked `> [!warning] Check`.
- Each solved exercise has a self-explanation prompt. V1 is a faded version of a solved
  exercise; V2 is a spot-the-mistake erroneous example; one variant mixes in an earlier chapter's method.
- `guide.py validate` 0 errors and every `calculation to look at` warning checked. Far over budget is fine when
  it is explanation, not repetition.

---

# S03 · <Seminar title>

> Source: <exact filename>, pages <a-b, question numbers for a Word file, or times for a video> · Theory in: C03

## Quick recap
<At most 6 lines: the concepts and formula IDs this seminar uses.>
Formulas used: F-C03-01, F-C02-04 (the build prints them in full)

## Solved exercises

### Exercise 1 (p. 2)
**Statement:** <full statement, or a faithful paraphrase if very long>

**Given:**
- <symbol = value, unit>: <what it is>

**Find:** <item by item: a), b), c)>

**Method:** <what kind of problem this is, how you can tell, why this method fits.> Uses F-C03-01.

**Step 1 · <What this step does>.** <One or two sentences of why.>
$$<formula in symbols>$$
$$<the same with the numbers> = <result with its unit>$$

**Step 2 · <…>.** <…>

**Answer:** **<result>**, <what it means economically>

**Check:** <second route, sign/size sanity check, or "matches the seminar's answer">
> [!question]- Explain it to yourself: <why this step / why this method and not X?>
> <one-line answer>

> [!warning] Common mistake
> <the typical error>

<Only for near-identical repeats, with the intermediate results as columns:>
| Exercise | PV of year 1 | PV of year 2 | Sum | − investment = NPV | Solved like |
|---|---|---|---|---|---|
| 5 | 555.56 | 556.84 | 1,112.40 | 112.40 | Ex. 1 |

## Variants to try
<3-4 variants, hints and answers in collapsed callouts. Every answer is a full solution with steps.>
- **V1 (completion):** a solved exercise with new numbers where the first steps are
  given and the student finishes the rest (faded worked example).
- **V2 (spot the mistake):** a short 3-5 line worked solution containing ONE intentional
  realistic error (from the chapter's common mistakes). Ask the student to: (1) pinpoint
  the wrong step, (2) explain why it is invalid, and (3) compute the correct answer
  (all three in the collapsed `> [!success]- Answer` callout).
- **V3:** the seminar's types with new numbers or a twist, no steps given.
- **V4 (mixed):** if an earlier chapter exists, a problem that also needs one of its
  methods, not labelled with which (interleaving).

## Formula drills
<One line per formula used, e.g. "Write the net present value formula and say when it does not apply." The
full drills live in the app.>

## Self-check
<3 quick questions, one of them "which method would you use for …, and why?". Answers
collapsed.>
