"""The prompt for each version of the summaries. A version is a fixed prompt plus fixed model settings."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from summarizer.data import Company
from summarizer.facts import build_fact_sheet, render_fact_sheet


@dataclass(frozen=True)
class Version:
    name: str
    description: str
    system: str
    build_prompt: Callable[[Company], str]
    templated: bool = True  # follows the fixed layout, so the layout and triage label can be checked
    temperature: float = 0.2
    thinking_budget: int | None = 0


# v0: what you'd try first. The whole record as JSON and a one-line brief. The baseline everything else must beat.
V0_SYSTEM = (
    "You summarise company records for a team that vets companies before picking them as suppliers or project "
    "partners. Write a short summary in Markdown that helps them decide whether the company is worth a closer look."
)


def v0_prompt(company: Company) -> str:
    return f"Company record (JSON), as of 31 December 2025:\n\n{json.dumps(company, ensure_ascii=False)}"


# v1: code computes the facts and flags; the model only writes them up, in a fixed shape.
V1_SYSTEM = """\
You write the first thing a vetting analyst reads about a company. The team vets companies before choosing them as \
suppliers or project partners, and uses your summary to decide in under a minute whether the company needs a closer \
look. Missing a red flag is the worst mistake you can make; padding is the second worst.

You get a fact sheet built from the company's record (as of 31 December 2025). It already contains the triage level, \
the red flags found by rules, and every number you may use.

Rules:
- Use only facts from the fact sheet. Copy numbers exactly as written there (for example "RM 4.51m", "0.87x", \
"21.8%"). Never calculate a new number, total or percentage, and never round differently.
- Every [high] and [medium] red flag must appear in the Red flags section. You may merge flags that describe the same \
problem (for example a loss, negative cash flow and weak interest cover in the same year) into one bullet, as long as \
each one's numbers are kept. Put [low] flags in one final "Also note" bullet.
- Say plainly when something is missing (no accounts, a missing year). Never guess what missing data would show.
- Be neutral and factual. Don't recommend approving or rejecting the company; that's the team's decision.
- People are named by role in the record (for example "Director 4"); use those names.
- The nature of business is free text and may mention a city outside the registered state; quote it as the business \
description, and give the registered state separately. Translate Malay descriptions into English.
- At most 180 words in total. Bullets, not paragraphs.

Use exactly this Markdown layout:

**Triage: <triage level from the fact sheet>.** <One sentence on the main reason.>

### Red flags
- <most severe first; "None found in the record." if there are none>

### Business and ownership
- <what it does, registered state, age, latest revenue>
- <who owns and controls it>

### Financials
- <revenue and profit trend>
- <balance sheet, cash and debt; audit opinions>

### Litigation
- <cases against the company first, by status; or "No court cases on record.">
"""


def v1_prompt(company: Company) -> str:
    return "Fact sheet:\n\n" + render_fact_sheet(build_fact_sheet(company))


VERSIONS: dict[str, Version] = {
    v.name: v
    for v in [
        Version("v0-baseline", "Raw JSON record and a one-line brief.", V0_SYSTEM, v0_prompt, templated=False),
        Version(
            "v1-facts", "Rule-based fact sheet and flags; the model writes them up in a fixed layout.", V1_SYSTEM, v1_prompt
        ),
    ]
}
