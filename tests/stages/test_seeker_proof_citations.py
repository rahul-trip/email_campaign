"""The proof page of a job seeker's note: a citation problem never loses the note, and a note
with no page says why. (The real run flagged a whole note because a true item about a past job
cited the general GitHub profile.) Invented people."""

from __future__ import annotations

from typing import Any

from outbound.stages.copy.graph import ProofSeed
from tests.stages.fakes import SEEKER_BODY
from tests.stages.test_seeker_sender_claims import (
    FINE,
    PAGE,
    PAGE_FINE,
    Script,
    copy_input,
    github,
    note,
    page_run,
)


def run(page: list[Any], check: list[Any]) -> tuple[Any, Script]:
    llm = Script(actor=[note(SEEKER_BODY)], critic=[FINE], page=page, page_check=check)
    return page_run(llm), llm


def _run(llm: Script, **changes: Any) -> Any:
    from outbound.stages.copy.graph import run_copy

    return run_copy(llm, copy_input(**changes))


GITHUB_PROFILE_NUMBER = 1  # option 1 is the general GitHub link


def test_an_item_citing_the_general_profile_gets_no_source_and_the_note_is_not_flagged() -> None:
    cited = {**PAGE, "done": [{**PAGE["done"][0], "source": GITHUB_PROFILE_NUMBER}]}
    (out, llm) = run([cited], [PAGE_FINE])
    assert out.proof is not None and out.proof["done"][0]["source"] is None
    assert not any(i.rule == "proof_page" for i in out.report.issues)
    assert len(llm.asked["page"]) == 1  # no rewrite was needed


def test_the_writer_is_not_offered_the_general_profile_link() -> None:
    (_, llm) = run([PAGE], [PAGE_FINE])
    offered = llm.asked["page"][0].split("## Sources")[1].split("## Company")[0]
    assert "GitHub" not in offered and "queue-workers (repository)" in offered


def test_when_only_a_source_is_objected_to_code_removes_it_and_passes_the_page() -> None:
    objection = {**PAGE_FINE, "grounded": True, "bad_sources": [1], "problem": "source 2"}
    (out, llm) = run([PAGE], [objection])
    assert out.proof is not None and out.proof["done"][0]["source"] is None
    assert not any(i.rule == "proof_page" for i in out.report.issues)
    assert len(llm.asked["page"]) == 1


def test_a_source_objection_with_a_false_claim_is_still_a_failure() -> None:
    objection = {
        **PAGE_FINE,
        "grounded": False,
        "respectful": False,
        "bad_sources": [1],
        "problem": "criticises their product",
    }
    (out, _) = run([PAGE], [objection])
    assert any(i.rule == "proof_page" for i in out.report.issues)


def test_a_real_objection_to_a_claim_is_still_flagged() -> None:
    objection = {**PAGE_FINE, "grounded": False, "problem": "the number is not in the profile"}
    (out, llm) = run([PAGE], [objection])
    assert any(i.rule == "proof_page" for i in out.report.issues)
    assert len(llm.asked["page"]) == 2  # one rewrite, as before


def test_the_writer_text_that_explains_why_it_matters_is_dropped() -> None:
    wordy = {
        **PAGE,
        "done": [
            {
                **PAGE["done"][0],
                "text": "Moved a nightly forecast job to workers. That is the layer where "
                "retries matter. Matches an API that your team exposes.",
            }
        ],
    }
    (out, _) = run([wordy], [PAGE_FINE])
    assert out.proof is not None
    assert out.proof["done"][0]["text"] == "Moved a nightly forecast job to workers."


def test_the_headline_reads_years_of_experience() -> None:
    (out, _) = run([PAGE], [PAGE_FINE])
    assert out.proof is not None
    assert out.proof["headline"] == "Backend engineer, 6 years of experience"


# ------------------------------------------------------------------ why a note has no page


def test_a_note_with_a_page_has_no_reason() -> None:
    (out, _) = run([PAGE], [PAGE_FINE])
    assert out.proof_reason is None and "proof_page_reason" not in out.snippets


def test_nothing_to_show_when_there_is_no_repository_or_thing_done() -> None:
    bare = {k: v for k, v in copy_input().sender.items() if k != "case_studies"}
    seed = ProofSeed("tok", "https://app.example/p/mira/tok", ())
    out = _run(Script(actor=[note(SEEKER_BODY)], critic=[FINE]), sender=bare, proof=seed)
    assert out.proof is None
    assert out.proof_reason == "nothing_to_show"
    assert out.snippets["proof_page_reason"] == "nothing_to_show"


def test_not_supported_when_the_writer_finds_nothing_the_research_supports() -> None:
    (out, _) = run([{"noticed": "", "done": []}], [PAGE_FINE])
    assert out.proof is None and out.proof_reason == "not_supported"


def test_failed_check_when_the_words_never_pass_the_cheap_checks() -> None:
    linked = {**PAGE, "noticed": "See https://example.com for what your team does."}
    (out, _) = run([linked], [PAGE_FINE])
    assert out.proof is None and out.proof_reason == "failed_check"
    assert "https://app.example/p/mira/tok123" not in out.body  # the link line is gone too


def test_a_page_that_already_stands_has_no_reason() -> None:
    seed = ProofSeed("tok", "https://app.example/p/mira/tok", (github(),), reuse=True)
    out = _run(Script(actor=[note(SEEKER_BODY)], critic=[FINE]), proof=seed)
    assert out.proof_reason is None
