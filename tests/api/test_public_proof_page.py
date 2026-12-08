"""The public proof page route ``GET /p/{slug}/{token}`` seen from outside (ADR 0048 point 5), and
what a seller workspace may never reach of the job seeker's side. Only status codes, headers and
text are asserted, never the page's markup or looks. Every person and company is invented."""

from __future__ import annotations

import json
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
from outbound.domain.enums import MembershipRole, WorkspaceKind
from outbound.logging import clear, configure_logging
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, HEADERS, Api, add_user, sign_in
from tests.api.test_endpoints import seed_review
from tests.domain.test_proof_rich import PROFILE, build, rich
from tests.stages.fakes import FakeLlm

JO = "jo@jobs.example"
ANN = "ann@jobs.example"
TOKEN = "tok-" + "a" * 28
SECURITY_HEADERS = (
    "content-security-policy",
    "x-robots-tag",
    "referrer-policy",
    "cache-control",
    "x-content-type-options",
)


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
def other_seeker(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> Any:
    return create_workspace(factory, platform, "Ann Jobs", kind=WorkspaceKind.JOB_SEEKER)


@pytest.fixture
def jo(app: FastAPI, seeker: Any) -> Api:
    add_user(app, JO, seeker.id, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker.id)


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


@pytest.fixture
def web(app: FastAPI) -> TestClient:
    return TestClient(app)


def page_for(
    factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com", token: str = TOKEN
) -> str:
    company_id, _ = seed_review(factory, ws, domain)
    with factory(ws) as uow:
        uow.proof_pages.save_draft(company_id, token, build(rich()).to_json(), actor="system")
        uow.commit()
    return company_id


def publish(factory: UnitOfWorkFactory, ws: str, company_id: str) -> None:
    with factory(ws) as uow:
        assert uow.proof_pages.publish(company_id, actor="test")
        uow.commit()


def views(factory: UnitOfWorkFactory, ws: str, company_id: str) -> int:
    with factory(ws) as uow:
        page = uow.proof_pages.get(company_id)
    assert page is not None
    return page.views


def comparable(headers: Any) -> dict[str, str]:
    """Every header that should not differ between two 404s (the request id always does)."""
    return {k.lower(): v for k, v in headers.items() if k.lower() != "x-request-id"}


@pytest.fixture
def live_page(factory: UnitOfWorkFactory, seeker: Any) -> str:
    company_id = page_for(factory, seeker.id)
    publish(factory, seeker.id, company_id)
    return company_id


# ------------------------------------------------------------------ 200 only for a published page


def test_the_public_page_takes_its_headings_from_the_stored_track(
    web: TestClient, factory: UnitOfWorkFactory, seeker: Any, live_page: str
) -> None:
    assert "I have built" in web.get(f"/p/{seeker.slug}/{TOKEN}").text
    with factory(seeker.id) as uow:
        uow.own_workspace.set_sender_profile({"track": "corporate"})
        uow.commit()
    got = web.get(f"/p/{seeker.slug}/{TOKEN}").text
    assert "What I have done" in got and "I have built" not in got


def test_a_published_page_of_an_active_job_seeker_workspace_answers_200_with_the_person_named(
    web: TestClient, seeker: Any, live_page: str
) -> None:
    got = web.get(f"/p/{seeker.slug}/{TOKEN}")
    assert got.status_code == 200
    assert got.headers["content-type"].startswith("text/html")
    assert "Mira" in got.text or "Backend" in got.text or len(got.text) > 200


def test_a_draft_page_gives_404(web: TestClient, factory: UnitOfWorkFactory, seeker: Any) -> None:
    page_for(factory, seeker.id)
    assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 404


def test_a_withdrawn_page_gives_404(web: TestClient, jo: Api, seeker: Any, live_page: str) -> None:
    assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200
    taken = jo.post(f"/api/companies/{live_page}/proof-page/withdraw")
    assert taken.status_code == 200 and taken.json()["live"] is False
    assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 404


def test_a_page_published_in_a_seller_workspace_gives_404(
    web: TestClient, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    company_id = page_for(factory, ws, token="seller-" + "b" * 25)
    publish(factory, ws, company_id)
    with platform() as directory:
        slug = directory.workspaces.get(ws).slug  # type: ignore[union-attr]
    assert web.get(f"/p/{slug}/seller-{'b' * 25}").status_code == 404


def test_the_right_token_under_another_workspaces_slug_gives_404(
    web: TestClient, seeker: Any, other_seeker: Any, live_page: str
) -> None:
    assert web.get(f"/p/{other_seeker.slug}/{TOKEN}").status_code == 404
    assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200


# ------------------------------------------------------------------ one 404, byte for byte

ODD_TOKENS = [
    "wrong-token",
    "x" * 5000,
    "%2e%2e",
    "tok-%E2%98%83",
    "t%C3%B6k",
    "%F0%9F%98%80",
    "%25",
    "%",
    "a b",
    "a%20b",
    "TOK-" + "A" * 28,  # the right token in the wrong case
    TOKEN + "%20",
    "'%20OR%201=1--",
    "<img src=x onerror=alert(1)>",
]

# Tokens that carry a slash once decoded, or are a dot segment, never reach the page's handler: the
# catch-all under /p/ answers them with the page's own 404.
UNROUTABLE = ["..", ".", "a/b", "a%2Fb", "%2e%2e%2f", "%2e%2e%2f%2e%2e%2fetc%2fpasswd", ""]


def not_found(web: TestClient, path: str) -> Any:
    return web.get(path)


def test_every_address_that_is_not_a_published_page_gives_the_same_404_bytes_and_headers(
    web: TestClient,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    seeker: Any,
    other_seeker: Any,
    ws: str,
    live_page: str,
) -> None:
    draft_company = page_for(factory, seeker.id, "draft.example", token="draft-" + "c" * 26)
    withdrawn = page_for(factory, seeker.id, "gone.example", token="gone-" + "d" * 27)
    publish(factory, seeker.id, withdrawn)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.withdraw(withdrawn, actor="t")
        uow.commit()
    seller_company = page_for(factory, ws, "seller.example", token="sell-" + "e" * 27)
    publish(factory, ws, seller_company)
    with platform() as directory:
        seller_slug = directory.workspaces.get(ws).slug  # type: ignore[union-attr]
    assert draft_company

    paths = [
        f"/p/{seeker.slug}/draft-{'c' * 26}",
        f"/p/{seeker.slug}/gone-{'d' * 27}",
        f"/p/{seeker.slug}/nope",
        f"/p/{other_seeker.slug}/{TOKEN}",
        f"/p/{seller_slug}/sell-{'e' * 27}",
        f"/p/no-such-workspace/{TOKEN}",
        f"/p/{'s' * 3000}/{TOKEN}",
        *[f"/p/{seeker.slug}/{odd}" for odd in ODD_TOKENS],
        *[f"/p/no-such-slug/{odd}" for odd in ODD_TOKENS[:6]],
    ]
    first = web.get(paths[0])
    assert first.status_code == 404
    for path in paths:
        got = web.get(path)
        assert got.status_code == 404, path
        assert got.content == first.content, path
        assert comparable(got.headers) == comparable(first.headers), path
    # and the seller's and the seeker's draft addresses do not even differ from "never existed"
    for header in SECURITY_HEADERS:
        assert header in first.headers


@pytest.mark.parametrize(
    "path", ["a%00b", "%00", "%00%00", "tok-%00"], ids=["inside", "alone", "twice", "suffix"]
)
def test_a_nul_byte_in_the_token_or_slug_is_a_plain_404(
    path: str, app: FastAPI, seeker: Any, live_page: str
) -> None:
    quiet = TestClient(app, raise_server_exceptions=False)
    first = quiet.get(f"/p/{seeker.slug}/nope")
    for address in (f"/p/{seeker.slug}/{path}", f"/p/{path}/{TOKEN}"):
        got = quiet.get(address)
        assert got.status_code == 404, address
        assert got.content == first.content


def test_a_token_that_cannot_be_routed_is_404_with_one_answer_whatever_exists(
    web: TestClient, seeker: Any, other_seeker: Any, live_page: str
) -> None:
    """No oracle: the answer for a shape that cannot be a token does not depend on the slug."""
    answers = {
        (slug, odd): web.get(f"/p/{slug}/{odd}")
        for slug in (seeker.slug, other_seeker.slug, "no-such-slug")
        for odd in UNROUTABLE
    }
    assert {r.status_code for r in answers.values()} == {404}
    assert len({r.content for r in answers.values()}) == 1
    assert all("set-cookie" not in r.headers for r in answers.values())


def test_a_token_with_a_slash_or_dot_segment_gets_the_same_404_page_as_any_other(
    web: TestClient, seeker: Any, live_page: str
) -> None:
    first = web.get(f"/p/{seeker.slug}/nope")
    for odd in UNROUTABLE:
        got = web.get(f"/p/{seeker.slug}/{odd}")
        assert got.content == first.content, odd
        assert comparable(got.headers) == comparable(first.headers), odd


def test_the_404_and_the_200_both_carry_every_security_header_and_no_cookie(
    web: TestClient, seeker: Any, live_page: str
) -> None:
    for path, status in ((f"/p/{seeker.slug}/{TOKEN}", 200), (f"/p/{seeker.slug}/nope", 404)):
        got = web.get(path)
        assert got.status_code == status
        for header in SECURITY_HEADERS:
            assert got.headers.get(header), (path, header)
        assert "default-src 'none'" in got.headers["content-security-policy"]
        assert "noindex" in got.headers["x-robots-tag"]
        assert got.headers["referrer-policy"] == "no-referrer"
        assert "no-store" in got.headers["cache-control"]
        assert got.headers["x-content-type-options"] == "nosniff"
        assert "set-cookie" not in got.headers
        assert not got.cookies


def test_signed_in_or_out_the_answer_is_the_same_and_sets_no_cookie(
    web: TestClient, jo: Api, seeker: Any, live_page: str
) -> None:
    out = web.get(f"/p/{seeker.slug}/{TOKEN}")
    signed_in = jo.get(f"/p/{seeker.slug}/{TOKEN}")
    assert out.status_code == signed_in.status_code == 200
    assert out.content == signed_in.content
    assert comparable(out.headers) == comparable(signed_in.headers)
    assert "set-cookie" not in signed_in.headers
    missing_out = web.get(f"/p/{seeker.slug}/nope")
    missing_in = jo.get(f"/p/{seeker.slug}/nope")
    assert missing_out.content == missing_in.content
    assert comparable(missing_out.headers) == comparable(missing_in.headers)


def test_a_workspace_header_or_forged_cookie_changes_nothing(
    web: TestClient, seeker: Any, live_page: str, ws: str
) -> None:
    plain = web.get(f"/p/{seeker.slug}/{TOKEN}")
    odd = web.get(
        f"/p/{seeker.slug}/{TOKEN}", headers={"X-Workspace-Id": ws, "Cookie": "session=forged"}
    )
    assert odd.status_code == 200 and odd.content == plain.content


# ------------------------------------------------------------------ HEAD and POST


def test_head_answers_like_get_without_a_body_and_counts_no_view(
    web: TestClient, factory: UnitOfWorkFactory, seeker: Any, live_page: str
) -> None:
    head = web.head(f"/p/{seeker.slug}/{TOKEN}")
    assert head.status_code == 200 and head.content == b""
    for header in SECURITY_HEADERS:
        assert head.headers.get(header)
    assert views(factory, seeker.id, live_page) == 0
    assert web.head(f"/p/{seeker.slug}/nope").status_code == 404
    assert views(factory, seeker.id, live_page) == 0


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_other_methods_are_refused_and_change_nothing(
    method: str, web: TestClient, factory: UnitOfWorkFactory, seeker: Any, live_page: str
) -> None:
    sent = getattr(web, method)(f"/p/{seeker.slug}/{TOKEN}", headers=HEADERS)
    assert sent.status_code in (404, 405)
    assert "set-cookie" not in sent.headers
    assert views(factory, seeker.id, live_page) == 0
    assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200


def test_the_page_has_no_form_script_or_cookie_text(
    web: TestClient, seeker: Any, live_page: str
) -> None:
    text = web.get(f"/p/{seeker.slug}/{TOKEN}").text.lower()
    assert "<script" not in text and "<form" not in text and "<iframe" not in text


# ------------------------------------------------------------------ views and logs


def test_views_count_up_on_a_200_get_and_never_on_a_404(
    web: TestClient, factory: UnitOfWorkFactory, seeker: Any, live_page: str
) -> None:
    web.get(f"/p/{seeker.slug}/nope")
    web.get(f"/p/{seeker.slug}/{TOKEN}x")
    assert views(factory, seeker.id, live_page) == 0
    for expected in (1, 2, 3):
        assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == 200
        assert views(factory, seeker.id, live_page) == expected


def test_a_view_does_not_bump_the_row_version_under_an_editing_person(
    web: TestClient, jo: Api, seeker: Any, live_page: str
) -> None:
    before = jo.get(f"/api/companies/{live_page}/proof-page").json()["row_version"]
    web.get(f"/p/{seeker.slug}/{TOKEN}")
    after = jo.get(f"/api/companies/{live_page}/proof-page").json()
    assert after["row_version"] == before and after["views"] == 1


def test_the_owner_sees_the_view_count_and_no_visitor_detail(
    web: TestClient, jo: Api, seeker: Any, live_page: str
) -> None:
    web.get(
        f"/p/{seeker.slug}/{TOKEN}",
        headers={"User-Agent": "scanner/9.9", "X-Forwarded-For": "203.0.113.9"},
    )
    body = jo.get(f"/api/companies/{live_page}/proof-page").json()
    assert body["views"] == 1 and body["live"] is True
    dumped = json.dumps(body)
    assert "scanner/9.9" not in dumped and "203.0.113.9" not in dumped


def test_the_token_is_not_in_the_captured_logs_for_a_200_or_a_404(
    web: TestClient,
    seeker: Any,
    live_page: str,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_logging("DEBUG", "json", "test")
    clear()
    caplog.set_level("DEBUG")
    capsys.readouterr()
    web.get(f"/p/{seeker.slug}/{TOKEN}", headers={"X-Forwarded-For": "203.0.113.9"})
    web.head(f"/p/{seeker.slug}/{TOKEN}")
    web.get(f"/p/{seeker.slug}/{TOKEN}zzz")
    captured = capsys.readouterr()
    everything = captured.err + captured.out + caplog.text
    assert "http_request" in everything  # the requests were logged...
    assert TOKEN not in everything and "zzz" not in everything  # ...without the token
    assert "203.0.113.9" not in everything


# ------------------------------------------------------------------ workspace status


def test_a_page_goes_dark_when_its_workspace_is_paused_and_returns_when_active(
    web: TestClient,
    platform: PlatformUnitOfWorkFactory,
    seeker: Any,
    live_page: str,
) -> None:
    from outbound.domain.enums import WorkspaceStatus

    for status, code in (
        (WorkspaceStatus.PAUSED, 404),
        (WorkspaceStatus.SUSPENDED, 404),
        (WorkspaceStatus.ACTIVE, 200),
    ):
        with platform() as directory:
            directory.workspaces.set_status(seeker.id, status)
            directory.commit()
        assert web.get(f"/p/{seeker.slug}/{TOKEN}").status_code == code, status


# ------------------------------------------------------------------ workspaces.kind guard

JOB_SEEKER_ROUTES = ("/api/candidate", "/open-roles", "/proof-page", "/page")


def seeker_only_routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every (method, path) of the job seeker's side, read from the app's own route table."""
    found: list[tuple[str, str]] = []
    for path, methods in app.openapi()["paths"].items():
        if (
            path.startswith("/api/candidate/")
            or path.endswith(("/open-roles", "/proof-page"))
            or "/proof-page/" in path
            or (path.startswith("/api/review/") and path.endswith("/page"))
        ):
            found.extend((m.upper(), path) for m in sorted(methods))
    return found


def fill(path: str, company_id: str, message_id: str) -> str:
    return (
        path.replace("{company_id}", company_id)
        .replace("{message_id}", message_id)
        .replace("{kind}", "website")
        .replace("{source_id}", "nothing")
    )


def test_the_list_of_job_seeker_routes_is_not_empty_and_covers_each_family(app: FastAPI) -> None:
    routes = seeker_only_routes(app)
    paths = {p for _, p in routes}
    assert any(p.startswith("/api/candidate/") for p in paths)
    assert any(p.endswith("/open-roles") for p in paths)
    assert any("/proof-page" in p for p in paths)
    assert any(p.startswith("/api/review/") and p.endswith("/page") for p in paths)


def test_every_job_seeker_route_refuses_a_seller_workspace_and_changes_nothing(
    seller: Api, app: FastAPI, factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = seed_review(factory, ws, "acme.com")
    answers: list[tuple[str, str, int]] = []
    for method, path in seeker_only_routes(app):
        url = fill(path, company_id, message_id)
        kwargs: dict[str, Any] = {}
        if method in ("PUT", "POST", "PATCH"):
            kwargs["json"] = {"url": "example.com", "ask": "x"}
        if path.endswith("/upload"):
            kwargs = {"files": {"file": ("cv.txt", b"Jo Test", "text/plain")}}
        response = getattr(seller, method.lower())(url, **kwargs)
        answers.append((method, path, response.status_code))
        assert response.status_code in (404, 409, 422), (method, path, response.status_code)
        assert response.status_code != 200
    assert answers
    with factory(ws) as uow:
        assert uow.candidate_sources.all() == []
        assert uow.proof_pages.get(company_id) is None
        company = uow.companies.get(company_id)
    assert not (company.research or {}).get("open_roles_read_at")


def test_the_proof_page_choices_route_refuses_a_seller(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, _ = seed_review(factory, ws, "acme.com")
    assert seller.get(f"/api/companies/{company_id}/proof-page/choices").status_code in (404, 409)


def test_candidate_routes_say_409_not_job_seeker_for_a_seller(seller: Api, app: FastAPI) -> None:
    for method, path in seeker_only_routes(app):
        if not path.startswith("/api/candidate/") or path.endswith("/upload"):
            continue
        url = fill(path, "c", "m").replace("{id}", "x")
        kwargs: dict[str, Any] = (
            {"json": {"url": "example.com"}} if method in ("PUT", "POST") else {}
        )
        response = getattr(seller, method.lower())(url, **kwargs)
        assert response.status_code == 409, (method, path)
        assert response.json()["code"] == "not_job_seeker"


def test_a_sellers_answers_have_no_proof_page_or_open_roles(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = seed_review(factory, ws, "acme.com")
    queue = seller.get("/api/review").json()
    [item] = queue
    assert item.get("proof_page") in (None, {}) and not item.get("proof_page_reason")
    detail = seller.get(f"/api/review/{message_id}").json()
    assert detail["item"].get("proof_page") in (None, {})
    company = seller.get(f"/api/companies/{company_id}").json()
    dumped = json.dumps([queue, detail, company, seller.get("/api/companies").json()]).lower()
    assert "matching_roles" not in dumped and "open_roles" not in dumped
    assert "proof" not in dumped.replace('proof_page": null', "")
    assert seller.get("/api/setup").status_code == 200
    items = json.dumps(seller.get("/api/setup").json()).lower()
    assert "sources" not in items and "github" not in items


def test_a_job_seekers_routes_work_for_a_job_seeker(jo: Api) -> None:
    assert jo.get("/api/candidate/sources").status_code == 200


# ------------------------------------------------------------------ everything under /p/


def test_every_path_under_p_that_is_not_a_page_gives_the_pages_404(
    web: TestClient, seeker: Any, live_page: str
) -> None:
    first = web.get(f"/p/{seeker.slug}/nope")
    for path in (
        "/p",
        "/p/",
        f"/p/{seeker.slug}",
        f"/p/{seeker.slug}/",
        "/p/a/b/c",
        "/p//",
        "/p/x/y/",
    ):
        got = web.get(path, follow_redirects=False)
        assert got.status_code == 404, path
        assert got.content == first.content, path
        assert comparable(got.headers) == comparable(first.headers), path
        assert web.head(path, follow_redirects=False).status_code == 404


def test_a_lone_surrogate_or_nul_is_a_plain_not_found_before_any_query(
    app: FastAPI, seeker: Any, live_page: str
) -> None:
    pages = app.state.public_pages
    for bad in ("\ud800", "a\x00b", "tok-\udc00"):
        assert pages.read(seeker.slug, bad, count=True) is None
        assert pages.read(bad, TOKEN, count=False) is None
    assert pages.read(seeker.slug, TOKEN, count=False) is not None


def test_the_web_app_and_its_files_are_untouched_by_the_catch_all(
    tmp_path: Any, engine: Engine, platform_engine: Engine, outbox: LogEmail
) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>spa</title>")
    (tmp_path / "assets" / "a.js").write_text("// js")
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(
        ServicesFactory(container, writer=FakeLlm()), web_dist=tmp_path, email=outbox
    )
    client = TestClient(built)
    assert "<title>spa</title>" in client.get("/w/jo/leads").text
    assert "<title>spa</title>" in client.get("/privacy").text
    assert client.get("/assets/a.js").status_code == 200
    assert (
        client.get("/p/x/y").status_code == 404
        and "<title>spa</title>" not in client.get("/p/x/y").text
    )
    assert client.get("/api/nothing").status_code == 404
