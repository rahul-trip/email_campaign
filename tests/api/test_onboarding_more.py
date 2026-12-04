# ruff: noqa: F811  (fixtures imported from test_candidate are used by name)
"""Rest of the job-seeker onboarding review: links found in the résumé, the draft kept on the
server, why a search found nothing, and the fake world's hiring companies."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.domains import is_reserved
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.enums import CandidateVerdict, EntityType
from outbound.providers.ports import SourceQuery
from outbound.services.candidate import suggest_links
from outbound.services.runs import RunRequest, RunService
from outbound.services.setup_draft import EVENT
from tests.api.conftest import Api
from tests.api.test_candidate import (  # noqa: F401  (fixtures: jo, app, ...)  # noqa: F401
    SOURCES,
    app,
    github,
    jo,
    search,
    seeker_ws,
    upload,
)
from tests.services.sample_files import docx, docx_with_links, pdf_with_links
from tests.stages.world import World

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF = "application/pdf"
LINKS = [
    "https://github.com/acme-org/tool/commits/main",  # a repository: its owner is not the person
    "https://github.com/octocat",  # a bare account link: the one GitHub suggestion
    "https://www.linkedin.com/in/jo-test/",
    "https://jo-test.example/portfolio?utm=x",
    "https://medium.com/@jo",
    "https://twitter.com/jo",
    "https://docs.google.com/document/d/abc",
    "https://stackoverflow.com/users/1/jo",
    "https://jo-test.example/blog",  # the same site again
    "https://other-site.example",
    "https://third.example",
    "https://fourth.example",
]


def resume(links: list[str]) -> bytes:
    return docx_with_links(["Jo's résumé"], links)


def pairs(response: dict) -> list[tuple[str, str]]:  # type: ignore[type-arg]
    return [(x["kind"], x["url"]) for x in response["suggested_links"]]


# ------------------------------------------------------------------ F12 links in the résumé


def test_a_resume_with_links_suggests_github_linkedin_and_three_websites(jo: Api) -> None:
    body = upload(jo, "resume", resume(LINKS), "cv.docx").json()
    assert pairs(body) == [
        ("github", "https://github.com/octocat"),
        ("linkedin", "https://www.linkedin.com/in/jo-test"),
        ("website", "https://jo-test.example/portfolio"),
        ("website", "https://other-site.example"),
        ("website", "https://third.example"),
    ]
    assert body["suggested_links"][0]["label"] == "github.com/octocat"
    resume_row = next(s for s in body["sources"] if s["kind"] == "resume")
    assert "links" not in resume_row["facts"]  # the raw list is not part of the source's facts


def test_a_pdf_resume_suggests_its_links_too(jo: Api) -> None:
    pdf = pdf_with_links("Jo's résumé", ["https://github.com/octocat", "https://jo-test.example"])
    body = upload(jo, "resume", pdf, "cv.pdf", PDF).json()
    assert pairs(body) == [
        ("github", "https://github.com/octocat"),
        ("website", "https://jo-test.example"),
    ]


def test_what_is_already_a_source_is_not_suggested(jo: Api) -> None:
    upload(jo, "resume", resume(LINKS), "cv.docx")
    added = jo.put(f"{SOURCES}/github", json={"url": "octocat"}).json()
    assert ("github", "https://github.com/octocat") not in pairs(added)
    added = jo.put(
        f"{SOURCES}/linkedin", json={"url": "https://www.linkedin.com/in/jo-test"}
    ).json()
    assert [k for k, _ in pairs(added)] == ["website", "website", "website"]
    added = jo.put(f"{SOURCES}/website", json={"url": "jo-test.example"}).json()
    assert "https://jo-test.example/portfolio" not in [u for _, u in pairs(added)]


def test_no_links_no_suggestions_and_a_new_resume_replaces_them(jo: Api) -> None:
    assert upload(jo, "resume", resume(LINKS), "cv.docx").json()["suggested_links"]
    assert upload(jo, "resume", docx(["Jo, no links"]), "cv.docx").json()["suggested_links"] == []


def test_a_javascript_link_is_never_suggested(jo: Api) -> None:
    body = upload(
        jo, "resume", resume(["javascript:alert(1)", "mailto:jo@jobs.example"]), "cv.docx"
    )
    assert body.json()["suggested_links"] == []


def resume_source(links: list[str], text: str = "") -> CandidateSource:
    return CandidateSource(kind=Kind.RESUME, url=None, text=text, facts={"links": links})


def test_a_link_into_a_repository_is_never_suggested_as_a_github_account() -> None:
    links = ["https://github.com/acme-org/tool/commits/main", "https://github.com/acme-org/tool"]
    assert suggest_links([resume_source(links)]) == []
    found = suggest_links([resume_source([*links, "https://github.com/jane-dev"])])
    assert [(x.kind, x.url) for x in found] == [(Kind.GITHUB, "https://github.com/jane-dev")]


def test_course_certificate_and_vendor_sites_are_not_suggested_as_websites() -> None:
    links = [
        "https://www.coursera.org/account/accomplishments/verify/ABC",
        "https://credentials.databricks.com/1234",
        "https://www.credly.com/badges/xyz",
        "https://learn.microsoft.com/en-us/users/jane",
        "https://jane-dev.example",
    ]
    found = suggest_links([resume_source(links)])
    assert [x.url for x in found] == ["https://jane-dev.example"]


def test_a_site_named_in_the_resume_text_is_an_employer_and_is_not_suggested() -> None:
    text = "Jane Dev\nSenior engineer, Acmeworks (2021 to now). https://jane-dev.example"
    links = ["https://acmeworks.ai", "https://jane-dev.example"]
    found = suggest_links([resume_source(links, text)])
    assert [x.url for x in found] == [
        "https://jane-dev.example"
    ]  # its own address in the text is not a mention


def test_suggest_links_with_no_resume_is_empty() -> None:
    assert suggest_links([CandidateSource(kind=Kind.WEBSITE, url="https://jo-test.example")]) == []


# ------------------------------------------------------------------ B1 the draft kept on the server


def drafted(jo: Api) -> dict:  # type: ignore[type-arg]
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx(["Jo's résumé"]), "cv.docx")
    answer = jo.post("/api/setup/profile-draft")
    assert answer.status_code == 200 and answer.json()["drafted"] is True, answer.text
    return answer.json()  # type: ignore[no-any-return]


def test_the_latest_draft_is_kept_with_its_sources_signature(jo: Api) -> None:
    assert jo.get("/api/setup/profile-draft").status_code == 204  # none yet: empty, not an error
    first = drafted(jo)
    kept = jo.get("/api/setup/profile-draft")
    assert kept.status_code == 200
    body = kept.json()
    assert body["fields"] == first["fields"]
    assert body["drafted_at"]
    sources = jo.get(SOURCES).json()["sources"]
    expected = "|".join(sorted(f"{s['id']}:{s['read_at']}" for s in sources))
    assert body["sources_signature"] == expected


def test_a_draft_older_than_a_day_is_not_returned(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    drafted(jo)
    with factory(seeker_ws) as uow:
        uow.session.execute(
            text("UPDATE events SET created_at = :t WHERE type = :e"),
            {"t": utcnow() - timedelta(hours=25), "e": EVENT},
        )
        uow.commit()
    assert jo.get("/api/setup/profile-draft").status_code == 204


def test_a_seller_has_no_stored_draft(api: Api) -> None:
    refused = api.get("/api/setup/profile-draft")
    assert refused.status_code == 409 and refused.json()["code"] == "not_job_seeker"


# ------------------------------------------------------------------ F6 why a search found nothing


def test_a_run_says_how_many_companies_it_screened_and_why_the_rest_were_left_out(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    run = RunService(factory, seeker_ws).queue(RunRequest())
    verdicts = [
        CandidateVerdict.REJECTED, CandidateVerdict.REJECTED, CandidateVerdict.REJECTED,
        CandidateVerdict.ALREADY_LEAD, CandidateVerdict.UNRESOLVED,
        CandidateVerdict.OVER_LIMIT, CandidateVerdict.UNSCREENED, CandidateVerdict.ACCEPTED,
    ]  # fmt: skip
    with factory(seeker_ws) as uow:
        campaign = uow.campaigns.create("jobs", ["CTO"])
        for i, verdict in enumerate(verdicts):
            uow.candidates.add(
                campaign_id=campaign.id, run_id=run.id, name=f"Co {i}", name_key=f"co {i}",
                domain=f"co{i}.test", sources=["hn_hiring"], screen_score=50, rank_score=50,
                verdict=verdict, reason="x",
            )  # fmt: skip
        uow.commit()
    answer = jo.get(f"/api/runs/{run.id}/screening")
    assert answer.status_code == 200
    assert answer.json() == {
        "looked_at": 8,
        "left_out": {
            "not_a_fit": 3, "already_known": 1, "no_website": 1, "over_limit": 1, "not_judged": 1,
        },
    }  # fmt: skip
    assert jo.get("/api/runs/nope/screening").status_code == 404


def test_a_seller_gets_no_screening_and_the_run_answer_is_unchanged(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    run = RunService(factory, ws).queue(RunRequest())
    assert api.get(f"/api/runs/{run.id}/screening").status_code == 409
    assert "looked_at" not in api.get(f"/api/runs/{run.id}").json()


# ------------------------------------------------------------------ the fake world


def test_the_fake_world_names_hiring_companies_for_a_job_seeker_only() -> None:
    assert len(World().providers().company_sources) == 1  # off unless asked for
    world = World(hiring_companies=True)
    sources = {s.name: s for s in world.providers().company_sources}
    seeker = SourceQuery(hiring_only=True)
    for name in ("hn_hiring", "hiring_boards"):
        found = sources[name].find(seeker, limit=10)
        # invented, but not a reserved placeholder domain: discovery drops those as no website
        assert found and all(m.domain and not is_reserved(m.domain) for m in found)
        assert all(m.source == name for m in found)
        assert sources[name].find(SourceQuery(), limit=10) == []
    known = tuple(m.domain for m in sources["hn_hiring"].find(seeker, limit=10) if m.domain)
    assert (
        sources["hn_hiring"].find(SourceQuery(hiring_only=True, exclude_domains=known), limit=10)
        == []
    )
    assert sources["yc_directory"].find(seeker, limit=10) == []


# ------------------------------------------------------------------ what we found


REF = {"kind": "resume", "label": "cv.docx", "quote": "Engineer"}
FOUND = {
    "sources": [{"kind": "resume", "label": "cv.docx", "facts": 2}],
    "fields": {
        "signature_name": {
            "status": "single", "value": "Jo Test",
            "sources": [{"kind": "resume", "label": "cv.docx", "quote": "Jo Test"}],
        },
        "signature_title": {
            "status": "choose",
            "options": [
                {"value": "Engineer", "sources": [REF]},
                {"value": "Lead", "sources": [{**REF, "kind": "website", "label": "jo.example"}]},
            ],
        },
        "location": {"status": "missing"},
    },
}  # fmt: skip


def keep_findings(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        uow.events.append(
            EntityType.WORKSPACE, ws, EVENT, "test",
            {"draft": {"signature_name": "Jo Test", "narrative": "Jo builds."},
             "sources_signature": "", "findings": FOUND},
        )  # fmt: skip
        uow.commit()


def test_findings_are_204_until_drafted_then_listed_with_counts(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    assert jo.get("/api/setup/findings").status_code == 204
    keep_findings(factory, seeker_ws)
    body = jo.get("/api/setup/findings").json()
    rows = {r["key"]: r for r in body["fields"]}
    assert rows["signature_name"]["section"] == "you" and rows["signature_name"]["label"] == "Name"
    assert (
        rows["signature_title"]["status"] == "choose"
        and len(rows["signature_title"]["options"]) == 2
    )
    assert rows["signature_name"]["sources"][0]["quote"] == "Jo Test"
    assert body["counts"]["choose"] == 1 and body["counts"]["ready"] == 1
    assert body["counts"]["missing"] == len(body["fields"]) - 2
    assert body["sources"] == FOUND["sources"] and body["drafted_at"]


def test_fill_returns_the_form_values_and_saves_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    keep_findings(factory, seeker_ws)
    before = jo.get("/api/settings/sender-profile").json()
    filled = jo.post(
        "/api/setup/findings/fill",
        json={"choices": {"signature_title": 1}, "include": {"signature_name": False}},
    )
    assert filled.status_code == 200
    fields = filled.json()["fields"]
    assert fields["signature_title"] == "Lead" and "signature_name" not in fields
    assert fields["narrative"] == "Jo builds."
    assert jo.get("/api/settings/sender-profile").json() == before  # nothing saved or ticked
    assert (
        jo.post("/api/setup/findings/fill", json={"choices": {"signature_title": 9}}).status_code
        == 422
    )


def test_a_seller_has_no_findings(api: Api) -> None:
    assert api.get("/api/setup/findings").status_code == 404
    assert api.post("/api/setup/findings/fill", json={}).status_code == 404
