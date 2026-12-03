"""A person edits the proof page of one company over the API: add, remove, reorder, their own
links, their words kept over a rewrite, restore, editing while live or withdrawn, two tabs, who may
edit, and one company's page never touching another's. Every person and company is invented."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import EntityType, MembershipRole, PlatformRole, WorkspaceKind
from outbound.domain.proof_page import LIMITS
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.api.test_endpoints import seed_review
from tests.domain.test_proof_rich import PROFILE, build, rich
from tests.stages.fakes import FakeLlm

JO = "jo@jobs.example"
MEMBER = "bo@jobs.example"
STAFF = "boss@platform.example"
OLD_PAGE = {
    "person": "Mira Test",
    "headline": "Backend engineer",
    "company": "Acme",
    "noticed": "Your team moves jobs to queues.",
    "done": [{"title": "One", "text": "Moved a job to workers.", "source": None}],
    "facts": [{"key": "years", "text": "6 years of experience"}],
    "links": [{"label": "GitHub", "url": "https://github.com/mira-test"}],
    "facts_hidden": [],
}


@pytest.fixture
def app(engine: Engine, platform_engine: Engine, outbox: LogEmail, ws: str) -> FastAPI:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)  # the seller workspace's admin
    return built


@pytest.fixture
def seeker(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> Any:
    created = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)
    with factory(created.id) as uow:
        uow.own_workspace.set_sender_profile(PROFILE)
        uow.commit()
    return created


@pytest.fixture
def jo(app: FastAPI, seeker: Any) -> Api:
    add_user(app, JO, seeker.id, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker.id)


def page_for(
    factory: UnitOfWorkFactory,
    ws: str,
    domain: str = "acme.com",
    content: dict[str, Any] | None = None,
    token: str = "tok-" + "a" * 28,
) -> tuple[str, str]:
    """A company with a draft page and a note waiting for review; (company id, message id)."""
    company_id, message_id = seed_review(factory, ws, domain)
    with factory(ws) as uow:
        uow.proof_pages.save_draft(
            company_id, token, content or build(rich()).to_json(), actor="system"
        )
        uow.commit()
    return company_id, message_id


def url(company_id: str) -> str:
    return f"/api/companies/{company_id}/proof-page"


def events(factory: UnitOfWorkFactory, ws: str, company_id: str) -> list[Any]:
    with factory(ws) as uow:
        return list(uow.events.for_entities([(EntityType.COMPANY, company_id)]))


# ------------------------------------------------------------------ reading


def test_the_page_comes_with_every_part_the_limits_and_the_live_flag(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    body = jo.get(url(company_id)).json()
    content = body["content"]
    assert body["live"] is False and body["can_restore"] is False and body["warnings"] == []
    assert body["limits"] == LIMITS and body["limits"]["done"]["text"] == 200
    assert content["looking_for"] and content["ask"] and content["edited"] == []
    assert content["figures"][0]["value"] == "3.5+"
    assert content["done"][0]["source_kind"] == "write_up" and content["done"][0]["metric"]
    assert content["noticed_sources"][0]["text"] == "news.example · 2026-10-02"
    assert content["record"]["items"][0]["label"] == "queue-workers"


def test_the_choices_list_the_confirmed_achievements_cut_to_the_limits(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    body = jo.get(f"{url(company_id)}/choices").json()
    assert body["limits"] == LIMITS
    [first] = body["achievements"]
    assert first["n"] == 0 and 0 < len(first["title"]) <= 80 and 0 < len(first["text"]) <= 200


def test_a_page_stored_in_the_old_shape_loads_edits_and_publishes(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any, app: FastAPI
) -> None:
    company_id, message_id = page_for(factory, seeker.id, content=OLD_PAGE)
    body = jo.get(url(company_id)).json()
    assert body["content"]["figures"] == [] and body["content"]["record"] is None
    assert body["content"]["done"][0]["source_kind"] == "none"
    edited = jo.put(url(company_id), json={"ask": "Is a call possible?"})
    assert edited.status_code == 200 and edited.json()["content"]["ask"] == "Is a call possible?"
    via_review = jo.put(
        f"/api/review/{message_id}/page",
        json={
            "noticed": "Your team moves jobs to queues, daily.",
            "done": [{"index": 0, "title": "One", "text": "Moved it."}],
        },
    )
    assert via_review.status_code == 200, via_review.text
    with factory(seeker.id) as uow:
        assert uow.proof_pages.publish(company_id, actor="test")
        uow.commit()
    html = TestClient(app).get(f"/p/{seeker.slug}/tok-{'a' * 28}")
    assert html.status_code == 200 and "Moved it." in html.text


# ------------------------------------------------------------------ add, remove, reorder, empty


def test_add_remove_reorder_and_empty_over_http(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    [choice] = jo.get(f"{url(company_id)}/choices").json()["achievements"]
    answer = jo.put(
        url(company_id),
        json={
            "done": [
                {"index": 0, "title": "Kept", "text": "Kept text."},
                {"achievement": choice["n"]},
                {"title": "By hand", "text": "Wrote it myself."},
            ],
            "figures": [{"value": "9", "label": "services run"}],
            "shared_tech": ["Rust", "Python"],
            "open_roles": [],
            "record": None,
            "looking_for": "Staff engineer",
            "ask": "",
            "links": [{"url": "https://mira.example/writing", "detail": "Notes"}],
        },
    )
    assert answer.status_code == 200, answer.text
    content = answer.json()["content"]
    assert [d["title"] for d in content["done"]] == ["Kept", choice["title"], "By hand"]
    assert content["done"][0]["source"] is not None  # kept from the item it edits
    assert content["figures"] == [{"value": "9", "label": "services run"}]
    assert content["shared_tech"] == ["Rust", "Python"]
    assert content["open_roles"] == [] and content["record"] is None and content["ask"] == ""
    assert content["links"] == [
        {"label": "mira.example", "url": "https://mira.example/writing", "detail": "Notes"}
    ]
    assert set(content["edited"]) >= {
        "done",
        "figures",
        "shared_tech",
        "open_roles",
        "record",
        "ask",
        "links",
        "looking_for",
    }
    assert content["noticed"] and content["noticed_sources"]  # untouched parts stay
    reordered = jo.put(
        url(company_id),
        json={
            "done": [
                {"index": 2, "title": "By hand", "text": "Wrote it myself."},
                {"index": 0, "title": "Kept", "text": "Kept text."},
            ]
        },
    ).json()["content"]["done"]
    assert [d["title"] for d in reordered] == ["By hand", "Kept"]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"noticed": ""}, "noticed"),
        ({"noticed": "x" * 241}, "noticed"),
        ({"done": []}, "done"),
        ({"done": [{"title": "T", "text": "x" * 201}]}, "done[0].text"),
        ({"done": [{"title": "T", "text": "**bold**"}]}, "done[0].text"),
        ({"links": [{"url": "http://plain.example"}]}, "links[0].url"),
        ({"links": [{"url": "https://127.0.0.1/x"}]}, "links[0].url"),
        ({"links": [{"url": "https://user:pw@mira.example"}]}, "links[0].url"),
        ({"links": [{"url": "https://mira.example:8443"}]}, "links[0].url"),
        ({"links": [{"url": "javascript:alert(1)"}]}, "links[0].url"),
        ({"figures": [{"value": "1", "label": "a"}] * 3}, "figures"),
        ({"shared_tech": ["t"] * 7}, "shared_tech"),
        ({"record": {"unit": "u", "items": [{"label": "a", "value": "1"}] * 5}}, "record.items"),
        ({"facts_hidden": ["nonsense"]}, "facts_hidden"),
    ],
)
def test_a_refusal_is_a_422_that_names_the_field_and_changes_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any, body: dict[str, Any], field: str
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    before = jo.get(url(company_id)).json()
    answer = jo.put(url(company_id), json=body)
    assert answer.status_code == 422, answer.text
    assert answer.json()["field"] == field
    assert jo.get(url(company_id)).json() == before


def test_unknown_fields_and_wrong_types_are_refused(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    assert jo.put(url(company_id), json={"person": "Someone Else"}).status_code == 422
    assert jo.put(url(company_id), json={"company": "Other"}).status_code == 422
    assert jo.put(url(company_id), json={"done": "nope"}).status_code == 422


def test_a_claim_about_the_person_is_a_warning_and_is_saved(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    answer = jo.put(
        url(company_id), json={"noticed": "I'm based in Norway and your queues fit my work."}
    )
    assert answer.status_code == 200
    body = answer.json()
    assert [w["field"] for w in body["warnings"]] == ["noticed"] and body["warnings"][0]["text"]
    assert "Norway" in body["content"]["noticed"]
    assert jo.get(url(company_id)).json()["warnings"] == []  # only the edit's answer carries them


# ------------------------------------------------------------------ theirs wins; restore


def test_the_persons_edits_survive_a_rewrite_and_restore_brings_the_engines_page_back(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    engine_page = jo.get(url(company_id)).json()["content"]
    jo.put(
        url(company_id),
        json={
            "ask": "My own ask.",
            "figures": [],
            "done": [{"index": 0, "title": "Mine", "text": "My words."}],
        },
    )
    fresh = build(rich(), noticed="A fresh observation about your queue workers.").to_json()
    with factory(seeker.id) as uow:
        uow.proof_pages.save_draft(
            company_id, "tok-" + "b" * 28, fresh, actor="system"
        )  # a rewrite
        uow.commit()
    after = jo.get(url(company_id)).json()
    assert after["can_restore"] is True
    assert after["content"]["ask"] == "My own ask." and after["content"]["figures"] == []
    assert after["content"]["done"][0]["title"] == "Mine"
    assert after["content"]["noticed"] == "A fresh observation about your queue workers."
    restored = jo.put(url(company_id), json={"restore": True}).json()
    assert restored["content"]["edited"] == [] and restored["can_restore"] is True
    assert (
        restored["content"]["ask"] == fresh["ask"]
        and restored["content"]["done"][0]["title"] == "Nightly jobs"
    )
    assert engine_page["noticed"] != restored["content"]["noticed"]  # the NEW engine version


def test_restore_with_nothing_to_go_back_to_is_refused_plainly(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    answer = jo.put(url(company_id), json={"restore": True})
    assert answer.status_code == 422 and answer.json()["field"] == "restore"


# ------------------------------------------------------------------ live, withdrawn, two tabs


def test_editing_a_published_page_changes_it_at_once_and_writes_an_event(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any, app: FastAPI
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    with factory(seeker.id) as uow:
        uow.proof_pages.publish(company_id, actor="test")
        uow.commit()
    answer = jo.put(url(company_id), json={"ask": "Say hello, please."})
    assert answer.status_code == 200 and answer.json()["live"] is True
    html = TestClient(app).get(f"/p/{seeker.slug}/tok-{'a' * 28}").text
    assert "Say hello, please." in html
    [edit] = [e for e in events(factory, seeker.id, company_id) if e.type == "proof_page_edited"]
    assert edit.data["live"] is True and edit.data["parts"] == ["ask"]


def test_a_withdrawn_page_can_be_edited_but_stays_down(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any, app: FastAPI
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    with factory(seeker.id) as uow:
        uow.proof_pages.publish(company_id, actor="test")
        uow.commit()
    jo.post(f"{url(company_id)}/withdraw")
    answer = jo.put(url(company_id), json={"ask": "Edited while down."})
    assert answer.status_code == 200 and answer.json()["state"] == "withdrawn"
    assert answer.json()["live"] is False
    assert TestClient(app).get(f"/p/{seeker.slug}/tok-{'a' * 28}").status_code == 404


def test_a_second_tab_with_an_old_version_is_told_409(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    version = jo.get(url(company_id)).json()["row_version"]
    first = jo.put(url(company_id), json={"ask": "First tab.", "row_version": version})
    assert first.status_code == 200 and first.json()["row_version"] > version
    second = jo.put(url(company_id), json={"ask": "Second tab.", "row_version": version})
    assert second.status_code == 409
    assert jo.get(url(company_id)).json()["content"]["ask"] == "First tab."


# ------------------------------------------------------------------ who may edit


def test_a_member_may_edit_but_a_viewer_and_a_stranger_may_not(
    app: FastAPI, jo: Api, factory: UnitOfWorkFactory, seeker: Any, ws: str
) -> None:
    company_id, _ = page_for(factory, seeker.id)
    add_user(app, MEMBER, seeker.id, MembershipRole.MEMBER)
    assert (
        sign_in(app, MEMBER, seeker.id).put(url(company_id), json={"ask": "Member."}).status_code
        == 200
    )
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    viewer = sign_in(app, STAFF, seeker.id)
    assert viewer.get(url(company_id)).status_code == 200  # reads
    assert viewer.get(f"{url(company_id)}/choices").status_code == 200
    assert viewer.put(url(company_id), json={"ask": "Staff."}).status_code == 403
    assert (
        TestClient(app)
        .put(url(company_id), json={"ask": "x"}, headers={"X-Requested-With": "outbound"})
        .status_code
        == 401
    )
    assert jo.get(url(company_id)).json()["content"]["ask"] == "Member."


def test_another_workspace_gets_not_found(
    app: FastAPI, factory: UnitOfWorkFactory, seeker: Any, ws: str
) -> None:
    company_id, message_id = page_for(factory, seeker.id)
    seller = sign_in(app, ADMIN, ws)
    assert seller.put(url(company_id), json={"ask": "Mine now."}).status_code == 404
    assert seller.get(url(company_id)).status_code == 404
    assert seller.get(f"{url(company_id)}/choices").status_code == 404
    assert seller.put(f"/api/review/{message_id}/page", json={"ask": "x"}).status_code in (404, 409)


def test_a_company_with_no_page_is_not_found_for_an_edit(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, _ = seed_review(factory, seeker.id, "nopage.com")
    assert jo.put(url(company_id), json={"ask": "x"}).status_code == 404


# ------------------------------------------------------------------ one company only


def test_two_companies_pages_are_independent_and_the_profile_is_not_touched(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    first, _ = page_for(factory, seeker.id, "acme.com", token="tok-" + "a" * 28)
    second, _ = page_for(factory, seeker.id, "beta.com", token="tok-" + "c" * 28)
    jo.put(
        url(first),
        json={"ask": "Only for Acme.", "shared_tech": ["Rust"], "looking_for": "Only here"},
    )
    other = jo.get(url(second)).json()["content"]
    assert (
        other["ask"] != "Only for Acme."
        and other["shared_tech"] != ["Rust"]
        and other["edited"] == []
    )
    with factory(seeker.id) as uow:
        workspace = uow.workspace()
        assert (
            workspace is not None
            and workspace.sender_profile["roles_sought"] == PROFILE["roles_sought"]
        )
        assert "Only here" not in str(workspace.sender_profile)


def test_the_review_route_edits_the_same_page_and_names_warnings(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, message_id = page_for(factory, seeker.id)
    answer = jo.put(f"/api/review/{message_id}/page", json={"ask": "Via review.", "restore": False})
    assert answer.status_code == 200, answer.text
    page = answer.json()["proof_page"]
    assert page["content"]["ask"] == "Via review." and page["live"] is False
    assert jo.get(url(company_id)).json()["content"]["ask"] == "Via review."
