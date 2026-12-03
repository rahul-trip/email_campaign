"""The job seeker's sources over the API (phase 6j): four routes, a seller refused, the
permissions, the profile's limits, the setup list, and one person's sources never shown to
another. No test reaches GitHub or a website: the code host and the search are fakes."""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from outbound import pipeline
from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.repositories.candidate_sources import CandidateSourceRepository
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CandidateSourceKind,
    MembershipRole,
    PlatformRole,
    WorkspaceKind,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.providers.ports import CodeProfile, CodeRepo
from outbound.services.admin import AdminService
from outbound.services.documents import UNREADABLE
from outbound.services.settings import NEEDS_SOURCES, TEMPLATE_FIELDS
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, HEADERS, PASSWORD, Api, add_user, sign_in
from tests.db.test_candidate_sources import SeekerLlm
from tests.services.sample_files import docx, docx_with_xml, docx_xml
from tests.stages.fakes import FakeSearch

JO = "jo@jobs.example"
BO = "bo@jobs.example"
STAFF = "staff@platform.example"
SUPER = "boss@platform.example"
MARK = "MARKER-api-7f3a"
RESUME_TEXT = f"{MARK} Jo's résumé"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF = "application/pdf"
SOURCES = "/api/candidate/sources"
PROFILE = "/api/settings/sender-profile"
ORDER = ["sources", "profile", "campaign", "mailbox", "leads", "signature"]


class FakeCodeHost:
    """GitHub stand-in, shared by every test in this file."""

    name = "github"

    def __init__(self) -> None:
        self.profiles: dict[str, CodeProfile | None] = {
            "octocat": CodeProfile(
                username="octocat",
                created_at="2011-01-25T18:44:36Z",
                public_repos=1,
                bio="Builds tools.",
                blog="",
                repos=(
                    CodeRepo(name="grid", language="Python", url="https://github.com/octocat/grid"),
                ),
            )
        }
        self.calls: list[str] = []

    def profile(self, username: str) -> CodeProfile | None:
        self.calls.append(username)
        return self.profiles.get(username.lower())


@pytest.fixture(autouse=True)
def github(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeCodeHost]:
    """No test in this file can reach GitHub: the workspace's code host is this fake, and the
    real client is refused if anything asks for it."""
    hub = FakeCodeHost()

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("a test reached the real GitHub client")

    monkeypatch.setattr(pipeline, "code_host", lambda settings: hub)
    monkeypatch.setattr(pipeline, "build_code_host", refuse)
    yield hub


@pytest.fixture
def search() -> FakeSearch:
    return FakeSearch(pages={"https://example.com": f"{MARK} Jo's portfolio"})


@pytest.fixture
def app(
    engine: Engine, platform_engine: Engine, search: FakeSearch, outbox: LogEmail, ws: str
) -> FastAPI:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    factory = ServicesFactory(container, search=search, writer=SeekerLlm())
    built = create_app(factory, web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)  # the seller workspace's admin
    return built


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def jo(app: FastAPI, seeker_ws: str) -> Api:
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker_ws)


def kinds_in(response: httpx.Response) -> list[str]:
    return [s["kind"] for s in response.json()["sources"]]


def rows(factory: UnitOfWorkFactory, ws: str) -> list[str]:
    with factory(ws) as uow:
        return [str(r[0]) for r in uow.session.execute(
            text("SELECT kind FROM candidate_sources WHERE workspace_id = :ws"), {"ws": ws}
        ).all()]  # fmt: skip


def upload(client: Api, kind: str, data: bytes, name: str, mime: str = DOCX) -> httpx.Response:
    response: httpx.Response = client.post(
        f"{SOURCES}/{kind}/upload", files={"file": (name, data, mime)}
    )
    return response


# ------------------------------------------------------------------ a seller is refused


def test_every_route_answers_409_in_a_seller_workspace(api: Api) -> None:
    refused = [
        api.get(SOURCES),
        api.put(f"{SOURCES}/website", json={"url": "example.com"}),
        upload(api, "resume", docx(["Jo"]), "cv.docx"),
        api.delete(f"{SOURCES}/github"),
    ]
    assert [r.status_code for r in refused] == [409, 409, 409, 409]
    assert all(r.json()["code"] == "not_job_seeker" for r in refused)


def test_a_sellers_upload_saves_nothing_and_is_not_even_read(
    api: Api, factory: UnitOfWorkFactory, services: Any
) -> None:
    refused = upload(api, "resume", docx([RESUME_TEXT]), "cv.docx")
    assert refused.status_code == 409
    assert rows(factory, services.workspace_id) == []


# ------------------------------------------------------------------ a job seeker's sources


def test_a_website_and_a_resume_make_two_sources_and_a_ready_profile(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    set_site = jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    assert set_site.status_code == 200, set_site.text
    sent = upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    assert sent.status_code == 200, sent.text

    listed = jo.get(SOURCES)
    assert listed.status_code == 200
    body = listed.json()
    assert kinds_in(listed) == ["resume", "website"]
    assert (body["counted"], body["needed"], body["ready"]) == (2, 2, True)
    by_kind = {s["kind"]: s for s in body["sources"]}
    assert by_kind["website"]["url"] == "https://example.com"
    assert by_kind["resume"]["filename"] == "cv.docx"
    assert by_kind["resume"]["characters"] == len(RESUME_TEXT)
    assert by_kind["resume"]["counted"] is True
    assert sorted(rows(factory, seeker_ws)) == ["resume", "website"]


def test_no_answer_holds_what_was_read_from_a_source(jo: Api) -> None:
    answers = [
        jo.put(f"{SOURCES}/website", json={"url": "example.com"}),
        upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx"),
        jo.get(SOURCES),
        jo.delete(f"{SOURCES}/resume"),
        jo.get(SOURCES),
    ]
    assert all(a.status_code == 200 for a in answers)
    assert all(MARK not in a.text for a in answers)


def test_deleting_one_source_leaves_the_profile_not_ready(jo: Api) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    removed = jo.delete(f"{SOURCES}/resume")
    assert removed.status_code == 200
    body = removed.json()
    assert kinds_in(removed) == ["website"]
    assert (body["counted"], body["ready"]) == (1, False)


def test_a_github_profile_is_read_and_its_facts_are_returned(jo: Api, github: FakeCodeHost) -> None:
    saved = jo.put(f"{SOURCES}/github", json={"url": "@OctoCat"})
    assert saved.status_code == 200, saved.text
    row = next(s for s in saved.json()["sources"] if s["kind"] == "github")
    assert row["url"] == "https://github.com/OctoCat"  # the link keeps the case it was typed in
    assert row["facts"]["username"] == "octocat"
    assert row["facts"]["repos"][0]["name"] == "grid"
    assert github.calls == ["OctoCat"]


# ------------------------------------------------------------------ what is refused


def test_only_a_resume_or_a_linkedin_export_is_uploaded(jo: Api) -> None:
    assert upload(jo, "website", docx(["x"]), "cv.docx").status_code == 422
    assert upload(jo, "github", docx(["x"]), "cv.docx").status_code == 422


def test_a_resume_is_not_set_by_a_link(jo: Api) -> None:
    assert jo.put(f"{SOURCES}/resume", json={"url": "example.com"}).status_code == 422


@pytest.mark.parametrize("method", ["put", "delete"])
def test_an_unknown_kind_is_refused(jo: Api, method: str) -> None:
    if method == "put":
        assert jo.put(f"{SOURCES}/passport", json={"url": "example.com"}).status_code == 422
    else:
        assert jo.delete(f"{SOURCES}/passport").status_code == 422


def test_an_unknown_kind_is_refused_for_an_upload(jo: Api) -> None:
    assert upload(jo, "passport", docx(["x"]), "cv.docx").status_code == 422


# ------------------------------------------------------------------ the profile


def test_saving_the_profile_with_one_source_is_refused_with_the_sentence(jo: Api) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    refused = jo.put(PROFILE, json={"company_name": "Jo Bloggs"})
    assert refused.status_code == 422
    assert refused.json()["detail"] == NEEDS_SOURCES


def test_saving_the_profile_with_two_sources_confirms_it_and_keeps_the_four_new_fields(
    jo: Api,
) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    fields = {
        "years": 7,
        "notice_period": "One month",
        "overlap_hours": "Mornings in London time",
        "roles_sought": ["Data engineer", "Analytics lead"],
    }
    saved = jo.put(PROFILE, json={"company_name": "Jo Bloggs", **fields})
    assert saved.status_code == 200, saved.text
    assert saved.json()["reviewed_at"]
    for key, value in fields.items():
        assert saved.json()[key] == value
    again = jo.get(PROFILE).json()
    assert {k: again[k] for k in fields} == fields


@pytest.mark.parametrize(
    "body",
    [
        {"years": -1},
        {"years": 61},
        {"notice_period": "x" * 201},
        {"roles_sought": [f"role {n}" for n in range(11)]},
    ],
    ids=["years_minus_one", "years_sixty_one", "notice_201", "roles_11"],
)
def test_the_profile_limits_are_enforced(jo: Api, body: dict[str, Any]) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    assert jo.put(PROFILE, json=body).status_code == 422


def test_a_seller_cannot_save_the_four_new_fields_and_nothing_is_saved(
    api: Api, services: Any
) -> None:
    before = api.get(PROFILE).json()
    for field in ("years", "notice_period", "overlap_hours", "roles_sought"):
        value: Any = [] if field == "roles_sought" else (1 if field == "years" else "x")
        assert api.put(PROFILE, json={field: value}).status_code == 422
    assert api.get(PROFILE).json() == before
    assert not {"years", "notice_period", "overlap_hours", "roles_sought"} & set(before)


def test_a_seller_profile_save_template_and_draft_work_as_before(api: Api) -> None:
    saved = api.put(PROFILE, json={"company_name": "Acme Ltd"})
    assert saved.status_code == 200 and saved.json()["company_name"] == "Acme Ltd"

    template = api.get(f"{PROFILE}/template")
    assert template.status_code == 200
    assert list(template.json()) == list(TEMPLATE_FIELDS)
    assert list(template.json()) == [
        "legal_name", "company_name", "domain", "postal_address", "registration_details",
        "contact_info", "signature_name", "signature_title", "greeting", "industry", "mission",
        "narrative", "geographic_focus", "value_propositions", "technologies",
        "target_verticals", "case_studies", "outreach_goal", "style_examples",
    ]  # fmt: skip

    drafted = api.post("/api/setup/profile-draft", json={"website": "globex-sensors.com"})
    assert drafted.status_code == 200
    assert (
        drafted.json()["drafted"] is False and drafted.json()["reason"] == "no_search"
    )  # as before
    assert api.post("/api/setup/profile-draft").status_code == 422  # a seller's body is required


# ------------------------------------------------------------------ the setup list


def test_a_job_seekers_setup_list_has_its_own_items_in_order(jo: Api) -> None:
    assert jo.put(f"{SOURCES}/website", json={"url": "example.com"}).status_code == 200
    listed = jo.get("/api/setup").json()["items"]
    assert [i["key"] for i in listed] == ORDER
    assert {i["key"]: i["status"] for i in listed}["sources"] == "missing"

    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    listed = jo.get("/api/setup").json()["items"]
    assert {i["key"]: i["status"] for i in listed}["sources"] == "ok"


def test_a_sellers_setup_list_has_no_sources_item(api: Api) -> None:
    keys = [i["key"] for i in api.get("/api/setup").json()["items"]]
    assert "sources" not in keys and "profile" in keys


# ------------------------------------------------------------------ permissions


def test_a_member_may_read_but_not_change_the_sources(app: FastAPI, seeker_ws: str) -> None:
    add_user(app, "member@jobs.example", seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, "member@jobs.example", seeker_ws)
    assert member.get(SOURCES).status_code == 200
    assert member.put(f"{SOURCES}/website", json={"url": "example.com"}).status_code == 403
    assert upload(member, "resume", docx(["x"]), "cv.docx").status_code == 403
    assert member.delete(f"{SOURCES}/resume").status_code == 403


def test_a_superadmin_views_the_sources_read_only(app: FastAPI, seeker_ws: str, jo: Api) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    add_user(app, SUPER, platform_role=PlatformRole.SUPERADMIN)
    viewer = sign_in(app, SUPER, seeker_ws)
    assert kinds_in(viewer.get(SOURCES)) == ["website"]
    assert viewer.put(f"{SOURCES}/github", json={"url": "octocat"}).status_code == 403
    assert upload(viewer, "resume", docx(["x"]), "cv.docx").status_code == 403
    assert viewer.delete(f"{SOURCES}/website").status_code == 403
    assert kinds_in(jo.get(SOURCES)) == ["website"]


def test_someone_signed_out_is_told_to_sign_in(app: FastAPI) -> None:
    anonymous = TestClient(app)
    assert anonymous.get(SOURCES).status_code == 401
    assert (
        anonymous.put(
            f"{SOURCES}/website", json={"url": "example.com"}, headers=HEADERS
        ).status_code
        == 401
    )
    assert anonymous.delete(f"{SOURCES}/website", headers=HEADERS).status_code == 401


# ---------------------------------------------- one person's sources are not another's


def test_another_persons_sources_are_never_shown_and_never_changed(
    app: FastAPI,
    seeker_ws: str,
    jo: Api,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    bo_ws = create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    add_user(app, BO, bo_ws, MembershipRole.ADMIN)
    bo = sign_in(app, BO, bo_ws)
    assert kinds_in(bo.get(SOURCES)) == []

    # Bo signs in to their own workspace but names Jo's in the header.
    intruder = sign_in(app, BO)
    intruder.client.headers["X-Workspace-Id"] = seeker_ws
    answers = [
        intruder.get(SOURCES),
        intruder.put(f"{SOURCES}/github", json={"url": "octocat"}),
        upload(intruder, "resume", docx(["x"]), "cv.docx"),
        intruder.delete(f"{SOURCES}/website"),
    ]
    assert [a.status_code for a in answers] == [403, 403, 403, 403]
    assert kinds_in(jo.get(SOURCES)) == ["website"]
    assert rows(factory, seeker_ws) == ["website"]


# ------------------------------------------------------------------ bad files


def test_a_resume_over_5_mb_is_refused_with_the_size_and_saves_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    too_big = b"%PDF-" + b"0" * (5 * 1024 * 1024 + 1 - 5)
    assert len(too_big) == 5 * 1024 * 1024 + 1
    refused = upload(jo, "resume", too_big, "cv.pdf", PDF)
    assert refused.status_code == 422
    assert refused.json()["detail"] == "The file is larger than 5 MB."
    assert rows(factory, seeker_ws) == []


def test_a_file_of_exactly_5_mb_gets_past_the_size_check_to_be_judged_as_a_file(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    at_limit = b"%PDF-" + b"0" * (5 * 1024 * 1024 - 5)
    refused = upload(jo, "resume", at_limit, "cv.pdf", PDF)
    assert refused.status_code == 422
    assert "5 MB" not in refused.json()["detail"]  # unreadable, not too big
    assert rows(factory, seeker_ws) == []


def test_a_docx_bomb_is_refused_over_the_api_and_saves_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    bomb = docx_with_xml(docx_xml("x", pad_to=30 * 1024 * 1024))
    assert len(bomb) < 5 * 1024 * 1024
    refused = upload(jo, "resume", bomb, "cv.docx")
    assert refused.status_code == 422
    assert refused.json()["detail"] == UNREADABLE
    assert rows(factory, seeker_ws) == []


def test_a_file_that_is_not_a_document_is_refused_over_the_api(jo: Api) -> None:
    refused = upload(jo, "resume", b"MZ\x90\x00 an executable", "cv.docx", DOCX)
    assert refused.status_code == 422
    assert refused.json()["detail"] == "Upload a PDF or a Word (.docx) file."


def test_a_sellers_garbage_upload_is_a_409_not_a_422_because_nothing_is_parsed(api: Api) -> None:
    refused = upload(
        api, "resume", b"MZ\x90\x00 an executable", "cv.exe", "application/x-msdownload"
    )
    assert refused.status_code == 409
    assert refused.json()["code"] == "not_job_seeker"


def test_an_upload_with_no_file_part_is_refused(jo: Api) -> None:
    assert jo.post(f"{SOURCES}/resume/upload").status_code == 422


# ------------------------------------------------------------------ two at once


def signed_in_without_reraise(app: FastAPI, email: str, workspace_id: str) -> TestClient:
    """A client that answers a 500 as a 500 instead of raising it into the test."""
    client = TestClient(app, raise_server_exceptions=False)
    login = client.post(
        "/api/auth/login", json={"email": email, "password": PASSWORD}, headers=HEADERS
    )
    assert login.status_code == 200, login.text
    client.headers["X-Workspace-Id"] = workspace_id
    return client


def test_two_saves_of_the_same_source_at_once_end_with_one_row_and_no_500(
    app: FastAPI,
    jo: Api,
    seeker_ws: str,
    factory: UnitOfWorkFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two clicks, or two tabs: both requests find nothing held and both insert. The barrier
    forces that interleaving; whichever loses must still get a normal answer."""
    barrier = threading.Barrier(2, timeout=10)
    original = CandidateSourceRepository._find

    def find_then_wait(self: CandidateSourceRepository, kind: CandidateSourceKind) -> Any:
        found = original(self, kind)
        if found is None:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait()
        return found

    monkeypatch.setattr(CandidateSourceRepository, "_find", find_then_wait)
    clients = [signed_in_without_reraise(app, JO, seeker_ws) for _ in range(2)]
    statuses: list[int] = []

    def save(client: TestClient) -> None:
        answer = client.put(f"{SOURCES}/github", json={"url": "octocat"}, headers=HEADERS)
        statuses.append(answer.status_code)

    threads = [threading.Thread(target=save, args=(c,)) for c in clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(statuses) == 2 and all(s < 500 for s in statuses), statuses
    assert rows(factory, seeker_ws) == ["github"]


# ------------------------------------------------------------------ deleting a customer


def test_deleting_a_customer_removes_its_sources_and_only_its_own(
    app: FastAPI,
    jo: Api,
    seeker_ws: str,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, STAFF)
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    bo_ws = create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    add_user(app, BO, bo_ws, MembershipRole.ADMIN)
    bo = sign_in(app, BO, bo_ws)
    upload(bo, "resume", docx(["Bo's résumé"]), "cv.docx")
    assert sorted(rows(factory, seeker_ws)) == ["resume", "website"]

    name = staff.get(f"/api/admin/customers/{seeker_ws}").json()["row"]["name"]
    scheduled = staff.post(f"/api/admin/customers/{seeker_ws}/delete", json={"confirm": name})
    assert scheduled.status_code == 200, scheduled.text
    assert sorted(rows(factory, seeker_ws)) == [
        "resume",
        "website",
    ]  # kept through the grace period

    admin: AdminService = app.state.admin
    assert admin.purge_due() == []  # not due yet
    assert sorted(rows(factory, seeker_ws)) == ["resume", "website"]
    later = datetime.now(UTC) + timedelta(days=31)
    admin._now = lambda: later
    assert admin.purge_due() == [seeker_ws]

    assert rows(factory, seeker_ws) == []
    assert rows(factory, bo_ws) == ["resume"]  # another person's are untouched


def test_deleting_now_removes_the_sources_at_once(
    app: FastAPI, jo: Api, seeker_ws: str, factory: UnitOfWorkFactory
) -> None:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, STAFF)
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    name = staff.get(f"/api/admin/customers/{seeker_ws}").json()["row"]["name"]
    done = staff.post(
        f"/api/admin/customers/{seeker_ws}/delete", json={"confirm": name, "now": True}
    )
    assert done.status_code == 200, done.text
    assert rows(factory, seeker_ws) == []
