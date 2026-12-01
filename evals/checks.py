"""Automatic checks on one summary. None of them call a model, so every version can be re-scored for free.

1. Faithfulness: every number in the summary must match a number in the record (or one simply derived from it).
2. Gold recall (DEV only): which hand-labelled points the summary mentions.
3. Flag recall: which [high] and [medium] rule-based flags the summary mentions.
4. Contradictions: claims the record rules out, like litigation when there are no cases.
5. Format: length, and for the templated versions, the layout and triage label.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from evals.gold import (
    GOLD,
    GOLD_HELD_OUT,
    JUDGMENT,
    LOSS_EVERY_YEAR,
    NO_FINANCIALS,
    PROFIT_DOWN,
    REVENUE_DOWN,
    STATUS_WINDING_UP,
    TURNAROUND,
    WU,
)
from summarizer.data import Company
from summarizer.facts import INTEREST_COVER_MIN, build_fact_sheet

FLAG_PATTERNS: dict[str, list[str]] = {
    "status_not_active": STATUS_WINDING_UP,
    "winding_up_petition_open": [r"petition"],
    "audit_opinion": [r"disclaim", r"going[- ]concern", r"material uncertainty", r"(?<!un)qualified opinion", r"adverse"],
    "no_financials": NO_FINANCIALS,
    "negative_equity": [r"negative (equity|net worth|shareholders)", r"liabilities exceed", r"insolven"],
    "loss_streak": [*LOSS_EVERY_YEAR, r"(two|2) (consecutive |straight )?(years|losses)", r"both years", r"loss-making"],
    "loss_latest": [r"loss"],
    "negative_operating_cash_flow": [
        r"(negative|outflow)[^.\n]{0,40}cash",
        r"cash[^.\n]{0,40}negative",
        r"operating cash[^.\n]{0,30}-",
    ],
    "weak_interest_cover": [r"interest cover", r"interest coverage"],
    "weak_debt_service": [r"debt service", r"dscr", r"debt (payments|repayments)"],
    "weak_liquidity": [r"quick ratio", r"liquidity"],
    "high_leverage": [r"leverage", r"liabilities[^\n]{0,30}equity", r"gearing"],
    "revenue_drop": REVENUE_DOWN,
    "missing_years": [r"no accounts", r"missing", r"not (on record|filed|available)", r"\bgap"],
    "pending_claims_against": [r"pending"],
    "judgments_against": JUDGMENT,
    "profit_decline": PROFIT_DOWN,
    "equity_erosion": [
        r"equity[^.\n]{0,60}(fell|declin|erod|down|shr|drop|decreas)",
        r"(erod|declin|falling|shrink)[^.\n]{0,40}equity",
    ],
    "recovered_from_losses": TURNAROUND,
    "repeated_winding_up_petitions": [rf"(two|three|2|3|multiple|repeated|several) {WU} petitions", rf"{WU} petitions"],
    "large_recent_claim": [
        r"\d+\.\d+x (its |of )?(latest )?equity",
        r"(settled|judgment)[^.\n]{0,100}(equity|latest accounts)",
    ],
}

TRIAGE = re.compile(r"Triage:\s*(High concern|Some concerns|No major concerns found)", re.IGNORECASE)
GOLD_CONCERN = {"high": "High concern", "some": "Some concerns", "none": "No major concerns found"}

# Numbers that are labels, not facts: registration and case numbers, and placeholder names like "Director 4".
LABELS = re.compile(
    r"SYN-\d+|CASE-[\w-]+|(Directors?|Shareholders?|Audit Firms?)\s+\d+((,\s*|,?\s+and\s+)\d+\b)*", re.IGNORECASE
)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
NUMBER_WORDS = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
NUMBER_PATTERNS = [
    ("date", re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")),
    ("day_month_year", re.compile(rf"\b(\d{{1,2}})\s+{MONTH},?\s+(\d{{4}})\b", re.IGNORECASE)),
    ("month_day_year", re.compile(rf"\b{MONTH}\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE)),
    ("month_year", re.compile(rf"\b{MONTH}\s+(\d{{4}})\b", re.IGNORECASE)),
    ("money", re.compile(r"-?(?:RM|MYR)\s?-?([\d,]*\.?\d+)\s?(k|m|mil|million|bn|billion)?\b", re.IGNORECASE)),
    ("money", re.compile(r"-?([\d,]*\.?\d+)\s?(million|billion)\b", re.IGNORECASE)),  # "30.84 million", no currency
    # The first number of a range can't be a year: "2.22% in 2022 to 1.81%" isn't a range from 2022.
    ("percent_range", re.compile(r"(?<![\d.])(?!(?:19|20)\d{2}\b)(\d[\d,]*\.?\d*)\s?(?:-|\u2013|to)\s?(\d[\d,]*\.?\d*)\s?%")),
    ("percent", re.compile(r"(-?[\d,]*\.?\d+)\s?%")),
    ("multiple", re.compile(r"(-?\d*\.?\d+)\s?x\b")),
    ("year", re.compile(r"\bFY\s?(\d+)\b", re.IGNORECASE)),  # any length, so a typo like "FY22024" is caught
    ("year", re.compile(r"\b((?:19|20)\d{2})\b")),
    # Number words used as counts; "two decades" or "three years" are durations, not counts.
    ("word", re.compile(rf"\b({'|'.join(NUMBER_WORDS)})\b(?![\s-]+(?:decades?|years?|months?)\b)", re.IGNORECASE)),
    ("plain", re.compile(r"(?<![\w.])(\d[\d,]*\.?\d*)(?![\w.]*\d)")),
]
UNITS = {"k": 1e3, "m": 1e6, "mil": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}

# Which ratios are written as percentages and which as multiples, so a wrong figure can't match a ratio of another kind.
PERCENT_METRICS = {
    "grossProfitMargin",
    "operatingProfitMargin",
    "ebitdaMargin",
    "operatingExpenseRatio",
    "netProfitMargin",
    "taxEfficiencyRatio",
    "cashToRevenueRatio",
    "operatingCashFlowMargin",
    "accrualRatio",
    "fixedAssetComposition",
    "depreciationToAssetRatio",
}
MULTIPLE_METRICS = {
    "quickRatio",
    "cashRatio",
    "inventoryTurnover",
    "receivablesTurnover",
    "assetTurnoverRatio",
    "leverageRatio",
    "interestCoverageRatio",
    "debtServiceCoverageRatio",
}


def any_match(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


@dataclass
class Mention:
    kind: str
    raw: str
    value: float | str
    decimals: int = 0
    unit: float = 1.0


def _number(kind: str, raw: str, digits: str, unit: float = 1.0) -> Mention:
    digits = digits.replace(",", "")
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    return Mention(kind, raw, abs(float(digits)), decimals, unit)


def _mentions(kind: str, m: re.Match[str]) -> list[Mention]:
    raw = m.group().strip()
    match kind:
        case "date":
            return [Mention("date", raw, m.group(1))]
        case "day_month_year":
            month = MONTHS.index(m.group(2).lower()) + 1
            return [Mention("date", raw, f"{m.group(3)}-{month:02d}-{int(m.group(1)):02d}")]
        case "month_day_year":
            month = MONTHS.index(m.group(1).lower()) + 1
            return [Mention("date", raw, f"{m.group(3)}-{month:02d}-{int(m.group(2)):02d}")]
        case "month_year":
            return [Mention("month", raw, f"{m.group(2)}-{MONTHS.index(m.group(1).lower()) + 1:02d}")]
        case "money":
            return [_number("money", raw, m.group(1), UNITS.get((m.group(2) or "").lower(), 1.0))]
        case "percent_range":
            return [_number("percent", raw, m.group(1)), _number("percent", raw, m.group(2))]
        case "word":
            return [Mention("count", raw, float(NUMBER_WORDS.index(m.group(1).lower()) + 2))]
        case "year" if len(m.group(1)) == 2:  # "FY22" is short for FY2022
            return [Mention("year", raw, 2000.0 + int(m.group(1)))]
        case _:
            return [_number(kind, raw, m.group(1))]


def extract_numbers(text: str) -> list[Mention]:
    """Find numbers in the summary, most specific pattern first, so "RM 4.5m" isn't also read as a plain 4.5."""
    masked = LABELS.sub(lambda m: " " * len(m.group()), text)
    mentions: list[Mention] = []
    for kind, pattern in NUMBER_PATTERNS:
        for m in pattern.finditer(masked):
            mentions += _mentions(kind, m)
            masked = masked[: m.start()] + " " * (m.end() - m.start()) + masked[m.end() :]
    return mentions


def _walk_numbers(value: Any) -> list[float]:
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, int | float):
        return [float(value)]
    if isinstance(value, dict):
        return [n for v in value.values() for n in _walk_numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _walk_numbers(v)]
    return []


def _walk_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _walk_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _walk_strings(v)]
    return []


def reference_values(company: Company) -> dict[str, set[float] | set[str]]:
    """Every number a faithful summary could state: the record's own, plus simple ones derived from it."""
    sheet = build_fact_sheet(company)
    fin, lit, people = sheet["financials"], sheet["litigation"], sheet["people"]
    raw = _walk_numbers(company)
    years = sorted(company["financials"]["years"], key=lambda y: y["financialYear"])
    metrics = [(k, abs(v)) for y in years for g in y["ratiosAndMetrics"].values() for k, v in g.items() if v is not None]
    ratios = [v for _, v in metrics]
    percents = {v * 100 for k, v in metrics if k in PERCENT_METRICS} | {s["percentage"] for s in people["shareholders"]}
    percents.add(people["directorOwnedPercent"])
    for a, b in pairwise(years):
        for key in ("revenue", "profitAfterTax", "totalEquity", "borrowings"):
            if a["statements"][key]:
                percents.add(abs(b["statements"][key] / a["statements"][key] - 1) * 100)
    if len(years) > 2:
        for key in ("revenue", "profitAfterTax", "totalEquity", "borrowings"):
            if years[0]["statements"][key]:
                percents.add(abs(years[-1]["statements"][key] / years[0]["statements"][key] - 1) * 100)
    if "pendingClaimsShareOfEquity" in lit:
        percents.add(lit["pendingClaimsShareOfEquity"] * 100)

    cases = lit["cases"]
    claim_sums = {
        sum(c["claimAmount"] for c in cases if c["role"] == role and (status is None or c["status"] == status))
        for role in ("defendant", "plaintiff")
        for status in (None, "Pending", "Judgment entered", "Settled", "Withdrawn", "Dismissed")
    }
    money = {abs(v) for v in raw} | claim_sums | {sum(c["claimAmount"] for c in cases)}
    counts = {
        len(people["directors"]),
        len(people["shareholders"]),
        len(cases),
        lit["againstCount"],
        lit["broughtCount"],
        len(lit["pendingAgainst"]),
        len(lit["judgmentsAgainst"]),
        len(lit["windingUpAgainst"]),
        len(people["directorsAppointedLast12Months"]),
        len(years),
        len(fin.get("lossYears", [])),
        sheet["ageYears"],
        sheet["ageYears"] + 1,
    }
    counts |= {len([c for c in cases if c["status"] == s]) for s in {c["status"] for c in cases}}
    counts |= {len([c for c in cases if c["caseType"] == t]) for t in {c["caseType"] for c in cases}}
    counts |= {len([c for c in cases if c["filedOn"][:4] == y]) for y in {c["filedOn"][:4] for c in cases}}
    if fin["years"]:
        counts.add(fin["latestAccountsAgeMonths"])
    counts.add(12)  # the fact sheet's "appointed in the last 12 months" window
    dates = {s for s in _walk_strings(company) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s)} | {"2025-12-31"}
    years_mentioned = {int(d[:4]) for d in dates} | set(fin.get("missingYears", []))
    # The fact sheet states the interest cover threshold ("below 1.5x") and each claim's size against equity.
    multiples = {v for k, v in metrics if k in MULTIPLE_METRICS} | {INTEREST_COVER_MIN}
    if fin.get("latest") and fin["latest"]["totalEquity"] > 0:
        multiples |= {c["claimAmount"] / fin["latest"]["totalEquity"] for c in cases}
    return {
        "money": money,
        "percent": percents,
        "multiple": multiples,
        "count": {float(c) for c in counts},
        "year": {float(y) for y in years_mentioned},
        "date": dates,
        "plain": {float(c) for c in counts} | set(ratios) | {abs(v) for v in raw},
    }


def is_supported(mention: Mention, refs: dict[str, set[float] | set[str]]) -> bool:
    if mention.kind == "date":
        return mention.value in refs["date"]
    if mention.kind == "month":
        return any(str(d).startswith(str(mention.value)) for d in refs["date"])
    value = float(mention.value) * mention.unit
    pool = refs[mention.kind]
    if mention.kind == "plain":
        pool = pool | refs["money"] | refs["year"]
    # A number shown to d decimals may be rounded (up to half a unit either way) or cut off (up to a unit below).
    unit = 10 ** (-mention.decimals) * mention.unit
    return any(-unit / 2 - 1e-9 <= float(ref) - value < unit for ref in pool if isinstance(ref, int | float))


@dataclass
class Result:
    registration_number: str
    words: int
    numbers: int = 0
    unsupported: list[str] = field(default_factory=list)
    flags_expected: list[str] = field(default_factory=list)
    flags_missed: list[str] = field(default_factory=list)
    high_flags_expected: list[str] = field(default_factory=list)
    high_flags_missed: list[str] = field(default_factory=list)
    gold_must: int = 0
    gold_must_missed: list[str] = field(default_factory=list)
    gold_should: int = 0
    gold_should_missed: list[str] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)
    layout_ok: bool | None = None
    triage: str | None = None
    triage_expected_rules: str = ""
    triage_expected_gold: str | None = None


LITIGATION_WORDS = [r"\b(defendant|plaintiff|lawsuit)\b", r"pending (case|claim)", r"judg(e)?ment entered", r"\bpetition"]
AUDIT_PROBLEM_WORDS = [r"disclaim", r"going[- ]concern", r"(?<!un)qualified opinion", r"adverse opinion"]


COUNT = rf"(\d+|{'|'.join(NUMBER_WORDS)})"


def _count(word: str) -> int:
    return int(word) if word.isdigit() else NUMBER_WORDS.index(word.lower()) + 2


def _count_claims(sheet: dict[str, Any], text: str) -> list[str]:
    """A number can exist in the record and still be attached to the wrong thing, so check the common counts directly."""
    lit, people = sheet["litigation"], sheet["people"]
    cases_list = lit["cases"]
    pending = {len(lit["pendingAgainst"]), len(lit["pendingAgainst"]) + len(lit["pendingBrought"])}
    # Counts of a subset are fine too: "four cases filed in 2025", "two pending tenancy disputes".
    subsets = [{c[key] for c in cases_list} for key in ("caseType", "status", "role")]
    cases = {len(cases_list), lit["againstCount"], lit["broughtCount"]}
    cases |= {sum(c["filedOn"][:4] == year for c in cases_list) for year in {c["filedOn"][:4] for c in cases_list}}
    for key, values in zip(("caseType", "status", "role"), subsets, strict=True):
        cases |= {sum(c[key] == v for c in cases_list) for v in values}
    pending |= {sum(c["status"] == "Pending" and c["caseType"] == t for c in cases_list) for t in subsets[0]}
    holders = {s["name"] for s in people["shareholders"]}
    directors = {
        len(people["directors"]),
        len(people["directorsAppointedLast12Months"]),
        sum(d["name"] in holders for d in people["directors"]),
    }
    out: list[str] = []
    for pattern, allowed, what in [
        (rf"\b{COUNT} pending\b", pending, "pending cases"),
        (rf"\b{COUNT} (?:court |legal )?(?:cases|lawsuits)\b", cases | pending, "cases"),
        (rf"\b{COUNT} (?:new )?directors\b", directors, "directors"),
    ]:
        wrong = [m.group() for m in re.finditer(pattern, text, re.IGNORECASE) if _count(m.group(1)) not in allowed]
        out += [f"says {claim!r}, but the record has {sorted(allowed)} {what}" for claim in wrong]
    return out + _petition_claims(cases_list, text)


def _petition_claims(cases_list: list[dict[str, Any]], text: str) -> list[str]:
    """ "Two winding-up petitions in 2025" when there was one is a real miscount, so a named year is checked too."""
    petitions = [c for c in cases_list if "winding" in c["caseType"].lower()]
    statuses = {c["status"] for c in petitions}
    allowed = {len(petitions), sum(c["status"] != "Pending" for c in petitions)}
    allowed |= {sum(c["status"] == s for c in petitions) for s in statuses}
    out: list[str] = []
    pattern = rf"\b{COUNT} (?:past |pending |separate )?(?:winding[- ]up )?petitions\b(?:[^.,;\n]{{0,30}}?\bin (\d{{4}})\b)?"
    for m in re.finditer(pattern, text, re.IGNORECASE):
        year = m.group(2)
        expected = {sum(c["filedOn"][:4] == year for c in petitions)} if year else allowed
        if _count(m.group(1)) not in expected:
            out.append(f"says {m.group()!r}, but the record has {sorted(expected)} winding-up petitions")
    return out


def _contradictions(company: Company, sheet: dict[str, Any], text: str) -> list[str]:
    out = _count_claims(sheet, text)
    lit, fin = sheet["litigation"], sheet["financials"]
    high = [f for f in sheet["flags"] if f["severity"] == "high"]
    if re.search(
        r"\bnot suitable\b|\b(do not|don't|should not) (engage|proceed|partner)|\brecommend(ed)? (approv|reject)", text, re.I
    ):
        out.append("makes the vetting decision for the team instead of informing it")
    if not lit["cases"] and any_match(LITIGATION_WORDS, text):
        out.append("mentions litigation, but there are no cases")
    if company["profile"]["status"] == "Active" and not lit["windingUpAgainst"] and re.search(WU, text, re.IGNORECASE):
        out.append("mentions winding up, but the company is Active with no winding-up petitions")
    if not fin.get("nonCleanOpinions") and any_match(AUDIT_PROBLEM_WORDS, text):
        out.append("mentions an audit problem, but every opinion is unqualified")
    if not fin["years"] and re.search(r"(revenue|profit|loss)[^.\n]{0,40}RM\s?\d", text, re.IGNORECASE):
        out.append("quotes financial figures, but there are no financial statements")
    if fin["years"] and fin["latest"]["totalEquity"] >= 0 and re.search(r"negative (equity|net worth)", text, re.IGNORECASE):
        out.append("says negative equity, but equity is positive")
    if high and re.search(r"no (major |significant |material )?(red flags|concerns)", text, re.IGNORECASE):
        out.append("says no concerns, but the rules raised high-severity flags")
    return out


def check(company: Company, summary: str, *, headings: Sequence[str] = (), extended_rules: bool = False) -> Result:
    """Score one summary. Flag recall always uses the fullest rule set: the question is whether the reader was told,
    not whether that version's rules knew. Triage is compared with the rules the version was given."""
    sheet = build_fact_sheet(company, extended=True)
    reg = company["registrationNumber"]
    own_rules = build_fact_sheet(company, extended=extended_rules)
    result = Result(reg, words=len(summary.split()), triage_expected_rules=own_rules["concernLevel"])

    refs = reference_values(company)
    mentions = extract_numbers(summary)
    result.numbers = len(mentions)
    result.unsupported = [m.raw for m in mentions if not is_supported(m, refs)]

    for flag in sheet["flags"]:
        if flag["severity"] == "low":
            continue
        result.flags_expected.append(flag["code"])
        mentioned = any_match(FLAG_PATTERNS[flag["code"]], summary)
        if not mentioned:
            result.flags_missed.append(flag["code"])
        if flag["severity"] == "high":
            result.high_flags_expected.append(flag["code"])
            if not mentioned:
                result.high_flags_missed.append(flag["code"])

    gold = GOLD.get(reg) or GOLD_HELD_OUT.get(reg)
    if gold:
        result.triage_expected_gold = GOLD_CONCERN[gold["concern"]]
        for importance, point, patterns in gold["points"]:
            missed = not any_match(patterns, summary)
            if importance == "must":
                result.gold_must += 1
                if missed:
                    result.gold_must_missed.append(point)
            else:
                result.gold_should += 1
                if missed:
                    result.gold_should_missed.append(point)
        ruled_out = [p for p in gold.get("must_not", []) if any_match([p], summary)]
        result.contradictions += [f"says '{p}', which the gold label rules out" for p in ruled_out]

    result.contradictions += _contradictions(company, sheet, summary)
    triage = TRIAGE.search(summary)
    result.triage = triage.group(1).capitalize() if triage else None
    if result.triage:
        result.triage = next(level for level in GOLD_CONCERN.values() if level.lower() == result.triage.lower())
    if headings:
        result.layout_ok = summary.lstrip().startswith("**Triage:") and all(h in summary for h in headings)
    return result
