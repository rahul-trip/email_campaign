"""FakeLlm names each real system prompt by the role it plays: a needle that stops matching
the prompt it is for would silently give a test the wrong reply."""

from __future__ import annotations

import pytest

from outbound.prompts import brief as p_brief
from outbound.prompts import copy as p_copy
from outbound.prompts import discovery as p_discovery
from outbound.prompts import linkedin as p_linkedin
from outbound.prompts import research as p_research
from outbound.prompts import seeker as p_seeker
from outbound.prompts import setup as p_setup
from tests.stages.fakes import FakeLlm

# Each system prompt and the role the fake model must give it.
PROMPTS: dict[str, tuple[str, str]] = {
    "seeker.brief": (p_seeker.SEEKER_BRIEF_SYSTEM_PROMPT, "seeker_brief"),
    "seeker.plan": (p_seeker.SEEKER_PLAN_SYSTEM_PROMPT, "seeker_discovery"),
    # Same reply shape as the seller's, so it shares the role on purpose.
    "seeker.extract": (p_seeker.SEEKER_EXTRACT_SYSTEM_PROMPT, "extract"),
    "seeker.screen": (p_seeker.SEEKER_SCREEN_SYSTEM_PROMPT, "seeker_screen"),
    "seeker.site": (p_seeker.SEEKER_SITE_SYSTEM_PROMPT, "seeker_site"),
    "seeker.news_signals": (p_seeker.SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT, "seeker_news_signals"),
    "seeker.fit": (p_seeker.SEEKER_FIT_SYSTEM_PROMPT, "seeker_fit"),
    "seeker.qualify": (p_seeker.SEEKER_QUALIFY_SYSTEM_PROMPT, "seeker_qualify"),
    "seeker.actor": (p_seeker.seeker_actor_system_prompt(50, 125), "seeker_actor"),
    "seeker.critic": (p_seeker.SEEKER_CRITIC_SYSTEM_PROMPT, "seeker_critic"),
    "seeker.revise": (p_seeker.SEEKER_REVISE_SYSTEM_PROMPT, "seeker_revise"),
    "seeker.linkedin": (p_seeker.SEEKER_LINKEDIN_SYSTEM_PROMPT, "seeker_linkedin"),
    "seeker.profile": (p_setup.SEEKER_PROFILE_SYSTEM_PROMPT, "seeker_profile"),
    "seeker.campaign": (p_seeker.SEEKER_CAMPAIGN_SYSTEM_PROMPT, "seeker_campaign_draft"),
    "seller.brief": (p_brief.SYSTEM_PROMPT, "brief"),
    "seller.discovery": (p_discovery.SYSTEM_PROMPT, "discovery"),
    "seller.extract": (p_discovery.EXTRACT_SYSTEM_PROMPT, "extract"),
    "seller.screen": (p_discovery.SCREEN_SYSTEM_PROMPT, "screen"),
    "seller.website": (p_discovery.WEBSITE_SYSTEM_PROMPT, "website"),
    "seller.site": (p_research.SITE_SYSTEM_PROMPT, "site"),
    "seller.employment": (p_research.EMPLOYMENT_SYSTEM_PROMPT, "employment"),
    "seller.news": (p_research.NEWS_SYSTEM_PROMPT, "news"),
    "seller.news_signals": (p_research.NEWS_SIGNALS_SYSTEM_PROMPT, "news_signals"),
    "seller.fit": (p_research.FIT_SYSTEM_PROMPT, "fit"),
    "seller.qualify": (p_research.QUALIFY_SYSTEM_PROMPT, "qualify"),
    "seller.actor": (p_copy.actor_system_prompt(120, 200), "actor"),
    "seller.critic": (p_copy.CRITIC_SYSTEM_PROMPT, "critic"),
    "seller.revise": (p_copy.REVISE_SYSTEM_PROMPT, "revise"),
    "seller.linkedin": (p_linkedin.LINKEDIN_SYSTEM_PROMPT, "linkedin"),
    "seller.profile": (p_setup.PROFILE_SYSTEM_PROMPT, "profile_draft"),
    "seller.campaign": (p_setup.CAMPAIGN_SYSTEM_PROMPT, "campaign_draft"),
}


@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_the_fake_model_gives_each_real_system_prompt_its_intended_role(name: str) -> None:
    system, role = PROMPTS[name]
    llm = FakeLlm({role: {}})
    llm.complete(system, "user")
    assert llm.calls == [role]
