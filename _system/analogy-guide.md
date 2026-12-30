# Formulas in simple words (PDF only)

Every formula gets a simple breakdown and an analogy. `guide.py` prints them in the study guide
PDF, under each formula's coloured box in the chapter that introduces it. They are **not** for the
practice app: never copy them into `formulas/`, `bank/` or `memory`, and never paste them into
the chapter's Markdown (the PDF would show them twice).

## `_guide/analogies/<ID>.json`
`{"unit": "<ID>", "analogies": [{"id": "F-C03-01", "breakdown": "…", "analogy": "…"}]}`
One entry for each formula in `formulas/<ID>.json`, in the guide's language, math in `$...$`.

- **breakdown** (15-30 words, 45 at most): what you do with each part, in the order you would do it, in
  everyday words. Say what the parts mean, don't read the symbols aloud. For an accounting
  sequence: what happens at each step and what it means.
- **analogy** (15-30 words, 45 at most): one picture from daily life (shops, trips, water, food, games)
  that works the same way as the formula. Someone who never took the course must get it.

## Rules
- The picture must behave like the formula: when an input goes up, the picture must move the
  same way. If it breaks for a normal case, find another one. A wrong picture is worse than none.
- One picture per formula. Mirror formulas (lender/borrower, call/put, buyer/seller) share the
  same picture seen from the other side.
- No new terms, sources or course facts. No "it is like magic", no jokes that need explaining.
- Different from `memory.intuition`, which explains why the formula is true.

Example (NPV): breakdown "Bring every future cash flow to today's money, add them, then subtract
what you pay now." Analogy "Buying a box of dated banknotes: work out what the box is worth
today, then take away its price. What is left is your gain."

`guide.py validate` lists the formulas that have none and the texts that are too long.
