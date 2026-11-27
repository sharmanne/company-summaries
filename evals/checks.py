"""Automatic checks on one summary. None of them call a model, so every version can be re-scored for free.

1. Faithfulness: every number in the summary must match a number in the record (or one simply derived from it).
2. Gold recall (DEV only): which hand-labelled points the summary mentions.
3. Flag recall: which [high] and [medium] rule-based flags the summary mentions.
4. Contradictions: claims the record rules out, like litigation when there are no cases.
5. Format: length, and for the templated versions, the layout and triage label.
"""

import re
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from evals.gold import GOLD, JUDGMENT, LOSS_EVERY_YEAR, NO_FINANCIALS, REVENUE_DOWN, STATUS_WINDING_UP, WU
from summarizer.data import Company
from summarizer.facts import build_fact_sheet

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
    "high_leverage": [r"leverage", r"liabilities[^.\n]{0,30}equity", r"gearing"],
    "revenue_drop": REVENUE_DOWN,
    "missing_years": [r"no accounts", r"missing", r"not (on record|filed|available)", r"\bgap"],
    "pending_claims_against": [r"pending"],
    "judgments_against": JUDGMENT,
}

TEMPLATE_HEADINGS = ["### Red flags", "### Business and ownership", "### Financials", "### Litigation"]
TRIAGE = re.compile(r"Triage:\s*(High concern|Some concerns|No major concerns found)", re.IGNORECASE)
GOLD_CONCERN = {"high": "High concern", "some": "Some concerns", "none": "No major concerns found"}

# Numbers that are labels, not facts: registration and case numbers, and placeholder names like "Director 4".
LABELS = re.compile(r"SYN-\d+|CASE-[\w-]+|(Director|Shareholder|Audit Firm)\s+\d+", re.IGNORECASE)
NUMBER_PATTERNS = [
    ("date", re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")),
    ("money", re.compile(r"-?RM\s?-?([\d,]*\.?\d+)\s?(k|m|mil|million|bn|billion)?\b", re.IGNORECASE)),
    ("percent", re.compile(r"(-?[\d,]*\.?\d+)\s?%")),
    ("multiple", re.compile(r"(-?\d*\.?\d+)\s?x\b")),
    ("year", re.compile(r"\b(?:FY\s?)?((?:19|20)\d{2})\b", re.IGNORECASE)),
    ("plain", re.compile(r"(?<![\w.])(\d[\d,]*\.?\d*)(?![\w.]*\d)")),
]
UNITS = {"k": 1e3, "m": 1e6, "mil": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}


def any_match(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


@dataclass
class Mention:
    kind: str
    raw: str
    value: float | str
    decimals: int = 0
    unit: float = 1.0


def extract_numbers(text: str) -> list[Mention]:
    """Find numbers in the summary, most specific pattern first, so "RM 4.5m" isn't also read as a plain 4.5."""
    masked = LABELS.sub(lambda m: " " * len(m.group()), text)
    mentions: list[Mention] = []
    for kind, pattern in NUMBER_PATTERNS:
        for m in pattern.finditer(masked):
            raw_number = m.group(1)
            if kind == "date":
                mentions.append(Mention(kind, m.group(), raw_number))
            else:
                digits = raw_number.replace(",", "")
                decimals = len(digits.split(".")[1]) if "." in digits else 0
                unit = UNITS.get((m.group(2) or "").lower(), 1.0) if kind == "money" else 1.0
                mentions.append(Mention(kind, m.group().strip(), abs(float(digits)), decimals, unit))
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
    ratios = [abs(v) for y in years for g in y["ratiosAndMetrics"].values() for v in g.values() if v is not None]
    percents = {abs(v) * 100 for v in ratios} | {s["percentage"] for s in people["shareholders"]}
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
    if fin["years"]:
        counts.add(fin["latestAccountsAgeMonths"])
    dates = {s for s in _walk_strings(company) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s)} | {"2025-12-31"}
    years_mentioned = {int(d[:4]) for d in dates}
    return {
        "money": money,
        "percent": percents,
        "multiple": set(ratios) | {abs(v) for v in raw if abs(v) < 1000},
        "year": {float(y) for y in years_mentioned},
        "date": dates,
        "plain": {float(c) for c in counts} | set(ratios) | {abs(v) for v in raw},
    }


def is_supported(mention: Mention, refs: dict[str, set[float] | set[str]]) -> bool:
    if mention.kind == "date":
        return mention.value in refs["date"]
    value = float(mention.value) * mention.unit
    # A number rounded to d decimals can be up to half a unit in the last place away from the truth.
    tolerance = 0.5 * 10 ** (-mention.decimals) * mention.unit + 1e-9
    pool = refs[mention.kind]
    if mention.kind == "plain":
        pool = pool | refs["money"] | refs["year"]
    if mention.kind == "percent":
        tolerance = max(tolerance, 0.051)
    return any(abs(value - float(ref)) <= tolerance for ref in pool if isinstance(ref, int | float))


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


LITIGATION_WORDS = [r"\b(defendant|plaintiff|lawsuit)\b", r"pending (case|claim)", r"judg(e)?ment entered", r"petition"]
AUDIT_PROBLEM_WORDS = [r"disclaim", r"going[- ]concern", r"(?<!un)qualified opinion", r"adverse opinion"]


def _contradictions(company: Company, sheet: dict[str, Any], text: str) -> list[str]:
    out: list[str] = []
    lit, fin = sheet["litigation"], sheet["financials"]
    high = [f for f in sheet["flags"] if f["severity"] == "high"]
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


def check(company: Company, summary: str, *, templated: bool) -> Result:
    sheet = build_fact_sheet(company)
    reg = company["registrationNumber"]
    result = Result(reg, words=len(summary.split()), triage_expected_rules=sheet["concernLevel"])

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

    gold = GOLD.get(reg)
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
    if templated:
        result.layout_ok = summary.lstrip().startswith("**Triage:") and all(h in summary for h in TEMPLATE_HEADINGS)
    return result
