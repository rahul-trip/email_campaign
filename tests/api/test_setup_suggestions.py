# ruff: noqa: F811  (fixtures imported from test_candidate are used by name)
"""``GET /api/setup/suggestions``: every onboarding field with what to suggest, for job seekers
only, and it saves nothing. The person here is invented."""

from __future__ import annotations

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.enums import EntityType
from outbound.services.setup_draft import EVENT
from tests.api.conftest import Api
from tests.api.test_candidate import (  # noqa: F401  (fixtures: jo, app, ...)
    app,
    github,
    jo,
    search,
    seeker_ws,
)

CV = "Ana Quill\nBackend Engineer, Series A startup\nLeeds, UK\nSkills: Go, SQL\n"
REF = {"kind": "resume", "label": "cv.pdf"}
FOUND = {
    "sources": [{"kind": "resume", "label": "cv.pdf", "facts": 3}],
    "fields": {
        "signature_name": {
            "status": "single", "value": "Ana Quill",
            "sources": [{**REF, "quote": "Ana Quill"}],
        },
        "location": {
            "status": "single", "value": "Leeds, UK", "sources": [{**REF, "quote": "Leeds, UK"}]
        },
        "search:company_sizes": {
            "status": "single", "value": ["startup"],
            "sources": [{**REF, "quote": "Series A startup"}],
            "items": [{"value": "startup", "sources": [{**REF, "quote": "Series A startup"}]}],
        },
    },
}  # fmt: skip


def keep(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        uow.candidate_sources.save(
            Kind.RESUME, url=None, filename="cv.pdf", text=CV, facts={}, error=None, actor="t"
        )
        uow.events.append(
            EntityType.WORKSPACE, ws, EVENT, "test",
            {"draft": {"signature_name": "Ana Quill", "narrative": "Ana writes Go services."},
             "sources_signature": "", "findings": FOUND},
        )  # fmt: skip
        uow.commit()


def test_suggestions_are_204_until_drafted_then_cover_every_section(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    assert jo.get("/api/setup/suggestions").status_code == 204
    keep(factory, seeker_ws)
    body = jo.get("/api/setup/suggestions").json()
    assert [s["key"] for s in body["sections"]] == ["you", "work", "search"]
    fields = {f["key"]: f for s in body["sections"] for f in s["fields"]}
    assert fields["regions"]["suggestions"][0]["value"] == "United Kingdom"
    assert fields["company_sizes"]["suggestions"][0]["sources"][0]["quote"] == "Series A startup"
    assert fields["target_titles"]["suggestions"][0]["reason"]
    assert fields["notice_period"]["missing"] and fields["notice_period"]["quick_answers"]
    assert fields["signature_name"]["required"] and not fields["signature_name"]["missing"]
    assert body["drafted_at"] and "sources_signature" in body


def test_getting_suggestions_saves_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    keep(factory, seeker_ws)
    profile = jo.get("/api/settings/sender-profile").json()
    campaigns = jo.get("/api/settings/campaigns").json()
    assert jo.get("/api/setup/suggestions").status_code == 200
    assert jo.get("/api/settings/sender-profile").json() == profile
    assert jo.get("/api/settings/campaigns").json() == campaigns


def test_a_seller_has_no_suggestions(api: Api) -> None:
    assert api.get("/api/setup/suggestions").status_code == 404


def test_regions_for_a_typed_location_are_for_job_seekers_only(jo: Api, api: Api) -> None:
    body = jo.get("/api/setup/regions-for", params={"location": "  Pune,   India "}).json()
    assert body["location"] == "Pune, India"
    assert [s["value"] for s in body["suggestions"]] == ["India", "Remote"]
    assert body["suggestions"][0]["reason"] == "You live in Pune, India"
    unknown = jo.get("/api/setup/regions-for", params={"location": "Nowhereville"}).json()
    assert unknown["suggestions"] == []
    assert api.get("/api/setup/regions-for", params={"location": "Leeds"}).status_code == 404


def test_quick_answers_need_no_kept_draft(jo: Api) -> None:
    """The Settings profile page shows the chips with no draft kept (the suggestions are 204)."""
    assert jo.get("/api/setup/suggestions").status_code == 204
    body = jo.get("/api/setup/quick-answers").json()
    assert {"years", "kind", "avoid"} <= set(body["answers"])
    assert body["answers"]["years"] and body["answers"]["kind"] and body["answers"]["avoid"]
    assert body["track"] in ("engineering", "corporate")


def test_quick_answers_for_a_corporate_seeker_with_a_resume(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    cv = (
        "Asha Verma\nTotal Rewards Manager\nPune, India\n"
        "Skills: Compensation, Benefits, Payroll, Workday\n"
        "2015 - Present Hooli Systems\nRan the annual pay review.\n"
    )
    with factory(seeker_ws) as uow:
        uow.candidate_sources.save(
            Kind.RESUME, url=None, filename="cv.pdf", text=cv, facts={}, error=None, actor="t"
        )
        uow.commit()
    body = jo.get("/api/setup/quick-answers").json()
    assert body["track"] == "corporate"
    assert body["answers"]["years"] and body["answers"]["kind"] and body["answers"]["avoid"]


def test_a_seller_has_no_quick_answers(api: Api) -> None:
    assert api.get("/api/setup/quick-answers").status_code == 404
