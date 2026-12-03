"""A job seeker's first note says plainly that a role is wanted, and which kind, before one
direct question. The prompts describe it (no sentence to copy), the critic judges it, and the
seeker lint catches a note that never mentions work. Sellers are unchanged."""

from __future__ import annotations

from typing import Any

from outbound.domain.copy_lint import LintRules, count_words, lint
from outbound.domain.enums import WorkspaceKind
from outbound.prompts import copy as seller_prompts
from outbound.prompts import seeker as sp
from outbound.stages.copy.graph import run_copy
from tests.seeker_support import KindLlm
from tests.stages.fakes import SEEKER_BODY, SEEKER_DRAFT, SEEKER_REVISED_BODY
from tests.stages.test_seeker_prompts import FINE, copy_input

SEEKER = WorkspaceKind.JOB_SEEKER
SELLER = WorkspaceKind.SELLER
RULES = LintRules.with_length(50, 125, SEEKER)

# A note as a live run once wrote it: a fact, work, and a question, but never a word saying that
# the sender wants a role.
NO_ROLE = (
    "Your site says the platform team runs its own message queue and ships changes every week. "
    "I have spent six years building Python services for energy companies, mostly forecasting "
    "pipelines and the APIs on top of them.\n\n"
    "I moved a nightly forecast job from one server to a queue of small workers. It went from "
    "five hours to forty minutes.\n\n"
    "Would a short call about the infrastructure side make sense?"
)


def issues(body: str, rules: LintRules = RULES, step: int = 0) -> list[str]:
    return [i.rule for i in lint(body=body, subject="queue work", step=step, rules=rules).issues]


# ------------------------------------------------------------------ the lint


def test_a_note_that_never_mentions_work_is_flagged_for_a_rewrite() -> None:
    assert count_words(NO_ROLE) >= 50
    assert "role_wanted" in issues(NO_ROLE)


def test_the_sample_notes_pass_the_check() -> None:
    assert "role_wanted" not in issues(SEEKER_BODY)
    assert "role_wanted" not in issues(SEEKER_DRAFT["body"])
    assert "role_wanted" not in issues(SEEKER_REVISED_BODY)
    assert issues(SEEKER_BODY) == []


def test_each_plain_way_of_saying_it_passes() -> None:
    for line in (
        "I'm looking for backend work. Is the team growing?",
        "I'm open to a platform role. Is the team growing?",
        "Is the team hiring for this?",
        "I would like to join a team like this. Is that possible?",
    ):
        body = NO_ROLE.rsplit("\n\n", 1)[0] + "\n\n" + line
        assert "role_wanted" not in issues(body), line


def test_a_seller_and_a_follow_up_are_not_held_to_it() -> None:
    assert "role_wanted" not in issues(NO_ROLE, LintRules.with_length(50, 125, SELLER))
    assert "role_wanted" not in issues(NO_ROLE, step=1)


# ------------------------------------------------------------------ the prompts


def test_the_writer_says_what_to_write_and_where_the_kind_comes_from() -> None:
    prompt = sp.seeker_actor_system_prompt(50, 125)
    flat = " ".join(prompt.split())
    assert "looking for a role and which kind" in flat
    for line in ("Roles they look for", "What they want", "Current or latest title"):
        assert line in flat
    assert "none of those three lines gives" in flat
    assert "50 to 125 words" in prompt
    assert "closest ONE or TWO pieces of work" in flat
    assert "Exactly one question mark" in prompt


def test_the_writer_is_not_given_a_sentence_to_copy() -> None:
    flat = " ".join(sp.seeker_actor_system_prompt(50, 125).split()).lower()
    assert "remote architect" not in flat and "agentic" not in flat
    assert "would a short call make sense" not in flat


def test_the_checker_judges_it_and_the_reviser_and_linkedin_message_keep_it() -> None:
    critic = " ".join(sp.SEEKER_CRITIC_SYSTEM_PROMPT.split())
    assert "wants_role" in critic and "does not give" in critic and "three questions" in critic
    assert "looking for a role" in " ".join(sp.SEEKER_REVISE_SYSTEM_PROMPT.split())
    linkedin = " ".join(sp.SEEKER_LINKEDIN_SYSTEM_PROMPT.split())
    message = linkedin.split("message: sent after they accept.")[1]
    assert "looking for a role" in message
    note = linkedin.split("note: ")[1].split("message: sent")[0]
    assert "looking for a role" not in note and "Do not ask for a job" in note


def test_the_sellers_prompts_are_untouched() -> None:
    for text in (
        seller_prompts.actor_system_prompt(120, 200),
        seller_prompts.CRITIC_SYSTEM_PROMPT,
        seller_prompts.REVISE_SYSTEM_PROMPT,
    ):
        assert "wants_role" not in text and "looking for a role" not in text


# ------------------------------------------------------------------ the critic's verdict


def test_a_note_the_critic_says_does_not_ask_for_a_role_is_rewritten() -> None:
    no = {**FINE, "wants_role": False, "problem": "Say that you want a backend role."}
    llm = KindLlm({"actor": SEEKER_DRAFT, "critic": no})
    out = run_copy(llm, copy_input(SEEKER, rules=RULES))
    assert out.report.flagged and "Say that you want a backend role." in out.report.feedback()


def test_a_critic_that_does_not_mention_it_passes_the_note() -> None:
    out = run_copy(
        KindLlm({"actor": SEEKER_DRAFT, "critic": FINE}), copy_input(SEEKER, rules=RULES)
    )
    assert not out.report.flagged, out.report.feedback()


def test_a_note_that_never_mentions_work_is_rewritten_with_the_reason() -> None:
    bad: dict[str, Any] = {**SEEKER_DRAFT, "body": NO_ROLE}
    llm = KindLlm(
        {"actor": [bad, SEEKER_DRAFT] and (lambda u: bad if "Fix" not in u else SEEKER_DRAFT)}
    )
    out = run_copy(llm, copy_input(SEEKER, rules=RULES))
    assert len(llm.of("actor")) == 2
    assert "looking for a role" in llm.of("actor")[1].user
    assert not out.report.flagged, out.report.feedback()
