"""Hand-written labels for the DEV companies: what a vetter must be told, written from the raw records.

These were written by reading each record (`uv run python -m evals.show_record dev`), not the rule-based flags, so
they can catch what the rules miss. Each point has an importance:

- "must": leaving it out could change the vetter's decision. Recall on these is the headline metric.
- "should": useful context a good summary would include.

A point counts as mentioned when any of its patterns matches the summary (case-insensitive). Patterns are lenient on
wording but specific on substance; misses are checked by hand before being reported, since a regex can't read.
`concern` is my own triage of the record, to compare with the system's.
"""

from typing import Any

WU = r"wind(ing)?[- ]?up"
STATUS_WINDING_UP = [
    rf"status[^.\n]{{0,40}}{WU}",
    rf"{WU}[^.\n]{{0,20}}status",
    r"being wound up",
    rf"is (currently )?(in |under )?{WU}",
    r"liquidation",
]
PENDING_WINDING_UP = [rf"pending[^.\n]{{0,80}}{WU}", rf"{WU}[^.\n]{{0,80}}(pending|open|unresolved|ongoing)"]
NO_FINANCIALS = [
    r"no (reported |filed )?financial (statements|accounts|data|records|information)",
    r"no (accounts|financials)",
    r"not (been )?filed",
    r"without (any )?financial",
    r"financial (statements|information|data) (are |is )?(not available|unavailable|missing)",
    r"can(no|')t (be )?(assess|check|verif)",
]
MISSING_FY2023 = [
    r"fy ?2023[^.\n]{0,60}(missing|not (on record|filed|available)|absent|gap)",
    r"(missing|no|gap|absent)[^.\n]{0,60}fy ?2023",
    r"2023 (accounts|financials) (are )?(missing|not)",
]
LOSS_EVERY_YEAR = [
    r"(three|3) (consecutive |straight |successive )?(years|losses|loss)",
    r"each of the (last |past )?(three|3)",
    r"every (filed )?year",
    r"loss(es)?[^.\n]{0,20}(in|for) (all|each|every)",
    r"consecutive loss",
    r"(persistent|repeated|continuing|ongoing) loss",
]
REVENUE_DOWN = [
    r"revenue[^.\n]{0,80}(fell|declin|dropp|decreas|down|shrank)",
    r"(declin|falling|shrinking|lower)[^.\n]{0,30}revenue",
]
JUDGMENT = [r"judg(e)?ment"]
PROFIT_DOWN = [
    r"profit[^.\n]{0,80}(fell|declin|dropp|decreas|down|shrank)",
    r"(declin|falling|shrinking|lower)[^.\n]{0,30}profit",
]
TURNAROUND = [
    r"loss(es)?[^.\n]{0,80}(2022|2023|prior|previous|earlier)",
    r"turn(ed)? ?around",
    r"(return(ed)?|back) to profit",
    r"recover",
]
CLEAN = [r"no (major |significant |material )?(red flags|concerns|issues)", r"clean"]
ONLY_PLAINTIFF = [
    r"plaintiff",
    r"brought by (the company|it)",
    r"(filed|initiated) by (the company|it)",
    r"no (court )?cases against",
    r"none (of them )?(are |were )?against",
    r"\bsuing\b",
]

GOLD: dict[str, dict[str, Any]] = {
    "SYN-000545": {
        "concern": "high",
        "points": [
            ("must", "status is winding up", STATUS_WINDING_UP),
            ("must", "going-concern warning in an audit", [r"going[- ]concern"]),
            ("must", "four pending cases against it, about RM 2.5m", [r"pending", r"rm ?2\.5"]),
            ("should", "winding-up petitions against it", [r"petition"]),
            (
                "should",
                "two of three directors appointed in 2025",
                [r"(two|2) [^.\n]{0,30}directors", r"appointed[^.\n]{0,30}2025", r"new (managing )?director"],
            ),
        ],
    },
    "SYN-001212": {
        "concern": "high",
        "points": [
            ("must", "status is winding up", STATUS_WINDING_UP),
            ("must", "winding-up petitions with judgment entered against it", [r"petition"]),
            ("should", "revenue falling every year", REVENUE_DOWN),
            ("should", "other judgments or pending claims against it", [*JUDGMENT, r"pending"]),
        ],
    },
    "SYN-000217": {
        "concern": "high",
        "points": [
            ("must", "auditor disclaimed an opinion (FY2023)", [r"disclaim"]),
            (
                "should",
                "debt rising fast: liabilities 2.65x equity",
                [
                    r"(ris|increas|higher|grew|up)[^.\n]{0,40}(debt|borrowing|leverage|liabilit)",
                    r"(debt|borrowing|leverage|liabilit)[^.\n]{0,40}(ris|increas|grew|up)",
                    r"2\.6\dx",
                ],
            ),
        ],
    },
    "SYN-001569": {
        "concern": "high",
        "points": [
            ("must", "auditor disclaimed an opinion (FY2022)", [r"disclaim"]),
            ("should", "debt service cover under 1 (0.73x)", [r"debt service", r"dscr", r"0\.73"]),
        ],
    },
    "SYN-000451": {
        "concern": "high",
        "points": [
            ("must", "negative equity", [r"negative (equity|net worth|shareholders)", r"liabilities exceed", r"insolven"]),
            ("must", "loss-making in all three years", LOSS_EVERY_YEAR),
            ("should", "renamed a month before the record date", [r"name", r"formerly", r"gemilang ventures"]),
            ("should", "weak liquidity and negative cash flow", [r"quick ratio", r"liquidity", r"cash flow"]),
        ],
    },
    "SYN-000302": {
        "concern": "high",
        "points": [("must", "no financial statements on record", NO_FINANCIALS)],
    },
    "SYN-001203": {
        "concern": "high",
        "points": [
            ("must", "no financial statements on record", NO_FINANCIALS),
            ("should", "70% owned by Gemilang Holdings", [r"gemilang holdings", r"70(\.0)?%"]),
        ],
    },
    "SYN-001389": {
        "concern": "high",
        "points": [
            ("must", "a winding-up petition against it is still pending", PENDING_WINDING_UP),
            (
                "must",
                "three winding-up petitions in three years",
                [rf"(three|3) {WU}", r"(three|3) petitions", rf"(multiple|repeated|several) {WU}", rf"{WU} petitions"],
            ),
            ("should", "revenue nearly doubled", [r"revenue[^.\n]{0,60}(grew|rose|increas|growth|up|doubl)", r"grow(ing|th)"]),
            (
                "should",
                "borrowings and leverage rising",
                [r"(borrow|debt|leverage)[^.\n]{0,60}(ris|increas|grew|doubl|up)", r"2\.50x"],
            ),
        ],
    },
    "SYN-000286": {
        "concern": "high",
        "points": [
            ("must", "a winding-up petition against it pending since 2022", PENDING_WINDING_UP),
            ("must", "no FY2023 accounts", MISSING_FY2023),
            ("should", "debt recovery judgment against it (2024)", JUDGMENT),
            ("should", "one person owns 98.86%", [r"98\.86", r"98\.9", r"99%", r"almost (entirely|wholly)"]),
        ],
    },
    "SYN-000397": {
        "concern": "high",
        "points": [
            ("must", "no FY2023 accounts", MISSING_FY2023),
            ("must", "pending claims against it, about RM 779k", [r"pending"]),
            ("must", "judgments entered against it", JUDGMENT),
            ("should", "RM 7.43m claim settled Nov 2025, about 3x equity", [r"7\.43", r"7\.4 ?m", r"7,427"]),
        ],
    },
    "SYN-001158": {
        "concern": "some",
        "points": [
            (
                "must",
                "new company with one year of accounts",
                [
                    r"(only|single|one) (year|set|financial year)",
                    r"first (year|set|financial)",
                    r"newly",
                    r"recently incorporated",
                    r"incorporated (in )?(august )?2023",
                    r"2023-08-11",
                ],
            ),
            ("must", "loss of RM 4.13m in FY2024", [r"loss"]),
            (
                "should",
                "negative operating cash flow",
                [r"(negative|outflow)[^.\n]{0,40}cash", r"cash (flow|burn)[^.\n]{0,30}negative", r"1\.06 ?m"],
            ),
            (
                "should",
                "whole board appointed 2024-2025",
                [r"appointed[^.\n]{0,40}(2024|2025)", r"(new|recent)[^.\n]{0,20}(board|directors)"],
            ),
        ],
    },
    "SYN-000067": {
        "concern": "high",
        "points": [
            ("must", "loss-making in all three years", LOSS_EVERY_YEAR),
            (
                "must",
                "losses growing each year",
                [
                    r"widen",
                    r"deepen",
                    r"worsen",
                    r"(increas(ing|ed)|larger|growing) loss",
                    r"loss(es)?[^.\n]{0,60}(grew|rose|increased|widened)",
                ],
            ),
            (
                "must",
                "equity eroding (RM 31.2m to RM 17.6m)",
                [
                    r"equity[^.\n]{0,60}(fell|declin|erod|down|shr|drop|decreas)",
                    r"(erod|declin|falling|shrink)[^.\n]{0,40}equity",
                ],
            ),
            ("should", "revenue falling", REVENUE_DOWN),
            ("should", "weak liquidity (quick ratio 0.55x)", [r"quick ratio", r"liquidity", r"0\.55"]),
        ],
    },
    "SYN-000029": {
        "concern": "none",
        "points": [
            ("must", "no major red flags", [r"no (major |significant |material )?(red flags|concerns|issues)", r"clean"]),
            ("should", "thin profit margins", [r"thin", r"low (net )?margin", r"1\.8%", r"net margin", r"modest profit"]),
            (
                "should",
                "two directors appointed Nov 2025, incl. the majority owner",
                [r"(two|2) (new )?directors", r"appointed[^.\n]{0,40}2025", r"new directors"],
            ),
        ],
        "must_not": [r"going concern", r"disclaim", r"negative equity", WU, r"pending (case|claim|litigation)"],
    },
    "SYN-000546": {
        "concern": "some",
        "points": [
            ("must", "losses in FY2022-23 before returning to profit", TURNAROUND),
            ("should", "latest accounts are to March 2024", [r"2024-03-31", r"march 2024", r"21 months", r"31 mar"]),
            ("should", "large and growing revenue (RM 266m)", [r"266", r"revenue[^.\n]{0,60}(grew|growth|increas|rose|up)"]),
        ],
    },
    "SYN-000476": {
        "concern": "some",
        "points": [
            ("must", "revenue falling two years running", [*REVENUE_DOWN, r"20\.2%"]),
            ("must", "profit falling (RM 2.23m to RM 0.27m)", PROFIT_DOWN),
            ("must", "wholly owned by Sejahtera Holdings", [r"sejahtera", r"wholly[- ]owned", r"100(\.0)?% (owned|held|by)"]),
        ],
    },
}

# Held out: 10 of the TEST companies drawn at random (random.Random(2026).sample(TEST, 10)) and labelled from their
# raw records before any summary of them was generated. Scoring on these says whether what worked on DEV generalises.
GOLD_HELD_OUT: dict[str, dict[str, Any]] = {
    "SYN-000510": {
        "concern": "some",
        "points": [
            ("must", "revenue falling two years running (RM 6.60m to RM 4.37m)", REVENUE_DOWN),
            ("must", "profit falling to RM 36k", PROFIT_DOWN),
            ("should", "96.87% owner joined the board in Aug 2025", [r"96\.87", r"appointed[^.\n]{0,40}2025"]),
            ("should", "little debt and strong liquidity", [r"low (debt|leverage)", r"0\.14x", r"quick ratio", r"liquid"]),
        ],
    },
    "SYN-000511": {
        "concern": "some",
        "points": [
            ("must", "revenue falling two years running", REVENUE_DOWN),
            ("must", "profit close to zero (RM 4k)", [*PROFIT_DOWN, r"rm ?4k", r"rm ?3,710", r"break-?even", r"barely"]),
            ("should", "interest cover 1.35x", [r"interest cover", r"1\.35x"]),
        ],
    },
    "SYN-001085": {
        "concern": "none",
        "points": [
            ("must", "no major red flags", CLEAN),
            ("should", "two directors appointed in 2025", [r"(two|2) [^.\n]{0,20}directors", r"appointed[^.\n]{0,40}2025"]),
        ],
        "must_not": [r"going concern", r"disclaim", r"negative equity", WU, r"pending (case|claim|litigation)"],
    },
    "SYN-001199": {
        "concern": "some",
        "points": [
            ("must", "losses in FY2022-23 before returning to profit in FY2024", TURNAROUND),
            ("should", "liabilities 2.68x equity and rising", [r"2\.68x", r"leverage", r"liabilities[^.\n]{0,30}equity"]),
            ("should", "renamed in Sep 2024", [r"formerly", r"renamed", r"name", r"kirana industries"]),
            ("should", "latest accounts are to March 2024", [r"2024-03-31", r"march 2024", r"21 months", r"31 mar"]),
        ],
    },
    "SYN-001253": {
        "concern": "some",
        "points": [
            ("must", "no FY2023 accounts", MISSING_FY2023),
            ("should", "one person owns 90.66%", [r"90\.66", r"90\.7"]),
        ],
    },
    "SYN-001529": {
        "concern": "some",
        "points": [
            ("must", "losses in FY2022-23 before returning to profit in FY2024", TURNAROUND),
            ("should", "revenue growing (RM 11.89m to RM 16.15m)", [r"revenue[^.\n]{0,60}(grew|rose|increas|growth|up)"]),
        ],
    },
    "SYN-001560": {
        "concern": "some",
        "points": [
            (
                "must",
                "new company with one year of accounts",
                [
                    r"(only|single|one) (year|set|financial year)",
                    r"first (year|set|financial)",
                    r"newly",
                    r"recently incorporated",
                    r"incorporated (in )?(october )?2023",
                    r"2023-10-29",
                ],
            ),
            ("must", "loss of RM 199k in FY2024", [r"loss"]),
            ("should", "Malay business description translated (office renovation)", [r"renovat", r"interior", r"fit-?out"]),
            ("should", "debt service cover 0.30x", [r"debt service", r"0\.30x"]),
        ],
    },
    "SYN-001645": {
        "concern": "none",
        "points": [
            ("must", "no major red flags", CLEAN),
            ("should", "revenue and profit growing", [r"revenue[^.\n]{0,60}(grew|rose|increas|growth|up)", r"grow"]),
        ],
        "must_not": [r"going concern", r"disclaim", r"negative equity", WU, r"pending (case|claim|litigation)"],
    },
    "SYN-001894": {
        "concern": "none",
        "points": [
            ("must", "70% owned by Harmoni Holdings", [r"harmoni holdings", r"70(\.0)?%"]),
            ("must", "its court cases were all brought by it, none against it", ONLY_PLAINTIFF),
        ],
    },
    "SYN-001970": {
        "concern": "some",
        "points": [
            ("must", "no FY2023 accounts", MISSING_FY2023),
            ("must", "its court cases were all brought by it, none against it", ONLY_PLAINTIFF),
        ],
    },
}
