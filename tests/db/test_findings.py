# ruff: noqa: F811  (fixtures imported by name are used as arguments)
"""What we found: every profile fact with where it came from. A quote counts only if the source
really says it; two sources that disagree become options; GitHub facts are attributed to the
right account. Every person here is invented."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.errors import InvalidInput
from outbound.domain.findings import Origin, build_findings, quote_in
from tests.db.test_candidate_sources import (  # noqa: F401  (fixtures used by name)
    SEEKER_REPLY,
    SeekerLlm,
    drafts,
    seeker,
)

CV = (
    "Jo Bloggs\nSenior data engineer at Acmeworks for 7 years. Skills: Python, SQL. "
    "Lives in Leeds, UK."
)
SITE = "Jo Bloggs. Staff data engineer. I write about pipelines."


def add(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        uow.candidate_sources.save(
            Kind.RESUME, url=None, filename="cv.pdf", text=CV, facts={}, error=None, actor="t"
        )
        uow.candidate_sources.save(
            Kind.WEBSITE, url="https://www.jo-bloggs.example/about", filename=None, text=SITE,
            facts={}, error=None, actor="t",
        )  # fmt: skip
        for login, repos, lang in (("octocat", 2, "Python"), ("hubot", 1, "Go")):
            uow.candidate_sources.save(
                Kind.GITHUB, url=f"https://github.com/{login}", filename=None, text=None,
                facts={
                    "username": login, "public_repos": repos, "created_at": "2015-02-03T00:00:00Z",
                    "repos": [{"name": "r", "language": lang, "stars": 1}] * repos,
                },
                error=None, actor="t",
            )  # fmt: skip
        uow.commit()


def reply(candidates: dict[str, Any]) -> dict[str, Any]:
    return {**SEEKER_REPLY, "candidates": candidates}


def cand(value: Any, source: int, quote: str) -> dict[str, Any]:
    return {"value": value, "source": source, "quote": quote}


def draft(factory: UnitOfWorkFactory, ws: str, candidates: dict[str, Any]) -> Any:
    add(factory, ws)
    llm = SeekerLlm(replies={"seeker_profile": reply(candidates)})
    service = drafts(factory, ws, llm=llm)
    assert service.seeker_profile().drafted
    stored = service.latest_seeker_draft()
    assert stored is not None and stored.findings is not None
    return service, stored.findings["fields"]


def test_quotes_match_ignoring_case_and_spacing() -> None:
    assert quote_in("SENIOR   data\nengineer", CV)
    assert not quote_in("principal engineer", CV)
    assert not quote_in("", CV)


def test_provenance_is_kept_only_when_the_quote_is_in_the_source(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    _, fields = draft(
        factory, seeker,
        {
            "signature_title": [cand("Senior data engineer", 1, "senior data engineer at Acme")],
            "location": [cand("Leeds, UK", 1, "Lives in Leeds, UK")],
            "notice_period": [cand("1 month", 1, "one month notice")],  # invented quote
            "years": [cand("7", 9, "for 7 years")],  # a source that does not exist
        },
    )  # fmt: skip
    title = fields["signature_title"]
    assert title["status"] == "single" and title["value"] == "Senior data engineer"
    assert title["sources"] == [
        {"kind": "resume", "label": "cv.pdf", "quote": "senior data engineer at Acme"}
    ]
    assert fields["location"]["status"] == "single"
    assert fields["notice_period"] == {"status": "missing"}
    # a source that does not exist is dropped; code reads the résumé's own "7 years" instead
    assert fields["years"]["value"] == 7
    assert fields["years"]["sources"] == [{"kind": "resume", "label": "cv.pdf", "quote": "7 years"}]
    assert fields["overlap_hours"] == {"status": "missing"}


def test_two_sources_that_disagree_become_options_and_that_agree_are_agreed(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    _, fields = draft(
        factory, seeker,
        {
            "signature_title": [
                cand("Senior data engineer", 1, "Senior data engineer"),
                cand("Staff data engineer", 2, "Staff data engineer"),
            ],
            "signature_name": [
                cand("Jo Bloggs", 1, "Jo Bloggs"),
                cand("jo bloggs", 2, "Jo Bloggs"),
            ],
        },
    )  # fmt: skip
    choose = fields["signature_title"]
    assert choose["status"] == "choose" and "value" not in choose
    assert [o["value"] for o in choose["options"]] == [
        "Senior data engineer",
        "Staff data engineer",
    ]
    assert choose["options"][1]["sources"][0]["label"] == "jo-bloggs.example"
    assert fields["signature_name"]["status"] == "agrees"
    assert len(fields["signature_name"]["sources"]) == 2


def test_github_facts_are_attributed_to_the_right_login(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    _, fields = draft(factory, seeker, {})
    assert fields["github:octocat"]["sources"][0]["label"] == "octocat"
    assert "2 public repositories" in fields["github:octocat"]["value"]
    assert "since 2015" in fields["github:octocat"]["value"]
    assert fields["github:hubot"]["value"].endswith("mostly Go")
    tech = fields["technologies"]
    assert tech["value"] == ["Python", "Go"]
    assert {(s["kind"], s["label"]) for s in tech["sources"]} == {
        ("github", "octocat"), ("github", "hubot"),
    }  # fmt: skip
    links = fields["contact_info"]["value"]
    assert "https://github.com/octocat" in links and "jo-bloggs.example" in links


def test_a_location_the_source_does_not_state_is_dropped(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    _, fields = draft(
        factory, seeker, {"location": [cand("Paris, France", 1, "Senior data engineer at Acme")]}
    )
    assert fields["location"] == {"status": "missing"}


def profile_of(factory: UnitOfWorkFactory, ws: str) -> dict[str, Any]:
    with factory(ws) as uow:
        workspace = uow.workspace()
        assert workspace is not None
        return dict(workspace.sender_profile)


def test_fill_follows_the_choices_and_saves_nothing(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, _ = draft(
        factory, seeker,
        {
            "signature_title": [
                cand("Senior data engineer", 1, "Senior data engineer"),
                cand("Staff data engineer", 2, "Staff data engineer"),
            ],
            "location": [cand("Leeds, UK", 1, "Leeds, UK")],
            "years": [cand("7", 1, "for 7 years")],
        },
    )  # fmt: skip
    before = profile_of(factory, seeker)
    by_index = service.fill_from_findings({"signature_title": 1}, {})
    assert by_index is not None
    assert by_index["signature_title"] == "Staff data engineer"
    assert by_index["location"] == "Leeds, UK" and by_index["years"] == 7
    assert by_index["narrative"]  # the drafted prose is kept as drafted
    by_value = service.fill_from_findings({"signature_title": "My own title"}, {"location": False})
    assert by_value is not None
    assert by_value["signature_title"] == "My own title" and "location" not in by_value
    first = service.fill_from_findings({}, {})
    assert first is not None and first["signature_title"] == "Senior data engineer"
    assert "notice_period" not in first  # missing: left out, never filled with a guess
    with pytest.raises(InvalidInput):
        service.fill_from_findings({"signature_title": 5}, {})
    after = profile_of(factory, seeker)
    assert after == before


def test_counts_and_sources_facts() -> None:
    origins = [Origin(1, "resume", "cv.pdf", CV)]
    built = build_findings({"signature_name": [cand("Jo Bloggs", 1, "Jo Bloggs")]}, origins)
    assert built["sources"] == [
        {"kind": "resume", "label": "cv.pdf", "facts": 2}
    ]  # name, and years read by code
    assert built["fields"]["contact_info"] == {"status": "missing"}


def test_the_drafted_value_is_the_first_option_even_when_more_sources_give_another() -> None:
    origins = [
        Origin(1, "resume", "cv.pdf", "Associate Manager at Acmeworks. I build agent products."),
        Origin(2, "linkedin", "LinkedIn", "Associate Manager, Acmeworks"),
    ]
    candidates = {
        "signature_title": [
            cand("AI engineer building agent products", 1, "I build agent products"),
            cand("Associate Manager", 1, "Associate Manager at Acmeworks"),
            cand("Associate Manager", 2, "Associate Manager, Acmeworks"),
        ]
    }
    plain = build_findings(candidates, origins)["fields"]["signature_title"]
    assert plain["options"][0]["value"] == "Associate Manager"  # two sources say it
    preferred = build_findings(
        candidates, origins, prefer={"signature_title": "AI engineer building agent products"}
    )["fields"]["signature_title"]
    assert preferred["status"] == "choose"
    assert [o["value"] for o in preferred["options"]] == [
        "AI engineer building agent products",
        "Associate Manager",
    ]


def test_the_e2e_fake_draft_gives_candidates_that_stand_in_their_sources() -> None:
    from outbound.prompts.setup import seeker_profile_user_prompt
    from tests.stages.world import seeker_profile_found

    cv = "Name: Ana Example\nHeadline: Data Engineer\nSkills: Python, SQL"
    site = "ana.example builds grid forecasting software."
    user = seeker_profile_user_prompt([("Résumé (cv.pdf)", cv), ("Website (ana.example)", site)])
    reply = seeker_profile_found(user)
    origins = [Origin(1, "resume", "cv.pdf", cv), Origin(2, "website", "ana.example", site)]
    fields = build_findings(reply["candidates"], origins)["fields"]
    assert fields["signature_name"]["value"] == "Ana Example"
    assert [o["value"] for o in fields["signature_title"]["options"]] == [
        "Data Engineer",
        "Backend engineer",
    ]
    assert fields["technologies"]["value"] == ["Python", "SQL"]
    assert fields["location"]["status"] == "missing"


RESUME_5_ROLES = (
    "Ana Quill\nSenior GenAI Developer - Northwind Labs 2022-Present\n"
    "Data Engineer - Contoso Data 2019-2022\nETL Developer - Fabrikam 2017-2019\n"
    "Sr. GenAI Developer - Northwind Labs\nBI Analyst - Tailspin 2015-2017\n"
    "Support Engineer - Wingtip 2014-2015\nLives in Leeds, UK."
)


def _titles(titles: list[str], text: str, prefer: str | None = None) -> list[str]:
    origins = [Origin(1, "resume", "cv.pdf", text)]
    candidates = {"signature_title": [cand(t, 1, t) for t in titles]}
    prefer_map = {"signature_title": prefer} if prefer else None
    field = build_findings(candidates, origins, prefer=prefer_map, year=2024)["fields"]
    options = field["signature_title"]["options"]
    return [o["value"] for o in options]


def test_the_headline_offers_the_drafted_one_the_current_title_and_one_more_never_past_jobs() -> (
    None
):
    text = RESUME_5_ROLES + "\nGenAI architect building LLM platforms."
    drafted = "GenAI architect building LLM platforms"
    shown = _titles(
        [
            drafted,
            "Senior GenAI Developer - Northwind Labs",
            "Sr. GenAI Developer - Northwind Labs",
            "Data Engineer - Contoso Data",
            "ETL Developer - Fabrikam",
            "BI Analyst - Tailspin",
            "Support Engineer - Wingtip",
        ],
        text,
        prefer=drafted,
    )
    assert len(shown) == 3
    assert shown[0] == drafted
    assert shown[1] == "Senior GenAI Developer - Northwind Labs"  # "Sr." is the same title
    assert "Sr. GenAI Developer - Northwind Labs" not in shown


def test_titles_that_differ_only_in_abbreviation_case_or_company_are_one_option() -> None:
    text = (
        "Ana Quill\nSenior Data Engineer at Northwind\nSr Data Engineer, Contoso\n"
        "senior data engineer - Contoso\nSr. Data Engineer\nPlatform Lead"
    )
    shown = _titles(["Sr. Data Engineer", "senior data engineer - Contoso", "Platform Lead"], text)
    assert len(shown) == 2


def test_other_scalars_offer_at_most_three_options() -> None:
    cities = ["Leeds", "York", "Hull", "Bath", "Derby"]
    text = ", ".join(cities)
    origins = [Origin(1, "resume", "cv.pdf", text)]
    candidates = {"location": [cand(c, 1, c) for c in cities]}
    field = build_findings(candidates, origins)["fields"]["location"]
    assert len(field["options"]) == 3


def test_years_the_model_missed_are_read_from_the_resume_with_its_own_words() -> None:
    for text, years, words in (
        ("Ana Quill\nData engineer with 8+ years of experience.", 8, "8+ years"),
        ("Ana Quill\nEngineer, Northwind 2015-2020\nEngineer, Contoso 2020-2024", 9, "2015-2020"),
    ):
        origins = [Origin(1, "resume", "cv.pdf", text)]
        for asked in ({}, {"years": [cand(12, 1, "twelve years")]}):  # none, or a bad quote
            field = build_findings(asked, origins, year=2026)["fields"]["years"]
            assert field["status"] == "single" and field["value"] == years
            [ref] = field["sources"]
            assert ref["kind"] == "resume" and ref["quote"] == words
            assert quote_in(ref["quote"], text)


def test_years_stay_missing_when_the_resume_gives_none() -> None:
    origins = [Origin(1, "resume", "cv.pdf", "Ana Quill\nData engineer at Northwind.")]
    assert build_findings({}, origins, year=2026)["fields"]["years"] == {"status": "missing"}
