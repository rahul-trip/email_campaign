"""A job seeker's note: it may name ONE listed open role exactly as titled and never one that is
not listed (S5b); it prefers work with a checkable number, in the scope the profile gives, and
opens with something the work connects to (the critic checks both). Sellers are unchanged."""

from __future__ import annotations

from typing import Any

from outbound.domain.copy_lint import LintRules
from outbound.domain.enums import WorkspaceKind
from outbound.prompts import copy as seller_prompts
from outbound.prompts import seeker as sp
from outbound.stages.copy.graph import run_copy
from tests.seeker_support import KindLlm
from tests.stages.fakes import SEEKER_DRAFT
from tests.stages.test_seeker_prompts import FINE, copy_input

SEEKER = WorkspaceKind.JOB_SEEKER
RULES = LintRules.with_length(50, 125, SEEKER)
ROLES = [
    {"title": "Staff Backend Engineer", "place": "Remote, UK", "url": "https://x/1", "match": True},
    {"title": "Office Manager", "place": "Leeds", "url": "", "match": False},
]


def flat(text: str) -> str:
    return " ".join(text.split())


def with_roles(roles: list[dict[str, Any]] | None) -> dict[str, Any]:
    return {"summary": "Payments API for shops", "products": ["Pay API"], "open_roles": roles}


def named(role: str) -> dict[str, Any]:
    first, rest = SEEKER_DRAFT["body"].split("\n\n", 1)
    return {**SEEKER_DRAFT, "body": f"{first} I saw your open {role} role.\n\n{rest}"}


# ------------------------------------------------------------------ open roles in the note


def test_the_writer_and_the_checker_are_shown_the_matching_roles_only() -> None:
    llm = KindLlm({"actor": SEEKER_DRAFT, "critic": FINE})
    run_copy(llm, copy_input(SEEKER, rules=RULES, research=with_roles(ROLES)))
    for role in ("actor", "critic"):
        user = llm.of(role)[0].user
        assert "Staff Backend Engineer (Remote, UK)" in user
        assert "Office Manager" not in user  # it does not suit the person


def test_no_matching_role_is_said_plainly_and_unread_roles_say_nothing() -> None:
    none = KindLlm({"actor": SEEKER_DRAFT, "critic": FINE})
    run_copy(none, copy_input(SEEKER, rules=RULES, research=with_roles([])))
    assert "Open roles that match the engineer: none listed." in none.of("actor")[0].user
    unread = KindLlm({"actor": SEEKER_DRAFT, "critic": FINE})
    run_copy(unread, copy_input(SEEKER, rules=RULES, research={"summary": "x", "products": []}))
    assert "Open roles" not in unread.of("actor")[0].user


def test_the_prompts_say_to_name_one_listed_role_exactly_and_the_critic_flags_others() -> None:
    actor = flat(sp.seeker_actor_system_prompt(50, 125))
    assert "may name ONE of them, exactly as titled" in actor
    assert "Never name a role as open that is not in that list" in actor
    critic = flat(sp.SEEKER_CRITIC_SYSTEM_PROMPT)
    assert "is it exactly one of those under" in critic and "grounded is false" in critic


def test_a_note_naming_a_listed_role_passes() -> None:
    llm = KindLlm({"actor": named("Staff Backend Engineer"), "critic": FINE})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES, research=with_roles(ROLES)))
    assert not out.report.flagged, out.report.feedback()


def test_a_note_naming_a_role_not_in_the_list_is_flagged_and_rewritten() -> None:
    bad = named("Platform Reliability Engineer")
    llm = KindLlm({"actor": lambda u: bad if "Fix" not in u else SEEKER_DRAFT, "critic": FINE})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES, research=with_roles(ROLES)))
    assert len(llm.of("actor")) == 2
    assert "not in the open roles list" in llm.of("actor")[1].user
    assert not out.report.flagged, out.report.feedback()


def test_a_note_still_naming_an_unlisted_role_on_the_last_try_stays_flagged() -> None:
    llm = KindLlm({"actor": named("Platform Reliability Engineer"), "critic": FINE})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES, research=with_roles(ROLES)))
    assert out.report.flagged
    assert any(i.rule == "open_role" for i in out.report.issues)


def test_with_no_match_any_open_role_named_is_flagged() -> None:
    llm = KindLlm({"actor": named("Staff Backend Engineer"), "critic": FINE})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES, research=with_roles([])))
    assert any(i.rule == "open_role" for i in out.report.issues)


def test_a_seller_note_is_never_checked_for_roles() -> None:
    from tests.stages.fakes import GOOD_DRAFT

    body = GOOD_DRAFT["body"] + " I saw your open Platform Engineer role."
    llm = KindLlm({"actor": {**GOOD_DRAFT, "body": body}})
    out = run_copy(llm, copy_input(WorkspaceKind.SELLER, research=with_roles(ROLES)))
    assert not any(i.rule == "open_role" for i in out.report.issues)
    assert "Open roles that match" not in llm.of("actor")[0].user
    assert "open roles" not in seller_prompts.actor_system_prompt(120, 200).lower()


# ------------------------------------------------------------------ work with a number


def test_the_writer_prefers_checkable_work_in_the_scope_the_profile_gives() -> None:
    actor = flat(sp.seeker_actor_system_prompt(50, 125))
    for phrase in (
        "prefer the one with a number or a public record the reader can check",
        '"14 merged PRs in X"',
        "never wider",
        "never moved to another project or employer",
        "never added to another count",
        "At most two pieces of work and one or two numbers",
        "Relevance comes first",
        "a big number about work unrelated to what the company builds is not used",
    ):
        assert phrase in actor, phrase


def test_the_opening_must_connect_the_work_and_not_list_features() -> None:
    actor = flat(sp.seeker_actor_system_prompt(50, 125))
    assert "that the sender's work connects to" in actor
    assert "not their product description read back to them" in actor
    assert "never an opening that only lists what the product does or its features" in actor


def test_the_critic_checks_count_and_scope_together_and_the_opening() -> None:
    critic = flat(sp.SEEKER_CRITIC_SYSTEM_PROMPT)
    assert "Its count and its scope must be exactly what the profile line gives" in critic
    assert '"14 merged PRs in X" may not become "14 PRs"' in critic
    assert "moved to another project, or be added to another count" in critic
    assert "More than two pieces of work or two numbers, or a list of work, is a problem" in critic
    assert "only restates the company's product description or lists its features" in critic


def test_a_verdict_that_fails_a_rescoped_count_triggers_a_rewrite_with_its_reason() -> None:
    why = 'The note says "14 PRs" but the profile says "14 merged PRs in Gridkit".'
    verdicts = iter([{**FINE, "grounded": False, "problem": why}, FINE])
    llm = KindLlm({"actor": SEEKER_DRAFT, "critic": lambda u: next(verdicts)})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES))
    assert len(llm.of("actor")) == 2 and len(llm.of("critic")) == 2
    assert why in llm.of("actor")[1].user  # the rewrite is told exactly what to fix
    assert not out.report.flagged, out.report.feedback()


def test_a_verdict_that_fails_an_opening_that_lists_features_triggers_a_rewrite() -> None:
    why = "The opening only lists the product's features."
    verdicts = iter([{**FINE, "grounded": False, "problem": why}, FINE])
    llm = KindLlm({"actor": SEEKER_DRAFT, "critic": lambda u: next(verdicts)})
    run_copy(llm, copy_input(SEEKER, rules=RULES))
    assert why in llm.of("actor")[1].user


def test_the_sellers_prompts_do_not_have_these_rules() -> None:
    for text in (seller_prompts.actor_system_prompt(120, 200), seller_prompts.CRITIC_SYSTEM_PROMPT):
        assert "work_claims" not in text and "merged PRs" not in text and "Open roles" not in text
