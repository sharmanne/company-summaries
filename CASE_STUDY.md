# Case study: first-read summaries for company vetting

## 1. What a good summary is for this team, and why

The team isn't using the summary to approve a company. They're using it to decide whether the company deserves a
closer look, so that their reading time goes where it's needed. That decision shaped everything else, and it gave me
a clear order of priorities.

1. **Don't miss a red flag.** This is the expensive mistake. If the summary leaves out that a company is being wound
   up, someone might skip the full record and approve it. Mentioning one flag too many only costs a few seconds.
2. **Get every fact right.** The first time the team spots a wrong number, they'll stop trusting the summary and go
   back to reading the whole record, and then the summary is worthless. So every number has to trace back to the
   record.
3. **Lead with the answer.** The first line gives a triage level ("High concern", "Some concerns" or "No major
   concerns found") and the main reason. The red flags come next, worst first, each with the numbers behind it.
4. **Say what's missing.** Missing accounts, or a missing year, is a finding in its own right. It shouldn't be glossed
   over or guessed at.
5. **Stay neutral.** The summary reports; it doesn't tell the team to approve or reject. That's their call, and a
   model that sounds sure of itself about a business decision is a liability.
6. **Keep it short.** It should take under a minute to read, which works out to about 150 words, with each fact
   stated once.

To make "red flag" concrete, I wrote the rules down as explicit thresholds, so anyone can see them and argue with
them. Some examples: winding-up status or petitions, an audit opinion that isn't clean, no filed accounts, negative
equity, losses in two or more years, interest cover below 1.5x, debt service cover below 1.0x, a quick ratio below
0.8x, liabilities above 3x equity, revenue down more than 20%, and pending claims worth 25% or more of equity. The
full list and severities are in [`summarizer/facts.py`](summarizer/facts.py). These are common rules of thumb, not
numbers I tuned to this data. A real team would set them from their own risk policy.

Before writing any code, I profiled all 50 records, and a few things stood out:

- 48 companies are Active and only 2 are Winding up, so status alone tells you very little. The signal is in the
  details.
- 3 companies have no financials at all, 5 were incorporated in 2023 and only have one year, and 4 are missing FY2023.
- 3 audit opinions aren't clean (2 disclaimers and 1 going-concern warning), and 1 company has negative equity.
- There are 72 court cases across 17 companies, and in some of them the company is the one suing. "12 court cases"
  means something very different depending on who is suing whom.
- Lots of ratios are null for good reasons (a service firm has no inventory, a loss year has no tax ratio), and some
  business descriptions are in Malay or mention a city in a different state.

## 2. What you built

The core idea is simple: **the code finds the facts, and the model only writes them up.** Language models are good
at writing, but they're unreliable at arithmetic and bad at noticing what isn't there. So I did the risky parts in
plain Python and gave the model a much narrower job: turn a fact sheet into readable prose.

```
companies.jsonl ──► fact sheet (Python rules) ──► LLM writes the summary ──► summaries/<version>.jsonl
                     triage level, flags,           fixed layout,              │
                     every number pre-formatted     ≤150 words                 ▼
                                                                        automatic checks + hand audit
```

- [`summarizer/facts.py`](summarizer/facts.py) builds a fact sheet for each company. It holds the triage level, the
  red flags and their severities, strengths, ownership and board, a financials table, and the litigation, with cases
  against the company kept separate from cases it brought. Every number is formatted once ("RM 4.51m", "0.87x",
  "21.8%"), so the model never has to calculate or round anything.
- [`summarizer/prompts.py`](summarizer/prompts.py) defines each version: its prompt, its input and its batch size.
- [`summarizer/llm.py`](summarizer/llm.py) calls Gemini with temperature 0.2, a fixed seed, thinking off and JSON
  output. Every response is saved to disk along with its token usage, so any result can be reproduced without
  spending quota.
- [`summarizer/generate.py`](summarizer/generate.py) runs a version on a set of companies and writes
  `summaries/<version>.jsonl`.

I used **Gemini 2.5 Flash** on the Google AI Studio free tier. The catch is that the free tier only allows 20
requests a day. I ran out partway through my first set of runs, which used one request per company, so I switched to
sending **5 companies per request**, with an instruction never to carry facts from one company to another. I kept
those first runs so I could measure what batching costs, and the answer depended on the input:

- **With the fact sheet, it cost almost nothing.** On the 5 companies I had both ways, batched v1 matched one-at-a-time
  v1 on gold points and triage, and missed one more medium flag (20/22 against 21/22).
- **With raw JSON, it cost a lot.** On the 12 dev companies I had both ways, batched v0 mentioned 71% of the "must"
  points against 86% one at a time, and 83% of the high flags against 100%. It also wrote less than half as much per
  company. Sometimes it returned one summary out of five and just stopped, and retrying didn't help. Five raw records
  come to about 11,700 input tokens, while five fact sheets are much smaller and already say what matters. That's
  another good reason to do the facts in code.

I built three versions, each one fixing what I saw go wrong in the one before:

| Version | Input to the model | What changed and why |
|---|---|---|
| `v0-baseline` | Raw JSON record, one-line brief | The baseline: what you get from a plain prompt. |
| `v1-facts` | Fact sheet with rules and triage | Fixes v0's miscounts, wrong ages and missed gaps (see section 3). |
| `v2-trends` | Fact sheet with extra rules | Adds what v1's rules missed on dev (falling profit, eroding equity, one profitable year after losses, repeated winding-up petitions, a large recent settled claim, and cases the company brought itself), plus a shorter layout that states each fact once. |

## 3. How you know whether it's good

**How I split the data.** I hand-picked 15 **dev** companies to cover the tricky cases: both winding-up companies,
the audit problems, negative equity, no financials, one year of history, missing years, a company that is only ever
the plaintiff, and a couple of clean companies. I only tuned on those. The other 35 are **test**, and I only used them
to report results. I also drew 10 test companies at random (`random.Random(2026)`) and wrote gold labels for them from
the raw records **before generating any summary for them**. That's my check that the rules and prompts didn't just
fit the dev set.

**Gold labels.** For each labelled company, I wrote down the triage level I'd expect, plus the points a summary must
mention and the points it should mention. Each point has text patterns that match a correct mention
([`evals/gold.py`](evals/gold.py)).

**Automatic checks.** Each check in [`evals/checks.py`](evals/checks.py) maps to one of the priorities in section 1:

| Priority | Check |
|---|---|
| Don't miss a red flag | Share of high and medium flags mentioned (always scored against the fullest rule set); gold "must" and "should" recall |
| Get every fact right | Every number in the summary (money, %, multiples, years, dates, counts, number words) has to match the record, with room for rounding only; contradictions (e.g. winding-up mentioned for a healthy company, litigation when there is none, wrong case counts, a recommendation) |
| Lead with the answer | Triage line present and agrees with the rules and my gold label; layout followed |
| Keep it short | Word count |

**Checking the checker.** An automatic check is only worth something if it's right, so every time it flagged a
failure, I went and read the summary myself. A lot of the time the checker was the one that was wrong. It treated
"MYR 4.5 million", written-out dates, percentage ranges and "two decades" as untraceable numbers, and it missed "Five
pending cases" when the record had four. After the batched runs I found more of the same: "30.84 million" with no
currency, "Directors 2, 3, and 1", a threshold quoted from the fact sheet ("below 1.5x"), a missing year named as
missing, "2.22% in 2022 to 1.81%" read as a range, and "competition" matching the word "petition". I fixed each one
and added a test for it in [`evals/test_checks.py`](evals/test_checks.py).

The audits also caught real model errors the checker had been missing. One was a typo ("FY22024"), which the checker
now flags. Another was a miscount: under a "Recent Activity (2025)" heading, v0 wrote "two winding-up petitions" when
only one was filed that year. The checker can now catch "two petitions in 2025" in a single sentence, but not this
case, because the year sits in a heading and "two" is a valid count of the company's past petitions. More generally,
a count passes if it matches any subset of the cases, so a correct number attached to the wrong group gets through.
That blind spot is why I kept reading summaries by hand rather than trusting the scores.

**First results.** These are from the one-company-per-request runs, before I switched to batching: all 15 dev
companies for v0, and 5 for v1 before the quota ran out.

| Metric | v0-baseline | v1-facts |
|---|---|---|
| Gold "must" points mentioned | 89% (25/28) | 100% (9/9) |
| High + medium flags mentioned | 88% (42/48) | 95% (21/22) |
| Numbers traced to the record | 457/459 | 188/189 |
| Summaries with a contradiction | 1 | 0 |
| Words, median (max) | 425 (567) | 223 (271) |

When I read v0's mistakes by hand, I found:
- It claimed "Five pending" cases when there were four, and in the same summary it made the decision for the team
  ("not suitable for a closer look").
- It got two companies' ages wrong by a year.
- It never mentioned the missing FY2023 accounts for two companies.
- It gave no overall "this one looks fine" signal for the clean company.

v1 fixed all of that, but it ran over its word limit and repeated the litigation in two places. That's what v2's
layout is for.

**Results on dev** (15 companies; batched unless it says otherwise; flags scored against v2's fuller rules for every
version):

| Metric | v0 one at a time | v0 batched | v1-facts | v2-trends |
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

**Results on test** (35 companies never used for tuning; gold points and triage are scored on the 10 held-out
companies):

| Metric | v0 one at a time | v1-facts | v2-trends |
|---|---|---|---|
| Summaries | 10 (held-out only) | 35 | 35 |
| Gold "must" points mentioned | 87% (13/15) | 80% (12/15) | 100% (15/15) |
| Gold "should" points mentioned | 67% (8/12) | 83% (10/12) | 75% (9/12) |
| High + medium flags mentioned | 69% (9/13) | 90% (56/62) | 100% (62/62) |
| Summaries with an untraceable number | 1 | 0 | 0 |
| Summaries with a contradiction | 0 | 0 | 0 |
| Triage matches my label | n/a | 80% (8/10) | 100% (10/10) |
| Words, median (max) | 424 (559) | 132 (184) | 103 (158) |

Batched v0 isn't in this table because it kept dropping companies. On test, 3 of its 5 requests came back with only
the first company, so it summarised just 13 of the 25 it was sent, including only 3 of the 10 held-out ones. Across
dev and test, it happened in 5 of its 9 requests. Even on the summaries it did return, it scored the lowest of any
version (57% of high and medium flags on test).

**v1's misses on test were exactly what v2 was built to fix.** Every time v1 missed a flag or a gold "must" point on
test, it was one of v2's new rules. There were three companies with eroding equity, one with falling profit, one with
a large claim that ended in judgment, one that returned to profit after two loss years, and two whose court cases
were all brought by the company itself. v2 got every one of them. That's my main evidence that the new rules weren't
just fitted to dev.

**How to read the 100%s.** Flag recall tells you whether the model wrote up what my rules found. It's high by design,
because the fact sheet hands the model those flags, and it says nothing about whether the rules themselves are right.
The independent evidence is the gold labels, which I wrote from the raw records before any summary of those
companies existed. There is one caveat: the held-out labels already existed when I wrote v2's rules, and I wrote
both, so they aren't fully independent of v2's design. A truly fair test needs labels from someone else, which in
practice means the team.

**Reading v2's test summaries by hand.** I found one problem that no automatic check would catch. For SYN-000640, v2
says two judgments were entered "in its favor". The record only says judgment was entered in two cases the company
brought. That probably means it won, but the record doesn't actually say so. Apart from that, the summaries do what I
wanted: they lead with the triage, give a clear "no major concerns" signal for clean companies, and say plainly when
every court case was brought by the company.

**What v2 gave up.** The "should" points v2 drops are softer context that v1's longer Financials section used to
include. Examples are leverage rising but still under the threshold, one person owning 98.86% of the shares, a whole
board appointed in the last two years, and revenue and profit growing. That's the price of cutting to 150 words and
stating each fact once. For a first read I think it's the right trade, since none of these is a red flag, but it is a
trade, and the team should be the ones to make it. v2's one "must" miss on dev (SYN-000067, "losses growing each
year") is really half a miss: the summary lists the losses as RM 4.24m, 6.12m and 7.52m, but never actually says
they're getting bigger.

**Limitations I want to be upfront about:**

- The gold labels and thresholds are mine (drafted with an AI assistant and reviewed by me), not the team's. The real
  test is whether the team agrees with them.
- v2 changes the rules and the layout at the same time, so I can't say how much each one helped. With more quota, I'd
  test them separately.
- I looked through all 50 records while profiling the data, before I split it. The held-out labels were written
  before any summaries were generated, but I can't claim they're completely blind.
- 35 test companies is a small sample, and a single extra miss moves a percentage by about 3 points.
- A pattern check can be fooled by a summary that uses the right words in the wrong sense, which is another reason I
  audited failures by hand.

## 4. What you'd do next, and how you'd keep improving it

v2 is the version I'd ship. Across all 50 companies, it mentioned every high and medium flag (110/110) and 98% of the
gold "must" points (42/43). Every one of its 620 numbers traced back to the record, and it reads in about 100 words.
Here's what I'd do next:

- **Ask the team.** I'd show them 10 summaries next to the full records and ask which flags they'd act on and which
  are just noise. Their answers would set the thresholds and severities, and their corrections would become new gold
  labels.
- **Track the miss rate.** In real use, the number I'd watch is how often someone opens the full record and finds
  something the summary missed.
- **Keep growing the gold set.** Every disagreement becomes a new label, and the whole suite reruns on every prompt or
  rule change, so nothing ships on gut feeling.
- **Try a second model as a judge** for things patterns can't check, like whether the "main reason" really is the
  main one. I'd only trust it after checking it against my hand labels.
- **Test v2's parts separately** (rules vs. layout), and compare other models once I have the quota.
- **Win back some of what v2 dropped** without bringing back the padding, for example one "Context" bullet for things
  heading the wrong way that haven't crossed a threshold yet (rising leverage, concentrated ownership, a brand-new
  board).

## Tools and time

- **AI tools:** I used Cursor's agent (Claude) to help profile the data, write the code and tests, and draft this case
  study. I reviewed and edited everything, and the decisions are mine.
- **Model:** Gemini 2.5 Flash (Google AI Studio free tier), temperature 0.2, thinking off.
- **Time:** About 3 days, spread out. A good part of that was waiting for the free tier's daily quota of 20 requests
  to reset between runs, not active work.

**To reproduce:** run `uv sync`, put your `GEMINI_API_KEY` in `.env`, then:

```
uv run python -m summarizer.generate v2-trends --split all --cached-only   # rebuild from saved responses, no quota
uv run python -m evals.report v0-baseline v1-facts v2-trends --split test
uv run python -m evals.report v0-baseline-single v1-facts v2-trends --split held-out
uv run python -m evals.audit v2-trends --split test                      # each flagged number in context
uv run pytest
```
