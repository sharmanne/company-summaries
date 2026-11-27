"""Print raw records compactly, for writing and checking gold labels without looking at the rule-based flags.

uv run python -m evals.show_record dev
uv run python -m evals.show_record SYN-000029 SYN-000067
"""

import sys

from evals.splits import DEV
from summarizer.data import companies_by_id


def show(company: dict) -> str:
    p, rel = company["profile"], company["relationships"]
    out = [
        f"## {company['registrationNumber']} {p['companyName']} | {p['status']} | inc {p['incorporationDate']} | "
        f"{p['industry']} | {p['state']} | {p['natureOfBusiness']} | capital {p['shareCapital']:,} | former {p['formerNames']}",
        "  directors: " + ", ".join(f"{d['name']} {d['designation']} {d['appointedOn']}" for d in rel["directors"]),
        "  shareholders: " + ", ".join(f"{s['name']} ({s['type']}) {s['percentage']}%" for s in rel["shareholders"]),
    ]
    for y in company["financials"]["years"]:
        s, r = y["statements"], y["ratiosAndMetrics"]
        out.append(
            f"  FY{y['financialYear']} to {y['financialYearEnd']} {y['audit']['firm']}: {y['audit']['opinion']} | "
            f"revenue {s['revenue']:,} PAT {s['profitAfterTax']:,} equity {s['totalEquity']:,} OCF {s['operatingCashFlow']:,} "
            f"borrowings {s['borrowings']:,} cash {s['cash']:,} | quick {r['liquidityAndCashFlow']['quickRatio']} "
            f"ICR {r['capitalStructure']['interestCoverageRatio']} DSCR {r['capitalStructure']['debtServiceCoverageRatio']} "
            f"L/E {r['capitalStructure']['leverageRatio']}"
        )
    out += [
        f"  case {k['filedOn']} {k['role']} {k['caseType']} {k['status']} RM {k['claimAmount']:,.0f}"
        for k in company["litigation"]["cases"]
    ]
    return "\n".join(out)


if __name__ == "__main__":
    companies = companies_by_id()
    regs = DEV if sys.argv[1:] == ["dev"] else sys.argv[1:]
    for reg in regs:
        print(show(companies[reg]))
