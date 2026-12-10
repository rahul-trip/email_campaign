# ruff: noqa: E501  (one hash per line)
"""Golden guard: an engineer job seeker's prompts are byte-identical to what they were before
corporate job seekers (phase 6l). Each hash is the SHA-256 of one prompt constant, or of a
user-prompt builder's output for fixed, made-up inputs. This file imports only ``outbound``."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace
from typing import Any

import pytest

from outbound.domain.brief import Brief
from outbound.domain.proof_page import Fact, Option
from outbound.prompts import proof as p_proof
from outbound.prompts import seeker as p_seeker
from outbound.prompts import setup as p_setup

MESSAGE = "An engineer job seeker's prompt changed. If that was intended, update the hash here."

PROFILE: dict[str, Any] = {
    "signature_name": "Alex Example",
    "signature_title": "Backend engineer",
    "years": 6,
    "roles_sought": ["Senior Backend Engineer"],
    "technologies": ["Python", "Postgres"],
    "value_propositions": ["Builds reliable services"],
    "case_studies": ["Rebuilt a billing job queue"],
    "target_verticals": ["fintech"],
    "location": "Pune",
    "geographic_focus": "India, Remote",
    "overlap_hours": "4 hours with CET",
    "notice_period": "60 days",
    "mission": "Work on data systems",
    "narrative": "Six years on backend systems.",
    "outreach_goal": "a short call",
    "style_examples": ["Hi Jo, quick one."],
}
BARE = {"signature_name": "Alex Example", "years": 0}
RESEARCH: dict[str, Any] = {
    "summary": "Payments company",
    "news_items": [
        {
            "date": "2026-10-10",
            "headline": "Acme launches a ledger",
            "detail": "A new product.",
            "matters": "More load",
            "url": "https://news.example.com/acme",
        }
    ],
    "triggers": [{"headline": "Payment rules change", "url": "https://x.example/rules"}],
    "products": ["Ledger"],
    "news": ["Opened a Pune office"],
    "hooks": ["Their ledger"],
    "hiring": "Backend engineers",
    "tech": ["Python"],
    "open_roles": [{"title": "Backend Engineer", "place": "Pune", "url": "https://x.example/job"}],
    "qualification": {
        "criteria": [{"criterion": "uses Python", "verdict": "met", "evidence": "careers page"}]
    },
}
CAMPAIGN = SimpleNamespace(
    icp_description="Fintech employers",
    target_titles=("Head of Engineering",),
    research_questions=("Which roles are open?",),
)
BRIEF = Brief.from_json(
    {
        "summary": "Fintech employers",
        "company_type": "startup",
        "keywords": ["payments"],
        "segments": ["fintech"],
        "regions": ["India"],
        "must_haves": [{"text": "builds software", "weight": 3}],
        "disqualifiers": ["recruitment agency"],
        "buying_signals": ["hiring engineers"],
        "source_hints": ["careers pages"],
    }
)
COMPANIES = [("Ledgerco", "ledgerco.example", "Payments", "list"), ("Acme", "", "", "")]
OPTIONS = (
    Option(1, "acme/queue", "https://github.com/x/queue", "A job queue", repo=True),
    Option(2, "alex.example", "https://alex.example", "", text="I rebuilt a billing job queue."),
    Option(3, "LinkedIn", "https://linkedin.example/in/x", cite=False),
)
FACTS = (Fact("github_repos", "12 public repositories"),)


def samples() -> dict[str, str]:
    """Every job-seeker prompt constant and each builder's output for fixed inputs."""
    out: dict[str, str] = {}
    for label, module in (("seeker", p_seeker), ("proof", p_proof)):
        for name in sorted(vars(module)):
            value = getattr(module, name)
            if name.isupper() and isinstance(value, str):
                out[f"{label}.{name}"] = value
    out["setup.SEEKER_PROFILE_SYSTEM_PROMPT"] = p_setup.SEEKER_PROFILE_SYSTEM_PROMPT
    out["seeker.PERSON_FIELDS"] = repr(p_seeker.PERSON_FIELDS)
    out["seeker.person_text"] = p_seeker.person_text(PROFILE)
    out["seeker.brief_user_prompt"] = p_seeker.seeker_brief_user_prompt(CAMPAIGN, PROFILE)  # type: ignore[arg-type]
    out["seeker.brief_text"] = p_seeker.seeker_brief_text(BRIEF)
    out["seeker.plan_user_prompt"] = p_seeker.seeker_plan_user_prompt(BRIEF, ["fintech list"], 3)
    out["seeker.screen_user_prompt"] = p_seeker.seeker_screen_user_prompt(BRIEF, COMPANIES)
    out["seeker.site_user_prompt"] = p_seeker.build_seeker_site_user_prompt(
        "Acme", "acme.example", "page text", ["D1. recruitment agency"], team="team text"
    )
    out["seeker.news_signals_user_prompt"] = p_seeker.build_seeker_news_signals_user_prompt(
        company="Acme", sector="fintech", summary="s", company_hits="c", market_hits="m",
        questions=["Which roles?"], pages="pages", search_snippets="snips",
    )  # fmt: skip
    out["seeker.rule_check_user_prompt"] = p_seeker.build_seeker_rule_check_user_prompt(
        "Acme", "payments", [("D1", "recruitment agency", "their site")]
    )
    out["seeker.fit_user_prompt"] = p_seeker.build_seeker_fit_user_prompt(
        "Fintech", "Acme", "payments", ["Ledger"], "notes", "answers", roles="Backend Engineer"
    )
    out["seeker.qualify_user_prompt"] = p_seeker.build_seeker_qualify_user_prompt(
        brief="Fintech", criteria=["M1. builds software"], company="Acme", research="r",
        notes="n", answers="a", pages="p",
    )  # fmt: skip
    out["seeker.notes"] = p_seeker.seeker_notes(RESEARCH)
    out["seeker.actor_system_prompt(80,150)"] = p_seeker.seeker_actor_system_prompt(80, 150)
    for label, sender, extra in (
        ("full", PROFILE, {"feedback": "too long", "previous": "Hi", "recent_asks": ["A call?"]}),
        ("bare", BARE, {"feedback": ""}),
    ):
        out[f"seeker.actor_user_prompt.{label}"] = p_seeker.build_seeker_actor_user_prompt(
            sender=sender, recipient="Jo Doe", title="CTO", company="Acme", research=RESEARCH,
            answers={"Which roles?": "backend"}, notes="from a list",
            examples=[("old", "new")], **extra,
        )  # fmt: skip
    out["seeker.critic_user_prompt"] = p_seeker.build_seeker_critic_user_prompt(
        "Acme", PROFILE, RESEARCH, "Hi Jo", "https://news.example.com/acme", "notes"
    )
    out["seeker.revise_user_prompt"] = p_seeker.build_seeker_revise_user_prompt(
        email="Hi Jo", instructions="shorter", research=RESEARCH, sender=PROFILE,
        fix="long", previous="Hi",
    )  # fmt: skip
    out["seeker.linkedin_user_prompt"] = p_seeker.build_seeker_linkedin_user_prompt(
        sender=PROFILE, recipients=[("Jo", "CTO"), ("Sam", "")], company="Acme",
        research=RESEARCH, notes="notes", rewrites={1: ("note", "message", "shorter")},
    )  # fmt: skip
    out["seeker.campaign_user_prompt"] = p_seeker.seeker_campaign_user_prompt(PROFILE)
    out["setup.seeker_profile_user_prompt"] = p_setup.seeker_profile_user_prompt(
        [("resume", "Six years on backend systems."), ("website", "My projects.")]
    )
    out["proof.writer_user_prompt"] = p_proof.build_proof_writer_user_prompt(
        profile=PROFILE, options=OPTIONS, company="Acme", research=RESEARCH,
        feedback="cut it", previous="old page", resumes=["I rebuilt a billing job queue."],
        facts=FACTS,
    )  # fmt: skip
    out["proof.critic_user_prompt"] = p_proof.build_proof_critic_user_prompt(
        profile=PROFILE, options=OPTIONS, company="Acme", research=RESEARCH,
        noticed="their ledger", done=[("Queue", "Rebuilt it", 1)],
        resumes=["I rebuilt a billing job queue."],
    )  # fmt: skip
    return out


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


GOLDEN: dict[str, str] = {
    "proof.PROOF_CRITIC_SYSTEM_PROMPT": "6b5ed7ae5e194c80eda894f212902673807ad4f059898b3af466c89eb4c35afa",
    "proof.PROOF_WRITER_SYSTEM_PROMPT": "0c10b615fbfc0ee87a6d7c91de81e1d7f63500776e6ff481ecd36d3df1bcf4df",
    "proof.UNTRUSTED_RULE": "a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f",
    "proof.critic_user_prompt": "3a11b9b9317793f297fb43908cc6d0b97b36f612b5d8596e325be98391c90eb7",
    "proof.writer_user_prompt": "f101ff0157e45a453a93d573e709ed641a4d3ef8ea60664fe4aa95f7618b1d88",
    "seeker.HOOK_LABEL": "44bd7ae60f478fae1061e11a7739f4b94d1daf917982d33b6fc8a01a63f89c21",
    "seeker.PERSON_FIELDS": "5d0228989c9ccffea118eff915bef7662ef35d2938cc942f811849aa2c28dced",
    "seeker.SEEKER_BRIEF_SYSTEM_PROMPT": "9c76b33e561c31d75aa98841d3b597de691e4b607e7c303bf8474e283e246b61",
    "seeker.SEEKER_CAMPAIGN_SYSTEM_PROMPT": "7fcedcf2c9c7fb4ee4156bb13a04d24c40bf22464a9185f2089c56049f2dd4a9",
    "seeker.SEEKER_CRITIC_SYSTEM_PROMPT": "35191a7df1dc28f974d02cdb263a41e9657e196a935e0c1abbc861113d3ca732",
    "seeker.SEEKER_EXTRACT_SYSTEM_PROMPT": "af7722504d94405cd8988e07cc60c4ab0911c8284ceb3c8070eaa458a8c44d6f",
    "seeker.SEEKER_FIT_SYSTEM_PROMPT": "f11b78204bbca335dcf4a78635e5669dd33c54e4b46e6ca7923a3d6042850117",
    "seeker.SEEKER_LINKEDIN_SYSTEM_PROMPT": "ef029367e0ea582a024e2ad66c47024f9980243789e70fb16bfcc744776534ce",
    "seeker.SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT": "b4acfea18d507bff5fb4991d65caef177d0f76912953213df7919f86649cc142",
    "seeker.SEEKER_PLAN_SYSTEM_PROMPT": "511bad4e07ea8aafdf6d33bdc5a953e783fdaad55518aef4080c8c960655fbdb",
    "seeker.SEEKER_QUALIFY_SYSTEM_PROMPT": "d40cfa3e2185832c27299eee9ad975a5dd1886396b35fdbc19fc621a72a67762",
    "seeker.SEEKER_REVISE_SYSTEM_PROMPT": "8f97c2794ebd8ebdd43ab04079602fe83652e4d93bee62712fc635b1341d69b3",
    "seeker.SEEKER_RULE_CHECK_SYSTEM_PROMPT": "a37ff7c663e0112fe3a842917e716aa4c2bd04845791233c471ccb64683d24d6",
    "seeker.SEEKER_SCREEN_SYSTEM_PROMPT": "b086718dee2a07e738130ff141a09242acdb961b46b00b7d47643a51265ae740",
    "seeker.SEEKER_SITE_SYSTEM_PROMPT": "ce0f581cb6f60bc864ed67879434ca03fec6d3537e82fd8613f976ce8490bbc0",
    "seeker.SEEKER_STYLE_EXAMPLES_NOTE": "f6c35e48ad248d77e2ac0ba087954c2f4446972f775fd55772903e95785a0bb7",
    "seeker.UNTRUSTED_RULE": "a4f8885365b22dcfebc86b171d555296e2a06f174aa7b4d89744d6132aa57e8f",
    "seeker._GROUNDED": "0c24129f736e509c4349e73bce606904aad67cd414fad3146dd430924a90110e",
    "seeker._JSON_ONLY": "054208bdc0f394b23683d7014bd69691369366d7c279fdc95c67aedfd8e24e2b",
    "seeker.actor_system_prompt(80,150)": "f8e25e3242c33421b0eef2ed1ff3a55d0f6f1da814608cf579e82ffa5303b563",
    "seeker.actor_user_prompt.bare": "886058ab87cad50e2cfaa6eac219c7b43d4b1a37fad877806a0c45acc283ee60",
    "seeker.actor_user_prompt.full": "4e3c3ce9fd0c09b009fbd293262fa31839c4256d25c14d3d30506653d300897f",
    "seeker.brief_text": "6cb597ec304be97768645cc223365aa7a12d1cba6ba473b6be760de61714d404",
    "seeker.brief_user_prompt": "6f8b671e1d7ac49cae72e2b729be2e8adfbd24522a87d8f123cb864a6eb5f05c",
    "seeker.campaign_user_prompt": "fa65ed7872b2fc3add449309e51ecdef55978d48383da6d7032b7cf3b1120be9",
    "seeker.critic_user_prompt": "3f3fe5ffc12c991712dc5dc04cabcf4d2f701c4eed22ad148883ff76374acb73",
    "seeker.fit_user_prompt": "a123ed618a4d513957386a2eb903647d48c34b65c3000b6cfbf1c2f02c005fa7",
    "seeker.linkedin_user_prompt": "f5898ff612f93c0ebfccbc7b08c102e287ab066f4209cbb6ec258ef95ecaa1eb",
    "seeker.news_signals_user_prompt": "7e40860cd36bad51cb91689ac2c26acc14a83471a2a160dde947dd5183197cfd",
    "seeker.notes": "50ea065c31feb629e187e08420632586d383cd829049cac472eb332967888876",
    "seeker.person_text": "6e30f99098f2536a3a28fdee5fbdb15174888675dcffb803c2b254c6f5e79a60",
    "seeker.plan_user_prompt": "64c83367ab054f569ec36539e30900014640919f2737f5df510fb1337a89d116",
    "seeker.qualify_user_prompt": "f51a399445a2f3cc2b8a155c33850994b129f483da3bb1358d8e8cd9c6bc34ba",
    "seeker.revise_user_prompt": "d40790685ee7e0d1d0ff369e0ec912a56f509e143a8d7dfd5931854bb7b92214",
    "seeker.rule_check_user_prompt": "e6ec3bc0dea6a5bff01d71762ba0916063d4693191aba22379ab9e9509d5b26f",
    "seeker.screen_user_prompt": "97d76616f75d9c95f4676bb0d3a1a558eaa5f75608eda4e0f96f9e216f66b18a",
    "seeker.site_user_prompt": "c421f4c89c1704aba4c997018b72a162f42f3c894bead5a966acf2c4303bcb6d",
    "setup.SEEKER_PROFILE_SYSTEM_PROMPT": "bc223a14d7d650a0dcfec21a79a77e8ff7042255b0824a248385ecbbda9cfcbe",
    "setup.seeker_profile_user_prompt": "bde38819e349ac26fc3a1d84257569a0cc8d6399e3d83f3ff9c9d330197ac7ec",
}


def test_the_golden_list_covers_exactly_the_samples() -> None:
    assert sorted(GOLDEN) == sorted(samples()), "a prompt was added or removed: " + MESSAGE


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_an_engineer_prompt_is_byte_identical_to_what_it_was(name: str) -> None:
    assert digest(samples()[name]) == GOLDEN[name], f"{name}: {MESSAGE}"
