"""Golden guard: a seller's prompts are byte-identical to what they were before job seekers
(phase 6j, commit 5500797). Each hash is the SHA-256 of one prompt constant, or of a user-prompt
builder's output for fixed inputs. This file imports only ``outbound``, so the sample builder can
also be run against an older copy of the code to take the hashes."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace
from typing import Any

import pytest

from outbound.domain.brief import Brief
from outbound.prompts import brief as p_brief
from outbound.prompts import copy as p_copy
from outbound.prompts import discovery as p_discovery
from outbound.prompts import linkedin as p_linkedin
from outbound.prompts import research as p_research
from outbound.prompts import setup as p_setup

MESSAGE = "A seller prompt changed. If that was intended, update the hash here."

SENDER = {
    "company_name": "Quantra",
    "narrative": "We forecast renewable output.",
    "value_propositions": ["Cuts forecast error 20-35%"],
    "case_studies": ["Halved imbalance cost for a UK trader"],
    "technologies": ["Python"],
    "target_verticals": ["utilities"],
    "industry": "energy software",
    "mission": "Cheaper clean power",
    "geographic_focus": "UK, Germany",
    "signature_name": "Sam Lee",
    "outreach_goal": "a short call",
    "style_examples": ["Hi Jo, quick one."],
}
RESEARCH: dict[str, Any] = {
    "summary": "Solar fleet operator",
    "news_items": [
        {
            "date": "2026-10-10",
            "headline": "Acme wins Leeds grid contract",
            "detail": "A three-year deal.",
            "matters": "More sites",
            "url": "https://news.example.com/acme",
        }
    ],
    "triggers": [{"headline": "Grid rules change", "url": "https://x.example/rules"}],
    "products": ["Forecaster"],
    "news": ["Opened a Leeds office"],
    "hooks": ["Their Leeds office"],
    "hiring": "Two data scientists",
}
CAMPAIGN = SimpleNamespace(
    icp_description="Utilities that need forecasts",
    target_titles=("CTO", "VP Engineering"),
    research_questions=("Do they trade power?",),
)
BRIEF = Brief.from_json(
    {
        "summary": "Grid operators",
        "company_type": "startup",
        "keywords": ["grid forecasting"],
        "segments": ["utilities"],
        "regions": ["UK"],
        "must_haves": [{"text": "operates on the grid", "weight": 3}],
        "disqualifiers": ["sells forecasting software"],
        "buying_signals": ["new grid project"],
        "source_hints": ["association member lists"],
    }
)
COMPANIES = [("Gridcast", "gridcast.io", "Grid software", "YC W22"), ("Acme", "", "", "")]


def samples() -> dict[str, str]:
    """Every seller prompt constant and each seller builder's output for fixed inputs."""
    out: dict[str, str] = {}
    for label, module in (
        ("brief", p_brief),
        ("discovery", p_discovery),
        ("research", p_research),
        ("copy", p_copy),
        ("linkedin", p_linkedin),
        ("setup", p_setup),
    ):
        for name in sorted(vars(module)):
            value = getattr(module, name)
            if name.isupper() and isinstance(value, str) and name != "SEEKER_PROFILE_SYSTEM_PROMPT":
                out[f"{label}.{name}"] = value
    out["copy.actor_system_prompt(120,200)"] = p_copy.actor_system_prompt(120, 200)
    out["copy.actor_system_prompt(50,125)"] = p_copy.actor_system_prompt(50, 125)
    out["brief.user_prompt"] = p_brief.user_prompt(CAMPAIGN, SENDER)  # type: ignore[arg-type]
    out["discovery.brief_text"] = p_discovery.brief_text(BRIEF)
    out["discovery.user_prompt"] = p_discovery.user_prompt(BRIEF, ["grid start-ups"], 3)
    out["discovery.extract_user_prompt"] = p_discovery.extract_user_prompt(
        "https://x.example/list", "Gridcast builds grid software."
    )
    out["discovery.screen_user_prompt"] = p_discovery.screen_user_prompt(BRIEF, COMPANIES)
    out["discovery.website_user_prompt"] = p_discovery.website_user_prompt(
        "Acme", "grid firm", [("acme.com", "Acme", "We build things")]
    )
    out["research.build_site_user_prompt"] = p_research.build_site_user_prompt(
        "Acme", "acme.com", "page text", ["D1. sells forecasting"], team="team text"
    )
    out["research.build_news_user_prompt"] = p_research.build_news_user_prompt(
        "Acme", "grid", "summary", "company hits", "market hits"
    )
    out["research.build_news_signals_user_prompt"] = p_research.build_news_signals_user_prompt(
        company="Acme", sector="grid", summary="s", company_hits="c", market_hits="m",
        questions=["Do they trade?"], pages="pages", search_snippets="snips",
    )  # fmt: skip
    out["research.build_fit_user_prompt"] = p_research.build_fit_user_prompt(
        "Utilities", "Acme", "does grid", ["Forecaster"], "notes", "answers"
    )
    out["research.build_qualify_user_prompt"] = p_research.build_qualify_user_prompt(
        brief="Grid", criteria=["M1. grid (counts 3)"], company="Acme", research="r",
        notes="n", answers="a", pages="p",
    )  # fmt: skip
    out["research.build_employment_user_prompt"] = p_research.build_employment_user_prompt(
        "Acme", "acme.com", "summary", "Jane Doe, CTO"
    )
    out["copy.research_notes"] = p_copy.research_notes(RESEARCH)
    out["copy.build_actor_user_prompt"] = p_copy.build_actor_user_prompt(
        sender=SENDER, recipient="Jane", title="CTO", company="Acme", research=RESEARCH,
        answers={"Do they trade?": "Yes"}, notes="met at expo",
        examples=[("generated", "sent")], feedback="too long", previous="old draft",
    )  # fmt: skip
    out["copy.build_critic_user_prompt"] = p_copy.build_critic_user_prompt(
        "Acme", SENDER, RESEARCH, "the body", "https://news.example.com/acme", "notes"
    )
    out["copy.build_revise_user_prompt"] = p_copy.build_revise_user_prompt(
        email="Hi Jane", instructions="shorter", research=RESEARCH, sender=SENDER
    )
    out["linkedin.build_linkedin_user_prompt"] = p_linkedin.build_linkedin_user_prompt(
        sender=SENDER, recipients=[("Jane", "CTO"), ("Al", "")], company="Acme",
        research=RESEARCH, notes="n", rewrites={2: ("note", "message", "fix")},
    )  # fmt: skip
    out["linkedin.feedback_for"] = p_linkedin.feedback_for(["a", "b"])
    out["setup.profile_user_prompt"] = p_setup.profile_user_prompt("acme.com", {"u": "text"})
    out["setup.campaign_user_prompt"] = p_setup.campaign_user_prompt(SENDER)
    return out


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Taken from the code at commit 5500797 (before 6j S3). The user prompts that fence web text
# (company, domain, summary, sector, people found) were re-taken after that fence was added;
# only the fence lines moved.
GOLDEN: dict[str, str] = {
    "brief.SYSTEM_PROMPT": ("512af372adc9e981d8f36443fe2ccdd4fa86afe6ce2b19c16f689c4beef2ee85"),
    "brief.UNTRUSTED_RULE": ("a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"),
    "brief.user_prompt": ("9c4c7d40e09ef9fb0aa3b3843d7131d029e49e6d9bdc55d18a14cb235d2b9edf"),
    "copy.CRITIC_SYSTEM_PROMPT": (
        "9bb6de9a3cfdae06c34b92b907bf57245f555c49e1e40752acc41378937a6cff"
    ),
    "copy.HOOK_LABEL": ("44bd7ae60f478fae1061e11a7739f4b94d1daf917982d33b6fc8a01a63f89c21"),
    "copy.REVISE_SYSTEM_PROMPT": (
        "5862bac32482c59a67649e2182c2a959a4ccd44f732fb825d48b0714006a59ec"
    ),
    "copy.STYLE_EXAMPLES_NOTE": (
        "7d880b1865e24f6567511c521a176fd810f760d6162ad690e6b82630d297bd7a"
    ),
    "copy.UNTRUSTED_RULE": ("a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"),
    "copy.actor_system_prompt(120,200)": (
        "a90859433dcada49e231b336c64c506b866f5a8b842ddcab7eb05d05a73e00fe"
    ),
    "copy.actor_system_prompt(50,125)": (
        "3d1b9f1e699c547174c974d6db28a56e6cd524e0024bb01fe58034e14d97e6df"
    ),
    "copy.build_actor_user_prompt": (
        "5ded8b7e7cb490ee10475db8ee1d26ef88fdb2d4e157cf3b886cb2ccd93fb6cd"
    ),
    "copy.build_critic_user_prompt": (
        "5c524cebd10414df13e8f24575608ed6265dbcb0ea7b88955d761ec5a314981a"
    ),
    "copy.build_revise_user_prompt": (
        "de4717f0107c9f00304fefe3955cc37e59da2146c66d25550284b9c4657c613d"
    ),
    "copy.research_notes": ("3060b22bf83fb2254eef126b9ab52ec7442ffb00b407f906c204f267451943dc"),
    "discovery.EXTRACT_SYSTEM_PROMPT": (
        "629b5507c125bbcff206ff4521d77ed851cabb7ea23f66cd4704f23e78c5b4d0"
    ),
    "discovery.SCREEN_SYSTEM_PROMPT": (
        "13b4dd8ac92d7dc6839f02bda82659812ee5b378e3d7ac3040f00b6228b126b5"
    ),
    "discovery.SYSTEM_PROMPT": ("ebaf6c627460fdbe6aa73aab2fe2647f5abe29d3d5cf7a399517627030e0974d"),
    "discovery.UNTRUSTED_RULE": (
        "a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"
    ),
    "discovery.WEBSITE_SYSTEM_PROMPT": (
        "bb9e1230b18752618e92e2f42420f890a7199dd828a4811fb0ef936e4dfc654d"
    ),
    "discovery.brief_text": ("ccf0b3582ee7286748cf9d35ecc25649963d478d5eaccdb94b77c9e6d790ce6a"),
    "discovery.extract_user_prompt": (
        "508e11d1231ba78d56f2f2ca483000506340a45ca06860f855d30cfde60db669"
    ),
    "discovery.screen_user_prompt": (
        "b02859fded7dc19d6a35046136188196904af4e186afd1d159fef6e5e9081007"
    ),
    "discovery.user_prompt": ("7500e8e2b1f536d80d7e1e5a530f9f62f3890e8ccd7aa13642ceb732dc2d4dc3"),
    "discovery.website_user_prompt": (
        "47f125bb479cd30a049a7bd17e6f81abaa40bbaac1a2399e3dc8ff1ed1b44a91"
    ),
    "linkedin.LINKEDIN_SYSTEM_PROMPT": (
        "58df984eef61a07a3cdfcd314c22558f7ff7d7de6ccd3952d92079e88a129f81"
    ),
    "linkedin.UNTRUSTED_RULE": ("a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"),
    "linkedin.build_linkedin_user_prompt": (
        "3ef569fc0ea71062a6fce25c734a22b82bfaad07a81971a44acbfc373d76a9d4"
    ),
    "linkedin.feedback_for": ("4e11985d599fbbf978c25d40a56777b17b1f399b68a59ed9c1971fa2e35cc281"),
    "research.EMPLOYMENT_SYSTEM_PROMPT": (
        "4feabcfe764f2f85c02e105f7c8da6a07cf2a8d1c2ae5d79045967f5326ac454"
    ),
    "research.FIT_SYSTEM_PROMPT": (
        "b37767ee16b34c5d4714db07aa588dd23e186c970ca7f810cfa4b6ba1efd1ac9"
    ),
    "research.NEWS_SIGNALS_SYSTEM_PROMPT": (
        "95a19ec2b3847a1c5551942c8d99281b56527fd30dc7126baa1d7012c6494827"
    ),
    "research.NEWS_SYSTEM_PROMPT": (
        "53916ddd958678a9cf4ec9c1664fedef05dfbd1759f6b6e6cba1267646bbebf4"
    ),
    "research.QUALIFY_SYSTEM_PROMPT": (
        "c4de0545e6920a3160bcd7b0299acb0a32cfdc6b0c6ff0ca88e78ebd94c36942"
    ),
    "research.DEEP_SEEKER_SYSTEM_PROMPT": (
        "d1d9461c21affc8a191064eea0cb4306fbbfad898acd5a03e5e75679c81bc94d"
    ),
    "research.DEEP_SYSTEM_PROMPT": (
        "8da8e635814fd245b8dfc3375ea0674f71a1428d654c523bf4f356776ecb2f6b"
    ),
    "research.SITE_SYSTEM_PROMPT": (
        "9cdd2ea7677511ea48ddf8615912ea198e5f0416dae1783cc0466ffb685c12e1"
    ),
    "research.UNTRUSTED_RULE": ("a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"),
    "research._GROUNDED": ("78c2934df5a12991b687e43f0044d15d023ee66dea619dacf1419b7ab6798713"),
    "research._JSON_ONLY": ("054208bdc0f394b23683d7014bd69691369366d7c279fdc95c67aedfd8e24e2b"),
    "research.build_employment_user_prompt": (
        "247fa7207375c0dfbd23b39e861b8712de029e8139924f0b0b28899ef61e76f3"
    ),
    "research.build_fit_user_prompt": (
        "e3fc1c3a941bd7c77dfddecc4b65554bbd2f2bf560a055a106f2792086e6ee59"
    ),
    "research.build_news_signals_user_prompt": (
        "4d18421154cdb906a52821607db3a80308fc54ed65b465dd637adf891bfc23d4"
    ),
    "research.build_news_user_prompt": (
        "beff73f1119b97c1fe4992e01d98242c97c1a1bd9accc2ed633bfbbb54487d9f"
    ),
    "research.build_qualify_user_prompt": (
        "0f87d0577904dd7625208ca4bcb813ec26105c495761551d90718fe6ee0c6058"
    ),
    "research.build_site_user_prompt": (
        "2647b4c4b7d9bb61306eb054e27b4c1c2365dfe8120475aec86b16633f1764fe"
    ),
    "setup.CAMPAIGN_SYSTEM_PROMPT": (
        "9dc22cecbba95ffb89520c1b5335a022e568269f26e307bddce374d467cb3d7a"
    ),
    "setup.PROFILE_SYSTEM_PROMPT": (
        "bde71119e28936bb968c9adc6a5c496d1cf97a0dd5ded5c34f38698058d2e8df"
    ),
    "setup.UNTRUSTED_RULE": ("a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f"),
    "setup.campaign_user_prompt": (
        "146439dbaa1a8cb0760a11e25aaf530091d2f80eb14bbb2edb05f66f621e3d3d"
    ),
    "setup.profile_user_prompt": (
        "cadf31c06ca8e2754e0817a0c2bf6cfe69e74a80805eb77ef02fd6de8a0e96ad"
    ),
}


def test_the_golden_list_covers_exactly_the_samples() -> None:
    assert sorted(GOLDEN) == sorted(samples()), "a prompt was added or removed: " + MESSAGE


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_a_seller_prompt_is_byte_identical_to_what_it_was(name: str) -> None:
    assert digest(samples()[name]) == GOLDEN[name], f"{name}: {MESSAGE}"
