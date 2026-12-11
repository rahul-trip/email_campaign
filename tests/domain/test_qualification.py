"""Qualifying a researched company against the brief, criterion by criterion."""

from __future__ import annotations

from outbound.domain.brief import Brief
from outbound.domain.qualification import Check, Verdict, checks, qualify

BRIEF = Brief.from_json(
    {
        "must_haves": [
            {"text": "operates on the power grid", "weight": 3},
            {"text": "has a data team", "weight": 1},
        ],
        "buying_signals": ["recent funding", "hiring data scientists"],
        "disqualifiers": ["sells forecasting software"],
    }
)


def said(verdict: str, evidence: str = "the site says so") -> dict[str, str]:
    return {"verdict": verdict, "evidence": evidence, "source": "https://acme.com"}


def test_every_criterion_has_a_short_id_the_model_answers_by() -> None:
    assert checks(BRIEF) == [
        Check("M1", "must_have", "operates on the power grid", 3),
        Check("M2", "must_have", "has a data team", 1),
        Check("S1", "signal", "recent funding", 1),
        Check("S2", "signal", "hiring data scientists", 1),
        Check("D1", "disqualifier", "sells forecasting software", 1),
    ]


def test_every_must_have_met_with_a_signal_scores_high() -> None:
    result = qualify(BRIEF, {"M1": said("met"), "M2": said("met"), "S1": said("met")})
    assert result.score == 90 and not result.ruled_out
    assert result.reason == "Meets 2 of 2 must-haves; signs they may buy now: recent funding"


def test_must_haves_count_by_weight_and_an_unknown_counts_half() -> None:
    result = qualify(BRIEF, {"M1": said("met"), "M2": said("unknown")})
    assert result.score == 70  # 80 x (3 + 0.5) / 4
    assert "not known: has a data team" in result.reason


def test_a_missing_must_have_says_which() -> None:
    result = qualify(BRIEF, {"M1": said("not_met"), "M2": said("met")})
    assert result.score == 20  # 80 x 1 / 4
    assert result.reason.startswith("Meets 1 of 2 must-haves; missing: operates on the power grid")


def test_a_disqualifier_that_is_met_rules_the_company_out_whatever_else() -> None:
    result = qualify(
        BRIEF,
        {"M1": said("met"), "M2": said("met"), "D1": said("met", "they sell Forecaster")},
    )
    assert result.score == 0 and result.ruled_out
    assert result.reason == "Ruled out: sells forecasting software (they sell Forecaster)"


def test_an_unanswered_or_garbled_criterion_is_unknown() -> None:
    result = qualify(BRIEF, {"M1": {"verdict": "maybe?"}, "X9": said("met")})
    assert {i.check.id: i.verdict for i in result.items}["M1"] is Verdict.UNKNOWN
    assert [i.check.id for i in result.items] == ["M1", "M2", "S1", "S2", "D1"]


def test_signals_add_at_most_twenty() -> None:
    many = Brief.from_json({"buying_signals": ["a", "b", "c", "d"]})
    result = qualify(many, {f"S{n}": said("met") for n in range(1, 5)})
    assert result.score == 80  # 60 with no must-haves set, plus 20


def test_the_scale_meets_the_default_fit_minimum_of_60() -> None:
    rules_only = Brief.from_json({"disqualifiers": ["sells forecasting software"]})
    assert qualify(rules_only, {"D1": said("not_met")}).score == 60  # nothing against it
    assert qualify(BRIEF, {"M1": said("met"), "M2": said("met")}).score >= 60
    assert qualify(BRIEF, {}).score < 60  # nothing known about any must-have


def test_the_breakdown_is_stored_as_plain_json() -> None:
    data = qualify(BRIEF, {"M1": said("met")}).to_json()
    assert data["score"] == qualify(BRIEF, {"M1": said("met")}).score
    first = data["criteria"][0]
    assert first == {
        "id": "M1",
        "kind": "must_have",
        "criterion": "operates on the power grid",
        "weight": 3,
        "verdict": "met",
        "evidence": "the site says so",
        "source": "https://acme.com",
    }


SUMMARY_ONLY = Brief.from_json(
    {"summary": "Energy start-ups", "company_type": "startup", "size_range": "10-200"}
)


def test_a_brief_without_must_haves_is_judged_against_its_summary_type_and_size() -> None:
    assert checks(SUMMARY_ONLY) == [
        Check("M1", "must_have", "It is the kind of company described here: Energy start-ups", 2),
        Check("M2", "must_have", "It is a start-up or scale-up, not an established firm", 1),
        Check("M3", "must_have", "Its size is about 10-200", 1),
    ]


def test_a_company_that_does_not_match_the_summary_no_longer_scores_60_for_nothing() -> None:
    fits = qualify(SUMMARY_ONLY, {"M1": said("met"), "M2": said("met"), "M3": said("met")})
    utility = qualify(
        SUMMARY_ONLY, {"M1": said("not_met"), "M2": said("not_met"), "M3": said("unknown")}
    )
    assert fits.score == 80 and fits.score >= 60
    assert utility.score < 60  # 80 x 0.5 / 4
    assert qualify(SUMMARY_ONLY, {}).score < 60  # nothing known: not a fit yet


def test_must_haves_a_person_wrote_replace_the_implied_ones() -> None:
    own = Brief.from_json({"summary": "Energy start-ups", "must_haves": ["has a CTO"]})
    assert [c.text for c in checks(own)] == ["has a CTO"]


def test_a_brief_with_nothing_to_judge_by_still_scores_60() -> None:
    assert qualify(Brief(), {}).score == 60


def test_a_lead_is_hot_only_above_seventy_five() -> None:
    from outbound.domain.qualification import is_hot

    assert [is_hot(s) for s in (None, 0, 75, 76, 100)] == [False, False, False, True, True]


TRADER_BRIEF = Brief.from_json(
    {
        "summary": "Energy traders and renewable generators selling on the day-ahead market.",
        "segments": ["energy traders", "renewable generators"],
        "must_haves": [
            {"text": "Generates or trades renewable power in the UK or EU", "weight": 3}
        ],
    }
)


def test_a_brief_with_segments_checks_the_company_is_one_of_them() -> None:
    segment = checks(TRADER_BRIEF)[-1]
    assert segment.id == "M2" and segment.kind == "must_have" and segment.weight == 3
    assert "energy traders or renewable generators" in segment.text
    assert "not a company that only buys from" in segment.text


def test_a_supplier_that_buys_from_generators_is_not_a_trader_so_it_falls_below_the_minimum() -> (
    None
):
    # Good Energy: "matched with 3,000 generators" meets the loose must-have, not the segment.
    result = qualify(
        TRADER_BRIEF,
        {
            "M1": said("met", "power matched with over 3,000 UK renewable generators"),
            "M2": said("not_met", "a household energy supplier, not a trader or generator"),
        },
    )
    assert result.score == 40 < 60
    assert "missing: It is itself one of these kinds of company" in result.reason


def test_an_unknown_segment_stays_unknown_and_does_not_pass_the_gate() -> None:
    result = qualify(TRADER_BRIEF, {"M1": said("met"), "M2": said("unknown", "")})
    assert result.score == 60  # 80 x (3 + 1.5) / 6, not a pass
    assert "not known: It is itself one of these kinds" in result.reason


def test_a_real_trader_or_generator_still_scores_high() -> None:
    result = qualify(
        TRADER_BRIEF,
        {"M1": said("met", "trades power on EPEX"), "M2": said("met", "Europe's trading arm")},
    )
    assert result.score == 80


def test_merge_rechecked_changes_only_what_a_read_page_settles() -> None:
    from outbound.domain.qualification import merge_rechecked

    first = {
        "M1": {"verdict": "met", "evidence": "a", "source": "https://x.co"},
        "M2": {"verdict": "unknown", "evidence": "", "source": ""},
        "M3": {"verdict": "not_met", "evidence": "b", "source": ""},
    }
    second = {
        "M1": {"verdict": "unknown", "evidence": "", "source": ""},
        "M2": {"verdict": "met", "evidence": "c", "source": "https://x.co/c"},
        "M3": {"verdict": "met", "evidence": "d", "source": "https://x.co/never-read"},
        "M9": {"verdict": "met", "evidence": "e", "source": "https://x.co/c"},
    }
    merged, changed = merge_rechecked(first, second, {"https://x.co", "https://x.co/c"})
    assert changed == ["M2"]
    assert merged["M1"] == first["M1"] and merged["M3"] == first["M3"]
    assert merged["M2"]["verdict"] == "met" and "M9" not in merged
