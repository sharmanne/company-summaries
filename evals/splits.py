"""Which companies are used to develop the prompts, and which are held out to report on.

DEV was picked by hand to cover every kind of trouble in the data at least once, plus a few clean companies, so prompt
changes are tested against the cases that matter. TEST is everything else and is only scored, never read while tuning.
"""

from evals.gold import GOLD_HELD_OUT
from summarizer.data import load_companies

DEV = [
    "SYN-000545",  # winding up, going-concern warning, winding-up petitions, heavy litigation
    "SYN-001212",  # winding up yet profitable with low debt: the trap for a finance-only summary
    "SYN-000217",  # disclaimer of audit opinion
    "SYN-001569",  # disclaimer of audit opinion
    "SYN-000451",  # negative equity, repeated losses
    "SYN-000302",  # no financial statements filed
    "SYN-001203",  # no financial statements, corporate shareholder
    "SYN-001389",  # pending winding-up petition while Active
    "SYN-000286",  # pending winding-up petition, a missing financial year
    "SYN-000397",  # litigation, a missing financial year
    "SYN-001158",  # incorporated 2023, one year of accounts, loss-making
    "SYN-000067",  # large, repeated heavy losses
    "SYN-000029",  # clean, steady small company
    "SYN-000546",  # the largest company, clean
    "SYN-000476",  # wholly owned by a holding company
]

TEST = [c["registrationNumber"] for c in load_companies() if c["registrationNumber"] not in DEV]


def companies_in(split: str) -> list[str]:
    if split == "dev":
        return DEV
    if split == "test":
        return TEST
    if split == "all":
        return DEV + TEST
    if split == "held-out":
        return [reg for reg in TEST if reg in GOLD_HELD_OUT]
    return split.split(",")
