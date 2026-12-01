"""Write one version of the summaries to summaries/<version>.jsonl.

    uv run python -m summarizer.generate v1-facts --split dev
    uv run python -m summarizer.generate v1-facts --split all
    uv run python -m summarizer.generate v1-facts --split dev --cached-only   # rebuild the file from saved responses
    uv run python -m summarizer.generate v1-facts --show SYN-000029            # print the prompt, don't call the model

Companies are sent in fixed batches (DEV and TEST are never mixed), so a re-run reuses every saved response, and the
file is written after each request, so running out of quota part-way loses nothing.
"""

import argparse
import json

from evals.splits import DEV, TEST, companies_in
from summarizer.data import Company, companies_by_id, write_summaries
from summarizer.llm import DEFAULT_MODEL, DailyQuotaError, complete
from summarizer.prompts import BATCH_SCHEMA, VERSIONS, Version


def batches(regs: list[str], size: int) -> list[list[str]]:
    return [regs[i : i + size] for i in range(0, len(regs), size)]


def groups_for(split: str, size: int) -> list[list[str]]:
    if split == "all":
        return batches(DEV, size) + batches(TEST, size)
    return batches(companies_in(split), size)


def parse(version: Version, group: list[str], text: str) -> dict[str, str]:
    if version.batch_size == 1:
        return {group[0]: text}
    try:
        rows = json.loads(text)["summaries"]
    except json.JSONDecodeError, KeyError, TypeError:
        print(f"  could not parse the response for {group}")
        return {}
    found = {row["registrationNumber"]: row["summary"].strip() for row in rows if row.get("registrationNumber") in group}
    for reg in sorted(set(group) - set(found)):
        print(f"  {reg}: missing from the response")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", choices=sorted(VERSIONS))
    parser.add_argument("--split", default="dev", help="dev, test, all, or comma-separated registration numbers")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--cached-only", action="store_true", help="never call the model; use saved responses only")
    parser.add_argument("--show", metavar="REG", help="print the system prompt and prompt for one company and stop")
    args = parser.parse_args()

    version = VERSIONS[args.version]
    companies = companies_by_id()
    if args.show:
        print(version.system, "\n" + "=" * 80 + "\n", version.build_prompt(companies[args.show]))
        return

    written = calls = tokens = 0
    for group in groups_for(args.split, version.batch_size):
        members: list[Company] = [companies[reg] for reg in group]
        tag = f"{version.name}/{group[0]}" if len(group) == 1 else f"{version.name}/batch-{group[0]}-to-{group[-1]}"
        try:
            result = complete(
                version.system,
                version.prompt_for(members),
                tag=tag,
                model=args.model,
                temperature=version.temperature,
                thinking_budget=version.thinking_budget,
                json_schema=BATCH_SCHEMA if version.batch_size > 1 else None,
                cached_only=args.cached_only,
            )
        except DailyQuotaError:
            print("Daily quota used up; it resets at midnight Pacific time. Re-run then: saved responses are reused.")
            break
        if result is None:
            print(f"{tag}: no saved response, skipped")
            continue
        summaries = parse(version, group, result["text"])
        write_summaries(version.name, summaries)
        written += len(summaries)
        if not result["cached"]:
            calls += 1
            tokens += result["usage"]["totalTokens"] or 0
        words = ", ".join(str(len(s.split())) for s in summaries.values())
        print(f"{tag}: {'cached' if result['cached'] else 'called'}, {len(summaries)} summaries ({words} words)")

    print(f"{written} summaries in summaries/{version.name}.jsonl ({calls} new calls, {tokens:,} tokens).")


if __name__ == "__main__":
    main()
