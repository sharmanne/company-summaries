# Case study: first-read summaries for company vetting

## 1. What a good summary is for this team, and why

The team reads the summary to decide one thing: **does this company need a closer look?** They are not deciding
whether to approve it; they are deciding where to spend their reading time. So I judged a summary on what it does for
that decision, in this order:

1. **It doesn't miss a red flag.** A missed problem costs the most: the team may skip the full record and approve a
   company that is being wound up. A summary that mentions one flag too many costs a few seconds of reading.
2. **Every fact in it is true.** If the team catches one wrong number, they'll stop trusting the summary and read
   the whole record anyway, and the summary has no value left. Every number must be traceable to the record.
3. **It leads with the answer.** The first line gives a triage level ("High concern", "Some concerns", "No major
   concerns found") and the main reason, then the red flags, most severe first, each with the numbers behind it.
4. **It says what is missing.** Missing accounts or a missing year is a finding in itself, not something to gloss over
   or guess about.
5. **It stays neutral.** It reports; it doesn't recommend approving or rejecting. That is the team's call, and a model
   that sounds confident about a business decision is a liability.
6. **It is short enough to read in under a minute**, which is about 150 words, and states each fact once.

What counts as a red flag. I wrote the rules down as explicit thresholds so they can be argued with, for example:
winding-up status or petitions, a non-clean audit opinion, no filed accounts, negative equity, losses in two or more
years, interest cover below 1.5x, debt service cover below 1.0x, quick ratio below 0.8x, liabilities above 3x equity,
revenue down more than 20%, pending claims against the company worth 25% or more of its equity. The full list, with
severities, is in [`summarizer/facts.py`](summarizer/facts.py). The thresholds are common rules of thumb, not tuned to
this data; a real team would set them with their own risk policy.

What the data taught me about this (from profiling all 50 records before writing anything):

- 48 companies are Active and 2 are Winding up. Status alone separates almost nothing; the signal is in the details.
- 3 companies have no financials at all, 5 were incorporated in 2023 and have one year, 4 are missing FY2023.
- 3 audit opinions are not clean (2 disclaimers, 1 going-concern), and 1 company has negative equity.
- 72 court cases across 17 companies, and in some of them the company is the plaintiff, not the defendant. A summary
  that says "12 court cases" without saying who is suing whom is misleading.
- Many ratios are null for good reasons (no inventory in a service firm, no tax ratio in a loss year), and some
  business descriptions are in Malay or mention a city outside the registered state.

## 2. What you built

**Idea: the code finds the facts, the model only writes them up.** A language model is good at writing and bad at
arithmetic and at noticing what is absent. So the risky parts are done deterministically, and the model's job is
narrowed to turning a fact sheet into readable prose.

```
companies.jsonl ──► fact sheet (Python rules) ──► LLM writes the summary ──► summaries/<version>.jsonl
                     triage level, flags,           fixed layout,              │
                     every number pre-formatted     ≤150 words                 ▼
                                                                        automatic checks + hand audit
```

- [`summarizer/facts.py`](summarizer/facts.py) builds a fact sheet per company: the triage level, the red flags with
  their severities, strengths, ownership and board, a financials table, and a litigation summary that separates cases
  against the company from cases it brought. Every number is formatted once ("RM 4.51m", "0.87x", "21.8%"), so the
  model never computes or rounds anything.
- [`summarizer/prompts.py`](summarizer/prompts.py) defines each version (prompt, input, batch size).
- [`summarizer/llm.py`](summarizer/llm.py) calls Gemini with temperature 0.2, a fixed seed, thinking off, and JSON
  output. Every response is cached on disk with its token usage, keyed by a hash of the full request, so any result
  can be reproduced without spending quota.
- [`summarizer/generate.py`](summarizer/generate.py) runs a version on a split and writes `summaries/<version>.jsonl`.

**Model:** Gemini 2.5 Flash on the Google AI Studio free tier, with JSON-schema output. The free tier allows 20
requests a day per model, so the final versions send **5 companies per request** with an instruction never to carry
facts from one company to another. I kept the first one-company-per-request runs to check what batching costs:

- **With the fact sheet, almost nothing.** On the 5 companies that have both, batched v1 matched single-call v1 on
  gold points and triage, with one fewer medium flag (20/22 vs 21/22).
- **With raw JSON, a lot.** On the 12 dev companies that have both, batched v0 mentioned 71% of "must" points against
  86% single-call, and 83% of high flags against 100%. It wrote less than half as much per company, and in one request
  it returned 1 summary out of 5 and stopped; a retry did the same. Five raw records are about 11,700 input tokens;
  five fact sheets are much smaller and already say what matters. That's another argument for doing the facts in code.

**Versions:**

| Version | Input to the model | What changed and why |
|---|---|---|
| `v0-baseline` | Raw JSON record, one-line brief | The baseline: what a plain prompt gets you. |
| `v1-facts` | Fact sheet with rules and triage | Fixes v0's miscounts, wrong ages and missed gaps (see section 3). |
| `v2-trends` | Fact sheet with extra rules | Adds what v1's rules missed on dev (falling profit, eroding equity, one profitable year after losses, repeated winding-up petitions, a large recent settled claim, "the company is only the plaintiff"), and a shorter layout that states each fact once. |

## 3. How you know whether it's good

**Split.** I picked 15 **dev** companies by hand to cover the edge cases (both winding-up companies, the audit
problems, negative equity, no financials, one year of history, missing years, plaintiff-only litigation, and a clean
company), and tuned only on them. The other 35 are **test**, used only to report results. From test, I drew 10
companies at random (`random.Random(2026)`) and wrote gold labels for them from the raw records **before generating
any summary for them**: that is the held-out check that my rules and prompts didn't just fit the dev set.

**Gold labels.** For each labelled company I wrote the expected triage level and the points a summary must and should
mention, each with text patterns that match a correct mention ([`evals/gold.py`](evals/gold.py)).

**Automatic checks** ([`evals/checks.py`](evals/checks.py)), each tied to a property from section 1:

| Property | Check |
|---|---|
| Doesn't miss a red flag | Share of high and medium flags mentioned (using the fullest rule set for every version); gold "must" and "should" recall |
| Every fact is true | Every number in the summary (money, %, multiples, years, dates, counts, number words) must match a value in the record, with tolerance for rounding only; contradictions (e.g. winding-up mentioned for a healthy company, litigation when there is none, wrong case counts, a recommendation) |
| Leads with the answer | Triage line present, and agrees with the rules and with my gold label; layout followed |
| Short | Word count |

**Checking the checker.** An automatic check is only useful if it is right, so I audited every failure by hand on the
first runs and fixed the checker where it was wrong. It was flagging "MYR 4.5 million", written dates, percentage
ranges and "two decades" as untraceable, and it missed "Five pending cases" when the record had four. Each fix has a
test in [`evals/test_checks.py`](evals/test_checks.py). A later audit caught a model typo ("FY22024") that the
checker had been skipping, and a miscount: under a "Recent Activity (2025)" heading, v0 wrote "two winding-up petitions"
when one was filed that year. The checker now catches counts tied to a year in the same sentence ("two petitions in
2025"), but not this one: the year is in a heading, and "two" is a valid count of the company's past petitions. Counts
are accepted if they match any subset of the cases, so a right number attached to the wrong subset passes. That is a
known blind spot, and why the hand audit stays part of the process.

**First results** *(single-call runs, 15 dev companies for v0, 5 for v1)*:

| Metric | v0-baseline | v1-facts |
|---|---|---|
| Gold "must" points mentioned | 89% (25/28) | 100% (9/9) |
| High + medium flags mentioned | 88% (42/48) | 95% (21/22) |
| Numbers traced to the record | 457/459 | 188/189 |
| Summaries with a contradiction | 1 | 0 |
| Words, median (max) | 425 (567) | 223 (271) |

What the v0 errors were, by hand: it said "Five pending" cases when there were four, and added a verdict ("not
suitable for a closer look") on the same company; it got two companies' ages wrong by a year; it didn't mention the
missing FY2023 accounts for two companies; and it gave no overall signal for the clean company. v1 fixed these but
ran over its word limit and repeated the litigation in two sections, which is what v2's layout addresses.

**Results on dev** (15 companies, batched unless marked; flags scored against v2's fuller rules for every version):

| Metric | v0 single-call | v0 batched | v1-facts | v2-trends |
|---|---|---|---|---|
| Summaries returned | 15 | 12 | 15 | 15 |
| Gold "must" points mentioned | 89% (25/28) | 71% (15/21) | 93% (26/28) | 96% (27/28) |
| Gold "should" points mentioned | 86% (19/22) | 72% (13/18) | 82% (18/22) | 68% (15/22) |
| High flags mentioned | 100% (19/19) | 83% (15/18) | 95% (18/19) | 100% (19/19) |
| High + medium flags mentioned | 88% (42/48) | 82% (32/39) | 92% (44/48) | 100% (48/48) |
| Summaries with an untraceable number | 2 | 1 | 0 | 0 |
| Summaries with a contradiction | 1 | 1 | 0 | 0 |
| Triage matches my label | n/a | n/a | 93% (14/15) | 100% (15/15) |
| Words, median (max) | 425 (567) | 186 (224) | 153 (235) | 127 (192) |

**Results on test** (35 companies, never used for tuning; gold points and triage are on the 10 held-out companies):

| Metric | v0 single-call | v1-facts | v2-trends |
|---|---|---|---|
| Summaries | 10 (held-out only) | 35 | 35 |
| Gold "must" points mentioned | 87% (13/15) | 80% (12/15) | 100% (15/15) |
| Gold "should" points mentioned | 67% (8/12) | 83% (10/12) | 75% (9/12) |
| High + medium flags mentioned | 69% (9/13) | 90% (56/62) | 100% (62/62) |
| Summaries with an untraceable number | 1 | 0 | 0 |
| Summaries with a contradiction | 0 | 0 | 0 |
| Triage matches my label | n/a | 80% (8/10) | 100% (10/10) |
| Words, median (max) | 424 (559) | 132 (184) | 103 (158) |

Batched v0 isn't in the table: on test, 3 of its 5 requests returned only the first company, so it summarised 13 of
the 25 companies it was sent, and 3 of the 10 held-out ones. Across dev and test, 5 of its 9 requests did this. Its
scores on what it did return were the lowest of all (57% of high and medium flags on test).

**v1's misses on test are what v2 was built to fix.** Every company where v1 missed a flag or a gold "must" point on
test is one of v2's new rules: equity eroding (3 companies), profit falling, a large claim that ended in judgment, a
return to profit after two loss years, and two companies whose court cases were all brought by themselves. v2 got
all of these. This is the main evidence that the v2 rules weren't only fitted to dev.

**How to read the 100%s.** Flag recall measures whether the model wrote up what my rules found, and it's high by
design, because the fact sheet hands the model those flags. It doesn't show that the rules are right. The independent
evidence is the gold labels, written from the raw records before any summary of those companies existed. One caveat:
the held-out labels already existed when I wrote v2's rules, and the same person wrote both, so they aren't fully
independent of v2's design. A fair test would use labels from someone else, which in practice means the team.

**Hand audit of v2 on test.** Reading the summaries turned up one thing no check catches: for SYN-000640, v2 says two
judgments were entered "in its favor". The record says judgment was entered in two cases the company brought, which
probably means it won, but the record doesn't say so. Otherwise the summaries lead with the triage, give a clear "no
major concerns" signal for clean companies, and say plainly when every court case was brought by the company.

**What v2 gave up.** The "should" points it drops are softer context that v1's longer Financials section used to
carry: leverage rising but still under the threshold, one person owning 98.86% of the shares, a whole board appointed
in the last two years, revenue and profit growing. Cutting to 150 words and "state each fact once" cost exactly this.
For a first read that's the right trade, since none of these is a red flag, but it is a trade, and the team should
decide it. The one "must" miss for v2 (SYN-000067, "losses growing each year") is half a miss: the summary lists the
losses as RM 4.24m, 6.12m and 7.52m, but never says they are growing.

**Auditing the batched runs.** Most "untraceable numbers" in the first report were the checker's mistakes again:
"30.84 million" with no currency, "Directors 2, 3, and 1", a rule threshold quoted from the fact sheet ("below
1.5x"), a missing year named as missing ("no accounts for FY2023"), "2.22% in 2022 to 1.81%" read as a range, and
"competition" matching the word "petition". The leverage pattern also missed "Liabilities are 24.20x equity" because
the decimal point broke it. Each is fixed and tested. Two real model errors remain: batched v0 wrote "Two winding-up
petitions in 2021" when the record has one in 2021 and one in 2022, and single-call v0 wrote ages one year short.

**Limitations to be honest about:**

- The gold labels and rule thresholds are mine (written with an AI assistant and reviewed by me), not the team's. The
  real test is whether the team agrees with them.
- v2 changes the rules and the layout at once, so I can't say how much each contributed. With more quota I'd run them
  separately.
- I looked at all 50 records while profiling the data, before splitting. The held-out labels were written before
  generation, but they aren't fully blind.
- 35 test companies is small: one more miss moves a percentage by about 3 points.
- Pattern checks can be fooled by a summary that uses the right words in the wrong sense; that is why failures are
  audited by hand.

## 4. What you'd do next, and how you'd keep improving it

**Where it stands.** v2 is the version I'd ship: on 50 companies it mentioned every high and medium flag (110/110),
98% of gold "must" points (42/43), every one of its 620 numbers traced to the record, and it fits in about 100 words. What's left:


- **Ask the team.** Show them 10 summaries next to the records and ask which flags they'd act on and which are noise.
  Use that to set the thresholds and severities, and turn their corrections into new gold labels.
- **Measure what matters in use:** how often a reader opens the full record and finds something the summary missed.
  That's the miss rate in production, and the one number I'd track.
- **Grow the gold set** from every disagreement, and rerun the checks on every prompt or rule change as a regression
  suite, so no change is shipped on vibes.
- **Try a second model as a judge** for things patterns can't check (is the main reason really the main one?),
  validated against my hand labels first.
- **Ablate v2** (rules vs. layout) and compare models once there is quota.
- **Give back some of what v2 dropped** without bringing back the padding: one "Context" bullet for trends that are
  moving the wrong way but haven't crossed a threshold yet (leverage rising, ownership concentrated, a new board).

## Tools and time

- **AI tools:** Cursor's agent (Claude) helped with data profiling, writing the code and tests, and drafting this case
  study. I reviewed and edited everything, and the decisions are mine.
- **Model:** Gemini 2.5 Flash (Google AI Studio free tier), temperature 0.2, thinking off.
- **Time:** **TBD**.

**Reproduce:** `uv sync`, put `GEMINI_API_KEY` in `.env`, then

```
uv run python -m summarizer.generate v2-trends --split all --cached-only   # rebuild from saved responses, no quota
uv run python -m evals.report v0-baseline v1-facts v2-trends --split test
uv run python -m evals.report v0-baseline-single v1-facts v2-trends --split held-out
uv run python -m evals.audit v2-trends --split test                      # each flagged number in context
uv run pytest
```
