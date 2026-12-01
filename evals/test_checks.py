"""Tests for the checks themselves: an evaluator that can't tell a right number from a wrong one is worse than none.

uv run pytest
"""

from evals.checks import check, extract_numbers, is_supported, reference_values
from summarizer.data import companies_by_id
from summarizer.prompts import V1_HEADINGS

COMPANIES = companies_by_id()


def supported(reg: str, text: str) -> list[bool]:
    refs = reference_values(COMPANIES[reg])
    return [is_supported(m, refs) for m in extract_numbers(text)]


def test_extracts_each_kind_once_and_ignores_labels() -> None:
    mentions = extract_numbers("SYN-001212: Director 3 holds 56.47%. Revenue RM 4.51m in FY2024, cover 0.87x, 8 cases.")
    assert [(m.kind, m.raw) for m in mentions] == [
        ("money", "RM 4.51m"),
        ("percent", "56.47%"),
        ("multiple", "0.87x"),
        ("year", "FY2024"),
        ("plain", "8"),
    ]


def test_numbers_from_the_record_are_supported_and_wrong_ones_are_not() -> None:
    assert supported("SYN-001212", "RM 4.51m, RM 4.5m, RM 4,512,871, 21.8%, 0.87x, RM 9.47m, 8 cases") == [True] * 7
    assert supported("SYN-001212", "RM 4.61m, 31.8%, RM 12m") == [False] * 3


def test_other_ways_of_writing_numbers() -> None:
    # SYN-000545: net margin 9.3% (FY2022) to 9.8% (FY2024), leverage 0.5972, 4 pending cases, FY2024 ended 2024-03-31.
    good = "MYR 12.38 million; margins of 9-9.8%; leverage 0.59; four pending cases; year to March 31, 2024; March 2024"
    assert supported("SYN-000545", good) == [True] * 7
    bad = "year to 30 June 2024; June 2021; margins of 20-30%"
    assert supported("SYN-000545", bad) == [False] * 4


def test_correct_counts_of_a_subset_are_not_flagged() -> None:
    # Both from v0-baseline-single on SYN-001389, and both true: 4 of its cases were filed in 2025, 2 tenancy disputes
    # are pending, and "two decades" is a duration.
    text = "Four cases filed in 2025, and two pending tenancy disputes. Operating for nearly two decades."
    result = check(COMPANIES["SYN-001389"], text)
    assert result.contradictions == []
    assert result.unsupported == []


def test_a_real_number_attached_to_the_wrong_thing_is_caught() -> None:
    # v0-baseline-single wrote "Five pending cases" for SYN-000545, which has four. Five is a real count in the record
    # (five breach-of-contract cases), so only checking the claim itself catches it.
    result = check(COMPANIES["SYN-000545"], "Five pending cases for breach of contract.")
    assert result.unsupported == []
    assert result.contradictions == ["says 'Five pending', but the record has [0, 1, 3, 4] pending cases"]


def test_petition_counts_are_checked_against_the_year_named():
    company = COMPANIES["SYN-001389"]  # petitions filed in 2023, 2024 and 2025, one each
    assert check(company, "It faced two winding-up petitions in 2025.").contradictions
    assert not check(company, "Three winding-up petitions, one in 2023, 2024 and 2025 each.").contradictions
    assert not check(company, "Two past petitions were settled or withdrawn.").contradictions


def test_formats_found_in_the_first_batched_runs_are_traced():
    company = COMPANIES["SYN-001389"]
    refs = reference_values(company)
    text = "Revenue rose from 30.84 million to 59.06 million. Directors 2, 3, and 1 own it. Cover is above 1.5x."
    assert [m.raw for m in extract_numbers(text) if not is_supported(m, refs)] == []
    assert [m.raw for m in extract_numbers("from 30.85 million") if not is_supported(m, refs)] == ["30.85 million"]
    margins = extract_numbers("margins fell from 2.22% in 2022 to 1.81% in 2024")
    assert {m.kind for m in margins} == {"percent", "year"}


def test_wording_found_in_the_first_batched_runs_is_recognised():
    leveraged = check(COMPANIES["SYN-000785"], "- Liabilities are 24.20x equity in FY2024.")
    assert "high_leverage" not in leveraged.flags_missed
    assert not check(COMPANIES["SYN-000510"], "Understand the competitive landscape. No litigation.").contradictions


def test_a_mistyped_financial_year_is_untraceable():
    company = COMPANIES["SYN-000217"]
    refs = reference_values(company)
    assert [m.raw for m in extract_numbers("profit rose (FY22024)") if not is_supported(m, refs)] == ["FY22024"]
    assert [m.raw for m in extract_numbers("positive in FY22, not FY21") if not is_supported(m, refs)] == ["FY21"]


def test_a_good_summary_of_a_company_being_wound_up_passes() -> None:
    summary = (
        "**Triage: High concern.** The company is being wound up.\n\n### Red flags\n"
        "- Status: Winding up. Two winding-up petitions ended in judgment against it (RM 9.47m and RM 301k).\n"
        "- Revenue fell 21.8% to RM 4.51m in FY2024, and profit after tax fell from RM 405k to RM 39k.\n"
        "- Debt service cover of 0.87x.\n"
        "- 2 pending cases against it (RM 479k); a judgment entered in a tenancy dispute.\n"
        "### Business and ownership\n- Boutique hotel.\n### Financials\n- Profitable.\n### Litigation\n- 8 cases."
    )
    result = check(COMPANIES["SYN-001212"], summary, headings=V1_HEADINGS)
    assert result.gold_must_missed == []
    assert result.high_flags_missed == []
    assert result.flags_missed == []
    assert result.unsupported == []
    assert result.contradictions == []
    assert result.layout_ok
    assert result.triage == "High concern"


def test_contradictions_are_caught() -> None:
    no_accounts = check(COMPANIES["SYN-000302"], "Revenue was RM 5.2m. A pending case is open.")
    assert "quotes financial figures, but there are no financial statements" in no_accounts.contradictions
    assert "mentions litigation, but there are no cases" in no_accounts.contradictions
    assert no_accounts.gold_must_missed == ["no financial statements on record"]

    clean = check(COMPANIES["SYN-000029"], "No major concerns. Unqualified opinion every year.")
    assert clean.contradictions == []


def test_missing_a_red_flag_is_counted() -> None:
    result = check(COMPANIES["SYN-000545"], "A profitable software company with revenue of RM 13.01m.")
    assert "status_not_active" in result.high_flags_missed
    assert "status is winding up" in result.gold_must_missed
