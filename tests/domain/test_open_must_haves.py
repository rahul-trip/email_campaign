"""An open must-have costs its share of the score and no more (ADR 0046)."""

from __future__ import annotations

from outbound.domain.brief import Brief
from outbound.domain.qualification import is_hot, qualify

SIX = Brief.from_json(
    {
        "must_haves": [{"text": f"must-have {n}", "weight": 1} for n in range(1, 7)],
        "buying_signals": ["recent funding", "hiring"],
    }
)


def said(verdict: str) -> dict[str, str]:
    return {"verdict": verdict, "evidence": "the site says so", "source": "https://acme.com"}


def six(**verdicts: str) -> dict[str, dict[str, str]]:
    answers = {f"M{n}": said("met") for n in range(1, 7)}
    answers.update({"S1": said("met"), "S2": said("met")})
    answers.update({k: said(v) for k, v in verdicts.items()})
    return answers


def test_an_open_must_have_costs_its_share_and_is_named_in_the_reason() -> None:
    failed = qualify(SIX, six(M6="not_met"))  # 5 of 6 met is 67, plus 20 for two signals
    assert failed.score == 87 and is_hot(failed.score)
    assert "Meets 5 of 6 must-haves" in failed.reason and "missing: must-have 6" in failed.reason
    unsure = qualify(SIX, six(M6="unknown"))  # an unknown one counts half: 73 plus 20
    assert unsure.score == 93 and "not known: must-have 6" in unsure.reason


def test_a_company_that_meets_them_all_still_ranks_first() -> None:
    assert qualify(SIX, six()).score == 100


def test_a_poor_match_is_not_hot_whatever_its_signals() -> None:
    answers = six(M3="not_met", M4="not_met", M5="not_met", M6="not_met")
    assert not is_hot(qualify(SIX, answers).score)  # 2 of 6 is 27, plus 20
