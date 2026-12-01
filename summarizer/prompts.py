"""The prompt for each version of the summaries. A version is a fixed prompt plus fixed model settings."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from summarizer.data import Company
from summarizer.facts import build_fact_sheet, render_fact_sheet

BATCH_INSTRUCTIONS = """

You will get several companies in one message, each under its own "=== Company: <registration number> ===" header. \
Write one summary per company, each as if it were the only one: use only that company's own data, and never carry a \
fact from one company over to another. Return JSON with one entry per company, in the order given: \
{"summaries": [{"registrationNumber": "...", "summary": "<the Markdown summary>"}]}.
"""

BATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "summaries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"registrationNumber": {"type": "string"}, "summary": {"type": "string"}},
                "required": ["registrationNumber", "summary"],
            },
        }
    },
    "required": ["summaries"],
}


@dataclass(frozen=True)
class Version:
    name: str
    description: str
    instructions: str
    build_prompt: Callable[[Company], str]
    batch_size: int = 5  # companies per request: the free tier allows only 20 requests a day
    headings: tuple[str, ...] = ()  # the layout's section headings, so the checks can tell if it was followed
    extended_rules: bool = False  # whether the fact sheet includes the v2 trend flags
    temperature: float = 0.2
    thinking_budget: int | None = 0

    @property
    def system(self) -> str:
        return self.instructions + (BATCH_INSTRUCTIONS if self.batch_size > 1 else "")

    def prompt_for(self, companies: list[Company]) -> str:
        if self.batch_size == 1:
            return self.build_prompt(companies[0])
        return "\n\n".join(f"=== Company: {c['registrationNumber']} ===\n{self.build_prompt(c)}" for c in companies)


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


# v2: what the DEV results showed v1 lacked. More rules (trends across years, repeated petitions, a large recent
# claim, cases the company brought itself), and a shorter layout that states each fact once.
V2_SYSTEM = """\
You write the first thing a vetting analyst reads about a company. The team vets companies before choosing them as \
suppliers or project partners, and uses your summary to decide in under a minute whether the company needs a closer \
look. Missing a red flag is the worst mistake you can make; padding and repetition are the second worst.

You get a fact sheet built from the company's record (as of 31 December 2025). It already contains the triage level, \
the red flags found by rules, and every number you may use.

Rules:
- Use only facts from the fact sheet. Copy numbers exactly as written there (for example "RM 4.51m", "0.87x", \
"21.8%"). Never calculate a new number, total or percentage, and never round differently.
- Every [high] and [medium] flag must appear under Red flags, most severe first, each with its numbers. Merge flags \
about the same problem into one bullet (for example a loss, negative cash flow and weak cover in the same year).
- State each fact once. Don't repeat a red flag in another section.
- Say plainly when something is missing (no accounts, a missing year). Never guess what missing data would show.
- If every court case was brought by the company itself, say so: those are claims it is making, not claims against it.
- Be neutral and factual. Don't recommend approving or rejecting the company; that's the team's decision.
- People are named by role in the record (for example "Director 4"); use those names.
- The nature of business is free text and may mention a city outside the registered state; give it as the business \
description, and the registered state separately. Translate Malay descriptions into English.
- At most 150 words in total.

Use exactly this Markdown layout:

**Triage: <triage level from the fact sheet>.** <One sentence on the main reason.>

### Red flags
- <one bullet per problem, most severe first; "None found in the record." if there are none>

### Also worth knowing
- <[low] flags, strengths, and litigation not already covered above; at most 3 bullets>

### Profile
- <what it does, registered state, age, latest revenue, and who owns it, in one or two sentences>
"""


def v2_prompt(company: Company) -> str:
    return "Fact sheet:\n\n" + render_fact_sheet(build_fact_sheet(company, extended=True))


V0_DESCRIPTION = "Raw JSON record and a one-line brief."
V1_DESCRIPTION = "Rule-based fact sheet and flags; the model writes them up in a fixed layout."
V2_DESCRIPTION = "v1 plus trend and litigation-pattern flags, in a shorter layout that states each fact once."
V1_HEADINGS = ("### Red flags", "### Business and ownership", "### Financials", "### Litigation")
V2_HEADINGS = ("### Red flags", "### Also worth knowing", "### Profile")

VERSIONS: dict[str, Version] = {
    v.name: v
    for v in [
        # One company per request: the first runs, kept to measure whether batching changes quality.
        Version("v0-baseline-single", V0_DESCRIPTION, V0_SYSTEM, v0_prompt, batch_size=1),
        Version("v1-facts-single", V1_DESCRIPTION, V1_SYSTEM, v1_prompt, batch_size=1, headings=V1_HEADINGS),
        Version("v0-baseline", V0_DESCRIPTION, V0_SYSTEM, v0_prompt),
        Version("v1-facts", V1_DESCRIPTION, V1_SYSTEM, v1_prompt, headings=V1_HEADINGS),
        Version("v2-trends", V2_DESCRIPTION, V2_SYSTEM, v2_prompt, headings=V2_HEADINGS, extended_rules=True),
    ]
}
