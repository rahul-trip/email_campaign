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
from tests.services.sample_files import (
    blank_pdf,
    docx,
    docx_with_xml,
    docx_xml,
    encrypted_pdf,
    text_pdf,
)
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
    assert (body["counted"], body["needed"], body["ready"]) == (
        2,
        1,
        True,
    )  # the résumé alone is enough
    by_kind = {s["kind"]: s for s in body["sources"]}
    assert by_kind["website"]["url"] == "https://example.com"
    assert by_kind["resume"]["filename"] == "cv.docx"
    assert by_kind["resume"]["characters"] == len(RESUME_TEXT)
    assert by_kind["resume"]["counted"] is True
    assert sorted(rows(factory, seeker_ws)) == ["resume", "website"]


def test_a_resume_answers_what_was_read_at_a_glance(jo: Api) -> None:
    text = [
        "Ana Example",
        "Data engineer",
        "Gridco, 2018 \u2013 Present",
        "Skills: Python, Spark, SQL",
    ]
    assert upload(jo, "resume", docx(text), "cv.docx").status_code == 200
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    by_kind = {s["kind"]: s for s in jo.get(SOURCES).json()["sources"]}
    seen = by_kind["resume"]["glance"]
    assert (seen["name"], seen["role"]) == ("Ana Example", "Data engineer")
    assert seen["years"] >= 8
    assert set(seen["skills"]) >= {"Python", "Spark", "SQL"}
    assert by_kind["website"]["glance"] is None  # only a résumé has one
    # A website's line is its first sentence of four words or more (this page has none); a
    # résumé never has one. `tests/domain/test_resume_glance.py` holds the reading itself.
    assert by_kind["website"]["about"] is None and by_kind["resume"]["about"] is None
    assert seen["employer"] == ""  # the role's line names none


def test_a_resume_role_with_its_employer_comes_apart_without_the_legal_form(jo: Api) -> None:
    text = ["Ana Example", "Data engineer - Gridco Technologies LLC", "2018 \u2013 Present"]
    assert upload(jo, "resume", docx(text), "cv.docx").status_code == 200
    [source] = jo.get(SOURCES).json()["sources"]
    assert (source["glance"]["role"], source["glance"]["employer"]) == (
        "Data engineer",
        "Gridco Technologies",
    )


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
    assert row["url"] == "https://github.com/octocat"  # the link keeps the case it was typed in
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
        "timezone": "Asia/Kolkata",
    }
    saved = jo.put(PROFILE, json={"company_name": "Jo Bloggs", **fields})
    assert saved.status_code == 200, saved.text
    assert saved.json()["reviewed_at"]
    for key, value in fields.items():
        assert saved.json()[key] == value
    again = jo.get(PROFILE).json()
    assert {k: again[k] for k in fields} == fields


def test_a_timezone_must_be_a_real_zone(jo: Api) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    refused = jo.put(PROFILE, json={"timezone": "Mars/Olympus"})
    assert refused.status_code == 422
    assert "Choose a timezone" in refused.text
    assert jo.put(PROFILE, json={"timezone": "x" * 65}).status_code == 422
    assert jo.put(PROFILE, json={"timezone": ""}).status_code == 200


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
        "legal_name", "company_name", "domain", "postal_address", "privacy_url",
        "registration_details",
        "contact_info", "signature_name", "signature_title", "greeting", "industry", "mission",
        "narrative", "geographic_focus", "value_propositions", "technologies",
        "target_verticals", "case_studies", "size_served", "outreach_goal", "style_examples",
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
    original = CandidateSourceRepository._match

    def find_then_wait(
        self: CandidateSourceRepository, kind: CandidateSourceKind, url: str | None
    ) -> Any:
        found = original(self, kind, url)
        if found is None:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait()
        return found

    monkeypatch.setattr(CandidateSourceRepository, "_match", find_then_wait)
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


# ------------------------------------------------ several sources and other documents (S5c)


def by_id(client: Api, source_id: str) -> httpx.Response:
    response: httpx.Response = client.delete(f"{SOURCES}/id/{source_id}")
    return response


def add_accounts(hub: FakeCodeHost, *names: str) -> None:
    for name in names:
        hub.profiles[name] = CodeProfile(
            username=name,
            created_at="2012-03-04T00:00:00Z",
            public_repos=2,
            bio=f"{name} builds things.",
            blog="",
            repos=(),
        )


def test_the_answer_gives_each_source_an_id_the_limits_and_which_kinds_count(
    jo: Api, github: FakeCodeHost
) -> None:
    add_accounts(github, "one", "two")
    jo.put(f"{SOURCES}/github", json={"url": "one"})
    jo.put(f"{SOURCES}/github", json={"url": "two"})
    upload(jo, "document", b"A reference letter", "ref.txt", "text/plain")
    body = jo.get(SOURCES).json()
    assert [s["kind"] for s in body["sources"]] == ["github", "github", "document"]
    assert len({s["id"] for s in body["sources"]}) == 3 and all(s["id"] for s in body["sources"])
    assert body["limits"] == {
        "resume": 1,
        "website": 5,
        "linkedin": 1,
        "github": 5,
        "document": 10,
    }
    assert (body["counted"], body["counted_kinds"], body["ready"]) == (1, ["github"], False)
    document = body["sources"][2]
    assert document["url"] is None and document["filename"] == "ref.txt"
    assert document["characters"] == len("A reference letter") and document["counted"] is False


def test_two_github_accounts_are_one_of_the_two_needed_and_a_document_is_none(
    jo: Api, github: FakeCodeHost
) -> None:
    add_accounts(github, "one", "two")
    jo.put(f"{SOURCES}/github", json={"url": "one"})
    jo.put(f"{SOURCES}/github", json={"url": "two"})
    upload(jo, "document", b"A certificate", "cert.md", "text/markdown")
    setup = {i["key"]: i for i in jo.get("/api/setup").json()["items"]}
    assert setup["sources"]["status"] == "missing"
    refused = jo.put(PROFILE, json={"company_name": "Jo Bloggs"})
    assert refused.status_code == 422 and refused.json()["detail"] == NEEDS_SOURCES
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    assert {i["key"]: i for i in jo.get("/api/setup").json()["items"]}["sources"]["status"] == "ok"
    assert jo.put(PROFILE, json={"company_name": "Jo Bloggs"}).status_code == 200


def test_a_repeated_link_is_an_update_and_a_sixth_account_is_refused_in_words(
    jo: Api, github: FakeCodeHost
) -> None:
    names = [f"user{i}" for i in range(6)]
    add_accounts(github, *names)
    for name in names[:5]:
        assert jo.put(f"{SOURCES}/github", json={"url": name}).status_code == 200
    again = jo.put(f"{SOURCES}/github", json={"url": "https://github.com/USER0/"})
    assert again.status_code == 200 and len(again.json()["sources"]) == 5
    refused = jo.put(f"{SOURCES}/github", json={"url": names[5]})
    assert refused.status_code == 422 and "up to 5 GitHub accounts" in refused.json()["detail"]


def test_an_eleventh_document_is_refused_in_words(jo: Api) -> None:
    for i in range(10):
        assert (
            upload(jo, "document", f"note {i}".encode(), f"n{i}.txt", "text/plain").status_code
            == 200
        )
    refused = upload(jo, "document", b"one more", "n10.txt", "text/plain")
    assert refused.status_code == 422 and "up to 10 other documents" in refused.json()["detail"]


@pytest.mark.parametrize(
    ("name", "data", "mime"),
    [
        pytest.param("letter.pdf", text_pdf(["A letter"]), PDF, id="pdf"),
        pytest.param("letter.docx", docx(["A letter"]), DOCX, id="docx"),
        pytest.param("letter.txt", b"A letter", "text/plain", id="txt"),
        pytest.param("letter.md", b"# A letter", "text/markdown", id="md"),
        pytest.param("bom.txt", b"\xef\xbb\xbfA letter", "text/plain", id="bom"),
    ],
)
def test_each_type_of_document_is_accepted(name: str, data: bytes, mime: str, jo: Api) -> None:
    sent = upload(jo, "document", data, name, mime)
    assert sent.status_code == 200, sent.text
    assert sent.json()["sources"][0]["kind"] == "document"


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("renamed.txt", text_pdf(["x"])),  # a PDF called .txt
        ("renamed.md", docx(["x"])),  # a Word file called .md
        ("picture.txt", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"),
        ("binary.txt", b"abc\x00\x01\x02def"),
        ("empty.txt", b""),
        ("blank.md", b"   \n"),
        ("scan.pdf", blank_pdf(2)),
        ("locked.pdf", encrypted_pdf()),
        ("sheet.xlsx", b"PK\x03\x04 not a docx"),
        ("latin.txt", "café".encode("latin-1")),
    ],
    # Fixed ids: the encrypted PDF is random bytes; parallel workers must collect the same names.
    ids=lambda value: value if isinstance(value, str) else "data",
)
def test_a_bad_document_is_refused_and_saves_nothing(
    name: str, data: bytes, jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    refused = upload(jo, "document", data, name, "application/octet-stream")
    assert refused.status_code == 422, refused.text
    assert rows(factory, seeker_ws) == []


def test_a_document_over_5_mb_is_refused_with_the_size(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    refused = upload(jo, "document", b"a" * (5 * 1024 * 1024 + 1), "big.txt", "text/plain")
    assert (
        refused.status_code == 422 and refused.json()["detail"] == "The file is larger than 5 MB."
    )
    assert rows(factory, seeker_ws) == []


def test_a_document_cannot_be_set_by_a_link(jo: Api) -> None:
    assert jo.put(f"{SOURCES}/document", json={"url": "https://example.com/x"}).status_code == 422


def test_one_source_is_removed_by_its_id_and_the_rest_stay(jo: Api, github: FakeCodeHost) -> None:
    add_accounts(github, "one", "two")
    jo.put(f"{SOURCES}/github", json={"url": "one"})
    both = jo.put(f"{SOURCES}/github", json={"url": "two"}).json()["sources"]
    after = by_id(jo, both[0]["id"])
    assert after.status_code == 200
    assert [s["url"] for s in after.json()["sources"]] == ["https://github.com/two"]
    assert after.json()["counted"] == 1
    assert by_id(jo, both[0]["id"]).status_code == 404  # already gone


def test_another_workspaces_source_by_id_is_a_404_and_stays(
    app: FastAPI,
    jo: Api,
    seeker_ws: str,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    upload(jo, "document", b"Jo's note", "jo.txt", "text/plain")
    jo_id = jo.get(SOURCES).json()["sources"][0]["id"]
    bo_ws = create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    add_user(app, BO, bo_ws, MembershipRole.ADMIN)
    bo = sign_in(app, BO, bo_ws)
    assert by_id(bo, jo_id).status_code == 404
    assert rows(factory, seeker_ws) == ["document"]
    intruder = sign_in(app, BO)  # Bo names Jo's workspace in the header
    intruder.client.headers["X-Workspace-Id"] = seeker_ws
    assert by_id(intruder, jo_id).status_code == 403
    assert rows(factory, seeker_ws) == ["document"]


def test_the_new_routes_follow_the_same_permissions(app: FastAPI, seeker_ws: str, jo: Api) -> None:
    upload(jo, "document", b"Jo's note", "jo.txt", "text/plain")
    source_id = jo.get(SOURCES).json()["sources"][0]["id"]
    add_user(app, "member@jobs.example", seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, "member@jobs.example", seeker_ws)
    assert member.get(SOURCES).status_code == 200
    assert upload(member, "document", b"x", "x.txt", "text/plain").status_code == 403
    assert by_id(member, source_id).status_code == 403
    add_user(app, SUPER, platform_role=PlatformRole.SUPERADMIN)
    viewer = sign_in(app, SUPER, seeker_ws)
    assert viewer.get(SOURCES).status_code == 200
    assert upload(viewer, "document", b"x", "x.txt", "text/plain").status_code == 403
    assert by_id(viewer, source_id).status_code == 403
    anonymous = TestClient(app)
    assert anonymous.delete(f"{SOURCES}/id/{source_id}", headers=HEADERS).status_code == 401
    assert jo.get(SOURCES).json()["sources"][0]["id"] == source_id  # nothing was removed


def test_a_seller_gets_a_409_on_the_new_route_and_a_document_upload(api: Api) -> None:
    assert by_id(api, "anything").status_code == 409
    assert upload(api, "document", b"x", "x.txt", "text/plain").status_code == 409


def test_two_uploads_of_the_same_resume_at_once_end_with_one_row_and_no_500(
    app: FastAPI,
    seeker_ws: str,
    jo: Api,
    factory: UnitOfWorkFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    barrier = threading.Barrier(2, timeout=10)
    original = CandidateSourceRepository._match

    def match_then_wait(
        self: CandidateSourceRepository, kind: CandidateSourceKind, url: str | None
    ) -> Any:
        found = original(self, kind, url)
        if found is None:
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait()
        return found

    monkeypatch.setattr(CandidateSourceRepository, "_match", match_then_wait)
    clients = [signed_in_without_reraise(app, JO, seeker_ws) for _ in range(2)]
    statuses: list[int] = []

    def save(client: TestClient) -> None:
        answer = client.post(
            f"{SOURCES}/resume/upload",
            files={"file": ("cv.docx", docx([RESUME_TEXT]), DOCX)},
            headers=HEADERS,
        )
        statuses.append(answer.status_code)

    threads = [threading.Thread(target=save, args=(c,)) for c in clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(statuses) == 2 and all(s < 500 for s in statuses), statuses
    assert rows(factory, seeker_ws) == ["resume"]


def test_deleting_a_customer_removes_all_its_sources_of_every_kind(
    app: FastAPI, jo: Api, seeker_ws: str, factory: UnitOfWorkFactory, github: FakeCodeHost
) -> None:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, STAFF)
    add_accounts(github, "one", "two")
    jo.put(f"{SOURCES}/github", json={"url": "one"})
    jo.put(f"{SOURCES}/github", json={"url": "two"})
    upload(jo, "document", b"note", "n.txt", "text/plain")
    upload(jo, "document", b"other", "o.md", "text/markdown")
    assert len(rows(factory, seeker_ws)) == 4
    name = staff.get(f"/api/admin/customers/{seeker_ws}").json()["row"]["name"]
    done = staff.post(
        f"/api/admin/customers/{seeker_ws}/delete", json={"confirm": name, "now": True}
    )
    assert done.status_code == 200, done.text
    assert rows(factory, seeker_ws) == []


def test_a_resume_alone_is_enough_to_confirm_the_profile(jo: Api) -> None:
    assert jo.put(PROFILE, json={"company_name": "Jo Bloggs"}).status_code == 422
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    body = jo.get(SOURCES).json()
    assert (body["counted"], body["needed"], body["ready"]) == (1, 1, True)
    setup = {i["key"]: i for i in jo.get("/api/setup").json()["items"]}
    assert setup["sources"]["status"] == "ok"
    assert jo.put(PROFILE, json={"company_name": "Jo Bloggs"}).status_code == 200


def test_an_old_timezone_name_is_saved_under_its_current_name(jo: Api) -> None:
    jo.put(f"{SOURCES}/website", json={"url": "example.com"})
    upload(jo, "resume", docx([RESUME_TEXT]), "cv.docx")
    saved = jo.put(PROFILE, json={"timezone": "Asia/Calcutta"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["timezone"] == "Asia/Kolkata"
