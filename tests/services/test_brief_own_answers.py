"""Onboarding's ideal-customer answers and the company size served reach the brief draft."""

from __future__ import annotations

from outbound.domain.brief import Brief, onboarding_gaps
from outbound.domain.enums import WorkspaceKind
from outbound.services.brief import draft
from tests.services.test_brief import CAMPAIGN, PROFILE
from tests.stages.fakes import FakeLlm


def test_company_size_served_reaches_the_prompt_and_sets_the_size_classes() -> None:
    llm = FakeLlm()
    profile = {**PROFILE, "size_served": ["50-500 staff"]}
    brief = draft(llm, campaign=CAMPAIGN, profile=profile).brief
    assert "Company sizes they sell to: 50-500 staff" in llm.users["brief"]
    assert brief.size_classes == ("startup", "scaleup")  # the person's own answer
    # words that name no size, or every size, leave it open
    for words in (["any size"], ["10-10,000 staff"]):
        open_brief = draft(None, campaign=CAMPAIGN, profile={**PROFILE, "size_served": words})
        assert open_brief.brief.size_classes == ()
    plain = draft(None, campaign=CAMPAIGN, profile=profile).brief  # no model: same answer
    assert plain.size_classes == ("startup", "scaleup")


def test_a_job_seekers_brief_ignores_size_served_and_own_answers() -> None:
    llm = FakeLlm()
    profile = {**PROFILE, "size_served": ["50-500 staff"]}
    own = {"never_sell_to": ["Retail"]}
    seeker = draft(llm, campaign=CAMPAIGN, profile=profile, kind=WorkspaceKind.JOB_SEEKER, own=own)
    assert seeker.brief.size_classes == ()
    assert "Retail" not in seeker.brief.disqualifiers
    assert all("own answers" not in text for text in llm.users.values())


def test_the_persons_own_answers_are_told_to_the_model_and_kept_word_for_word() -> None:
    llm = FakeLlm()
    own = {
        "example_customers": ["acme-grid.example", "Beta Power"],
        "never_sell_to": ["Competitors", "COMPETITOR: sells forecasting software", "Retail"],
        "buying_trigger": ["New wind farm commissioned"],
    }
    brief = draft(llm, campaign=CAMPAIGN, profile=PROFILE, own=own).brief
    sent = llm.users["brief"]
    assert "Example customers or past wins: acme-grid.example; Beta Power" in sent
    assert "Who they never sell to: Competitors; COMPETITOR" in sent
    assert brief.seed_companies == ("acme-grid.example", "Beta Power")
    # theirs first and word for word; the model's repeat (ignoring case) is kept once
    assert brief.disqualifiers == (
        "Competitors",
        "COMPETITOR: sells forecasting software",
        "Retail",
    )
    assert brief.buying_signals == ("New wind farm commissioned", "new grid project")
    plain = draft(None, campaign=CAMPAIGN, profile=PROFILE, own=own).brief  # no model
    assert plain.seed_companies == ("acme-grid.example", "Beta Power")
    assert "Retail" in plain.disqualifiers


def test_the_prompt_is_the_same_without_own_answers() -> None:
    llm = FakeLlm()
    draft(llm, campaign=CAMPAIGN, profile=PROFILE)
    assert "own answers" not in llm.users["brief"]


def test_a_thin_brief_lists_its_gaps() -> None:
    assert len(onboarding_gaps(Brief())) == 3
    brief = Brief.from_json(
        {
            "summary": "Grid operators",
            "must_haves": [{"text": "a"}, {"text": "b"}],
            "disqualifiers": ["competitor"],
        }
    )
    assert onboarding_gaps(brief) == ()
    one = Brief.from_json({**brief.to_json(), "must_haves": [{"text": "a"}]})
    assert len(onboarding_gaps(one)) == 1
