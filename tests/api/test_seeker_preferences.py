"""A job seeker's search wishes are saved without confirming the profile, confirming needs only
what it always needed (two sources), and no search starts before the profile is confirmed."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.enums import EntityType, MembershipRole, WorkspaceKind
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.stages.fakes import FakeLlm

JO = "jo@jobs.example"
MEMBER = "member@jobs.example"
PATH = "/api/settings/seeker-preferences"
UNCONFIRMED = "Confirm your profile first: every note is written from it."


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def app(engine: Any, platform_engine: Any, outbox: LogEmail, ws: str) -> FastAPI:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)
    return built


@pytest.fixture
def jo(app: FastAPI, seeker_ws: str) -> Api:
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker_ws)


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


def two_sources(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        for kind in (Kind.RESUME, Kind.WEBSITE):
            uow.candidate_sources.save(
                kind, url="https://jo.example/me", filename="cv.pdf", text="Backend work",
                facts={}, error=None, actor="test",
            )  # fmt: skip
        uow.commit()


def profile(factory: UnitOfWorkFactory, ws: str) -> dict[str, Any]:
    with factory(ws) as uow:
        workspace = uow.workspace()
        assert workspace is not None
        return dict(workspace.sender_profile)


def test_saving_preferences_leaves_an_unconfirmed_profile_unconfirmed(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    got = jo.patch(
        PATH,
        json={
            "roles_sought": ["Backend Engineer", "Platform Engineer"],
            "notice_period": "1 month",
            "overlap_hours": "4 hours with UK time",
            "geographic_focus": "Europe, remote",
        },
    )
    assert got.status_code == 200, got.text
    assert got.json()["roles_sought"] == ["Backend Engineer", "Platform Engineer"]
    saved = profile(factory, seeker_ws)
    assert saved["notice_period"] == "1 month"
    assert saved["geographic_focus"] == "Europe, remote"
    assert "reviewed_at" not in saved  # no sources yet, and nothing was confirmed


def test_saving_preferences_keeps_a_confirmed_profile_as_confirmed_as_it_was(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    two_sources(factory, seeker_ws)
    confirmed = jo.put("/api/settings/sender-profile", json={"mission": "I build backends"})
    assert confirmed.status_code == 200, confirmed.text
    stamp = confirmed.json()["reviewed_at"]
    assert stamp
    got = jo.patch(PATH, json={"notice_period": "2 weeks"})
    assert got.status_code == 200, got.text
    saved = profile(factory, seeker_ws)
    assert saved["reviewed_at"] == stamp
    assert saved["mission"] == "I build backends"
    assert saved["notice_period"] == "2 weeks"


def test_a_save_records_the_field_names_only(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    jo.patch(PATH, json={"notice_period": "secret-looking value"})
    with factory(seeker_ws) as uow:
        events = {e.type: e.data for e in uow.events.for_entity(EntityType.WORKSPACE, seeker_ws)}
    assert events["seeker_preferences_saved"] == {"fields": ["notice_period"]}


def test_a_seller_is_refused(seller: Api) -> None:
    got = seller.patch(PATH, json={"notice_period": "1 month"})
    assert got.status_code == 409
    assert "job-seeker" in got.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"roles_sought": [f"role {i}" for i in range(11)]},
        {"roles_sought": ["x" * 121]},
        {"notice_period": "x" * 81},
        {"overlap_hours": "x" * 81},
        {"geographic_focus": "x" * 501},
        {"years": 5},
        {"reviewed_at": "2020-01-01"},
        {"mission": "not a preference"},
    ],
)
def test_bad_values_and_other_fields_are_refused(jo: Api, body: dict[str, Any]) -> None:
    assert jo.patch(PATH, json=body).status_code == 422


def test_a_member_cannot_save_preferences(app: FastAPI, jo: Api, seeker_ws: str) -> None:
    add_user(app, MEMBER, seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, seeker_ws)
    assert member.patch(PATH, json={"notice_period": "1 month"}).status_code == 403


def test_confirming_needs_only_two_sources_and_none_of_the_moved_fields(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    two_sources(factory, seeker_ws)
    # The "You" and "Your work" parts only: no roles, notice, overlap, goal or "More" fields.
    got = jo.put(
        "/api/settings/sender-profile",
        json={
            "signature_name": "Jo Invented",
            "signature_title": "Backend engineer",
            "years": 7,
            "location": "Lisbon",
            "narrative": "I build and run backend systems.",
            "technologies": ["Python"],
        },
    )
    assert got.status_code == 200, got.text
    assert got.json()["reviewed_at"]


def test_an_unconfirmed_seeker_cannot_start_a_search(jo: Api, seeker_ws: str) -> None:
    got = jo.post("/api/runs", json={"mode": "manual"})
    assert got.status_code == 409
    assert got.json()["detail"] == UNCONFIRMED
    assert jo.get("/api/runs").json() == []


def test_a_confirmed_seeker_can_start_a_search(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    two_sources(factory, seeker_ws)
    assert jo.put("/api/settings/sender-profile", json={"mission": "x"}).status_code == 200
    assert jo.post("/api/runs", json={"mode": "manual"}).status_code == 202


def test_a_seller_starts_a_search_as_before(seller: Api) -> None:
    assert seller.post("/api/runs", json={"mode": "manual"}).status_code == 202


def test_the_server_keeps_the_track_and_never_shows_it(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    def stored() -> dict[str, Any]:
        with factory(seeker_ws) as uow:
            workspace = uow.workspace()
            assert workspace is not None
            return dict(workspace.sender_profile)

    saved = jo.patch(PATH, json={"roles_sought": ["Total Rewards Manager"]})
    assert saved.status_code == 200 and "track" not in saved.json()
    assert (stored()["track"], stored()["family"]) == ("corporate", "hr_total_rewards")
    shown = jo.get("/api/settings/sender-profile").json()
    assert not {"track", "family", "track_locked"} & set(shown)
    # The client may not set it, and what staff set is kept.
    assert jo.patch(PATH, json={"track": "engineering"}).status_code == 422
    with factory(seeker_ws) as uow:
        uow.own_workspace.set_sender_profile({**stored(), "track_locked": True})
        uow.commit()
    assert jo.patch(PATH, json={"roles_sought": ["Backend Engineer"]}).status_code == 200
    assert stored()["track"] == "corporate"
