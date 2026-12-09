"""Signing in by an emailed link (ADR 0050): who gets one, that it works once and for fifteen
minutes, that platform staff never use one, and that asking is limited without saying who has an
account."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update

from outbound.api.deps import Services
from outbound.db.models import AuditRow, AuthTokenRow
from outbound.db.types import utcnow
from outbound.domain.enums import AuthTokenPurpose, PlatformRole, UserStatus
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.identity import LinkRequestLimit
from tests.api.conftest import ADMIN, HEADERS, PASSWORD, add_user

ASK, USE = "/api/auth/sign-in-link", "/api/auth/sign-in-link/use"
STAFF = "staff@platform.example"


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


def ask(app: FastAPI, email: str, path: str = ASK) -> tuple[int, object]:
    answer = TestClient(app).post(path, json={"email": email}, headers=HEADERS)
    return answer.status_code, answer.json()


def use(client: TestClient, token: str) -> int:
    return client.post(USE, json={"token": token}, headers=HEADERS).status_code


def token_in(outbox: LogEmail) -> str:
    text = outbox.sent[-1].text
    assert "/sign-in-link?token=" in text
    return text.split("/sign-in-link?token=")[1].split()[0]


def test_a_link_signs_a_person_in_once_and_is_audited(
    app: FastAPI, outbox: LogEmail, owner_engine: Engine
) -> None:
    status, _ = ask(app, f"  {ADMIN.upper()} ")
    assert status == 202
    assert [e.to for e in outbox.sent] == [ADMIN]
    assert outbox.sent[-1].subject == "Your Outbound sign-in link"
    token = token_in(outbox)

    browser = TestClient(app)
    assert browser.get(f"/sign-in-link?token={token}").status_code in (200, 404)  # uses nothing
    assert browser.get(USE).status_code in (404, 405)
    signed = browser.post(USE, json={"token": token}, headers=HEADERS)
    assert signed.status_code == 200, signed.text
    assert signed.json()["user"]["email"] == ADMIN
    assert browser.get("/api/auth/me").status_code == 200

    again = TestClient(app).post(USE, json={"token": token}, headers=HEADERS)
    assert again.status_code == 400 and again.json()["code"] == "link_invalid"
    with owner_engine.connect() as connection:
        used = connection.execute(
            select(AuditRow.actor_user_id).where(AuditRow.action == "signed_in_by_link")
        ).all()
    assert [str(row[0]) for row in used] == [signed.json()["user"]["id"]]
    # The password still works: a link changes nothing about the account.
    assert (
        TestClient(app)
        .post("/api/auth/login", json={"email": ADMIN, "password": PASSWORD}, headers=HEADERS)
        .status_code
        == 200
    )


def test_it_needs_the_write_header_and_a_real_token(app: FastAPI, outbox: LogEmail) -> None:
    ask(app, ADMIN)
    token = token_in(outbox)
    assert TestClient(app).post(USE, json={"token": token}).status_code == 403
    assert use(TestClient(app), "made-up") == 400
    assert use(TestClient(app), token) == 200


def test_a_newer_link_retires_the_earlier_one(app: FastAPI, outbox: LogEmail) -> None:
    ask(app, ADMIN)
    first = token_in(outbox)
    ask(app, ADMIN)
    second = token_in(outbox)
    assert use(TestClient(app), first) == 400
    assert use(TestClient(app), second) == 200


def test_a_link_expires_after_fifteen_minutes(
    app: FastAPI, outbox: LogEmail, owner_engine: Engine
) -> None:
    before = utcnow()
    ask(app, ADMIN)
    token = token_in(outbox)
    with owner_engine.begin() as connection:
        expires = connection.execute(select(AuthTokenRow.expires_at)).scalar_one()
        assert timedelta(minutes=14) < expires - before < timedelta(minutes=16)
        connection.execute(update(AuthTokenRow).values(expires_at=utcnow() - timedelta(seconds=1)))
    assert use(TestClient(app), token) == 400


def test_a_reset_link_is_not_a_sign_in_link(app: FastAPI, outbox: LogEmail) -> None:
    ask(app, ADMIN, "/api/auth/password/forgot")
    token = outbox.sent[-1].text.split("reset-password?token=")[1].split()[0]
    assert use(TestClient(app), token) == 400


def test_unknown_disabled_and_staff_get_the_same_answer_and_no_email(
    app: FastAPI, outbox: LogEmail
) -> None:
    known = ask(app, ADMIN)
    outbox.sent.clear()
    gone = add_user(app, "gone@customer.example")
    with app.state.identity._identity() as ids:
        ids.users.set_status(gone, UserStatus.DISABLED)
        ids.commit()
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    add_user(app, "root@platform.example", platform_role=PlatformRole.SUPERADMIN)
    for email in (
        "nobody@x.example",
        "gone@customer.example",
        STAFF,
        "root@platform.example",
        "not an address",
    ):
        assert ask(app, email) == known, email
    assert outbox.sent == []


@pytest.mark.parametrize("role", [PlatformRole.ADMIN, PlatformRole.SUPERADMIN, None])
def test_an_account_that_changed_since_the_link_was_sent_cannot_use_it(
    app: FastAPI, outbox: LogEmail, role: PlatformRole | None
) -> None:
    person = add_user(app, "later@customer.example")
    ask(app, "later@customer.example")
    token = token_in(outbox)
    with app.state.identity._identity() as ids:
        if role is None:
            ids.users.set_status(person, UserStatus.DISABLED)
        else:
            ids.users.set_platform_role(person, role)
        ids.commit()
    client = TestClient(app)
    refused = client.post(USE, json={"token": token}, headers=HEADERS)
    assert refused.status_code == 400 and refused.json()["code"] == "link_invalid"
    assert client.get("/api/auth/me").status_code == 401


def test_a_new_password_retires_an_open_link(app: FastAPI, outbox: LogEmail) -> None:
    ask(app, ADMIN)
    link = token_in(outbox)
    ask(app, ADMIN, "/api/auth/password/forgot")
    reset = outbox.sent[-1].text.split("reset-password?token=")[1].split()[0]
    done = TestClient(app).post(
        "/api/auth/password/reset",
        json={"token": reset, "password": "A different long passphrase 42!"},
        headers=HEADERS,
    )
    assert done.status_code == 200, done.text
    assert use(TestClient(app), link) == 400


@pytest.mark.parametrize(
    ("path", "purpose"),
    [(ASK, AuthTokenPurpose.SIGN_IN), ("/api/auth/password/forgot", AuthTokenPurpose.RESET)],
)
def test_asking_too_often_sends_nothing_more_and_answers_the_same(
    app: FastAPI, outbox: LogEmail, owner_engine: Engine, path: str, purpose: AuthTokenPurpose
) -> None:
    answers = [ask(app, ADMIN, path) for _ in range(5)]
    answers += [ask(app, "nobody@x.example", path) for _ in range(5)]
    assert len({str(a) for a in answers}) == 1 and answers[0][0] == 202
    assert len(outbox.sent) == 3  # per address
    with owner_engine.connect() as connection:
        made = connection.execute(
            select(AuthTokenRow.id).where(AuthTokenRow.purpose == purpose)
        ).all()
    assert len(made) == 3


def test_one_client_is_limited_across_addresses(app: FastAPI, outbox: LogEmail) -> None:
    for n in range(12):
        add_user(app, f"p{n}@customer.example")
    for n in range(12):
        assert ask(app, f"p{n}@customer.example")[0] == 202
    assert len(outbox.sent) == 10


def test_the_limit_frees_up_after_its_window_and_refusals_do_not_extend_it() -> None:
    limit = LinkRequestLimit(per_address=2, per_client=3, window=100)
    assert limit.allow("a", "c", now=0) and limit.allow("a", "c", now=1)
    assert not limit.allow("a", "c", now=2)
    assert limit.allow("b", "c", now=3)  # the refusal was not counted against the client
    assert not limit.allow("d", "c", now=4)
    assert limit.allow("d", "other", now=4)
    assert limit.allow("a", "c", now=102)
