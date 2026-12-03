"""The note's voice (one plain fact, one thing done, one ask), the rules every writer prompt
carries about the sender, and the fake model and e2e server that speak the proof prompts."""

from __future__ import annotations

import json

import pytest

from outbound.api.deps import ServicesFactory  # noqa: F401  (the app the e2e server builds)
from outbound.domain.enums import WorkspaceKind
from outbound.prompts import proof as p_proof
from outbound.prompts import seeker as p_seeker
from outbound.prompts import setup as p_setup
from outbound.stages.copy.graph import ProofSeed  # noqa: F401
from scripts.e2e_server import build
from tests.stages.fakes import SEEKER_BODY, SEEKER_REPLIES, FakeLlm  # noqa: F401


def squashed(text: str) -> str:
    return " ".join(text.split())


ACTOR = squashed(p_seeker.seeker_actor_system_prompt(80, 110))


def test_the_note_is_a_fact_the_closest_work_and_what_the_sender_wants_with_one_question() -> None:
    assert "one concrete fact about the company; the sender's closest one or two" in ACTOR
    assert "what the sender wants and the question" in ACTOR


def test_an_opening_is_a_fact_not_an_opinion_and_has_no_filler() -> None:
    assert "A fact is not an opinion" in ACTOR
    assert "no verdict on the product" in ACTOR
    assert 'no "is a neat way to"' in ACTOR
    assert "filler that comments on your own sentences" in ACTOR
    assert "No sentence whose only job is to say why it matters" in ACTOR


PROMPTS = {
    "actor": (ACTOR, "A name, a college or an employer says nothing about any of them"),
    "critic": (squashed(p_seeker.SEEKER_CRITIC_SYSTEM_PROMPT), "never a guess from their name"),
    "revise": (squashed(p_seeker.SEEKER_REVISE_SYSTEM_PROMPT), "Never say where the engineer is"),
    "linkedin": (
        squashed(p_seeker.SEEKER_LINKEDIN_SYSTEM_PROMPT),
        "If that line is missing, say no place",
    ),
    "proof writer": (
        squashed(p_proof.PROOF_WRITER_SYSTEM_PROMPT),
        "A name or an employer says nothing",
    ),
    "proof critic": (
        squashed(p_proof.PROOF_CRITIC_SYSTEM_PROMPT),
        "language, permit, age, gender or nationality",
    ),
    "profile": (squashed(p_setup.SEEKER_PROFILE_SYSTEM_PROMPT), "Never infer where they live"),
}


@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_every_prompt_that_writes_or_checks_for_the_person_says_never_to_guess_where_they_are(
    name: str,
) -> None:
    prompt, phrase = PROMPTS[name]
    assert phrase in prompt
    assert "nationality" in prompt


def test_a_seller_prompt_is_untouched() -> None:
    from outbound.prompts import copy as p_copy

    assert "nationality" not in p_copy.actor_system_prompt(120, 200)


# ------------------------------------------------------------------ the fake model


def test_the_fake_model_answers_the_proof_prompts() -> None:
    llm = FakeLlm()
    writer = json.loads(llm.complete(p_proof.PROOF_WRITER_SYSTEM_PROMPT, "x").text)
    checker = json.loads(llm.complete(p_proof.PROOF_CRITIC_SYSTEM_PROMPT, "x").text)
    assert llm.calls == ["proof_writer", "proof_critic"]
    assert writer["noticed"] and writer["done"][0]["title"]
    assert checker["grounded"] and checker["respectful"] and checker["no_invented_numbers"]


def test_the_sample_note_is_80_to_110_words_and_says_no_place() -> None:
    from outbound.domain.copy_lint import count_words
    from outbound.domain.sender_claims import unsupported_claims

    assert 80 <= count_words(SEEKER_BODY) <= 110
    assert unsupported_claims(SEEKER_BODY, {}) == []


# ------------------------------------------------------------------ the e2e server


def test_the_e2e_server_reads_its_base_url_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from outbound import pipeline as pipelines

    monkeypatch.setattr(pipelines, "code_host", pipelines.code_host)  # build() swaps it: undo
    monkeypatch.delenv("E2E_BASE_URL", raising=False)
    app, _ = build()
    assert app.state.container.settings.app_base_url.startswith("http://127.0.0.1:")
    monkeypatch.setenv("E2E_BASE_URL", "https://e2e.example")
    app, _ = build()
    assert app.state.container.settings.app_base_url == "https://e2e.example"
    assert WorkspaceKind.JOB_SEEKER  # (kept: the module speaks both kinds)
