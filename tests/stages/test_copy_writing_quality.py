"""Writing quality (live check, 2026-12-04): opener grounding in code, the extra rewrite, a
rotating closing ask, availability claims, footers and the ask for a peer."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.copy_lint import (
    BANNED_PHRASES,
    LintRules,
    is_peer_title,
    lint,
    peer_ask_problem,
    repeats_ask,
)
from outbound.domain.enums import WorkspaceKind
from outbound.domain.footer import (
    JOB_SEEKER_OPT_OUT,
    OPT_OUT,
    default_footer,
    linkedin_url,
    seeker_footer,
    with_privacy,
)
from outbound.domain.linkedin import lint_linkedin
from outbound.domain.sender_claims import claim_issues, remove_claims, unsupported_claims
from outbound.prompts import copy as prompts
from outbound.prompts import seeker as seeker_prompts
from outbound.stages.copy.graph import (
    EXTRA_REWRITES,
    MAX_REWRITES,
    CopyInput,
    Draft,
    opener_grounding_issues,
    run_copy,
)
from outbound.stages.copy.stage import _closing_asks
from tests.seeker_support import KindLlm
from tests.stages.fakes import GOOD_BODY, GOOD_DRAFT, ScriptedLlm

SENDER = {
    "company_name": "Quantra",
    "narrative": "We forecast renewable output.",
    "value_propositions": ["Cuts forecast error 20-35%"],
    "signature_name": "Sam Lee",
    "signature_title": "CPO, Quantra",
}
FINE = {"grounded": True, "human": True, "problem": ""}
STIFF = {"grounded": True, "human": False, "problem": "Rewrite 'a lot bigger' in plain words."}
RESEARCH = {
    "summary": "Acme runs a solar fleet across northern England.",
    "products": ["Day-ahead trading desk"],
    "news": ["Runs 14 solar farms"],
    "hooks": ["A new battery site could change how they schedule output"],
    "news_items": [],
    "triggers": [],
}


def inp(**kwargs: Any) -> CopyInput:
    values: dict[str, Any] = {
        "sender": SENDER,
        "first_name": "Jane",
        "title": "CTO",
        "company_name": "Acme",
        "research": RESEARCH,
    }
    values.update(kwargs)
    return CopyInput(**values)


def grounded(draft: dict[str, Any], **kwargs: Any) -> list[str]:
    return [i.rule for i in opener_grounding_issues(Draft(**draft), inp(**kwargs))]


# ------------------------------------------------------------------ 1. opener grounding


def test_the_research_notes_give_every_fact_an_id_the_writer_names() -> None:
    research = {
        **RESEARCH,
        "news_items": [{"headline": "Acme opens a site", "url": "https://n.example/a"}],
    }
    notes = prompts.research_notes(research)
    assert "[N1]" in notes and "[P1] Day-ahead trading desk" in notes
    assert "[S1] Runs 14 solar farms" in notes and "[H1] A new battery site" in notes
    assert prompts.fact_table(research)["H1"].startswith("A new battery site")
    assert "[S1]" in seeker_prompts.seeker_notes(research)


def test_an_opener_that_rests_on_a_hook_idea_is_a_blocking_grounded_issue() -> None:
    issues = opener_grounding_issues(Draft(**{**GOOD_DRAFT, "fact_id": "[h1]"}), inp())
    assert [i.rule for i in issues] == ["grounded"] and issues[0].blocks
    assert "no source" in issues[0].message
    assert grounded({**GOOD_DRAFT, "fact_id": "S1"}) == []
    assert grounded({**GOOD_DRAFT, "fact_id": ""}) == []  # an older reply names none
    assert grounded({**GOOD_DRAFT, "fact_id": None}) == []


@pytest.mark.parametrize(
    ("body", "bad"),
    [
        ("Your site says Acme plans a hydrogen plant in Wales. Do you plan more?", True),
        ("Your website mentions an award for offshore wind. Is that on your radar?", True),
        ("Your site says Acme runs 14 solar farms. Is scheduling a topic for you?", False),
        ("Your site mentions the day-ahead trading desk. Is it busy?", False),
        ("Acme opened a site last month. Is scheduling a topic for you?", False),
        ("Your site says it. Is that so?", False),  # nothing specific to check
    ],
)
def test_your_site_says_must_be_in_what_research_read_on_their_site(body: str, bad: bool) -> None:
    found = grounded({"subject": "x", "body": body})
    assert found == (["grounded"] if bad else [])


def test_a_hook_opener_is_rewritten_and_the_writer_is_told_why() -> None:
    hooked = {**GOOD_DRAFT, "fact_id": "H1"}
    llm = ScriptedLlm([hooked, {**GOOD_DRAFT, "fact_id": "S1"}], [FINE])
    out = run_copy(llm, inp(footer=None))
    assert out.attempts == 2 and not out.report.flagged
    assert "hook idea" in llm.prompts["actor"][1]
    assert out.snippets["fact_id"] == "S1"  # the copy graph returns which fact the opener uses


def test_a_hook_opener_that_never_changes_stays_flagged() -> None:
    llm = ScriptedLlm([{**GOOD_DRAFT, "fact_id": "H1"}], [FINE])
    out = run_copy(llm, inp(footer=None))
    assert out.report.flagged and "grounded" in {i.rule for i in out.report.issues}


# ------------------------------------------------------------------ 2. the extra rewrite


def test_a_draft_the_critic_still_flags_gets_one_more_rewrite_with_its_words() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [STIFF, STIFF, STIFF, FINE])
    out = run_copy(llm, inp(footer=None))
    assert out.attempts == MAX_REWRITES + EXTRA_REWRITES + 1 == 4
    assert not out.report.flagged
    assert "plain words" in llm.prompts["actor"][3]  # the critic's text goes to the writer


def test_if_it_is_still_flagged_after_the_extra_rewrite_it_stays_flagged() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [STIFF])
    out = run_copy(llm, inp(footer=None))
    assert out.attempts == 4
    assert out.report.flagged and [i.rule for i in out.report.issues] == ["human"]


def test_no_extra_rewrite_for_style_issues_alone() -> None:
    short = {**GOOD_DRAFT, "body": "Short. Would a call help?"}
    out = run_copy(ScriptedLlm([short], [FINE]), inp(footer=None))
    assert out.attempts == MAX_REWRITES + 1


# ------------------------------------------------------------------ 3. a rotating ask


def test_the_writer_gets_ask_patterns_and_the_stock_ask_is_gone() -> None:
    system = prompts.actor_system_prompt(50, 90)
    assert system.count("   - ") >= 6
    assert "Is forecasting something you want to improve this year?" not in system
    assert 'never the one the "Asks used recently" list shows' in system
    assert "meeting slot" in system


def test_recent_asks_reach_the_writer_in_both_kinds() -> None:
    asks = ("Is X on your list this year?",)
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(footer=None, recent_asks=asks))
    assert "Asks used recently" in llm.prompts["actor"][0]
    assert "Is X on your list this year?" in llm.prompts["actor"][0]
    seeker = seeker_prompts.build_seeker_actor_user_prompt(
        sender=SENDER, recipient="Jane", title="CTO", company="Acme", research=RESEARCH,
        answers={}, notes="", examples=(), feedback="", recent_asks=asks,
    )  # fmt: skip
    assert "Is X on your list this year?" in seeker


def test_the_stock_closing_ask_is_banned_in_every_form() -> None:
    for ask in (
        "Is forecasting something you want to improve this year?",
        "Is it something you'd like to improve this year?",
        "Is reporting something you're looking to improve?",
    ):
        issues = lint(body=f"{GOOD_BODY}\n\n{ask}", subject="Leeds solar", step=0)
        assert any(i.rule == "banned_phrase" for i in issues.issues), ask
    assert "improve this year" in BANNED_PHRASES


def test_an_ask_that_repeats_a_recent_one_is_flagged_but_never_blocks() -> None:
    recent = ("Do you want better forecasts across the new sites this year?",)
    rules = LintRules(recent_asks=recent)
    report = lint(body=GOOD_BODY, subject="Leeds solar", step=0, core=GOOD_BODY, rules=rules)
    repeat = [i for i in report.issues if i.rule == "ask_repeat"]
    assert repeat and not repeat[0].blocks
    other = GOOD_BODY.replace(
        "Do you want better forecasts across the new sites this year?",
        "Who looks after scheduling for the new sites?",
    )
    report = lint(body=other, subject="Leeds solar", step=0, core=other, rules=rules)
    assert not [i for i in report.issues if i.rule == "ask_repeat"]
    assert repeats_ask("Is it a topic for you?", recent) is None


def test_the_closing_asks_are_read_from_the_latest_drafts() -> None:
    class M:
        def __init__(self, body: str, final: str | None = None) -> None:
            self.generated_body, self.final_body = body, final

    mails = [
        M("Hi Jo,\n\nA fact. A claim.\n\nIs this a priority?\n\nBest,\nSam"),
        M("Hi Jo,\n\nA fact.\n\nNo question here.\n\nBest,\nSam"),
        M(
            "Hi Jo,\n\nA fact.\n\nOld ask?\n\nBest,\nSam",
            "Hi Jo,\n\nA fact.\n\nSent ask?\n\nBest,\nSam",
        ),
    ]
    assert _closing_asks(mails) == ("Is this a priority?", "Sent ask?")


# ------------------------------------------------------------------ 4. the numbers up front


def test_the_writers_are_told_the_hard_numbers_and_shown_an_example() -> None:
    seller = prompts.actor_system_prompt(50, 90)
    assert "Flesch-Kincaid grade of 8 or lower" in seller
    assert "25 words or fewer" in seller and "At most two clauses" in seller
    assert "Marlow Freight" in seller and '"fact_id": "N1"' in seller
    seeker = seeker_prompts.seeker_actor_system_prompt(50, 125)
    assert "Flesch-Kincaid grade of 9 or lower" in seeker
    assert "25 words or fewer" in seeker and "at most\n  two clauses" in seeker
    assert "Brightpath" in seeker and '"fact_id": "P1"' in seeker
    assert "50 to 125 words" in seeker


# ------------------------------------------------------------------ 5. availability claims

NONE = {"signature_name": "Mira Test", "geographic_focus": "Remote"}


@pytest.mark.parametrize(
    "text",
    [
        "The hours with your team work fine.",
        "The overlap with your team is easy.",
        "We would be in the same time zone.",
        "I have a 30-day notice period.",
        "I am serving notice at the moment.",
    ],
)
def test_availability_claims_need_the_profile_to_give_them(text: str) -> None:
    assert unsupported_claims(text, NONE) != []
    assert "profile gives no" in claim_issues(text, NONE)[0]
    assert unsupported_claims(text, {**NONE, "overlap_hours": "UK mornings",
                                     "notice_period": "30 days"}) == []  # fmt: skip


def test_the_sentence_with_an_availability_claim_can_be_cut_and_the_ask_is_kept() -> None:
    text = "I built a queue in Go.\n\nThe overlap with your team is easy.\n\nIs your team hiring?"
    assert remove_claims(text, NONE) == "I built a queue in Go.\n\nIs your team hiring?"
    assert claim_issues("I overlap in the mornings.", NONE, stated="overlap in the mornings") == []


# ------------------------------------------------------------------ 6. footers


def test_a_sellers_footer_adds_the_privacy_page_when_set() -> None:
    footer = "Acme Ltd, 1 High St. Reply unsubscribe and we will stop."
    sender = {"privacy_url": "https://acme.example/privacy"}
    assert with_privacy(footer, sender) == f"{footer}\nPrivacy: https://acme.example/privacy"
    assert with_privacy(footer, {}) == footer
    already = f"{footer}\nhttps://acme.example/privacy"
    assert with_privacy(already, sender) == already  # not shown twice
    assert default_footer({"legal_name": "Acme Ltd", **sender}).endswith(
        "Acme Ltd · Privacy: https://acme.example/privacy"
    )


def test_a_job_seekers_footer_is_the_opt_out_then_name_city_and_linkedin() -> None:
    profile = {
        "signature_name": "Mira Kovacs",
        "location": "Lisbon, Portugal",
        "contact_info": "https://www.linkedin.com/in/mira-kovacs-example",
        "legal_name": "Not Shown Ltd",
        "postal_address": "1 Nowhere Road",
    }
    assert seeker_footer(profile) == (
        f"{JOB_SEEKER_OPT_OUT}\nMira Kovacs · Lisbon, Portugal"
        " · https://www.linkedin.com/in/mira-kovacs-example"
    )
    assert default_footer(profile, WorkspaceKind.JOB_SEEKER) == seeker_footer(profile)
    # Parts the profile lacks are left out; nothing is invented.
    assert seeker_footer({"signature_name": "Mira Kovacs"}) == f"{JOB_SEEKER_OPT_OUT}\nMira Kovacs"
    assert seeker_footer({"contact_info": "mira@example.com"}) == JOB_SEEKER_OPT_OUT
    assert linkedin_url({"contact_info": "Find me at linkedin.com/in/mira-k, thanks"}) == (
        "linkedin.com/in/mira-k"
    )
    assert OPT_OUT == JOB_SEEKER_OPT_OUT


def test_the_linkedin_address_in_the_footer_is_not_a_link_in_the_note() -> None:
    footer = seeker_footer(
        {"signature_name": "Mira", "contact_info": "https://www.linkedin.com/in/mira-k"}
    )
    body = f"Hi Jane,\n\n{GOOD_BODY}\n\nBest,\nMira\n\n-- \n{footer}"
    report = lint(body=body, subject="Backend engineer, payments", step=0, footer=footer)
    assert not [i for i in report.issues if i.rule in ("links", "footer")]


# ------------------------------------------------------------------ 7. the ask depends on who reads


@pytest.mark.parametrize(
    ("title", "peer"),
    [
        ("Senior Software Engineer", True),
        ("Staff Engineer", True),
        ("Engineering Manager", False),
        ("Head of Engineering", False),
        ("VP Engineering", False),
        ("CTO", False),
        ("Co-founder", False),
        ("Technical Recruiter", False),
        ("Talent Acquisition Partner", False),
        ("Director of Platform", False),
        ("", False),  # unknown: nobody is called a peer
    ],
)
def test_who_counts_as_a_peer(title: str, peer: bool) -> None:
    assert is_peer_title(title) is peer


def test_a_peer_is_asked_who_the_right_person_is_never_are_you_hiring() -> None:
    assert peer_ask_problem("Are you hiring backend engineers?") is not None
    assert peer_ask_problem("Do you have any open roles?") is not None
    assert peer_ask_problem("Is there a role open?") is not None  # does not ask who
    assert peer_ask_problem("Who is the right person to ask about backend roles?") is None
    assert peer_ask_problem("Is your team hiring for backend work like this?") is None


def test_a_note_to_a_peer_with_the_wrong_ask_is_flagged_and_rewritten() -> None:
    wrong = {**GOOD_DRAFT, "body": GOOD_BODY.replace(
        "Do you want better forecasts across the new sites this year?",
        "Are you hiring forecasting engineers?",
    )}  # fmt: skip
    right = {**GOOD_DRAFT, "body": GOOD_BODY.replace(
        "Do you want better forecasts across the new sites this year?",
        "Who is the right person to ask about forecasting roles?",
    )}  # fmt: skip
    kind = WorkspaceKind.JOB_SEEKER
    rules = LintRules.with_length(50, 125, kind)
    sent = [wrong, right]
    llm = KindLlm({"actor": lambda user: sent.pop(0) if len(sent) > 1 else sent[0], "critic": FINE})
    out = run_copy(
        llm, inp(title="Senior Software Engineer", kind=kind, rules=rules, sender=SEEKER_SENDER)
    )
    assert "do not ask whether they are hiring" in llm.of("actor")[1].user
    assert not any(i.rule == "ask_target" for i in out.report.issues)
    # A head of engineering decides: the same ask is not an issue for them.
    llm = KindLlm({"actor": wrong, "critic": FINE})
    out = run_copy(
        llm, inp(title="Head of Engineering", kind=kind, rules=rules, sender=SEEKER_SENDER)
    )
    assert not any(i.rule == "ask_target" for i in out.report.issues)
    # A peer who keeps getting the wrong ask is flagged by the lint, not by the critic.
    llm = KindLlm({"actor": wrong, "critic": FINE})
    out = run_copy(
        llm, inp(title="Senior Software Engineer", kind=kind, rules=rules, sender=SEEKER_SENDER)
    )
    assert any(i.rule == "ask_target" for i in out.report.issues)


SEEKER_SENDER = {**SENDER, "signature_title": "", "roles_sought": ["Backend engineer"]}

MESSAGE = (
    "Jane, the dispatch rebuild reads like a hard problem to have taken on early.\n"
    "I moved route scoring from nightly batches to a stream in Go and Kafka, which cut the delay "
    "from 6 hours to 90 seconds at a logistics startup, and I like that kind of work a lot. "
    "I'm looking for a backend engineer role now.\n"
    "{ask}"
)


def test_a_linkedin_message_to_a_peer_asks_who_the_right_person_is() -> None:
    wrong = MESSAGE.format(ask="Are you hiring backend engineers?")
    right = MESSAGE.format(ask="Who is the right person to ask about backend roles?")
    note = "Jane, the dispatch rebuild is a hard problem to take on early."
    bad = lint_linkedin(note, wrong, first_name="Jane", seeker=True, peer=True)
    assert any("wrong for this reader" in i for i in bad)
    assert not any("wrong for this reader" in i for i in lint_linkedin(
        note, right, first_name="Jane", seeker=True, peer=True))  # fmt: skip
    assert not any("wrong for this reader" in i for i in lint_linkedin(
        note, wrong, first_name="Jane", seeker=True, peer=False))  # fmt: skip


def test_the_seeker_prompts_carry_the_recipient_title_and_the_peer_rule() -> None:
    system = " ".join(seeker_prompts.seeker_actor_system_prompt(50, 125).split())
    assert "ask who the right person is" in system
    assert 'Never write "are you hiring?"' in system
    user = seeker_prompts.build_seeker_actor_user_prompt(
        sender=SEEKER_SENDER, recipient="Jane", title="Senior Software Engineer", company="Acme",
        research=RESEARCH, answers={}, notes="", examples=(), feedback="",
    )  # fmt: skip
    assert "Jane, Senior Software Engineer, at Acme" in user
    assert "ask who the right person" in " ".join(
        seeker_prompts.SEEKER_LINKEDIN_SYSTEM_PROMPT.split()
    )
    linked = seeker_prompts.build_seeker_linkedin_user_prompt(
        sender=SEEKER_SENDER, recipients=[("Jane", "Senior Software Engineer")], company="Acme",
        research=RESEARCH, notes="",
    )  # fmt: skip
    assert "1. Jane, Senior Software Engineer" in linked
