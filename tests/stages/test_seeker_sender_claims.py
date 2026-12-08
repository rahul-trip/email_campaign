"""A job seeker's note, revised note, LinkedIn texts, proof page and drafted profile never say
where the sender is (or a time zone, language, permit, age, gender, nationality) unless the
profile does. The real run that showed it: no location in the profile, and the note said "I'm in
<country> and looking for remote work", which the critic passed. Invented people throughout."""

from __future__ import annotations

import json
from typing import Any

from outbound.domain.copy_lint import LintRules
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind, WorkspaceKind
from outbound.providers.ports import LlmResult
from outbound.services.setup_draft import _without_guesses
from outbound.stages.copy.graph import STYLE_ATTEMPTS, CopyInput, ProofSeed, revise_email, run_copy
from outbound.stages.linkedin import LinkedInLead, write_linkedin_many
from tests.stages.fakes import SEEKER_BODY

PROFILE: dict[str, Any] = {
    "signature_name": "Mira Test",
    "signature_title": "Backend engineer",
    "years": 6,
    "case_studies": ["Moved a nightly forecast job to a queue of small workers"],
    "geographic_focus": "Remote",
    "location": "",
}
RESEARCH = {
    "summary": "Acme builds dispatch tooling in Python for energy teams.",
    "hooks": ["Moving dispatch tooling to Python"],
    "products": ["Dispatcher"],
}
RULES = LintRules.with_length(50, 125, WorkspaceKind.JOB_SEEKER)
CLAIM = "I'm in Norway and looking for remote work."
ASK = (
    "I'm looking for a backend engineer role. Is the one on your careers page still open, "
    "and who reads applications for it?"
)


def with_claim(body: str = SEEKER_BODY) -> str:
    """The sample note with a sentence about where the sender is added to its first paragraph."""
    first, second, ask = body.split("\n\n")
    return f"{first} {CLAIM}\n\n{second}\n\n{ask}"


class Script:
    """A model answering by the first words of the system prompt, each role in turn (the last
    answer repeats), and recording what it was asked."""

    NEEDLES = (
        ("You write the first note from one engineer", "actor"),
        ("You check a note from an engineer", "critic"),
        ("You revise a note from an engineer", "revise"),
        ("You write two LinkedIn texts from one engineer", "linkedin"),
        ("You write a short public page from one engineer", "page"),
        ("You check a short public page from an engineer", "page_check"),
    )
    name = "script"
    model = "script-model"

    def __init__(self, **roles: list[Any]) -> None:
        self.roles = {k: list(v) for k, v in roles.items()}
        self.asked: dict[str, list[str]] = {}

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        role = next(r for needle, r in self.NEEDLES if needle in system)
        self.asked.setdefault(role, []).append(user)
        queue = self.roles[role]
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        return LlmResult(text=json.dumps(reply), provider=self.name, model=self.model)


FINE = {"claims": [], "grounded": True, "human": True, "problem": ""}


def note(body: str) -> dict[str, str]:
    return {"subject": "Dispatch tooling in Python", "body": body, "based_on": ""}


def copy_input(**changes: Any) -> CopyInput:
    values: dict[str, Any] = {
        "sender": PROFILE,
        "first_name": "Jane",
        "title": "CTO",
        "company_name": "Acme",
        "research": RESEARCH,
        "rules": RULES,
        "kind": WorkspaceKind.JOB_SEEKER,
    }
    values.update(changes)
    return CopyInput(**values)


# ------------------------------------------------------------------ the note


def test_a_place_the_profile_does_not_give_is_rewritten_with_the_reason() -> None:
    llm = Script(actor=[note(with_claim()), note(SEEKER_BODY)], critic=[FINE])
    out = run_copy(llm, copy_input())
    assert out.attempts == 2
    assert "Norway" not in out.body
    assert not out.report.flagged
    # The second request carries the reason, naming the words, and no model call was spent
    # asking the critic about the first draft.
    assert "I'm in Norway" in llm.asked["actor"][1]
    assert "take it out" in llm.asked["actor"][1]
    assert len(llm.asked["critic"]) == 1


def test_on_the_last_try_the_sentence_is_cut_when_that_is_clean() -> None:
    llm = Script(actor=[note(with_claim())], critic=[FINE])
    out = run_copy(llm, copy_input())
    assert out.attempts == STYLE_ATTEMPTS  # the same issue twice: no third try
    assert "Norway" not in out.body
    assert "remote work" not in out.body
    assert ASK in out.body  # the ask stays
    assert not any(i.rule == "sender_claim" for i in out.report.issues)


def test_when_the_sentence_cannot_be_cut_cleanly_the_note_is_flagged() -> None:
    asking = SEEKER_BODY.replace(ASK, "Would UK hours work, as I'm in Oslo?")
    llm = Script(actor=[note(asking)], critic=[FINE])
    out = run_copy(llm, copy_input())
    assert any(i.rule == "sender_claim" for i in out.report.issues)
    assert out.report.flagged


def test_a_place_the_profile_gives_is_fine() -> None:
    placed = {**PROFILE, "location": "Oslo, Norway"}
    llm = Script(actor=[note(with_claim())], critic=[FINE])
    out = run_copy(llm, copy_input(sender=placed))
    assert out.attempts == 1 and not out.report.flagged
    assert "I'm in Norway" in out.body


def test_the_writer_is_told_when_no_place_is_given() -> None:
    llm = Script(actor=[note(SEEKER_BODY)], critic=[FINE])
    run_copy(llm, copy_input())
    assert "No place is given for the sender" in llm.asked["actor"][0]
    assert "No place is given for the sender" in llm.asked["critic"][0]


def test_a_claim_the_critic_found_no_profile_line_for_is_not_grounded() -> None:
    unsupported = {
        **FINE,
        "claims": [
            {"claim": "six years of Python", "profile_line": "Years of experience: 6"},
            {"claim": "speaks Hindi", "profile_line": "none"},
        ],
    }
    llm = Script(actor=[note(SEEKER_BODY)], critic=[unsupported])
    out = run_copy(llm, copy_input())
    assert out.report.flagged
    assert [i.rule for i in out.report.issues if i.rule == "grounded"] == ["grounded"]
    assert "speaks Hindi" in out.report.feedback()


def test_the_critic_is_asked_to_list_each_claim_with_its_profile_line() -> None:
    from outbound.prompts.seeker import SEEKER_CRITIC_SYSTEM_PROMPT

    assert '"claims"' in SEEKER_CRITIC_SYSTEM_PROMPT
    assert "profile_line" in SEEKER_CRITIC_SYSTEM_PROMPT
    assert "Where they live now" in SEEKER_CRITIC_SYSTEM_PROMPT


def test_a_sellers_note_is_not_touched_by_the_check() -> None:
    from tests.stages.fakes import GOOD_BODY, GOOD_DRAFT, ScriptedLlm

    said = {**GOOD_DRAFT, "body": GOOD_BODY + " I'm in Norway."}
    llm = ScriptedLlm([said], [{"grounded": True, "human": True, "problem": ""}])
    out = run_copy(
        llm,
        CopyInput(
            sender={"signature_name": "Sam Lee", "signature_title": "CPO"},
            first_name="Jane",
            title="CTO",
            company_name="Acme",
            research={"summary": "Solar fleet operator", "news": ["Leeds office"]},
        ),
    )
    assert not any(i.rule == "sender_claim" for i in out.report.issues)


# ------------------------------------------------------------------ a revised note


REVISION_MAIN = "Hi Jane,\n\n" + SEEKER_BODY + "\n\nMira Test\nBackend engineer"


def revise(llm: Script, *, instructions: str = "Shorter, please.") -> Any:
    return revise_email(
        llm,
        email=REVISION_MAIN,
        instructions=instructions,
        sender=PROFILE,
        research=RESEARCH,
        subject="Dispatch tooling in Python",
        rules=RULES,
        kind=WorkspaceKind.JOB_SEEKER,
    )


def test_a_revision_that_invents_a_place_is_asked_again_with_the_reason() -> None:
    bad = {"body": REVISION_MAIN.replace("Hi Jane,\n\n", f"Hi Jane,\n\n{CLAIM} ")}
    llm = Script(revise=[bad, {"body": REVISION_MAIN}])
    result = revise(llm)
    assert "Norway" not in result.body
    assert len(llm.asked["revise"]) == 2
    assert "I'm in Norway" in llm.asked["revise"][1]


def test_a_revision_that_keeps_it_has_the_sentence_cut_or_is_flagged() -> None:
    bad = {"body": REVISION_MAIN.replace("Hi Jane,\n\n", f"Hi Jane,\n\n{CLAIM} ")}
    cut = revise(Script(revise=[bad]))
    assert "Norway" not in cut.body
    asking = {"body": REVISION_MAIN.replace(ASK, "Would UK hours work, as I'm in Oslo?")}
    flagged = revise(Script(revise=[asking]))
    assert any(i.rule == "sender_claim" for i in flagged.report.issues)


def test_what_the_engineer_typed_may_be_said() -> None:
    said = {"body": REVISION_MAIN.replace("Hi Jane,\n\n", f"Hi Jane,\n\n{CLAIM} ")}
    llm = Script(revise=[said])
    result = revise(llm, instructions="Mention that I'm in Norway for now.")
    assert "I'm in Norway" in result.body
    assert len(llm.asked["revise"]) == 1


# ------------------------------------------------------------------ LinkedIn


def pair(note_text: str, message: str) -> dict[str, Any]:
    return {"drafts": [{"n": 1, "note": note_text, "message": message}]}


GOOD_NOTE = (
    "Jane, I saw you are moving dispatch tooling to Python. I build queue workers and would"
    " like to connect."
)
GOOD_MESSAGE = (
    "Hi Jane, your move of dispatch tooling to Python stood out, because I spent the last six "
    "years doing something close for energy forecasting pipelines. I moved a nightly forecast "
    "job from one server to a queue of small workers, so it stopped needing a restart. I am "
    "looking for a backend role like that.\n\n"
    "Are you hiring for backend work like that at the moment?"
)


def lead() -> LinkedInLead:
    return LinkedInLead(PROFILE, "Acme", RESEARCH, kind=WorkspaceKind.JOB_SEEKER)


def test_a_linkedin_text_that_says_where_the_sender_is_is_written_again() -> None:
    bad = pair(GOOD_NOTE, GOOD_MESSAGE.replace("restart. ", f"restart. {CLAIM} "))
    llm = Script(linkedin=[bad, pair(GOOD_NOTE, GOOD_MESSAGE)])
    [draft] = write_linkedin_many(llm, lead(), [("Jane", "CTO")])
    assert draft is not None and "Norway" not in draft.message and not draft.issues
    assert "I'm in Norway" in llm.asked["linkedin"][1]


def test_a_linkedin_text_that_keeps_it_is_cut_on_the_last_try() -> None:
    bad = pair(GOOD_NOTE, GOOD_MESSAGE.replace("restart. ", f"restart. {CLAIM} "))
    llm = Script(linkedin=[bad])
    [draft] = write_linkedin_many(llm, lead(), [("Jane", "CTO")])
    assert draft is not None and "Norway" not in draft.message and not draft.issues


def test_a_linkedin_note_that_cannot_be_cut_is_kept_with_the_issue() -> None:
    bad = pair("I'm in Norway.", GOOD_MESSAGE)
    llm = Script(linkedin=[bad])
    [draft] = write_linkedin_many(llm, lead(), [("Jane", "CTO")])
    assert draft is not None and any("Norway" in why for why in draft.issues)


# ------------------------------------------------------------------ the proof page


def github() -> CandidateSource:
    return CandidateSource(
        CandidateSourceKind.GITHUB,
        "https://github.com/mira-test",
        facts={
            "public_repos": 3,
            "created_at": "2019-04-01T00:00:00Z",
            "repos": [
                {
                    "name": "queue-workers",
                    "url": "https://github.com/mira-test/queue-workers",
                    "description": "Small workers for nightly jobs",
                    "language": "Python",
                    "stars": 3,
                }
            ],
        },
    )


def seed() -> ProofSeed:
    return ProofSeed("tok123", "https://app.example/p/mira/tok123", (github(),))


PAGE: dict[str, Any] = {
    "noticed": "Your team is moving dispatch tooling to Python.",
    "done": [
        {
            "title": "Nightly jobs on workers",
            "text": "Moved a nightly forecast job to a queue of small workers.",
            "source": 2,
        }
    ],
}
PAGE_FINE: dict[str, Any] = {
    "grounded": True,
    "respectful": True,
    "no_invented_numbers": True,
    "bad_sources": [],
    "problem": "",
}


def page_run(llm: Script) -> Any:
    return run_copy(
        llm,
        copy_input(proof=seed()),
    )


def test_a_page_that_says_where_the_person_is_is_written_again() -> None:
    bad = {**PAGE, "noticed": f"{CLAIM} Your team is moving dispatch tooling to Python."}
    llm = Script(actor=[note(SEEKER_BODY)], critic=[FINE], page=[bad, PAGE], page_check=[PAGE_FINE])
    out = page_run(llm)
    assert out.proof is not None and "Norway" not in json.dumps(out.proof)
    assert "I'm in Norway" in llm.asked["page"][1]


def test_a_page_that_keeps_it_has_the_sentence_cut_on_the_last_try() -> None:
    bad = {**PAGE, "noticed": f"{CLAIM} Your team is moving dispatch tooling to Python."}
    llm = Script(actor=[note(SEEKER_BODY)], critic=[FINE], page=[bad], page_check=[PAGE_FINE])
    out = page_run(llm)
    assert out.proof is not None and "Norway" not in json.dumps(out.proof)
    assert out.proof["noticed"] == "Your team is moving dispatch tooling to Python."


# ------------------------------------------------------------------ a drafted profile


def test_a_drafted_profile_keeps_a_place_only_when_a_source_states_it() -> None:
    fields: dict[str, Any] = {
        "location": "Pune, India",
        "narrative": "Mira builds queues. She lives in Pune. She looks for a backend role.",
        "mission": "Build reliable job systems.",
        "case_studies": ["Moved a nightly job to workers", "Lives in Pune and speaks Hindi"],
    }
    _without_guesses(fields, "Mira Test. Backend engineer. Built queue workers at Acme.")
    assert "location" not in fields  # no source says Pune or India
    assert "Pune" not in fields["narrative"]
    assert fields["narrative"] == "Mira builds queues. She looks for a backend role."
    assert fields["case_studies"] == ["Moved a nightly job to workers"]


def test_a_drafted_profile_keeps_what_a_source_states() -> None:
    fields: dict[str, Any] = {"location": "Pune, India", "narrative": "Mira builds queues."}
    _without_guesses(fields, "Mira Test. Based in Pune, India. Backend engineer.")
    assert fields["location"] == "Pune, India"


def test_a_generic_opening_is_a_matter_of_style_not_of_grounding() -> None:
    from outbound.prompts.seeker import SEEKER_CRITIC_SYSTEM_PROMPT

    opening = SEEKER_CRITIC_SYSTEM_PROMPT.split("opening: does")[1].split("wants_role:")[0]
    assert "human is false" in opening and "does not make grounded false" in opening
