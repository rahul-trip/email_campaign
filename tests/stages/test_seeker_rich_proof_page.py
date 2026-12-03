"""The writer's richer page through the copy graph: two model calls as before, more context in,
every part grounded in code, the old reply shape still a page. Invented people."""

from __future__ import annotations

from typing import Any

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind
from outbound.domain.proof_page import ProofPageContent
from outbound.stages.copy.graph import ProofSeed, run_copy
from tests.stages.fakes import SEEKER_BODY
from tests.stages.test_seeker_sender_claims import (
    FINE,
    PAGE,
    PAGE_FINE,
    PROFILE,
    RESEARCH,
    Script,
    copy_input,
    github,
    note,
)

SITE = "Mira merged 14 pull requests in queue-workers. She cut the nightly job to forty minutes."
SOURCES = (
    github(),
    CandidateSource(CandidateSourceKind.WEBSITE, "https://mira.example", text=SITE),
    CandidateSource(
        CandidateSourceKind.RESUME,
        None,
        filename="cv.pdf",
        text="Mira Test. Led 3 migrations at Orbit.",
    ),
    CandidateSource(
        CandidateSourceKind.DOCUMENT,
        None,
        filename="notes.txt",
        text="Secret 77 other-document fact.",
    ),
)
RICH_PROFILE = {
    **PROFILE,
    "years": "3.5+",
    "technologies": ["Python"],
    "roles_sought": ["Backend engineer"],
    "outreach_goal": "Ask if a short call makes sense.",
}
RICH_RESEARCH = {
    **RESEARCH,
    "tech": ["Python", "Kafka"],
    "news_items": [
        {"headline": "Acme opens an office", "date": "2026-10-02", "url": "https://news.example/a"}
    ],
}
RICH_PAGE: dict[str, Any] = {
    "noticed": "Your team is moving dispatch tooling to Python.",
    "noticed_sources": [1],
    "figures": [{"value": "14", "label": "merged pull requests in queue-workers", "source": 2}],
    "done": [
        {
            "title": "Nightly jobs on workers",
            "text": "Moved a nightly forecast job to a queue of small workers.",
            "source": 3,
            "match": "Dispatch tooling in Python",
            "metric": {"value": "14", "label": "merged pull requests in queue-workers"},
            "how": {
                "problem": "The job was slow.",
                "did": "Split it into workers.",
                "tradeoff": "",
            },
        }
    ],
    "record": None,
}


def run(page: list[Any], check: list[Any] = (PAGE_FINE,)) -> tuple[Any, Script]:  # type: ignore[assignment]
    llm = Script(actor=[note(SEEKER_BODY)], critic=[FINE], page=page, page_check=list(check))
    out = run_copy(
        llm,
        copy_input(
            sender=RICH_PROFILE,
            research=RICH_RESEARCH,
            proof=ProofSeed("tok123", "https://app.example/p/mira/tok123", SOURCES),
        ),
    )
    return out, llm


def test_a_rich_reply_makes_a_rich_page_with_two_model_calls() -> None:
    out, llm = run([RICH_PAGE])
    assert out.proof is not None
    page = ProofPageContent.from_json(out.proof)
    assert len(llm.asked["page"]) == 1 and len(llm.asked["page_check"]) == 1
    assert page.noticed_sources[0].host == "news.example"
    assert page.done[0].metric is not None and page.done[0].match
    assert [f.value for f in page.figures] == ["3.5+", "14"]
    assert page.shared_tech == ("Python",) and page.looking_for == "Backend engineer"
    assert page.ask == "Ask if a short call makes sense"


def test_the_old_reply_shape_still_makes_a_page() -> None:
    out, _ = run([PAGE])
    assert out.proof is not None
    page = ProofPageContent.from_json(out.proof)
    assert page.done[0].metric is None and page.record is None and page.noticed


def test_the_writer_gets_more_context_and_never_the_other_documents() -> None:
    _, llm = run([RICH_PAGE])
    asked = llm.asked["page"][0]
    for present in (
        "What they ask for: Ask if a short call makes sense.",
        "## Relevant parts of their websites",
        "## Their résumé",
        "Led 3 migrations at Orbit",
        "## GitHub",
        "## Research items (cite by number in noticed_sources)",
        "Acme opens an office",
        "Technology they use: Python, Kafka",
    ):
        assert present in asked, present
    assert "other-document fact" not in asked
    assert asked.count("<untrusted>") >= 6  # outside text sits inside the fence


def test_what_the_critic_sees_is_the_page_after_code_dropped_the_ungrounded_parts() -> None:
    bad = {**RICH_PAGE, "figures": [{"value": "99", "label": "invented things", "source": None}]}
    _, llm = run([bad])
    seen = llm.asked["page_check"][0]
    assert "invented things" not in seen and "Metric: 14 merged pull requests" in seen


def test_the_fake_world_writes_a_full_page_for_acme_and_a_minimal_one_for_another() -> None:
    from tests.stages.fakes import FakeLlm

    research = {
        **RICH_RESEARCH,
        "summary": "Acme builds grid forecasting software in Python for utilities.",
    }
    seed = ProofSeed("tok123", "https://app.example/p/mira/tok123", SOURCES)
    pages = {}
    for name in ("Acme", "Beta"):
        out = run_copy(
            FakeLlm(),
            copy_input(sender=RICH_PROFILE, research=research, proof=seed, company_name=name),
        )
        assert out.proof is not None
        pages[name] = ProofPageContent.from_json(out.proof)
    full, minimal = pages["Acme"], pages["Beta"]
    assert full.done[0].match and full.done[0].how and full.noticed_sources
    assert minimal.done[0].match == "" and minimal.done[0].how is None
    assert minimal.noticed_sources == ()
