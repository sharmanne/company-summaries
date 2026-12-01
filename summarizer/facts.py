"""Turns a raw company record into a fact sheet: the figures a vetter needs, and red flags raised by explicit rules.

Everything here is deterministic. The LLM only gets to phrase these facts, never to compute or judge them, so every
number in a summary can be traced back to this file and every flag to a rule with a stated threshold.
"""

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Literal

from summarizer.data import Company

AS_OF = date(2025, 12, 31)  # the records are as of this date

# Thresholds for the flags. Each one is a judgement call, written down so it can be argued with.
INTEREST_COVER_MIN = 1.5  # operating profit under 1.5x interest leaves little room if profit dips
DEBT_SERVICE_COVER_MIN = 1.0  # under 1.0, cash from operations doesn't cover debt payments
QUICK_RATIO_MIN = 0.8  # liquid assets cover less than 80% of short-term liabilities
LEVERAGE_MAX = 3.0  # liabilities more than three times equity
REVENUE_DROP_MAX = -0.20  # revenue down more than 20% on the previous filed year
PENDING_CLAIMS_SHARE_OF_EQUITY = 0.25  # pending claims against the company worth a quarter of its equity or more
RECENT_MONTHS = 24  # name changes within two years are worth a question
STALE_ACCOUNTS_MONTHS = 18  # latest accounts older than this at the record date may mean late filing
# Added in v2, after the DEV gold labels showed the rules above only look at the latest year.
PROFIT_DROP_MIN = 0.50  # profit still positive but down by half or more over the filed years
EQUITY_DROP_MIN = 0.20  # equity down a fifth or more over the filed years
RESOLVED_CLAIM_SHARE_OF_EQUITY = 0.50  # a claim against the company settled or decided in the last year, half of equity

Severity = Literal["high", "medium", "low"]
SEVERITY_ORDER: dict[str, int] = {"high": 0, "medium": 1, "low": 2}
CLEAN_OPINION = "Unqualified"


@dataclass(frozen=True)
class Flag:
    code: str
    severity: Severity
    text: str


def money(amount: float) -> str:
    sign = "-" if amount < 0 else ""
    value = abs(amount)
    if value >= 1_000_000:
        return f"{sign}RM {value / 1_000_000:.2f}m"
    if value >= 1_000:
        return f"{sign}RM {value / 1_000:.0f}k"
    return f"{sign}RM {value:.0f}"


def pct(ratio: float) -> str:
    return f"{ratio * 100:.1f}%"


def times(ratio: float) -> str:
    return f"{ratio:.2f}x"


def months_before_as_of(day: str) -> int:
    d = date.fromisoformat(day)
    return (AS_OF.year - d.year) * 12 + AS_OF.month - d.month


def _year_metrics(year: dict[str, Any]) -> dict[str, Any]:
    s, r = year["statements"], year["ratiosAndMetrics"]
    return {
        "financialYear": year["financialYear"],
        "yearEnd": year["financialYearEnd"],
        "auditFirm": year["audit"]["firm"],
        "auditOpinion": year["audit"]["opinion"],
        "revenue": s["revenue"],
        "grossMargin": r["profitability"]["grossProfitMargin"],
        "operatingProfit": s["operatingProfit"],
        "profitAfterTax": s["profitAfterTax"],
        "netMargin": r["profitability"]["netProfitMargin"],
        "operatingCashFlow": s["operatingCashFlow"],
        "freeCashFlow": r["liquidityAndCashFlow"]["freeCashFlow"],
        "cash": s["cash"],
        "borrowings": s["borrowings"],
        "totalEquity": s["totalEquity"],
        "quickRatio": r["liquidityAndCashFlow"]["quickRatio"],
        "interestCover": r["capitalStructure"]["interestCoverageRatio"],
        "debtServiceCover": r["capitalStructure"]["debtServiceCoverageRatio"],
        "leverage": r["capitalStructure"]["leverageRatio"],
        "daysSalesOutstanding": r["operationalEfficiency"]["daysSalesOutstanding"],
        "interestExpense": s["interestExpense"],
    }


def _financials(company: Company) -> dict[str, Any]:
    years = sorted(company["financials"]["years"], key=lambda y: y["financialYear"])
    rows = [_year_metrics(y) for y in years]
    if not rows:
        return {"years": [], "filedYears": [], "missingYears": []}
    filed = [r["financialYear"] for r in rows]
    missing = [y for y in range(filed[0], filed[-1] + 1) if y not in filed]
    latest = rows[-1]
    out: dict[str, Any] = {
        "years": rows,
        "filedYears": filed,
        "missingYears": missing,
        "latest": latest,
        "latestAccountsAgeMonths": months_before_as_of(latest["yearEnd"]),
        "auditFirms": sorted({r["auditFirm"] for r in rows}),
        "nonCleanOpinions": [(r["financialYear"], r["auditOpinion"]) for r in rows if r["auditOpinion"] != CLEAN_OPINION],
    }
    loss_streak = 0
    for row in reversed(rows):
        if row["profitAfterTax"] >= 0:
            break
        loss_streak += 1
    out["lossStreak"] = loss_streak
    out["lossYears"] = [r["financialYear"] for r in rows if r["profitAfterTax"] < 0]
    if len(rows) >= 2:
        previous = rows[-2]
        out["previous"] = previous
        if previous["revenue"]:
            out["revenueChange"] = latest["revenue"] / previous["revenue"] - 1
    return out


def _litigation(company: Company, latest_equity: float | None) -> dict[str, Any]:
    cases = sorted(company["litigation"]["cases"], key=lambda c: c["filedOn"])
    against = [c for c in cases if c["role"] == "defendant"]
    brought = [c for c in cases if c["role"] == "plaintiff"]
    pending_against = [c for c in against if c["status"] == "Pending"]
    pending_claims = sum(c["claimAmount"] for c in pending_against)
    out: dict[str, Any] = {
        "cases": cases,
        "againstCount": len(against),
        "broughtCount": len(brought),
        "pendingAgainst": pending_against,
        "pendingClaimsAgainst": pending_claims,
        "judgmentsAgainst": [c for c in against if c["status"] == "Judgment entered"],
        "windingUpAgainst": [c for c in against if c["caseType"] == "Winding-up petition"],
        "pendingBrought": [c for c in brought if c["status"] == "Pending"],
    }
    if latest_equity and latest_equity > 0:
        out["pendingClaimsShareOfEquity"] = pending_claims / latest_equity
    return out


def _people(company: Company) -> dict[str, Any]:
    directors = company["relationships"]["directors"]
    shareholders = sorted(company["relationships"]["shareholders"], key=lambda s: -s["percentage"])
    director_names = {d["name"] for d in directors}
    recent = [d for d in directors if months_before_as_of(d["appointedOn"]) < 12]
    return {
        "directors": directors,
        "directorsAppointedLast12Months": recent,
        "shareholders": shareholders,
        "corporateShareholders": [s for s in shareholders if s["type"] == "company"],
        "largestShareholder": shareholders[0] if shareholders else None,
        "directorOwnedPercent": round(sum(s["percentage"] for s in shareholders if s["name"] in director_names), 2),
    }


def _case_line(case: dict[str, Any]) -> str:
    return f"{case['caseType'].lower()} ({case['status'].lower()}, filed {case['filedOn']}, claim {money(case['claimAmount'])})"


def _flags(profile: dict[str, Any], fin: dict[str, Any], lit: dict[str, Any], people: dict[str, Any]) -> list[Flag]:
    flags: list[Flag] = []

    def add(code: str, severity: Severity, text: str) -> None:
        flags.append(Flag(code, severity, text))

    if profile["status"] != "Active":
        add("status_not_active", "high", f"Company status is '{profile['status']}', not Active.")

    wu_open = [c for c in lit["windingUpAgainst"] if c["status"] in {"Pending", "Judgment entered"}]
    wu_closed = [c for c in lit["windingUpAgainst"] if c not in wu_open]
    if wu_open:
        add(
            "winding_up_petition_open",
            "high",
            "Winding-up petition against the company: " + "; ".join(map(_case_line, wu_open)) + ".",
        )
    if wu_closed:
        add(
            "winding_up_petition_past",
            "low",
            "Past winding-up petition against the company: " + "; ".join(map(_case_line, wu_closed)) + ".",
        )

    for year, opinion in fin.get("nonCleanOpinions", []):
        add("audit_opinion", "high", f"FY{year} audit opinion: {opinion}.")

    if not fin["years"]:
        add("no_financials", "high", "No financial statements on record, so its finances can't be checked.")
    else:
        latest = fin["latest"]
        fy = latest["financialYear"]
        if latest["totalEquity"] < 0:
            add(
                "negative_equity",
                "high",
                f"Negative equity of {money(latest['totalEquity'])} in FY{fy}: liabilities exceed assets.",
            )
        if fin["lossStreak"] >= 2:
            losses = ", ".join(
                f"FY{r['financialYear']} {money(r['profitAfterTax'])}" for r in fin["years"][-fin["lossStreak"] :]
            )
            add("loss_streak", "high", f"Loss-making in each of the last {fin['lossStreak']} filed years ({losses}).")
        elif fin["lossStreak"] == 1:
            add("loss_latest", "medium", f"Made a loss of {money(-latest['profitAfterTax'])} in FY{fy}.")
        if latest["operatingCashFlow"] < 0:
            add(
                "negative_operating_cash_flow",
                "medium",
                f"Operating cash flow was negative ({money(latest['operatingCashFlow'])}) in FY{fy}.",
            )
        if (
            latest["interestExpense"] > 0
            and latest["interestCover"] is not None
            and latest["interestCover"] < INTEREST_COVER_MIN
        ):
            add(
                "weak_interest_cover",
                "medium",
                f"Interest cover of {times(latest['interestCover'])} in FY{fy} (below {INTEREST_COVER_MIN}x).",
            )
        if latest["debtServiceCover"] is not None and latest["debtServiceCover"] < DEBT_SERVICE_COVER_MIN:
            cover = times(latest["debtServiceCover"])
            add("weak_debt_service", "medium", f"Debt service cover of {cover} in FY{fy}: cash doesn't cover debt payments.")
        if latest["quickRatio"] is not None and latest["quickRatio"] < QUICK_RATIO_MIN:
            add(
                "weak_liquidity",
                "medium",
                f"Quick ratio of {times(latest['quickRatio'])} in FY{fy}: liquid assets don't cover short-term liabilities.",
            )
        if latest["totalEquity"] > 0 and latest["leverage"] is not None and latest["leverage"] > LEVERAGE_MAX:
            add("high_leverage", "medium", f"Liabilities are {times(latest['leverage'])} equity in FY{fy}.")
        change = fin.get("revenueChange")
        if change is not None and change < REVENUE_DROP_MAX:
            since = fin["previous"]["financialYear"]
            add(
                "revenue_drop",
                "medium",
                f"Revenue fell {pct(-change)} to {money(latest['revenue'])} in FY{fy} (from FY{since}).",
            )
        if fin["missingYears"]:
            add(
                "missing_years", "medium", "No accounts on record for " + ", ".join(f"FY{y}" for y in fin["missingYears"]) + "."
            )
        if len(fin["auditFirms"]) > 1:
            add(
                "auditor_change",
                "low",
                "Changed auditor: " + ", ".join(f"FY{r['financialYear']} {r['auditFirm']}" for r in fin["years"]) + ".",
            )
        if fin["latestAccountsAgeMonths"] > STALE_ACCOUNTS_MONTHS:
            age = fin["latestAccountsAgeMonths"]
            add("stale_accounts", "low", f"Latest accounts are for the year ended {latest['yearEnd']}, {age} months old.")
        if len(fin["years"]) == 1:
            add("short_history", "low", f"Only one year of accounts (FY{fy}); incorporated {profile['incorporationDate']}.")

    if lit["pendingAgainst"]:
        share = lit.get("pendingClaimsShareOfEquity")
        large = share is None or share >= PENDING_CLAIMS_SHARE_OF_EQUITY
        relative = f", {pct(share)} of equity" if share is not None else ""
        count, total = len(lit["pendingAgainst"]), money(lit["pendingClaimsAgainst"])
        text = f"{count} pending case(s) against the company, claims totalling {total}{relative}."
        add("pending_claims_against", "high" if large and fin["years"] else "medium", text)
    judgments = [c for c in lit["judgmentsAgainst"] if c["caseType"] != "Winding-up petition"]
    if judgments:
        add(
            "judgments_against",
            "medium",
            "Judgment entered against the company: " + "; ".join(map(_case_line, judgments)) + ".",
        )

    renames = [f for f in profile["formerNames"] if months_before_as_of(f["changedOn"]) < RECENT_MONTHS]
    if renames:
        add(
            "recent_name_change",
            "low",
            "Changed name recently: " + "; ".join(f"formerly {f['name']} until {f['changedOn']}" for f in renames) + ".",
        )
    recent = people["directorsAppointedLast12Months"]
    if len(recent) >= 2:
        add(
            "board_changes",
            "low",
            f"{len(recent)} of {len(people['directors'])} directors were appointed in the last 12 months.",
        )

    return sorted(flags, key=lambda f: SEVERITY_ORDER[f.severity])


def _trend_flags(fin: dict[str, Any], lit: dict[str, Any]) -> list[Flag]:
    """Flags about the direction of travel across years, and litigation patterns, rather than the latest year alone."""
    flags: list[Flag] = []
    years = fin["years"]
    if len(years) >= 2:
        first, latest = years[0], years[-1]
        span = f"FY{first['financialYear']} to FY{latest['financialYear']}"
        p0, p1 = first["profitAfterTax"], latest["profitAfterTax"]
        if 0 < p1 <= p0 * (1 - PROFIT_DROP_MIN):
            flags.append(Flag("profit_decline", "medium", f"Profit after tax fell from {money(p0)} to {money(p1)}, {span}."))
        e0, e1 = first["totalEquity"], latest["totalEquity"]
        if 0 < e1 <= e0 * (1 - EQUITY_DROP_MIN):
            text = f"Equity fell {pct(1 - e1 / e0)}, from {money(e0)} to {money(e1)}, {span}."
            flags.append(Flag("equity_erosion", "medium", text))
        losses = [r for r in years[:-1] if r["profitAfterTax"] < 0]
        if p1 > 0 and losses:
            before = ", ".join(f"FY{r['financialYear']} ({money(-r['profitAfterTax'])})" for r in losses)
            back = f"Back in profit in FY{latest['financialYear']} ({money(p1)})"
            flags.append(
                Flag("recovered_from_losses", "medium", f"{back} after losses in {before}: one year is a short record.")
            )

    petitions = lit["windingUpAgainst"]
    if len(petitions) >= 2:
        filed = ", ".join(f"{c['filedOn'][:4]} ({c['status'].lower()})" for c in petitions)
        text = f"{len(petitions)} winding-up petitions against the company ({filed}): creditors keep trying to wind it up."
        flags.append(Flag("repeated_winding_up_petitions", "high", text))

    equity = fin["latest"]["totalEquity"] if years else None
    outcome = {"Settled": "was settled", "Judgment entered": "ended in judgment"}
    for case in lit["cases"]:
        resolved = case["role"] == "defendant" and case["status"] in outcome
        if resolved and equity and equity > 0 and months_before_as_of(case["filedOn"]) < 12:
            share = case["claimAmount"] / equity
            if share >= RESOLVED_CLAIM_SHARE_OF_EQUITY:
                text = (
                    f"A {money(case['claimAmount'])} {case['caseType'].lower()} claim against the company, filed "
                    f"{case['filedOn']}, {outcome[case['status']]}: {times(share)} its latest equity. The terms aren't "
                    "in the record and come after the latest accounts."
                )
                flags.append(Flag("large_recent_claim", "medium", text))
    return flags


def _strengths(fin: dict[str, Any], lit: dict[str, Any]) -> list[str]:
    if not fin["years"]:
        return []
    out: list[str] = []
    years = fin["years"]
    if len(years) >= 2 and all(r["profitAfterTax"] > 0 for r in years):
        out.append(f"Profitable in every filed year ({len(years)} years).")
    change = fin.get("revenueChange")
    if change is not None and change > 0.10:
        out.append(f"Revenue grew {pct(change)} in FY{fin['latest']['financialYear']}.")
    latest = fin["latest"]
    if latest["totalEquity"] > 0 and latest["leverage"] is not None and latest["leverage"] < 0.5:
        out.append(f"Low leverage: liabilities are {times(latest['leverage'])} equity.")
    if not fin["nonCleanOpinions"] and len(years) >= 2:
        out.append("Clean (unqualified) audit opinion every year.")
    if not lit["cases"]:
        out.append("No court cases on record.")
    return out


def concern_level(flags: list[Flag]) -> str:
    """A triage label, not a decision: it tells the reader how hard to look, from the most severe flag."""
    if any(f.severity == "high" for f in flags):
        return "High concern"
    if any(f.severity == "medium" for f in flags):
        return "Some concerns"
    return "No major concerns found"


def build_fact_sheet(company: Company, *, extended: bool = False) -> dict[str, Any]:
    """`extended` adds the v2 trend and litigation-pattern flags; v1 keeps the original rules so its runs stay valid."""
    profile = company["profile"]
    fin = _financials(company)
    lit = _litigation(company, fin["latest"]["totalEquity"] if fin["years"] else None)
    people = _people(company)
    flags = _flags(profile, fin, lit, people)
    if extended:
        flags = sorted(flags + _trend_flags(fin, lit), key=lambda f: SEVERITY_ORDER[f.severity])
    return {
        "extended": extended,
        "registrationNumber": company["registrationNumber"],
        "profile": profile,
        "ageYears": (AS_OF - date.fromisoformat(profile["incorporationDate"])).days // 365,
        "people": people,
        "financials": fin,
        "litigation": lit,
        "flags": [asdict(f) for f in flags],
        "strengths": _strengths(fin, lit),
        "concernLevel": concern_level(flags),
    }


def _num(value: float | None, fmt: str) -> str:
    if value is None:
        return "n/a"
    return {"money": money, "pct": pct, "x": times}[fmt](value)


def render_fact_sheet(sheet: dict[str, Any]) -> str:
    """The fact sheet as compact text for the prompt. Every number the model may use appears here, already formatted."""
    p, people, fin, lit = sheet["profile"], sheet["people"], sheet["financials"], sheet["litigation"]
    lines = [
        f"# {p['companyName']} ({sheet['registrationNumber']})",
        f"Status: {p['status']}. {p['companyType']}, incorporated {p['incorporationDate']} ({sheet['ageYears']} years old).",
        f"Industry: {p['industry']}. Registered state: {p['state']}. Nature of business: {p['natureOfBusiness']}.",
        f"Share capital: {money(p['shareCapital'])}.",
    ]
    if p["formerNames"]:
        lines.append("Former names: " + "; ".join(f"{f['name']} (changed {f['changedOn']})" for f in p["formerNames"]) + ".")

    lines += ["", f"## Triage: {sheet['concernLevel']}", "Red flags (most severe first):"]
    lines += [f"- [{f['severity']}] {f['text']}" for f in sheet["flags"]] or ["- None raised by the rules."]
    lines += ["Strengths:"] + ([f"- {s}" for s in sheet["strengths"]] or ["- None noted."])

    lines += ["", "## Ownership and board"]

    def holder(s: dict[str, Any]) -> str:
        kind = f"company incorporated in {s.get('incorporatedIn')}" if s["type"] == "company" else "individual"
        return f"{s['name']} ({kind}) {s['percentage']}%"

    holders = "; ".join(map(holder, people["shareholders"]))
    lines.append(f"Shareholders: {holders}.")
    lines.append(f"Directors hold {people['directorOwnedPercent']}% of shares in total.")
    lines.append(
        f"{len(people['directors'])} directors: "
        + "; ".join(f"{d['name']} ({d['designation']}, appointed {d['appointedOn']})" for d in people["directors"])
        + "."
    )

    lines += ["", "## Financials (RM)"]
    if not fin["years"]:
        lines.append("No financial statements on record.")
    else:
        header = ["Metric"] + [f"FY{r['financialYear']} (to {r['yearEnd']})" for r in fin["years"]]
        metrics = [
            ("Revenue", "revenue", "money"),
            ("Gross margin", "grossMargin", "pct"),
            ("Operating profit", "operatingProfit", "money"),
            ("Profit after tax", "profitAfterTax", "money"),
            ("Net margin", "netMargin", "pct"),
            ("Operating cash flow", "operatingCashFlow", "money"),
            ("Free cash flow", "freeCashFlow", "money"),
            ("Cash", "cash", "money"),
            ("Borrowings", "borrowings", "money"),
            ("Total equity", "totalEquity", "money"),
            ("Quick ratio", "quickRatio", "x"),
            ("Interest cover", "interestCover", "x"),
            ("Debt service cover", "debtServiceCover", "x"),
            ("Liabilities / equity", "leverage", "x"),
        ]
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "---|" * len(header))
        for label, key, fmt in metrics:
            lines.append("| " + " | ".join([label] + [_num(r[key], fmt) for r in fin["years"]]) + " |")
        if "revenueChange" in fin:
            span = f"FY{fin['previous']['financialYear']} to FY{fin['latest']['financialYear']}"
            lines.append(f"Revenue change, {span}: {pct(fin['revenueChange'])}.")
        opinions = "; ".join(f"FY{r['financialYear']} {r['auditFirm']}: {r['auditOpinion']}" for r in fin["years"])
        lines.append(f"Audit: {opinions}.")

    lines += ["", "## Litigation"]
    if not lit["cases"]:
        lines.append("No court cases on record.")
    else:
        against, brought = lit["againstCount"], lit["broughtCount"]
        lines.append(
            f"{len(lit['cases'])} cases: {against} against the company (defendant), {brought} brought by it (plaintiff)."
        )
        lines += [
            f"- {c['filedOn']} {c['role']}, {c['caseType']}, {c['court']}, {c['status']}, claim {money(c['claimAmount'])}"
            for c in lit["cases"]
        ]
    return "\n".join(lines)
