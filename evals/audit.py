"""Print each untraceable number and contradiction with the sentence around it, for auditing the checker by hand.

uv run python -m evals.audit v2-trends --split dev
"""

import argparse
import re

from evals.checks import check, extract_numbers, is_supported, reference_values
from evals.splits import companies_in
from summarizer.data import companies_by_id, read_summaries
from summarizer.prompts import VERSIONS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version")
    parser.add_argument("--split", default="dev")
    args = parser.parse_args()

    spec = VERSIONS.get(args.version)
    summaries = read_summaries(args.version)
    companies = companies_by_id()
    for reg in companies_in(args.split):
        if reg not in summaries:
            continue
        company, summary = companies[reg], summaries[reg]
        refs = reference_values(company)
        flat = re.sub(r"\s+", " ", summary)
        for mention in extract_numbers(summary):
            if is_supported(mention, refs):
                continue
            at = flat.find(mention.raw)
            print(f"{reg} number {mention.raw!r}: ...{flat[max(0, at - 90) : at + 60]}...")
        headings = spec.headings if spec else ()
        extended = spec.extended_rules if spec else False
        for contradiction in check(company, summary, headings=headings, extended_rules=extended).contradictions:
            print(f"{reg} contradiction: {contradiction}")


if __name__ == "__main__":
    main()
