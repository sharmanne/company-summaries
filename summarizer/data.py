"""Loading the company records and writing summary files in the viewer's format."""

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
COMPANIES_PATH = ROOT / "data" / "companies.jsonl"
SUMMARIES_DIR = ROOT / "summaries"

type Company = dict[str, Any]


def load_companies() -> list[Company]:
    lines = COMPANIES_PATH.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def companies_by_id() -> dict[str, Company]:
    return {c["registrationNumber"]: c for c in load_companies()}


def read_summaries(version: str) -> dict[str, str]:
    path = SUMMARIES_DIR / f"{version}.jsonl"
    if not path.is_file():
        return {}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["registrationNumber"]: row["summary"] for row in rows}


def write_summaries(version: str, summaries: dict[str, str]) -> Path:
    """Write one line per company, in the same order as the data file, merging with what's already there."""
    merged = read_summaries(version) | summaries
    order = [c["registrationNumber"] for c in load_companies()]
    path = SUMMARIES_DIR / f"{version}.jsonl"
    lines = [
        json.dumps({"registrationNumber": reg, "summary": merged[reg]}, ensure_ascii=False) for reg in order if reg in merged
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
