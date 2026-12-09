"""The routes the new web app needs: a rule-out from a lead, archive with undo, and the counts
beside the list's filters. Each with its permission and its tenant isolation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.brief import MAX_ITEMS, Brief
from outbound.domain.enums import (
    CandidateVerdict,
    CompanySource,
    CompanyStatus,
    HoldReason,
    MembershipRole,
    PlatformRole,
)
from tests.api.conftest import ADMIN, Api, add_user, sign_in

C = CompanyStatus
MEMBER = "member@customer.example"
STAFF = "staff@platform.example"
BRIEF = {"summary": "UK solar installers", "disqualifiers": ["Recruiters"]}


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def api(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


def campaign(factory: UnitOfWorkFactory, ws: str, brief: dict[str, Any] | None = BRIEF) -> str:
    with factory(ws) as uow:
        made = uow.campaigns.create("Solar", ["Founder"])
        if brief:
            uow.campaigns.update(made.id, {"icp_brief": Brief.from_json(brief).to_json()})
        uow.commit()
        return str(made.id)


def lead(
    factory: UnitOfWorkFactory,
    ws: str,
    domain: str = "acme.com",
    *path: CompanyStatus,
    campaign_id: str | None = None,
    source: CompanySource = CompanySource.MANUAL,
    fit: int | None = None,
    roles: int | None = None,
    hold: HoldReason | None = None,
) -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=source, campaign_id=campaign_id)
        version = company.row_version
        changes = {"fit_score": fit, "matching_roles": roles}
        changes = {k: v for k, v in changes.items() if v is not None}
        if changes:
            version = uow.companies.update_fields(
                company.id, changes, actor="system", expected_version=version
            ).row_version
        for step in path:
            version = uow.companies.transition(
                company.id,
                step,
                expected_version=version,
                hold_reason=hold if step is C.HELD else None,
            ).row_version
        uow.commit()
        return str(company.id)


def disqualifiers(factory: UnitOfWorkFactory, ws: str, campaign_id: str) -> list[str]:
    with factory(ws) as uow:
        return list(Brief.from_json(uow.campaigns.get(campaign_id).icp_brief).disqualifiers)


# ------------------------------------------------------------------ not a fit


def test_a_rule_out_is_added_to_the_leads_brief_and_can_be_undone(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign_id = campaign(factory, ws)
    company_id = lead(factory, ws, campaign_id=campaign_id)
    with factory(ws) as uow:
        uow.candidates.add(
            campaign_id=campaign_id, run_id=None, name="Waiting",
            name_key="waiting", domain="waiting.com",
            sources=["yc"], source_urls=[], verdict=CandidateVerdict.OVER_LIMIT,
        )  # fmt: skip
        uow.commit()

    path = f"/api/companies/{company_id}/rule-out"
    added = api.post(path, json={"reason": "  Sells   to  consumers "})
    assert added.status_code == 200, added.text
    assert added.json() == {
        "campaign_id": campaign_id,
        "rule_out": "Sells to consumers",
        "disqualifiers": ["Recruiters", "Sells to consumers"],
    }
    assert disqualifiers(factory, ws, campaign_id) == ["Recruiters", "Sells to consumers"]
    lead_now = api.get(f"/api/companies/{company_id}").json()["company"]
    assert lead_now["status"] == "new"
    with factory(ws) as uow:  # judged against the old brief, as with any change to it
        assert uow.candidates.unscreened(campaign_id, 10) == []

    again = api.post(path, json={"reason": "sells TO consumers"})
    assert again.status_code == 409 and again.json()["code"] == "rule_out_duplicate"
    assert "already a rule-out" in again.json()["detail"]

    undone = api.post(f"{path}/undo", json={"text": "SELLS to consumers"})
    assert undone.status_code == 200, undone.text
    assert undone.json()["disqualifiers"] == ["Recruiters"]
    assert disqualifiers(factory, ws, campaign_id) == ["Recruiters"]
    gone = api.post(f"{path}/undo", json={"text": "Sells to consumers"})
    assert gone.status_code == 409 and gone.json()["code"] == "rule_out_not_found"


def test_a_rule_out_keeps_the_briefs_limits(api: Api, factory: UnitOfWorkFactory, ws: str) -> None:
    full = {**BRIEF, "disqualifiers": [f"rule {i}" for i in range(MAX_ITEMS)]}
    campaign_id = campaign(factory, ws, full)
    path = f"/api/companies/{lead(factory, ws, campaign_id=campaign_id)}/rule-out"
    for reason in ("x" * 121, "   "):
        refused = api.post(path, json={"reason": reason})
        assert refused.status_code == 422 and refused.json()["code"] == "invalid_request"
    refused = api.post(path, json={"reason": "one more"})
    assert refused.status_code == 409 and refused.json()["code"] == "rule_out_full"
    assert len(disqualifiers(factory, ws, campaign_id)) == MAX_ITEMS


def test_a_rule_out_needs_a_campaign_with_a_brief(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    loose = lead(factory, ws, "loose.com")
    refused = api.post(f"/api/companies/{loose}/rule-out", json={"reason": "no"})
    assert refused.status_code == 409 and refused.json()["code"] == "rule_out_no_campaign"

    bare = lead(factory, ws, "bare.com", campaign_id=campaign(factory, ws, None))
    refused = api.post(f"/api/companies/{bare}/rule-out", json={"reason": "no"})
    assert refused.status_code == 409 and refused.json()["code"] == "rule_out_no_brief"


def test_rule_outs_are_for_members_of_the_workspace_only(
    app: FastAPI, factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    theirs_campaign = campaign(factory, other_ws)
    theirs = lead(factory, other_ws, campaign_id=theirs_campaign)
    mine = lead(factory, ws, campaign_id=campaign(factory, ws))
    add_user(app, MEMBER, ws, role=MembershipRole.MEMBER)
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    member, staff = sign_in(app, MEMBER, ws), sign_in(app, STAFF, ws)

    for path, body in (("rule-out", {"reason": "no"}), ("rule-out/undo", {"text": "Recruiters"})):
        assert member.post(f"/api/companies/{theirs}/{path}", json=body).status_code == 404
        assert staff.post(f"/api/companies/{mine}/{path}", json=body).status_code == 403
        assert member.post(f"/api/companies/{mine}/{path}", json=body).status_code == 200
    assert disqualifiers(factory, other_ws, theirs_campaign) == ["Recruiters"]


# ------------------------------------------------------------------ archive


def test_archive_and_restore_through_the_routes(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    acme = lead(factory, ws, "acme.com")
    lead(factory, ws, "beta.io")
    before = api.get(f"/api/companies/{acme}").json()["company"]
    assert "archived_at" not in before

    done = api.post("/api/companies/archive", json={"company_ids": [acme, "nope"]})
    assert done.status_code == 200, done.text
    assert done.json() == {"changed": 1, "skipped": 1}
    listed = api.get("/api/companies").json()
    assert [c["domain"] for c in listed["items"]] == ["beta.io"] and listed["total"] == 1
    [row] = api.get("/api/companies?archived=true").json()["items"]
    assert row["id"] == acme and row["archived_at"]
    assert api.get(f"/api/companies/{acme}").json()["company"]["archived_at"]
    assert api.get("/api/status").status_code == 200

    undone = api.post("/api/companies/unarchive", json={"company_ids": [acme]})
    assert undone.json() == {"changed": 1, "skipped": 0}
    after = api.get(f"/api/companies/{acme}").json()["company"]
    unchanged = set(before) - {"row_version", "updated_at"}
    assert {k: after[k] for k in unchanged} == {k: before[k] for k in unchanged}
    assert "archived_at" not in after
    kinds = [e["type"] for e in api.get(f"/api/companies/{acme}/timeline").json()]
    assert kinds[-2:] == ["archived", "unarchived"]


def test_archive_limits_permission_and_isolation(
    app: FastAPI, factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    mine = lead(factory, ws)
    theirs = lead(factory, other_ws)
    add_user(app, MEMBER, ws, role=MembershipRole.MEMBER)
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    member, staff = sign_in(app, MEMBER, ws), sign_in(app, STAFF, ws)
    for path in ("/api/companies/archive", "/api/companies/unarchive"):
        assert member.post(path, json={"company_ids": []}).status_code == 422
        assert member.post(path, json={"company_ids": ["x"] * 201}).status_code == 422
        assert staff.post(path, json={"company_ids": [mine]}).status_code == 403
    done = member.post("/api/companies/archive", json={"company_ids": [mine, theirs]})
    assert done.json() == {"changed": 1, "skipped": 1}
    with factory(other_ws) as uow:
        assert uow.companies.get(theirs).archived_at is None


# ------------------------------------------------------------------ counts beside the filters


def seed_mix(factory: UnitOfWorkFactory, ws: str) -> None:
    found = CompanySource.DISCOVERY
    lead(factory, ws, "new.com", fit=None)
    lead(factory, ws, "hot.com", fit=90, source=found, roles=2)
    lead(factory, ws, "warm.com", fit=72, roles=0)
    lead(factory, ws, "cold.com", C.RESEARCHED, C.DISQUALIFIED, fit=20, source=found)
    lead(
        factory, ws, "held.com", C.RESEARCHED, C.HELD,
        fit=80, hold=HoldReason.COUNTRY_UNKNOWN, roles=1,
    )  # fmt: skip
    done = (C.RESEARCHED, C.QUALIFIED, C.CONTACTS_FOUND, C.EMAIL_READY, C.COPY_READY)
    lead(factory, ws, "ready.com", *done, fit=76, source=found)


EXTRAS = {
    "hot": "hot=true",
    "min_fit_70": "min_fit=70",
    "source_discovery": "source=discovery",
    "matching_roles": "matching_roles=true",
}


@pytest.mark.parametrize(
    "chosen",
    [
        {},
        {"hot": "false"},
        {"min_fit": "75", "source": "discovery"},
        {"bucket": "decision", "matching_roles": "true"},
        {"q": "o", "status": "new"},
    ],
)
def test_each_count_is_what_the_list_would_give(
    api: Api, factory: UnitOfWorkFactory, ws: str, other_ws: str, chosen: dict[str, str]
) -> None:
    seed_mix(factory, ws)
    seed_mix(factory, other_ws)  # never counted
    gone = lead(factory, ws, "gone.com", fit=99, source=CompanySource.DISCOVERY, roles=3)
    api.post("/api/companies/archive", json={"company_ids": [gone]})

    def total(params: dict[str, str]) -> int:
        answer = api.get("/api/companies", params=params)
        assert answer.status_code == 200, answer.text
        return int(answer.json()["total"])

    answer = api.get("/api/companies/counts", params=chosen)
    assert answer.status_code == 200, answer.text
    counts = answer.json()
    assert counts["total"] == total(chosen)
    for name, extra in EXTRAS.items():
        key, value = extra.split("=")
        assert counts[name] == total({**chosen, key: value}), name
    for bucket in ("working", "decision", "ready", "done", "screened_out"):
        assert counts["buckets"][bucket] == total({**chosen, "bucket": bucket}), bucket


def test_counts_of_everything_and_of_the_archive(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    empty = api.get("/api/companies/counts").json()
    assert empty["total"] == 0 and set(empty["buckets"].values()) == {0}
    seed_mix(factory, ws)
    counts = api.get("/api/companies/counts").json()
    assert (counts["total"], counts["hot"], counts["min_fit_70"]) == (6, 3, 4)
    assert (counts["source_discovery"], counts["matching_roles"]) == (3, 2)
    assert sum(counts["buckets"].values()) == 6
    assert api.get("/api/companies/counts?archived=true").json()["total"] == 0


def test_a_superadmin_may_read_the_counts(app: FastAPI, ws: str) -> None:
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    assert sign_in(app, STAFF, ws).get("/api/companies/counts").status_code == 200


def test_added_within_days_filters_the_list_and_the_counts(
    api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    from datetime import timedelta

    from outbound.db.models import CompanyRow
    from outbound.db.types import utcnow

    fresh = lead(factory, ws, "fresh.example")
    week = lead(factory, ws, "week.example")
    old = lead(factory, ws, "old.example")
    with factory(ws) as uow:
        for company_id, days in ((week, 5), (old, 40)):
            row = uow.session.get(CompanyRow, company_id)
            assert row is not None
            row.created_at = utcnow() - timedelta(days=days)
        uow.commit()

    def ids(days: int) -> set[str]:
        body = api.get("/api/companies", params={"added_days": days}).json()
        return {i["id"] for i in body["items"]}

    assert ids(1) == {fresh}
    assert ids(7) == {fresh, week}
    assert ids(30) == {fresh, week}
    assert ids(60) == {fresh, week, old}
    assert api.get("/api/companies/counts", params={"added_days": 7}).json()["total"] == 2
    assert api.get("/api/companies", params={"added_days": 0}).status_code == 422
    assert api.get("/api/companies", params={"added_days": 999}).status_code == 422


def test_added_within_days_never_shows_another_workspaces_companies(
    api: Api, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    from outbound.services.workspaces import create_workspace

    lead(factory, ws, "mine.example")
    other = create_workspace(factory, platform, "Other").id
    lead(factory, other, "theirs.example")
    items = api.get("/api/companies", params={"added_days": 7}).json()["items"]
    assert [i["domain"] for i in items] == ["mine.example"]
