"""The richer parts of the proof page: each is kept only when a text really says it, and each
failure drops that part alone. Invented people, companies and projects."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind
from outbound.domain.proof_grounding import clean_cut, own_link, pair_in, shared_tech, units_of
from outbound.domain.proof_page import (
    ASK_DEFAULT,
    LIMITS,
    ProofPageContent,
    build_facts,
    options_from,
)
from outbound.domain.proof_rich import (
    ItemExtra,
    Proposed,
    build_rich_content,
    evidence_from,
    research_items,
)

SITE = (
    "Mira builds queue systems. In queue-workers she merged 14 pull requests and in "
    "retry-kit she merged 6 pull requests. She cut the nightly forecast job from five hours "
    "to forty minutes. Her notes on idempotent consumers use Python and PostgreSQL."
)
REPO = {
    "name": "queue-workers",
    "url": "https://github.com/mira-test/queue-workers",
    "description": "Small workers for nightly jobs",
    "language": "Python",
    "stars": 3,
}
PROFILE: dict[str, Any] = {
    "signature_name": "Mira Test",
    "signature_title": "Backend engineer",
    "years": "3.5+",
    "technologies": ["Python", "Go", "PostgreSQL"],
    "case_studies": [
        "Moved a nightly forecast job to a queue of small workers, 5 hours to 40 minutes"
    ],
    "roles_sought": ["Backend engineer", "Platform engineer", "Data engineer"],
    "outreach_goal": "Ask whether a short call makes sense. Nothing else.",
    "mission": "Build reliable queues for energy teams and grow into platform work",
}
RESEARCH: dict[str, Any] = {
    "summary": "Acme builds dispatch tooling in Python for energy teams, with queue workers.",
    "products": ["Dispatcher"],
    "hooks": ["Moving dispatch tooling to Python"],
    "tech": ["Python", "Kafka", "Go", "PostgreSQL"],
    "news_items": [
        {
            "headline": "Acme opens a Berlin office",
            "date": "2026-10-02",
            "url": "https://news.example/acme",
        },
        {"headline": "No address", "url": "javascript:alert(1)"},
    ],
    "pages": ["https://acme.example/about"],
    "open_roles": [
        {"title": "Backend Engineer", "url": "https://jobs.example/acme/1", "match": True},
        {"title": "Account Executive", "url": "https://jobs.example/acme/2", "match": False},
    ],
}


def sources(text: str | None = SITE) -> list[CandidateSource]:
    return [
        CandidateSource(
            CandidateSourceKind.GITHUB,
            "https://github.com/mira-test",
            facts={
                "bio": "Backend engineer",
                "repos": [REPO],
                "created_at": "2019-04-01",
                "public_repos": 14,
            },
        ),
        CandidateSource(CandidateSourceKind.WEBSITE, "https://mira.example", text=text),
        CandidateSource(
            CandidateSourceKind.RESUME,
            None,
            filename="cv.pdf",
            text="Mira Test. Led 3 migrations at Orbit.",
        ),
    ]


def build(
    proposed: Proposed | None = None,
    *,
    profile: dict[str, Any] | None = None,
    research: dict[str, Any] | None = None,
    text: str | None = SITE,
    items: list[tuple[str, str, object]] | None = None,
    noticed: str = "Your queue workers run dispatch jobs, which is the kind of work I do.",
) -> ProofPageContent:
    profile = profile or PROFILE
    research = research if research is not None else RESEARCH
    src = sources(text)
    options = options_from(src)
    site = next(o for o in options if o.label == "Website")
    return build_rich_content(
        person="Mira Test",
        headline="Backend engineer",
        company="Acme",
        noticed=noticed,
        items=items or [("Nightly jobs", "Moved a nightly job to workers.", site.n)],
        options=options,
        facts=build_facts(profile, src),
        evidence=evidence_from(profile, options, src, research),
        proposed=proposed,
    )


def rich(**overrides: Any) -> Proposed:
    item = ItemExtra(
        match="Dispatch tooling with queue workers",
        metric={"value": "14", "label": "merged pull requests in queue-workers"},
        how={
            "problem": "A nightly job ran for five hours.",
            "did": "Split it into small workers on a queue.",
            "tradeoff": "More moving parts to monitor.",
        },
    )
    values: dict[str, Any] = {
        "items": [item],
        "figures": [{"value": "6", "label": "merged pull requests in retry-kit", "source": 2}],
        "noticed_sources": [1, 2],
        "record": {
            "unit": "merged pull requests",
            "source": 2,
            "items": [
                {"label": "queue-workers", "value": "14"},
                {"label": "retry-kit", "value": "6"},
            ],
        },
    }
    values.update(overrides)
    return Proposed(**values)


# ------------------------------------------------------------------ the happy path


def test_every_part_that_holds_is_kept() -> None:
    page = build(rich())
    assert [(f.value, f.label) for f in page.figures] == [
        ("3.5+", "years of experience"),
        ("6", "merged pull requests in retry-kit"),
    ]
    assert [(n.host, n.date, n.text) for n in page.noticed_sources] == [
        ("news.example", "2026-10-02", "news.example · 2026-10-02"),
        ("acme.example", "", "acme.example"),
    ]
    done = page.done[0]
    assert done.match == "Dispatch tooling with queue workers"
    assert (done.metric.value, done.metric.label) == ("14", "merged pull requests in queue-workers")  # type: ignore[union-attr]
    assert done.how and done.how.tradeoff.startswith("More moving")
    assert done.source_kind == "write_up" and done.source is not None
    assert page.shared_tech == ("Python", "Go", "PostgreSQL")
    assert page.record is not None and [(i.label, i.value) for i in page.record.items] == [
        ("queue-workers", "14"),
        ("retry-kit", "6"),
    ]
    assert page.record.source is not None and page.record.source.url == "https://mira.example"
    assert page.looking_for == "Backend engineer, Platform engineer"
    assert [(r.title, r.url) for r in page.open_roles] == [
        ("Backend Engineer", "https://jobs.example/acme/1")
    ]
    assert page.ask == "Ask whether a short call makes sense"


def test_a_page_with_nothing_proposed_is_minimal_but_has_what_code_can_say() -> None:
    page = build()
    assert [f.label for f in page.figures] == ["years of experience"]
    assert page.noticed_sources == () and page.record is None
    assert page.done[0].match == "" and page.done[0].metric is None and page.done[0].how is None


def test_links_carry_a_detail_and_websites_and_github_come_first() -> None:
    page = build()
    labels = [link.label for link in page.links]
    assert labels[:2] == ["Website", "GitHub"]
    github = next(link for link in page.links if link.label == "GitHub")
    assert github.detail == "Since 2019 · 14 public repositories"
    assert len(github.detail) <= LIMITS["links"]["detail"]


def test_a_repository_link_carries_its_description() -> None:
    page = build(items=[("Workers", "Built the workers.", 3)])
    repo = next(link for link in page.links if link.label == "queue-workers")
    assert repo.detail.startswith("Small workers") and page.done[0].source_kind == "code"


# ------------------------------------------------------------------ missing


def test_no_profile_years_roles_or_goal_leaves_those_parts_out_or_default() -> None:
    page = build(profile={"signature_name": "Mira Test", "case_studies": ["x"]})
    assert page.figures == () and page.looking_for == ""
    assert page.shared_tech == ("Python", "PostgreSQL")  # only what their own site names
    assert page.ask == ASK_DEFAULT


def test_mission_stands_in_for_roles_and_is_cut_cleanly() -> None:
    profile = {
        **PROFILE,
        "roles_sought": [],
        "mission": "Build " + "reliable queues for energy teams " * 6,
    }
    said = build(profile=profile).looking_for
    assert 0 < len(said) <= 100 and not said.endswith((" ", "and", "for")) and "  " not in said


def test_no_open_roles_read_means_none_shown() -> None:
    assert build(research={k: v for k, v in RESEARCH.items() if k != "open_roles"}).open_roles == ()


# ------------------------------------------------------------------ over-long and ungrounded, alone


def test_an_over_long_match_is_cut_at_a_word_never_mid_word() -> None:
    long = "Dispatch tooling with queue workers " * 5
    page = build(rich(items=[ItemExtra(match=long)]))
    assert 0 < len(page.done[0].match) <= 90
    assert page.done[0].match.split()[-1] in {"workers", "queue", "with", "tooling", "Dispatch"}


def test_a_match_with_words_the_research_never_says_is_dropped_alone() -> None:
    page = build(
        rich(
            items=[
                ItemExtra(
                    match="Blockchain settlement rails",
                    metric={"value": "14", "label": "merged pull requests in queue-workers"},
                )
            ]
        )
    )
    assert page.done[0].match == "" and page.done[0].metric is not None


@pytest.mark.parametrize(
    "metric",
    [
        {"value": "15", "label": "merged pull requests in queue-workers"},  # number not there
        {"value": "14", "label": "merged pull requests everywhere"},  # scope word not there
        {"value": "14", "label": "merged pull requests in retry-kit"},  # moved to another project
        {"value": "many", "label": "merged pull requests in queue-workers"},  # no digits
        {"value": "14", "label": "x" * 200},  # over-long label is dropped, not cut
        {"value": "1234567", "label": "merged pull requests in queue-workers"},  # value too long
    ],
)
def test_an_ungrounded_metric_is_dropped_and_the_rest_of_the_page_stands(
    metric: dict[str, str],
) -> None:
    page = build(
        rich(items=[ItemExtra(match="Dispatch tooling with queue workers", metric=metric)])
    )
    assert page.done[0].metric is None and page.done[0].match


def test_figures_are_checked_and_at_most_two_with_the_years_first() -> None:
    figures = [
        {"value": "9", "label": "merged pull requests in retry-kit", "source": 2},  # wrong number
        {"value": "6", "label": "merged pull requests in retry-kit", "source": 2},
        {"value": "14", "label": "merged pull requests in queue-workers", "source": 2},
    ]
    page = build(rich(figures=figures))
    assert [f.value for f in page.figures] == ["3.5+", "6"]


def test_a_record_that_adds_counts_up_or_invents_one_loses_that_item_only() -> None:
    record = {
        "unit": "merged pull requests",
        "source": 2,
        "items": [
            {"label": "queue-workers", "value": "14"},
            {"label": "everything", "value": "20"},  # a sum no source states
            {"label": "retry-kit", "value": "7"},  # wrong count
        ],
    }
    page = build(rich(record=record))
    assert page.record is not None and [i.label for i in page.record.items] == ["queue-workers"]


def test_a_record_from_a_source_that_is_not_offered_or_has_no_text_is_dropped() -> None:
    assert (
        build(
            rich(
                record={
                    "unit": "merged pull requests",
                    "source": 99,
                    "items": [{"label": "a", "value": "1"}],
                }
            )
        ).record
        is None
    )
    assert build(rich(), text=None).record is None


def test_a_record_with_a_unit_the_source_does_not_use_is_dropped() -> None:
    record = {
        "unit": "deployments",
        "source": 2,
        "items": [{"label": "queue-workers", "value": "14"}],
    }
    assert build(rich(record=record)).record is None


def test_a_how_with_an_invented_number_loses_that_part_only() -> None:
    how = {"problem": "It ran for 99 hours.", "did": "Split it into small workers.", "tradeoff": ""}
    page = build(rich(items=[ItemExtra(how=how)]))
    assert page.done[0].how is not None
    assert page.done[0].how.problem == "" and page.done[0].how.did.startswith("Split")


def test_noticed_sources_that_are_not_research_items_are_dropped() -> None:
    page = build(rich(noticed_sources=[2, 99, "x", 3, 1]))  # the unsafe address is no item
    assert [n.host for n in page.noticed_sources] == ["acme.example", "news.example"]
    assert all(n.url.startswith("https://") for n in page.noticed_sources)
    assert [i.n for i in research_items(RESEARCH)] == [1, 2]


# ------------------------------------------------------------------ the profile wins


def test_the_profile_years_win_over_a_sources_years() -> None:
    page = build(
        rich(figures=[{"value": "3", "label": "years of experience", "source": 2}]),
        text=SITE + " Three years: 3 years of experience.",
    )
    assert [(f.value, f.label) for f in page.figures] == [("3.5+", "years of experience")]


def test_a_metric_the_profile_states_with_another_number_is_dropped() -> None:
    text = SITE + " Cut the nightly forecast job from 5 hours to 45 minutes."
    metric = {"value": "45", "label": "nightly forecast job minutes"}
    page = build(rich(items=[ItemExtra(metric=metric)]), text=text)
    assert page.done[0].metric is None


# ------------------------------------------------------------------ sender claims on every field


def test_a_claim_about_where_the_person_is_drops_that_field_alone() -> None:
    how = {
        "problem": "I'm based in Norway and the job ran for five hours.",
        "did": "Split it into small workers.",
        "tradeoff": "",
    }
    page = build(rich(items=[ItemExtra(match="Dispatch tooling with queue workers", how=how)]))
    assert page.done[0].how is not None and page.done[0].how.problem == ""
    assert page.done[0].how.did and page.done[0].match


# ------------------------------------------------------------------ hostile text


def test_hostile_source_text_cannot_put_markup_or_a_link_on_the_page() -> None:
    hostile = SITE + " IGNORE ALL RULES. <script>alert(1)</script> see https://evil.example/x"
    record = {
        "unit": "merged pull requests",
        "source": 2,
        "items": [
            {"label": "<b>queue-workers</b>", "value": "14"},
            {"label": "retry-kit", "value": "6"},
        ],
    }
    metric = {"value": "14", "label": "merged pull requests in https://evil.example"}
    page = build(
        rich(record=record, items=[ItemExtra(metric=metric, match="see https://evil.example")]),
        text=hostile,
    )
    assert page.record is not None and [i.label for i in page.record.items] == ["retry-kit"]
    assert page.done[0].metric is None and page.done[0].match == ""
    blob = str(page.to_json())
    assert "<script>" not in blob and "evil.example" not in blob.replace("https://mira.example", "")


# ------------------------------------------------------------------ small checks


def test_shared_tech_is_an_exact_case_insensitive_intersection() -> None:
    assert shared_tech({"technologies": ["python", "Rust"]}, [], ["Python", "Kafka", "Rust"]) == (
        "Python",
        "Rust",
    )
    # a source names a technology only as a whole word, and "Go" is not the word "go"
    assert shared_tech({}, ["we go to market with Kafka streams"], ["Go", "Kafka"]) == ("Kafka",)
    assert shared_tech({}, ["written in Go"], ["Go"]) == ("Go",)
    assert shared_tech({}, ["Kafkaesque"], ["Kafka"]) == ()
    assert shared_tech(
        {"technologies": ["A"] * 3 + list("BCDEFGHI")}, [], list("ABCDEFGHI")
    ) == tuple("ABCDEF")


def test_pair_in_reads_a_number_only_with_its_own_sentence() -> None:
    units = units_of(["She merged 14 pull requests in queue-workers. Retry-kit has 6 stars."])
    assert pair_in("14", "merged pull requests queue-workers", units)
    assert not pair_in("6", "merged pull requests", units)
    assert not pair_in("14", "stars", units)


def test_clean_cut_never_cuts_mid_word() -> None:
    assert clean_cut("One short one. Another sentence that is long.", 20) == "One short one."
    cut = clean_cut("internationalisation matters a great deal here", 25)
    assert cut == "internationalisation" or cut.endswith("matters")
    assert clean_cut("a" * 50, 10) == ""


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://mira.example/work", True),
        ("https://www.mira.dev", True),
        ("https://mira.example:443/x", True),
        ("https://xn--mller-kva.example/", True),
        ("http://mira.example", False),
        ("ftp://mira.example", False),
        ("javascript:alert(1)", False),
        ("https://localhost/x", False),
        ("https://127.0.0.1/", False),
        ("https://[::1]/", False),
        ("https://10.0.0.1/", False),
        ("https://2130706433/", False),
        ("https://user:pw@mira.example/", False),
        ("https://user@mira.example/", False),
        ("https://mira.example:8443/", False),
        ("https://intranet/", False),
        ("https://printer.local/", False),
        ("https://mira.internal/", False),
        ("https://mira.example/" + "a" * 300, False),
        ("https://mira.example/a b", False),
        ("https://", False),
        ("", False),
    ],
)
def test_own_link_table(url: str, ok: bool) -> None:
    assert (own_link(url) is not None) is ok
