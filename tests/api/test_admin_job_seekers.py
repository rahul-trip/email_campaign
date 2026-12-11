"""What the platform's staff do for job seekers (the admin audit, 2026-12): the purge empties a
customer's own words, staff take one public page down, a person can always take their own page
down, a returning person asks for the right kind of workspace, free services are told apart from
the language model, and the console's counts. Every person and company is invented."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from outbound.api.app import create_app
from outbound.api.deps import Services, ServicesFactory
from outbound.bootstrap import Container
from outbound.db.models import EventRow, ProviderCallRow
from outbound.domain.enums import CallOutcome, MembershipRole, PlatformRole, WorkspaceKind
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.admin import AdminService
from outbound.services.notices import NoticeService
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.api.test_admin import audited
from tests.api.test_public_proof_page import TOKEN, page_for, publish
from tests.domain.test_proof_rich import PROFILE
from tests.stages.fakes import FakeLlm

STAFF = "ops@platform.example"
SUPER = "super@platform.example"
JO = "jo@jobs.example"
PERSON = "back@jobs.example"


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


@pytest.fixture
def superadmin(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, SUPER, platform_role=PlatformRole.SUPERADMIN)
    return sign_in(app, SUPER)


@pytest.fixture
def seeker(app_and_services: tuple[FastAPI, Services]) -> Any:
    _, services = app_and_services
    c = services.container
    created = create_workspace(c.uow, c.platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)
    with c.uow(created.id) as uow:
        uow.own_workspace.set_sender_profile(PROFILE)
        uow.commit()
    return created


@pytest.fixture
def jo(app_and_services: tuple[FastAPI, Services], seeker: Any) -> Api:
    app, _ = app_and_services
    add_user(app, JO, seeker.id, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker.id)


@pytest.fixture
def many(container: Container, outbox: LogEmail, seeker: Any) -> FastAPI:
    """An app whose tenant routes serve any workspace (the other fixture's serve only ``ws``),
    with a job seeker, her page and a platform admin."""
    app = create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=outbox)
    add_user(app, JO, seeker.id, MembershipRole.ADMIN)
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return app


@pytest.fixture
def live_page(app_and_services: tuple[FastAPI, Services], seeker: Any) -> str:
    c = app_and_services[1].container
    company_id = page_for(c.uow, seeker.id)
    publish(c.uow, seeker.id, company_id)
    return company_id


def web(app: FastAPI) -> TestClient:
    return TestClient(app)


def down(client: Api, workspace_id: str, address: str) -> Any:
    return client.post(
        f"/api/admin/customers/{workspace_id}/pages/withdraw", json={"address": address}
    )


# ------------------------------------------------------------------ row 1: the purge


def test_a_purge_blanks_the_profile_and_settings_and_a_seekers_name(
    app_and_services: tuple[FastAPI, Services], staff: Api, seeker: Any, ws: str
) -> None:
    _, services = app_and_services
    c = services.container
    with c.platform() as p:
        before = p.workspaces.get(ws)
    assert before is not None and before.sender_profile and before.settings
    for workspace in (seeker.id, ws):
        done = staff.post(
            f"/api/admin/customers/{workspace}/delete",
            json={"confirm": staff.get(f"/api/admin/customers/{workspace}").json()["row"]["name"],
                  "now": True},
        )  # fmt: skip
        assert done.status_code == 200, done.text
    with c.platform() as p:
        gone_seeker, gone_seller = p.workspaces.get(seeker.id), p.workspaces.get(ws)
    assert gone_seeker is not None and gone_seller is not None
    for gone in (gone_seeker, gone_seller):
        assert gone.status.value == "deleted"
        assert gone.sender_profile == {} and gone.settings == {}
    # a job seeker's name and address are the person's own name: neutral and unique now
    assert gone_seeker.name == "Deleted workspace" and "jo" not in gone_seeker.slug
    assert gone_seeker.slug.startswith("deleted-") and gone_seeker.slug != gone_seller.slug
    assert gone_seller.name == before.name and gone_seller.slug == before.slug  # a company's stay
    # the audit log is append-only: its rows are still there, with the name they were written with
    created = audited(services, "workspace_created", seeker.id) + audited(
        services, "customer_created", seeker.id
    )
    assert all("Jo Jobs" in str(e["data"]) for e in created)
    assert audited(services, "customer_deleted", seeker.id)
    # the console still reads a deleted customer (empty settings are not an error)
    assert staff.get(f"/api/admin/customers/{seeker.id}").status_code == 200
    assert staff.get("/api/admin/customers").status_code == 200


# ------------------------------------------------------------------ row 2: take one page down


def test_staff_take_one_page_down_by_link_path_or_token_and_it_is_audited(
    app_and_services: tuple[FastAPI, Services], staff: Api, seeker: Any, live_page: str
) -> None:
    app, services = app_and_services
    assert web(app).get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200
    got = down(staff, seeker.id, f"https://outbound.example/p/{seeker.slug}/{TOKEN}?utm=x")
    assert got.status_code == 200, got.text
    assert got.json() == {"company_id": live_page, "company_name": "Acme", "state": "withdrawn"}
    assert TOKEN not in got.text
    assert web(app).get(f"/p/{seeker.slug}/{TOKEN}").status_code == 404
    rows = audited(services, "proof_page_taken_down", seeker.id)
    assert len(rows) == 1 and rows[0]["data"].get("company_id") == live_page
    assert TOKEN not in str(rows[0])
    with services.container.uow(seeker.id) as uow:
        events = list(uow.session.scalars(select(EventRow)))
    assert any(e.type == "proof_page_withdrawn" and e.actor == "staff" for e in events)
    assert all(TOKEN not in str(e.data) for e in events)
    # again, by the path and by the bare token: 200, unchanged, nothing more is recorded
    for address in (f"/p/{seeker.slug}/{TOKEN}", TOKEN, f"{TOKEN}/"):
        again = down(staff, seeker.id, address)
        assert again.status_code == 200 and again.json()["state"] == "withdrawn"
    assert len(audited(services, "proof_page_taken_down", seeker.id)) == 1


def test_a_take_down_names_what_is_wrong_in_plain_words(
    app_and_services: tuple[FastAPI, Services], staff: Api, seeker: Any, live_page: str, ws: str
) -> None:
    missing = down(staff, seeker.id, "https://outbound.example/p/jo/no-such-token")
    assert missing.status_code == 404 and missing.json()["code"] == "page_not_found"
    assert "no public page" in missing.json()["detail"]
    assert down(staff, seeker.id, "   ").status_code == 404  # nothing in it
    assert down(staff, "no-such-workspace", TOKEN).status_code == 404
    # a seller's workspace has no public pages at all
    seller = down(staff, ws, TOKEN)
    assert seller.status_code == 409 and seller.json()["code"] == "no_pages"
    # the page is still up: a token of THIS workspace is the only thing that takes one down
    other = create_workspace(
        app_and_services[1].container.uow,
        app_and_services[1].container.platform,
        "Ann Jobs",
        kind=WorkspaceKind.JOB_SEEKER,
    )
    assert down(staff, other.id, TOKEN).status_code == 404
    assert web(app_and_services[0]).get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200


def test_a_take_down_has_a_permission_walk(
    app_and_services: tuple[FastAPI, Services],
    staff: Api,
    superadmin: Api,
    jo: Api,
    seeker: Any,
    live_page: str,
    ws: str,
) -> None:
    app, _ = app_and_services
    seller = sign_in(app, ADMIN, ws)  # an admin of ANOTHER workspace
    anonymous = Api(TestClient(app))
    for client in (jo, seller):
        refused = client.post(
            f"/api/admin/customers/{seeker.id}/pages/withdraw", json={"address": TOKEN}
        )
        assert refused.status_code == 403
    assert anonymous.post(
        f"/api/admin/customers/{seeker.id}/pages/withdraw", json={"address": TOKEN}
    ).status_code in (401, 403)
    assert web(app).get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200  # nothing happened
    assert down(superadmin, seeker.id, TOKEN).status_code == 200  # staff of either kind may
    assert down(staff, seeker.id, TOKEN).status_code == 200  # repeat by the other: unchanged


@pytest.mark.parametrize("state", ["paused", "suspended", "access_ended"])
def test_a_take_down_works_when_the_workspace_is_closed_or_its_access_ended(
    app_and_services: tuple[FastAPI, Services],
    staff: Api,
    seeker: Any,
    live_page: str,
    state: str,
) -> None:
    _, services = app_and_services
    if state == "access_ended":
        with services.container.platform() as p:
            p.plans.set_access_until(seeker.id, datetime.now(UTC) - timedelta(days=2))
            p.commit()
    else:
        staff.patch(f"/api/admin/customers/{seeker.id}/status", json={"status": state})
    got = down(staff, seeker.id, TOKEN)
    assert got.status_code == 200 and got.json()["state"] == "withdrawn"
    with services.container.uow(seeker.id) as uow:
        page = uow.proof_pages.get(live_page)
    assert page is not None and page.state.value == "withdrawn"


# ------------------------------------------------------------------ row 3: own page, access ended


def test_a_person_may_take_their_own_page_down_after_access_ended_and_nothing_else(
    many: FastAPI, container: Container, seeker: Any, live_page: str
) -> None:
    app, jo = many, sign_in(many, JO, seeker.id)
    with container.platform() as p:
        p.plans.set_access_until(seeker.id, datetime.now(UTC) - timedelta(days=2))
        p.commit()
    # the rest of the workspace is read-only
    edit = jo.put(f"/api/companies/{live_page}/proof-page", json={"noticed": "x", "row_version": 1})
    assert edit.status_code == 403 and edit.json()["code"] == "access_ended"
    # ... but the person can always take a page down
    taken = jo.post(f"/api/companies/{live_page}/proof-page/withdraw")
    assert taken.status_code == 200 and taken.json()["live"] is False
    assert web(app).get(f"/p/{seeker.slug}/{TOKEN}").status_code == 404


# ------------------------------------------------------------------ row 4: the kind of a request


def lose_workspace(
    app: FastAPI, staff: Api, workspace_id: str, email: str, role: MembershipRole
) -> Api:
    add_user(app, email, workspace_id, role)
    name = staff.get(f"/api/admin/customers/{workspace_id}").json()["row"]["name"]
    staff.post(f"/api/admin/customers/{workspace_id}/delete", json={"confirm": name, "now": True})
    return sign_in(app, email)


def test_a_returning_job_seeker_is_suggested_the_kind_they_had_and_staff_choose(
    app_and_services: tuple[FastAPI, Services], staff: Api, seeker: Any
) -> None:
    app, _ = app_and_services
    person = lose_workspace(app, staff, seeker.id, PERSON, MembershipRole.ADMIN)
    asked = person.post("/api/me/workspace-request", json={"name": "Jo Again"})
    assert asked.status_code == 201 and asked.json()["kind"] is None
    listed = staff.get("/api/admin/workspace-requests").json()
    assert listed[0]["kind"] == "job_seeker"  # suggested from the deleted workspace
    made = staff.post(
        f"/api/admin/workspace-requests/{listed[0]['user_id']}/approve",
        json={"name": "Jo Again", "kind": "job_seeker"},
    )
    assert made.status_code == 201, made.text
    mine = person.get("/api/auth/me").json()["workspaces"]
    assert [(w["name"], w["kind"]) for w in mine] == [("Jo Again", "job_seeker")]


def test_a_request_keeps_the_kind_the_person_named(
    app_and_services: tuple[FastAPI, Services], staff: Api, ws: str
) -> None:
    app, _ = app_and_services
    person = lose_workspace(app, staff, ws, PERSON, MembershipRole.ADMIN)  # a seller's workspace
    asked = person.post(
        "/api/me/workspace-request", json={"name": "Me Myself", "kind": "job_seeker"}
    )
    assert asked.status_code == 201 and asked.json()["kind"] == "job_seeker"
    assert person.get("/api/me/workspace-request").json()["kind"] == "job_seeker"
    assert staff.get("/api/admin/workspace-requests").json()[0]["kind"] == "job_seeker"
    bad = person.post("/api/me/workspace-request", json={"name": "x", "kind": "wizard"})
    assert bad.status_code == 422


def test_a_request_from_someone_who_never_had_a_workspace_has_no_suggestion(
    app_and_services: tuple[FastAPI, Services], staff: Api
) -> None:
    app, _ = app_and_services
    add_user(app, PERSON)
    # a person with no workspace and no loss may not ask (the route needs a deleted one), so the
    # unit under test is the listing: no memberships at all
    assert (
        AdminService(
            app_and_services[1].container.platform,
            app_and_services[1].container.identity,
            app_and_services[1].container.uow,
        )._last_kind("no-such-user")
        is None
    )


# ------------------------------------------------------------------ rows 10 to 12: free services


def add_calls(services: Services, provider: str, error: str | None, count: int) -> None:
    with services.container.uow(services.workspace_id) as uow:
        for n in range(count):
            uow.session.add(
                ProviderCallRow(
                    workspace_id=services.workspace_id, provider=provider, operation="x",
                    request_hash=f"{provider[:3]}{n}".ljust(64, "0"),
                    outcome=CallOutcome.ERROR if error else CallOutcome.HIT,
                    response={"error": error} if error else {}, created_at=datetime.now(UTC),
                )
            )  # fmt: skip
        uow.commit()


def test_free_services_are_never_the_language_models_refusals_or_spend(
    app_and_services: tuple[FastAPI, Services], staff: Api, outbox: LogEmail
) -> None:
    _, services = app_and_services
    c = services.container
    for name in ("job_boards", "yc_directory", "techeu", "directory"):
        add_calls(services, name, "ProviderAuthError", 4)
    listing = staff.get("/api/admin/vendors").json()
    llm = next(v for v in listing["vendors"] if v["code"] == "llm")
    assert llm["key_refusals"] == 0
    admin = AdminService(c.platform, c.identity, c.uow)
    assert admin.key_refusals(datetime.now(UTC) - timedelta(days=1)) == {}
    notices = NoticeService(admin, c.identity, outbox, "https://app.example")
    assert notices.run()["staff"] == 0 and not outbox.sent
    # ... and their calls and failures are listed on their own
    free = {f["name"]: f for f in listing["free_services"]}
    assert set(free) == {
        "github",
        "job_boards",
        "yc_directory",
        "techeu",
        "hn_hiring",
        "hiring_boards",
        "directory",
        "gleif",
    }
    assert free["job_boards"]["calls_24h"] == 4 and free["job_boards"]["errors_24h"] == 4
    assert free["github"] == {"name": "github", "calls_24h": 0, "errors_24h": 0}


def test_a_refused_github_token_reaches_staff_once_a_day_but_a_busy_hour_does_not(
    app_and_services: tuple[FastAPI, Services], staff: Api, outbox: LogEmail
) -> None:
    _, services = app_and_services
    c = services.container
    add_calls(services, "github", "ProviderError", 5)  # the hourly limit: a plain ProviderError
    admin = AdminService(c.platform, c.identity, c.uow)
    notices = NoticeService(admin, c.identity, outbox, "https://app.example")
    assert admin.key_refusals(datetime.now(UTC) - timedelta(days=1)) == {}
    assert notices.run()["staff"] == 0
    add_calls(services, "github", "ProviderAuthError", 3)  # 401: the token is refused
    assert admin.key_refusals(datetime.now(UTC) - timedelta(days=1)) == {"github": 3}
    assert notices.run()["staff"] >= 1
    assert any("GitHub is refusing our token" in m.subject for m in outbox.sent)
    sent = len(outbox.sent)
    assert notices.run()["staff"] == 0 and len(outbox.sent) == sent  # once a day
    listing = staff.get("/api/admin/vendors").json()
    free = {f["name"]: f for f in listing["free_services"]}
    assert free["github"]["calls_24h"] == 8 and free["github"]["errors_24h"] == 8
    assert next(v for v in listing["vendors"] if v["code"] == "llm")["key_refusals"] == 0


# ------------------------------------------------------------------ rows 14 and 18: the counts


def test_progress_has_pages_live_for_job_seekers_and_the_next_step_for_both(
    staff: Api, seeker: Any, live_page: str, ws: str
) -> None:
    got = staff.get(f"/api/admin/customers/{seeker.id}/progress").json()
    assert got["pages_live"] == 1
    assert got["next_step"] and isinstance(got["next_step"], str)
    assert got["setup_done"] < got["setup_total"]
    seller = staff.get(f"/api/admin/customers/{ws}/progress").json()
    assert seller["pages_live"] is None and "next_step" in seller
    staff.post(f"/api/admin/customers/{seeker.id}/pages/withdraw", json={"address": TOKEN})
    assert staff.get(f"/api/admin/customers/{seeker.id}/progress").json()["pages_live"] == 0


def test_the_overview_counts_active_customers_by_kind(staff: Api, seeker: Any, ws: str) -> None:
    found = staff.get("/api/admin/overview").json()
    assert found["customers"] == 2 and (found["sellers"], found["job_seekers"]) == (1, 1)
    staff.patch(f"/api/admin/customers/{seeker.id}/status", json={"status": "paused"})
    found = staff.get("/api/admin/overview").json()
    assert (found["customers"], found["sellers"], found["job_seekers"]) == (1, 1, 0)


# ------------------------------------------------------------------ row 15: the invitation


def test_an_invitation_to_a_new_job_seekers_workspace_says_it_is_ready(
    app_and_services: tuple[FastAPI, Services], staff: Api, outbox: LogEmail
) -> None:
    app, _ = app_and_services
    made = staff.post(
        "/api/admin/customers",
        json={"name": "Priya Sharma", "admin_email": "priya@jobs.example", "kind": "job_seeker"},
    )
    assert made.status_code == 201, made.text
    mail = outbox.sent[-1]
    assert mail.subject == "Your Outbound workspace is ready"
    assert "Priya" not in mail.text and "invited" not in mail.text
    token = mail.text.split("/invite/")[1].split()[0]
    shown = Api(TestClient(app)).get(f"/api/auth/invitations/{token}").json()
    assert shown["workspace_kind"] == "job_seeker" and shown["first_person"] is True
    assert shown["workspace_name"] == "Priya Sharma"


def test_an_invitation_to_a_seller_or_to_a_team_keeps_its_words(
    app_and_services: tuple[FastAPI, Services], staff: Api, api: Api, outbox: LogEmail
) -> None:
    app, _ = app_and_services
    staff.post(
        "/api/admin/customers", json={"name": "Acme Ltd", "admin_email": "boss@acme.example"}
    )
    assert outbox.sent[-1].subject == "Your invitation to Acme Ltd on Outbound"
    token = outbox.sent[-1].text.split("/invite/")[1].split()[0]
    shown = Api(TestClient(app)).get(f"/api/auth/invitations/{token}").json()
    assert shown["workspace_kind"] == "seller" and shown["first_person"] is True
    # a later invitation into a workspace that has people is not the first person's
    invited = api.post("/api/team/invitations", json={"email": "new@customer.example"})
    assert invited.status_code == 201
    later = outbox.sent[-1].text.split("/invite/")[1].split()[0]
    got = Api(TestClient(app)).get(f"/api/auth/invitations/{later}").json()
    assert got["first_person"] is False
    assert outbox.sent[-1].subject.startswith("Your invitation to ")


def test_a_seekers_second_invitation_keeps_the_ordinary_words(
    app_and_services: tuple[FastAPI, Services], seeker: Any, jo: Api, outbox: LogEmail
) -> None:
    sent = jo.post("/api/team/invitations", json={"email": "friend@jobs.example"})
    assert sent.status_code in (200, 201), sent.text
    assert outbox.sent[-1].subject == "Your invitation to Jo Jobs on Outbound"


# ------------------------------------------------------------------ row 17: country rules on


def test_a_job_seeker_with_country_rules_on_still_sets_up_and_notes_do_not_fail_raw(
    many: FastAPI, seeker: Any
) -> None:
    staff, jo = sign_in(many, STAFF), sign_in(many, JO, seeker.id)
    on = staff.put(f"/api/admin/customers/{seeker.id}/country-rules", json={"choice": "on"})
    assert on.status_code == 200, on.text
    setup = jo.get("/api/setup")
    assert setup.status_code == 200
    items = {i["key"]: i for i in setup.json()["items"]}
    # still the job seeker's own list (no DNS or country-review item) ...
    assert "dns" not in items and "rules" not in items
    # ... plus the one thing a country footer would stop a note for, said in advance
    assert items["legal"]["status"] == "missing" and items["legal"]["title"] == "Postal address"
    done = staff.get(f"/api/admin/customers/{seeker.id}/progress").json()
    assert done["next_step"] and done["setup_total"] == len(items)
    # with the rules off again the item goes away
    staff.put(f"/api/admin/customers/{seeker.id}/country-rules", json={"choice": "off"})
    off = {i["key"] for i in jo.get("/api/setup").json()["items"]}
    assert "legal" not in off


def test_the_users_list_names_each_workspaces_kind(staff: Api, seeker: Any, jo: Api) -> None:
    mine = next(u for u in staff.get("/api/admin/users").json() if u["email"] == JO)
    assert mine["workspaces"] == ["Jo Jobs (admin)"] and mine["workspace_kinds"] == ["job_seeker"]
    admin = next(u for u in staff.get("/api/admin/users").json() if u["email"] == ADMIN)
    assert admin["workspace_kinds"] == ["seller"]
