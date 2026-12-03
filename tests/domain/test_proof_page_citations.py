"""The proof page: what an item may cite, how its words read, and where an editor's error is.

A real run flagged a whole note because a true item about a past job cited the general GitHub
profile and the page critic objected. Invented people.
"""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind
from outbound.domain.proof_page import (
    ProofPageContent,
    ProofPageError,
    build_content,
    edited,
    headline_of,
    link_of,
    options_from,
    without_sources,
    without_why,
)
from outbound.prompts.proof import PROOF_WRITER_SYSTEM_PROMPT, _sources

REPO = {
    "name": "queue-workers",
    "url": "https://github.com/mira-test/queue-workers",
    "description": "Small workers for nightly jobs",
    "language": "Python",
    "stars": 3,
}


def sources(
    *, site_text: str | None = "Mira builds queues and writes about retries."
) -> list[CandidateSource]:
    return [
        CandidateSource(CandidateSourceKind.GITHUB, "https://github.com/mira-test",
                        facts={"bio": "Backend engineer", "repos": [REPO]}),
        CandidateSource(CandidateSourceKind.LINKEDIN, "https://www.linkedin.com/in/mira-test"),
        CandidateSource(CandidateSourceKind.WEBSITE, "https://mira.example", text=site_text),
    ]  # fmt: skip


def test_the_general_profile_links_are_not_offered_for_an_item() -> None:
    offered = [o for o in options_from(sources()) if o.cite]
    assert [o.label for o in offered] == ["Website", "queue-workers"]
    shown = _sources(options_from(sources()))
    assert "GitHub" not in shown and "LinkedIn" not in shown
    assert "queue-workers" in shown and "Website" in shown


def test_the_website_is_offered_only_when_it_has_text_to_hold_the_claim() -> None:
    options = options_from(sources(site_text=None))
    assert [o.label for o in options if o.cite] == ["queue-workers"]


def test_the_general_links_are_still_links_on_the_page() -> None:
    options = options_from(sources())
    content = build_content(
        person="Mira Test",
        headline="Backend engineer",
        company="Acme",
        noticed="Your team is moving dispatch tooling to Python.",
        items=[("Nightly jobs", "Moved a nightly job to workers.", None)],
        options=options,
        facts=(),
    )
    assert {link.label for link in content.links} >= {"GitHub", "LinkedIn", "Website"}


def test_an_item_that_names_the_general_profile_gets_no_source_and_no_error() -> None:
    options = options_from(sources())
    github = next(o for o in options if o.label == "GitHub")
    assert link_of(options, github.n) is None
    content = build_content(
        person="Mira Test",
        headline="Backend engineer",
        company="Acme",
        noticed="Your team is moving dispatch tooling to Python.",
        items=[("A past job", "Ran the payments queue at an earlier employer.", github.n)],
        options=options,
        facts=(),
    )
    assert content.done[0].source is None


def test_a_repository_is_still_a_source() -> None:
    options = options_from(sources())
    repo = next(o for o in options if o.repo)
    link = link_of(options, repo.n)
    assert link is not None and link.url == REPO["url"]


def test_a_number_that_is_not_in_the_list_still_asks_for_a_rewrite() -> None:
    with pytest.raises(ProofPageError):
        link_of(options_from(sources()), 99)


def test_a_source_can_be_taken_off_without_touching_the_rest() -> None:
    options = options_from(sources())
    repo = next(o for o in options if o.repo)
    content = build_content(
        person="Mira Test",
        headline="Backend engineer",
        company="Acme",
        noticed="Your team is moving dispatch tooling to Python.",
        items=[
            ("One", "Moved a nightly job to workers.", repo.n),
            ("Two", "Ran the payments queue.", repo.n),
        ],
        options=options,
        facts=(),
    )
    one = without_sources(content, [1])
    assert one.done[0].source is not None and one.done[1].source is None
    assert all(d.source is None for d in without_sources(content).done)
    assert one.links == content.links


def test_the_writer_is_told_a_past_job_has_no_source() -> None:
    text = " ".join(PROOF_WRITER_SYSTEM_PROMPT.split())
    assert "A job at an earlier employer has no source" in text
    assert "no sentence such as" in text


# ------------------------------------------------------------------ words of an item


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        (
            "Moved a nightly job to workers. That is the layer where retries matter.",
            "Moved a nightly job to workers.",
        ),
        (
            "Built the refund API. Matches an API that your team exposes.",
            "Built the refund API.",
        ),
        (
            "Cut the job to forty minutes. This is why queues help. It matches your stack.",
            "Cut the job to forty minutes.",
        ),
        ("Moved a nightly job to workers.", "Moved a nightly job to workers."),
        ("That is the layer where retries matter.", "That is the layer where retries matter."),
    ],
)
def test_sentences_that_explain_why_it_matters_are_dropped(text: str, kept: str) -> None:
    assert without_why(text) == kept


def test_build_content_drops_them_from_every_item() -> None:
    content = build_content(
        person="Mira Test",
        headline="",
        company="Acme",
        noticed="Your team is moving dispatch tooling to Python.",
        items=[("One", "Moved a job to workers. That is the layer where retries matter.", None)],
        options=(),
        facts=(),
    )
    assert content.done[0].text == "Moved a job to workers."


# ------------------------------------------------------------------ the headline


@pytest.mark.parametrize(
    ("title", "years", "said"),
    [
        ("Backend engineer", 10, "Backend engineer, 10 years of experience"),
        ("Backend engineer", 1, "Backend engineer, 1 year of experience"),
        ("", 10, "10 years of experience"),
        ("Backend engineer", None, "Backend engineer"),
        ("", None, ""),
    ],
)
def test_the_headline_says_years_of_experience(title: str, years: object, said: str) -> None:
    assert headline_of({"signature_title": title, "years": years}) == said


# ------------------------------------------------------------------ the editor's errors


def page() -> ProofPageContent:
    return build_content(
        person="Mira Test",
        headline="",
        company="Acme",
        noticed="Your team is moving dispatch tooling to Python.",
        items=[("One", "Moved a job to workers.", None), ("Two", "Ran a queue.", None)],
        options=(),
        facts=(),
    )


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"noticed": ""}, "noticed"),
        ({"noticed": "x" * 500}, "noticed"),
        ({"done": [(0, "", "Text")]}, "done[0].title"),
        ({"done": [(0, "Title", "see https://example.com/a")]}, "done[0].text"),
        ({"done": [(0, "Fine", "Fine."), (1, "Title", "x" * 400)]}, "done[1].text"),
        ({"done": [(0, "Fine", "Fine."), (1, "<b>Title</b>", "Fine.")]}, "done[1].title"),
        ({"done": [(5, "Fine", "Fine.")]}, "done[0].index"),
        ({"done": []}, "done"),
        ({"facts_hidden": ["nonsense"]}, "facts_hidden"),
    ],
)
def test_an_editors_error_names_the_field(kwargs: dict[str, Any], field: str) -> None:
    arguments = {
        "noticed": "Your team moves jobs to queues.",
        "done": [(0, "One", "Moved a job to workers.")],
        "facts_hidden": [],
        **kwargs,
    }
    with pytest.raises(ProofPageError) as raised:
        edited(page(), **arguments)
    assert raised.value.field == field
    assert str(raised.value)
