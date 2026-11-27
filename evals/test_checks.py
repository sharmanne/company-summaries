"""Tests for the checks themselves: an evaluator that can't tell a right number from a wrong one is worse than none.

uv run pytest
"""

from evals.checks import check, extract_numbers, is_supported, reference_values
from summarizer.data import companies_by_id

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
    assert supported("SYN-001212", "RM 4.61m, 31.8%, 0.97x, RM 12m") == [False] * 4


def test_a_good_summary_of_a_company_being_wound_up_passes() -> None:
    summary = (
        "**Triage: High concern.** The company is being wound up.\n\n### Red flags\n"
        "- Status: Winding up. Two winding-up petitions ended in judgment against it (RM 9.47m and RM 301k).\n"
        "- Revenue fell 21.8% to RM 4.51m in FY2024.\n- Debt service cover of 0.87x.\n"
        "- 2 pending cases against it (RM 479k); a judgment entered in a tenancy dispute.\n"
        "### Business and ownership\n- Boutique hotel.\n### Financials\n- Profitable.\n### Litigation\n- 8 cases."
    )
    result = check(COMPANIES["SYN-001212"], summary, templated=True)
    assert result.gold_must_missed == []
    assert result.high_flags_missed == []
    assert result.flags_missed == []
    assert result.unsupported == []
    assert result.contradictions == []
    assert result.layout_ok
    assert result.triage == "High concern"


def test_contradictions_are_caught() -> None:
    no_accounts = check(COMPANIES["SYN-000302"], "Revenue was RM 5.2m. A pending case is open.", templated=False)
    assert "quotes financial figures, but there are no financial statements" in no_accounts.contradictions
    assert "mentions litigation, but there are no cases" in no_accounts.contradictions
    assert no_accounts.gold_must_missed == ["no financial statements on record"]

    clean = check(COMPANIES["SYN-000029"], "No major concerns. Unqualified opinion every year.", templated=False)
    assert clean.contradictions == []


def test_missing_a_red_flag_is_counted() -> None:
    result = check(COMPANIES["SYN-000545"], "A profitable software company with revenue of RM 13.01m.", templated=False)
    assert "status_not_active" in result.high_flags_missed
    assert "status is winding up" in result.gold_must_missed
