"""Buying signals over the API (GET /api/signals) and a seller's "why did the search add
nothing" answer (GET /api/runs/{id}/explanation). Every company is invented."""

from __future__ import annotations

# ruff: noqa: F811  (fixtures are imported from test_open_roles, then used by name)
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateVerdict
from outbound.services.runs import RunRequest, RunService
from tests.api.conftest import Api
from tests.api.test_open_roles import (  # noqa: F401
    FakeBoard,
    app,
    board,
    company,
    jo,
    seeker_ws,
    seller,
)


def day(ago: int) -> str:
    return (datetime.now(UTC) - timedelta(days=ago)).date().isoformat()


def seed(factory: UnitOfWorkFactory, ws: str) -> None:
    company(
        factory,
        ws,
        "acme.example",
        research={
            "news_items": [
                {
                    "date": day(3),
                    "headline": "Acme opens a Berlin office",
                    "url": "https://n.example/a",
                },
                {"date": "", "headline": "Acme hires a new CFO", "detail": "Announced on a call"},
            ],
            "triggers": [
                {"date": day(40), "headline": "Grid rules change", "matters": "Needs help"}
            ],
            "hooks": ["Runs a podcast"],
            "hiring": "Hiring five engineers",
            "tech": ["Postgres", "Kubernetes"],
        },
    )
    company(
        factory,
        ws,
        "zed.example",
        research={"news_items": [{"date": day(1), "headline": "Zed raises a seed round"}]},
    )
    company(factory, ws, "nothing.example")  # never researched
    company(factory, ws, "blank.example", research={"summary": "no signals"})


def test_flattened_newest_first_undated_last(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    seed(factory, ws)
    body = seller.get("/api/signals").json()
    dates = [i["date"] for i in body["items"]]
    dated = [d for d in dates if d]
    assert dates == sorted(dated, reverse=True) + [d for d in dates if not d]
    assert body["items"][0]["headline"] == "Zed raises a seed round"
    assert body["total"] == 8 and body["companies"] == 2
    assert body["by_kind"] == {"news": 3, "trigger": 1, "hiring": 1, "tech": 2, "hook": 1}
    first = body["items"][1]
    assert set(first) == {
        "company_id", "company_name", "domain", "kind", "headline", "detail", "matters",
        "url", "date", "seen",
    }  # fmt: skip
    assert first["url"] == "https://n.example/a"


def test_filters_and_paging(seller: Api, factory: UnitOfWorkFactory, ws: str) -> None:
    seed(factory, ws)
    only = seller.get("/api/signals", params={"kind": "tech"}).json()
    assert {i["kind"] for i in only["items"]} == {"tech"} and only["total"] == 2
    assert only["by_kind"]["news"] == 3  # counts ignore the kind filter
    by_company = seller.get("/api/signals", params={"q": "ZED"}).json()
    assert {i["domain"] for i in by_company["items"]} == {"zed.example"}
    recent = seller.get("/api/signals", params={"since_days": 7}).json()
    assert [i["headline"] for i in recent["items"]] == [
        "Zed raises a seed round",
        "Acme opens a Berlin office",
    ]  # undated and older are not "within"
    full = seller.get("/api/signals").json()
    page = seller.get("/api/signals", params={"limit": 2, "offset": 1}).json()
    assert page["items"] == full["items"][1:3] and page["total"] == full["total"]
    assert seller.get("/api/signals", params={"limit": 201}).status_code == 422
    assert seller.get("/api/signals", params={"kind": "other"}).status_code == 422


def test_a_bad_research_shape_is_skipped(seller: Api, factory: UnitOfWorkFactory, ws: str) -> None:
    company(
        factory,
        ws,
        "odd.example",
        research={
            "news_items": "x",
            "triggers": [1, {"headline": "Ok", "date": "soon"}],
            "hooks": 5,
            "hiring": 3,
            "tech": "Go",
        },
    )
    body = seller.get("/api/signals").json()
    assert sorted(i["headline"] for i in body["items"]) == ["Go", "Ok"]
    assert all(i["date"] == "" for i in body["items"])


def test_signals_need_a_signed_in_person(app: Any) -> None:
    assert TestClient(app).get("/api/signals").status_code in (401, 403)


# ------------------------------------------------------------------ why a search added nothing


def _run(factory: UnitOfWorkFactory, ws: str, verdicts: list[CandidateVerdict]) -> str:
    run = RunService(factory, ws).queue(RunRequest())
    with factory(ws) as uow:
        campaign = uow.campaigns.create(f"grid {run.id[-6:]}", ["CTO"])
        for n, verdict in enumerate(verdicts):
            uow.candidates.add(
                campaign_id=campaign.id, run_id=run.id, name=f"Gridco {n}", name_key=f"gridco {n}",
                domain=f"gridco{n}.example", sources=["exa"], screen_score=50, rank_score=50,
                verdict=verdict, reason="",
            )  # fmt: skip
        uow.commit()
    return run.id


def codes(body: dict[str, Any]) -> list[str]:
    return [r["code"] for r in body["reasons"]]


def test_nothing_found_points_at_region_and_sources(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    body = seller.get(f"/api/runs/{_run(factory, ws, [])}/explanation").json()
    assert body["looked_at"] == 0 and body["added"] == 0 and codes(body) == ["none_in_region"]


def test_mostly_rejected_says_too_narrow_and_all_known_says_contacted(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    rejected = CandidateVerdict.REJECTED
    body = seller.get(
        f"/api/runs/{_run(factory, ws, [rejected, rejected, CandidateVerdict.ALREADY_LEAD])}"
        "/explanation"
    ).json()
    assert codes(body) == ["too_narrow"] and body["left_out"]["not_a_fit"] == 2
    known = CandidateVerdict.ALREADY_LEAD
    body = seller.get(f"/api/runs/{_run(factory, ws, [known, known])}/explanation").json()
    assert codes(body) == ["all_contacted"] and body["reasons"][0]["count"] == 2


def test_a_search_that_added_something_has_no_reasons(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    run = _run(factory, ws, [CandidateVerdict.ACCEPTED, CandidateVerdict.REJECTED])
    body = seller.get(f"/api/runs/{run}/explanation").json()
    assert body["added"] == 1 and body["reasons"] == []


def test_a_job_seeker_gets_409_and_no_sign_in_is_refused(jo: Api, app: Any) -> None:
    assert jo.get("/api/runs/anything/explanation").status_code == 409
    assert TestClient(app).get("/api/runs/x/explanation").status_code in (401, 403)
