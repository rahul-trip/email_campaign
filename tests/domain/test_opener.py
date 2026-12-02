"""Whose news an email opens with (``domain.opener``)."""

from __future__ import annotations

import pytest

from outbound.domain.opener import borrowed_names, names_in, retells

RAISE = "Daytona raises $60M in Series B funding for its agentic cloud computers"
REVIEW = "California Insurance Department launches AI oversight review of underwriting"


@pytest.mark.parametrize("own", ["Flexgen's", "Flexgen\u2019s"])
def test_the_companys_own_name_in_the_possessive_is_not_borrowed(own: str) -> None:
    opener = f"{own} new storage plant opened in May."
    assert "flexgen" in names_in(opener)
    assert borrowed_names(opener, own=["Flexgen"], elsewhere=["Flexgen's plant opened"]) == []


def test_another_companys_name_is_still_borrowed() -> None:
    found = borrowed_names("Daytona's $60M raise says a lot.", own=["Orgo"], elsewhere=[RAISE])
    assert found == ["daytona"]


def test_market_news_that_names_no_company_is_caught() -> None:
    opener = "The state's insurance department opened an oversight review covering underwriting."
    assert retells(opener, company="Hedi", own=["Hedi helps clinics"], items=[REVIEW])


@pytest.mark.parametrize(
    "opener",
    [
        "Your insurance oversight review covering underwriting was a good read.",  # to them
        "Hedi answered the insurance oversight review of underwriting.",  # names them
        "Saw the $350M raise this month.",  # shares too little with any item
    ],
)
def test_an_opening_about_the_company_is_left_alone(opener: str) -> None:
    assert not retells(opener, company="Hedi", own=["Hedi helps clinics"], items=[REVIEW])


def test_their_own_news_wins_when_it_matches_as_well() -> None:
    opener = "The oversight review of underwriting went live in insurance."
    assert not retells(opener, company="Hedi", own=[REVIEW], items=[REVIEW])
