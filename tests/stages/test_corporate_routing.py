"""A corporate job seeker's calls take the corporate prompts; an engineer's do not."""

from __future__ import annotations

import pytest

from outbound.domain.enums import Track
from outbound.prompts import proof, seeker, seeker_corporate, setup
from outbound.prompts.tracks import profile_for, proof_for, seeker_for
from tests.stages.fakes import FakeLlm


def test_each_track_has_its_module() -> None:
    assert seeker_for(Track.ENGINEERING) is seeker
    assert proof_for(Track.ENGINEERING) is proof
    assert profile_for(Track.ENGINEERING) is setup
    for pick in (seeker_for, proof_for, profile_for):
        assert pick(Track.CORPORATE) is seeker_corporate


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("SEEKER_BRIEF_SYSTEM_PROMPT", "seeker_brief"),
        ("SEEKER_PLAN_SYSTEM_PROMPT", "seeker_discovery"),
        ("SEEKER_SCREEN_SYSTEM_PROMPT", "seeker_screen"),
        ("SEEKER_SITE_SYSTEM_PROMPT", "seeker_site"),
        ("SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT", "seeker_news_signals"),
        ("SEEKER_CRITIC_SYSTEM_PROMPT", "seeker_critic"),
        ("SEEKER_REVISE_SYSTEM_PROMPT", "seeker_revise"),
        ("SEEKER_LINKEDIN_SYSTEM_PROMPT", "seeker_linkedin"),
        ("PROOF_WRITER_SYSTEM_PROMPT", "proof_writer"),
        ("PROOF_CRITIC_SYSTEM_PROMPT", "proof_critic"),
        ("SEEKER_PROFILE_SYSTEM_PROMPT", "seeker_profile"),
        ("SEEKER_CAMPAIGN_SYSTEM_PROMPT", "seeker_campaign_draft"),
    ],
)
def test_the_fake_model_knows_the_corporate_openings(name: str, role: str) -> None:
    llm = FakeLlm()
    llm.complete(getattr(seeker_corporate, name), "1. Initech (initech.example)\n")
    assert llm.calls == [role]


def test_outsourcing_firms_are_not_screened_out_for_operations_work() -> None:
    screen = " ".join(seeker_corporate.SEEKER_SCREEN_SYSTEM_PROMPT.split())
    assert "never screened out or marked down for serving clients" in screen
    brief = " ".join(seeker_corporate.SEEKER_BRIEF_SYSTEM_PROMPT.split())
    assert "never list such a firm under disqualifiers" in brief
