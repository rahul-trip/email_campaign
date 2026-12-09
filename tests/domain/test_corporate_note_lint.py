"""The checks only a corporate job seeker's note gets (live fixes 15). Synthetic notes only."""

from __future__ import annotations

from outbound.domain.copy_lint import ADVISORY_RULES, LintIssue
from outbound.domain.corporate_note_lint import (
    award_opener_issues,
    current_employer_issues,
    role_match_issues,
    stock_phrase_issues,
    without_current_employer,
)

TRIAD = (
    "I set up and roll out programs, tighten audit controls and automate manual workflows "
    "for a living."
)


def test_the_stock_triad_is_flagged_but_one_phrase_is_not() -> None:
    assert [i.rule for i in stock_phrase_issues(f"Northfield runs a pay desk.\n\n{TRIAD}")] == [
        "stock_phrase"
    ]
    assert stock_phrase_issues("I cut audit controls testing from nine days to three.") == []
    assert stock_phrase_issues("I ran a payroll move for 3,000 people in two countries.") == []
    assert "stock_phrase" in ADVISORY_RULES  # steers the rewrite, never stops an approval


def test_an_award_or_certification_opener_is_weak() -> None:
    for opener in (
        "Northfield is a Top Employer in 2026.",
        "Northfield is a Great Place to Work.",
        "Northfield is certified under Europrivacy.",
    ):
        issues = award_opener_issues(f"{opener} It hires in Pune.\n\nI ran payroll.")
        assert [i.rule for i in issues] == ["weak_opener"], opener
    assert award_opener_issues("Northfield hires a pay analyst in Pune.\n\nI ran payroll.") == []
    # an award later in the note is not an opener
    assert award_opener_issues("Northfield hires in Pune. It is a Top Employer.") == []


def test_my_current_employer_is_blocking() -> None:
    for text in (
        "At my current employer I ran payroll.",
        "I built a reward model at my current company.",
        "I ran payroll for my current organisation.",
    ):
        found = current_employer_issues(text)
        assert [i.rule for i in found] == ["current_employer"], text
        assert found[0].blocks
    assert current_employer_issues("I ran payroll for a retail group.") == []


def test_the_sentence_with_it_can_be_cut() -> None:
    body = (
        "Northfield hires a pay analyst.\n\nAt my current employer I ran payroll."
        " I cut errors by half.\n\nIs your team hiring?"
    )
    cut = without_current_employer(body)
    assert cut is not None and "current employer" not in cut and "cut errors" in cut
    only = "At my current employer I ran payroll."
    assert without_current_employer(only) is None


def test_the_ask_uses_the_matched_postings_title() -> None:
    roles = [{"title": "Compensation Analyst", "match": True}]
    wrong = (
        "Northfield hires.\n\nI am looking for a Total Rewards Manager role. Is your team hiring?"
    )
    right = "Northfield hires.\n\nI saw your open Compensation Analyst role. Is your team hiring?"
    assert [i.rule for i in role_match_issues(wrong, roles)] == ["role_match"]
    assert role_match_issues(right, roles) == []
    # no match, or roles never read: the posting-neutral ask stands
    assert role_match_issues(wrong, []) == []
    assert role_match_issues(wrong, None) == []
    assert isinstance(role_match_issues(wrong, roles)[0], LintIssue)


def test_a_near_miss_of_the_posting_title_is_flagged_and_mended() -> None:
    from outbound.domain.corporate_note_lint import with_posting_title

    roles = [{"title": "Compensation Analyst", "match": True}]
    body = "Northfield hires.\n\nI saw your Compensation Program Manager posting. Is it open?"
    found = role_match_issues(body, roles)
    assert [i.rule for i in found] == ["role_match"]
    fixed = with_posting_title(body, roles)
    assert fixed is not None and "your Compensation Analyst posting" in fixed
    assert role_match_issues(fixed, roles) == []
    assert with_posting_title(fixed, roles) is None


def test_a_posting_level_is_cut_from_the_ask_but_kept_where_the_posting_is_named() -> None:
    from outbound.domain.corporate_note_lint import posting_level_issues, without_posting_level

    roles = [{"title": "Compensation Analyst III", "match": True}]
    body = (
        "I saw your Compensation Analyst III posting.\n\n"
        "I would like to be considered as a Compensation Analyst III."
    )
    assert [i.rule for i in posting_level_issues(body, roles, "Pay Analyst")] == ["posting_level"]
    fixed = without_posting_level(body, roles, "Pay Analyst")
    assert fixed is not None
    assert "your Compensation Analyst III posting" in fixed
    assert "considered as a Compensation Analyst." in fixed
    assert role_match_issues(fixed, roles) == []
    # the person's own level lets it stand
    assert posting_level_issues(body, roles, "Compensation Analyst III") == []


def test_a_product_list_opener_is_weak() -> None:
    found = award_opener_issues("Northfield's platform includes payroll, tax and time.\n\nOk.")
    assert [i.rule for i in found] == ["weak_opener"]
