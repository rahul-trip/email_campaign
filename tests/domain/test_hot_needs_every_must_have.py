"""A company is hot (above 80) only when every must-have is met (ADR 0043)."""

from __future__ import annotations

from outbound.domain.brief import Brief
from outbound.domain.qualification import qualify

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


def test_a_company_missing_a_must_have_is_never_hot_however_many_signals() -> None:
    # 5 met, 1 not met: 67 plus 20 for two signals was 87 (hot); it now stops at 80.
    failed = qualify(SIX, six(M6="not_met"))
    assert failed.score == 80 and "not hot until every must-have is met" in failed.reason
    unsure = qualify(SIX, six(M6="unknown"))  # 5 met, 1 unknown: 73 plus 20 was 93
    assert unsure.score == 80


def test_every_must_have_met_is_still_hot() -> None:
    assert qualify(SIX, six()).score == 100


def test_the_cap_changes_nothing_below_it() -> None:
    # 1 of 6 met and 5 unknown is 47 (plus signals): below the cap, so unchanged.
    answers = {f"M{n}": said("unknown") for n in range(2, 7)} | {"M1": said("met")}
    result = qualify(SIX, answers)
    assert result.score == 47 and "not hot" not in result.reason
