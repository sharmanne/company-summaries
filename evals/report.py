"""Score versions of the summaries side by side, from the saved files only (no model calls).

uv run python -m evals.report v0-baseline v1-facts --split dev
"""

import argparse
import json
import statistics
from dataclasses import asdict

from evals.checks import Result, check
from evals.splits import companies_in
from summarizer.data import ROOT, companies_by_id, read_summaries
from summarizer.prompts import VERSIONS

RESULTS_DIR = ROOT / "evals" / "results"


def _rate(hit: int, total: int) -> str:
    return f"{hit / total:.0%} ({hit}/{total})" if total else "n/a"


def score(version: str, regs: list[str]) -> list[Result]:
    companies, summaries = companies_by_id(), read_summaries(version)
    spec = VERSIONS.get(version)
    headings, extended = (spec.headings, spec.extended_rules) if spec else ((), False)
    return [
        check(companies[reg], summaries[reg], headings=headings, extended_rules=extended) for reg in regs if reg in summaries
    ]


def metrics(results: list[Result]) -> dict[str, str]:
    numbers = sum(r.numbers for r in results)
    unsupported = sum(len(r.unsupported) for r in results)
    high = sum(len(r.high_flags_expected) for r in results)
    high_missed = sum(len(r.high_flags_missed) for r in results)
    flags = sum(len(r.flags_expected) for r in results)
    flags_missed = sum(len(r.flags_missed) for r in results)
    must = sum(r.gold_must for r in results)
    must_missed = sum(len(r.gold_must_missed) for r in results)
    should = sum(r.gold_should for r in results)
    should_missed = sum(len(r.gold_should_missed) for r in results)
    with_triage = [r for r in results if r.triage]
    with_gold = [r for r in with_triage if r.triage_expected_gold]
    layouts = [r.layout_ok for r in results if r.layout_ok is not None]
    words = [r.words for r in results]
    return {
        "Summaries": str(len(results)),
        "Gold 'must' points mentioned": _rate(must - must_missed, must),
        "Gold 'should' points mentioned": _rate(should - should_missed, should),
        "High flags mentioned": _rate(high - high_missed, high),
        "High + medium flags mentioned": _rate(flags - flags_missed, flags),
        "Numbers traced to the record": _rate(numbers - unsupported, numbers),
        "Summaries with an untraceable number": str(sum(bool(r.unsupported) for r in results)),
        "Summaries with a contradiction": str(sum(bool(r.contradictions) for r in results)),
        "Triage matches rules": _rate(sum(r.triage == r.triage_expected_rules for r in with_triage), len(with_triage)),
        "Triage matches my label": _rate(sum(r.triage == r.triage_expected_gold for r in with_gold), len(with_gold)),
        "Layout followed": _rate(sum(layouts), len(layouts)),
        "Words, median (max)": f"{statistics.median(words):.0f} ({max(words)})" if words else "n/a",
    }


def failures(version: str, results: list[Result]) -> list[str]:
    lines = [f"### {version}"]
    for r in results:
        triage_off = r.triage is not None and r.triage != r.triage_expected_rules
        problems = (
            [f"missed must: {p}" for p in r.gold_must_missed]
            + [f"missed high flag: {f}" for f in r.high_flags_missed]
            + [f"missed medium flag: {f}" for f in r.flags_missed if f not in r.high_flags_missed]
            + [f"untraceable number: {n}" for n in r.unsupported]
            + [f"contradiction: {c}" for c in r.contradictions]
            + ([f"triage '{r.triage}', rules say '{r.triage_expected_rules}'"] if triage_off else [])
            + (["layout not followed"] if r.layout_ok is False else [])
        )
        if problems:
            lines.append(f"- **{r.registration_number}**: " + "; ".join(problems))
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("versions", nargs="+")
    parser.add_argument("--split", default="dev")
    args = parser.parse_args()
    regs = companies_in(args.split)

    scored = {v: score(v, regs) for v in args.versions}
    table = {v: metrics(results) for v, results in scored.items()}
    rows = list(next(iter(table.values())))
    out = [f"## Scores on the {args.split} split ({len(regs)} companies)", ""]
    out.append("| Metric | " + " | ".join(args.versions) + " |")
    out.append("|---|" + "---|" * len(args.versions))
    out += [f"| {row} | " + " | ".join(table[v][row] for v in args.versions) + " |" for row in rows]
    out += ["", "## Failures, per company", ""]
    for version, results in scored.items():
        out += [*failures(version, results), ""]
    report = "\n".join(out)
    print(report)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"report-{args.split}.md").write_text(report + "\n", encoding="utf-8")
    for version, results in scored.items():
        detail = [asdict(r) for r in results]
        (RESULTS_DIR / f"{version}-{args.split}.json").write_text(json.dumps(detail, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
