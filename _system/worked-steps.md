# Worked steps: how every calculation and explanation is written

The reader is a student who did NOT understand the lecture. A list of numbers with a result at the end teaches
nothing. Every solution says what is being done, why, with which formula, with which numbers, and what came out.

## In chapters, tests and exam models
```
### Exercise 1 (p. 2): <what it is about>
**Statement:** <the full question, readable on its own>

**Given:**
- $I_0 = 1{,}000$ EUR: paid today
- $k = 8\%$ a year: the cost of capital

**Find:** the NPV, and whether to accept.

**Method:** <1-3 sentences: what kind of problem this is, how you can tell, and why this formula fits.> Uses F-C04-01.

**Step 1 · Turn each future cash flow into today's money.** A euro received later is worth less, so each cash flow is
divided by $1+k$ once for every year of waiting.
$$PV_t = \frac{CF_t}{(1+k)^t}$$
$$PV_1 = \frac{400}{1.08} = 370.37 \qquad PV_2 = \frac{400}{1.08^2} = \frac{400}{1.1664} = 342.94$$

**Step 2 · Add them up and subtract the investment.** …

**Answer:** **NPV = 30.84 EUR.** <what the number means, in a sentence a non-specialist understands>

**Check:** <a second route or a sense check, with its numbers>
```
- One idea per step, 2-6 steps. Each step has a short title that says what it does (a verb), one or two sentences of
  why, then **the formula in symbols → the same formula with the numbers → the result with its unit**. Show the
  intermediate values (powers, factors, logs, table look-ups), so the student can follow with a calculator.
- Blank line before and after every label (`**Given:**`, `**Find:**`, `**Method:**`, `**Step n · …**`, `**Answer:**`,
  `**Check:**`): the PDF and the app colour each of them. Always write these English labels exactly so
  (Romanian guide: `**Se dă:** **Se cere:** **Metodă:** **Pasul n · …** **Răspuns:** **Verificare:**`).
- **Formulas are shown, never coded.** A formula ID (`F-C04-01`) is only a marker: the build replaces it with the formula's
  name and prints the formula itself in a coloured box with its letters explained. Write the ID once in the `Method`
  line of every exercise, so the box comes back each time. Everywhere else use the formula's name or the formula
  itself ("discount with $PV=CF/(1+k)^t$"), never a sentence that only makes sense with the code. No backticks around IDs.
- Several look-alike cases: solve the first in full; for the others a table with **every** intermediate column, not only the result.
- Accounting entries: say what happened in words, which accounts move and why (asset up = debit…), then the entry, then the amount
  with its calculation. A table of entries needs a `Why` column in full words, not arrows alone.
- Every answer inside `> [!success]- Answer` is a full solution too: 2-5 numbered steps
  (`> **Step 1 · …** …`, a `>` line between them) with formula, numbers and result. One line of numbers is not enough.
  Spot-the-mistake: what is wrong, why it is wrong, then the corrected calculation.
- Self-explanation answers (`> [!question]-`) are 2-4 sentences with a reason, not a slogan.
- Theory: after each definition add what it means in plain words and one small example with numbers. Explain every arrow
  and every "so": the reader must never have to guess the step in between. Split dense lines into short paragraphs or bullets.
- Length is no concern (there is no page limit), but no padding: a longer text must explain more.

## In the app
- `mcq.explanation`: Markdown with blank lines between the parts:
  `**Method:** …` (how to recognise the problem, and which formula by NAME) · `**Step 1 · …** …` with formula in symbols → numbers → result ·
  `**Answer:** …` · `**Why the others are wrong:**` then one bullet for each wrong option, quoting its text and naming the mistake.
  A question without calculation: `**Why:**` with 2-4 sentences of reasoning in place of the steps.
- `apply` drills: `steps`, a list of 2-5 Markdown texts, each `**What this step does.** why, then formula → numbers → result`. The app draws new numbers
  each time, so write every number that depends on the inputs as a placeholder, which the app fills in:
  `{{k}}` an input, `{{cf/(1+k)}}` any calculation in the input names (same functions as `expr`), `{{cf/(1+k)|2}}` with 2 decimals,
  `{{k|%}}` an input like 0.08 shown as 8, `{{k|%2}}` with 2 decimals (write the % sign yourself: `{{k|%}}\%` in a formula, `{{k|%}}%` outside).
  The last step ends with the answer, `{{<the whole expr>|2}}`. Placeholders work inside `$...$`; in an exponent write `^{ {{n}} }`.
  Example: `"steps": ["**Find how much one euro grows.** Each year multiplies the money by $1+r$, for {{n}} years.\n$$(1+r)^n = (1+{{r}})^{ {{n}} } = {{(1+r)**n|4}}$$",
  "**Multiply by the deposit.**\n$$V_n = CF_0(1+r)^n = {{cf0}}\\times {{(1+r)**n|4}} = {{cf0*(1+r)**n|2}}$$"]`
  A drill without `vary` may use plain numbers.
- Never write formula IDs in app texts: the app shows the formula itself, coloured, from `formula_id` / `formula_ids`.
