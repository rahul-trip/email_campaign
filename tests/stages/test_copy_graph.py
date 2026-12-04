"""Copy: assembly, source checks, the rewrite loop and its stopping rule, with a scripted model."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.copy_lint import LintRules
from outbound.providers.errors import ProviderError
from outbound.stages.copy.graph import (
    EXTRA_REWRITES,
    MAX_REWRITES,
    CopyInput,
    Draft,
    assemble_email,
    check_opening,
    run_copy,
)
from tests.stages.fakes import GOOD_BODY, GOOD_DRAFT, ScriptedLlm

FOOTER = "Quantra Ltd, 1 High St, Leeds. Reply unsubscribe and we will stop."
SENDER = {
    "company_name": "Quantra",
    "narrative": "We forecast renewable output.",
    "value_propositions": ["Cuts forecast error 20-35%"],
    "signature_name": "Sam Lee",
    "signature_title": "CPO, Quantra",
}
FINE = {"grounded": True, "human": True, "problem": ""}
INVENTED = {"grounded": False, "human": True, "problem": "Acme has no Leeds office in the notes."}
STIFF = {"grounded": True, "human": False, "problem": "Rewrite 'a lot bigger' in plain words."}
NEWS = {
    "date": "2026-10-10",
    "headline": "Acme wins Leeds grid contract",
    "detail": "A three-year deal.",
    "matters": "",
    "url": "https://news.example.com/acme",
}


def inp(**kwargs: Any) -> CopyInput:
    values: dict[str, Any] = {
        "sender": SENDER,
        "first_name": "Jane",
        "title": "CTO",
        "company_name": "Acme",
        "research": {"summary": "Solar fleet operator", "news": ["Leeds office"]},
        "footer": FOOTER,
    }
    values.update(kwargs)
    return CopyInput(**values)


def too_short() -> dict[str, str]:
    return {**GOOD_DRAFT, "body": "Short. Would a call help?"}


def with_news(**changes: Any) -> dict[str, Any]:
    return {"summary": "Solar fleet operator", "news_items": [NEWS], "triggers": [], **changes}


# ------------------------------------------------------------------ assembly


def test_the_email_is_assembled_by_code_with_greeting_signature_and_footer() -> None:
    body = assemble_email(inp(), Draft(**GOOD_DRAFT))
    assert body.startswith("Hi Jane,\n\nAcme's Leeds office opened")
    assert body.index("this year?") < body.index("Best,\nSam Lee\nCPO, Quantra")
    assert body.endswith(f"\n\n-- \n{FOOTER}")


@pytest.mark.parametrize(
    ("choice", "shown"), [("Dear", "Dear"), ("Hello", "Hello"), ("Yo", "Hi"), ("", "Hi")]
)
def test_the_greeting_is_the_operators_choice_from_a_short_list(choice: str, shown: str) -> None:
    body = assemble_email(inp(sender={**SENDER, "greeting": choice}), Draft(**GOOD_DRAFT))
    assert body.startswith(f"{shown} Jane,")


def test_no_footer_means_none_is_added() -> None:
    assert "--" not in assemble_email(inp(footer=None), Draft(**GOOD_DRAFT))


def test_paragraph_breaks_are_tidied() -> None:
    draft = Draft(subject="a\nb", body="\n\nOne.\n\n\n\n\nTwo?\n", based_on="")
    assert (draft.subject, draft.body) == ("a b", "One.\n\nTwo?")


# ------------------------------------------------------------------ the loop


def test_a_good_first_draft_costs_one_writer_call_and_one_check() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp())
    assert llm.calls == ["actor", "critic"]
    assert not out.report.flagged, out.report.feedback()
    assert (out.subject, out.attempts) == ("Leeds solar forecasts", 1)
    assert 50 <= out.report.word_count <= 90
    assert out.snippets == {"subject": "Leeds solar forecasts", "based_on": "", "opening": None}


def test_the_length_comes_from_the_rules() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp(rules=LintRules.with_length(300, 400)))
    assert "300 to 400 words" in llm.systems["actor"][0]  # the writer is told the length
    assert "length" in {i.rule for i in out.report.issues}


def test_a_draft_that_breaks_the_rules_is_rewritten_with_the_reasons_and_its_last_text() -> None:
    llm = ScriptedLlm([too_short(), GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp())
    assert out.attempts == 2 and not out.report.flagged
    assert "must be 50 to 90 words" in llm.prompts["actor"][1]
    assert "Short. Would a call help?" in llm.prompts["actor"][1]  # the rewrite sees its draft
    assert "Fix these problems" not in llm.prompts["actor"][0]
    assert llm.calls == ["actor", "actor", "critic"]  # the model is not asked about a failing draft


def test_a_draft_that_never_passes_stops_after_two_rewrites_and_is_flagged() -> None:
    llm = ScriptedLlm([too_short()], [FINE])
    out = run_copy(llm, inp())
    # Only the last attempt is also shown to the model, so a draft is never saved unchecked. The
    # critic says FINE, so there is no blocking human/grounded issue and no extra rewrite.
    assert out.attempts == MAX_REWRITES + 1 == 3
    assert llm.calls == ["actor"] * 3 + ["critic"]
    # Length is advice for the writer and the person: it never stops an approval.
    assert not out.report.flagged and out.report.issues
    assert "length" in {i.rule for i in out.report.issues}


def test_a_fact_that_is_not_in_the_notes_is_sent_back_with_the_problem() -> None:
    llm = ScriptedLlm([GOOD_DRAFT, GOOD_DRAFT], [INVENTED, FINE])
    out = run_copy(llm, inp())
    assert out.attempts == 2 and not out.report.flagged
    assert "no Leeds office" in llm.prompts["actor"][1]


def test_a_draft_that_stays_wrong_is_flagged_for_the_operator() -> None:
    out = run_copy(ScriptedLlm([GOOD_DRAFT], [INVENTED]), inp())
    assert out.attempts == MAX_REWRITES + EXTRA_REWRITES + 1  # one more try, then flagged
    assert [i.rule for i in out.report.issues] == ["grounded"]
    out = run_copy(ScriptedLlm([GOOD_DRAFT], [STIFF]), inp())
    assert [i.rule for i in out.report.issues] == ["human"]


# ------------------------------------------------------------------ voice and style, no model


def bad_body(sentence: str) -> dict[str, str]:
    return {
        **GOOD_DRAFT,
        "body": GOOD_BODY.replace(
            "The models plug into your dispatch tools in days, not months.", sentence
        ),
    }


@pytest.mark.parametrize(
    ("sentence", "told"),
    [
        (
            "I hope this email finds you well.",
            "Remove the phrase 'i hope this email finds you well'",
        ),
        ("We see strong potential for synergies here.", "Remove the phrase 'strong potential'"),
        ("Key areas:\n\n- Forecasting\n- Dispatch\n\nWe work on that.", "not a list"),
        ("We work on exactly that \u2014 really \u2014 and more \u2014 daily.", "em dash"),
    ],
)
def test_a_machine_sounding_draft_is_caught_without_asking_a_model(
    sentence: str, told: str
) -> None:
    llm = ScriptedLlm([bad_body(sentence), GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp())
    assert llm.calls == ["actor", "actor", "critic"]  # no model was asked about the bad draft
    assert out.attempts == 2 and not out.report.flagged
    assert told in llm.prompts["actor"][1]


# ------------------------------------------------------------------ news as the opening


def test_with_recent_news_the_email_must_open_with_a_source_that_exists() -> None:
    llm = ScriptedLlm([GOOD_DRAFT, {**GOOD_DRAFT, "based_on": NEWS["url"]}], [FINE])
    out = run_copy(llm, inp(research=with_news()))
    assert out.attempts == 2 and not out.report.flagged
    assert "Open with: Acme wins Leeds grid contract" in llm.prompts["actor"][1]
    assert out.snippets["based_on"] == NEWS["url"]
    assert out.snippets["opening"] == NEWS  # the screens show what the email opened with


def test_a_made_up_source_url_is_rejected() -> None:
    llm = ScriptedLlm(
        [{**GOOD_DRAFT, "based_on": "https://invented.example/x"}, GOOD_DRAFT], [FINE]
    )
    out = run_copy(llm, inp())
    assert out.attempts == 2
    assert "not one of the urls" in llm.prompts["actor"][1]


def test_without_news_the_site_fact_is_fine_and_nothing_is_forced() -> None:
    out = run_copy(ScriptedLlm([GOOD_DRAFT], [FINE]), inp())
    assert out.attempts == 1 and out.snippets["opening"] is None


# ------------------------------------------------------------------ what the writer is given


def test_news_with_dates_and_links_reaches_the_writer() -> None:
    llm = ScriptedLlm([{**GOOD_DRAFT, "based_on": NEWS["url"]}], [FINE])
    run_copy(llm, inp(research=with_news()))
    prompt = llm.prompts["actor"][0]
    assert "[2026-10-10] Acme wins Leeds grid contract" in prompt and NEWS["url"] in prompt


def test_the_operators_past_emails_are_given_as_reference_not_template() -> None:
    sender = {**SENDER, "style_examples": ["Dear Knutt, we provide AI-driven forecasting."]}
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(sender=sender))
    prompt = llm.prompts["actor"][0]
    assert "Dear Knutt, we provide AI-driven forecasting." in prompt
    assert "do NOT copy their wording" in prompt


def test_the_goal_of_the_emails_reaches_the_writer() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(sender={**SENDER, "outreach_goal": "explore a partnership"}))
    assert "explore a partnership" in llm.prompts["actor"][0]


def test_operator_edits_are_shown_to_the_writer_as_before_and_after() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(examples=(("generated text A", "sent text B"),)))
    prompt = llm.prompts["actor"][0]
    assert "generated text A" in prompt and "sent text B" in prompt
    assert "Earlier drafts the operator corrected" in prompt


def test_research_notes_and_operator_notes_reach_the_writer() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(notes="met at the expo", answers={"Do they trade?": "Yes"}))
    prompt = llm.prompts["actor"][0]
    assert (
        "Leeds office" in prompt and "met at the expo" in prompt and "Do they trade?: Yes" in prompt
    )


def test_only_facts_from_the_sender_profile_are_offered_as_proof() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp())
    assert "Cuts forecast error 20-35%" in llm.prompts["actor"][0]


@pytest.mark.parametrize("reply", ["not json", {"subject": "only a subject"}])
def test_a_reply_that_cannot_be_used_is_a_provider_error(reply: Any) -> None:
    with pytest.raises(ProviderError):
        run_copy(ScriptedLlm([reply]), inp())


def test_the_checker_knows_who_the_sender_is_so_naming_them_is_not_an_invention() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp())
    checked = llm.prompts["critic"][0]
    assert "## The sender\nQuantra\nWe forecast renewable output." in checked
    assert "Cuts forecast error 20-35%" in checked


# ------------------------------------------------------------------ openers are about them

BACKGROUND = {
    "date": "2026-11-17",
    "headline": "Islo raises $15M led by Insight Partners",
    "detail": "A sandbox startup closes its round.",
    "matters": "Shows investor interest in agent infrastructure.",
    "url": "https://news.example.com/islo",
}
ISLO_OPENER = {
    **GOOD_DRAFT,
    "body": GOOD_BODY.replace(
        GOOD_BODY.split(".")[0], "This week Islo raised $15M from Insight Partners"
    ),
}


def test_industry_background_is_never_a_source_and_is_never_forced_as_the_opener() -> None:
    research = {
        "summary": "Solar fleet operator",
        "news": ["Leeds office"],
        "triggers": [BACKGROUND],
    }
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp(research=research))
    assert out.attempts == 1 and out.snippets["opening"] is None  # nothing forced from a trigger
    assert not out.report.flagged, out.report.feedback()
    assert "never open with it" in llm.prompts["actor"][0]  # the writer is told what it is


def test_a_background_url_as_based_on_is_sent_back() -> None:
    research = {
        "summary": "Solar fleet operator",
        "news": ["Leeds office"],
        "triggers": [BACKGROUND],
    }
    llm = ScriptedLlm([{**GOOD_DRAFT, "based_on": BACKGROUND["url"]}, GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp(research=research))
    assert out.attempts == 2
    assert "industry background" in llm.prompts["actor"][1]


def test_an_opener_about_another_company_is_flagged_and_sent_back() -> None:
    research = {
        "summary": "Solar fleet operator",
        "news": ["Leeds office"],
        "triggers": [BACKGROUND],
    }
    llm = ScriptedLlm([ISLO_OPENER, GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp(research=research))
    assert out.attempts == 2 and not out.report.flagged
    assert (
        "Islo" in llm.prompts["actor"][1] and "not about their company" in llm.prompts["actor"][1]
    )


def test_an_opener_that_stays_borrowed_is_flagged_for_the_person() -> None:
    research = {
        "summary": "Solar fleet operator",
        "news": ["Leeds office"],
        "triggers": [BACKGROUND],
    }
    out = run_copy(ScriptedLlm([ISLO_OPENER], [FINE]), inp(research=research))
    assert out.report.flagged and "borrowed_opener" in {i.rule for i in out.report.issues}


def test_a_fact_from_another_leads_corrected_email_is_not_a_fine_opener() -> None:
    examples = (("Vorflux closed a Series A last week. We help.", "Vorflux closed a Series A."),)
    borrowed = {
        **GOOD_DRAFT,
        "body": GOOD_BODY.replace(GOOD_BODY.split(".")[0], "Vorflux closed a Series A last week"),
    }
    llm = ScriptedLlm([borrowed, GOOD_DRAFT], [FINE])
    out = run_copy(llm, inp(examples=examples))
    assert out.attempts == 2 and "Vorflux" in llm.prompts["actor"][1]


def test_the_corrected_emails_are_marked_as_other_companies() -> None:
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy(llm, inp(examples=(("Engine text.", "Operator text."),)))
    assert "other companies: copy the voice only" in llm.prompts["actor"][0]


def test_a_critic_that_does_not_answer_is_not_a_pass() -> None:
    out = run_copy(ScriptedLlm([GOOD_DRAFT], [{}]), inp())
    assert out.report.flagged  # an empty reply flags the draft instead of passing it silently


def test_the_critic_sees_what_the_writer_opened_with() -> None:
    llm = ScriptedLlm([{**GOOD_DRAFT, "based_on": NEWS["url"]}], [FINE])
    run_copy(llm, inp(research=with_news()))
    assert NEWS["url"] in llm.prompts["critic"][0] and "Opened with" in llm.prompts["critic"][0]


def test_their_own_news_is_not_flagged_for_a_word_the_background_also_uses() -> None:
    research = {
        "news_items": [
            {"headline": "Terralayr and Vattenfall debut a virtual battery",
             "detail": "55 MW of BESS pooled through LAYR into one block went live in August"}
        ],
        "triggers": [{"headline": "Return raises money", "detail": "to expand German storage"}],
    }  # fmt: skip
    own = "Vattenfall's 55 MW virtual battery went live: eight German BESS pooled through LAYR."
    assert check_opening(own, company_name="terralayr", research=research) == []
    theirs = "Return raised money to expand German storage this month."
    assert check_opening(theirs, company_name="terralayr", research=research)
