"""Write one version of the summaries to summaries/<version>.jsonl.

uv run python -m summarizer.generate v1-facts --split dev
uv run python -m summarizer.generate v1-facts --split all
uv run python -m summarizer.generate v1-facts --show SYN-000029   # print the prompt, don't call the model
"""

import argparse

from evals.splits import companies_in
from summarizer.data import companies_by_id, write_summaries
from summarizer.llm import DEFAULT_MODEL, complete
from summarizer.prompts import VERSIONS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", choices=sorted(VERSIONS))
    parser.add_argument("--split", default="dev", help="dev, test, all, or comma-separated registration numbers")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--show", metavar="REG", help="print the system prompt and prompt for one company and stop")
    args = parser.parse_args()

    version = VERSIONS[args.version]
    companies = companies_by_id()
    if args.show:
        print(version.system, "\n" + "=" * 80 + "\n", version.build_prompt(companies[args.show]))
        return

    summaries: dict[str, str] = {}
    tokens = calls = 0
    for reg in companies_in(args.split):
        result = complete(
            version.system,
            version.build_prompt(companies[reg]),
            tag=f"{version.name}/{reg}",
            model=args.model,
            temperature=version.temperature,
            thinking_budget=version.thinking_budget,
        )
        summaries[reg] = result["text"]
        if not result["cached"]:
            calls += 1
            tokens += result["usage"]["totalTokens"] or 0
        print(f"{reg}: {'cached' if result['cached'] else 'called'}, {len(result['text'].split())} words")

    path = write_summaries(version.name, summaries)
    print(f"Wrote {len(summaries)} summaries to {path.relative_to(path.parent.parent)} ({calls} new calls, {tokens:,} tokens).")


if __name__ == "__main__":
    main()
