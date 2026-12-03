"""The public page's quiet "Report this page" link (SUPPORT_EMAIL): only for one plain address,
with the page's own address in the body, nothing about the visitor, and never on the 404."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.api.proof_html import report_link
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.domain.enums import WorkspaceKind
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.test_public_proof_page import TOKEN, page_for, publish
from tests.stages.fakes import FakeLlm

PLACEHOLDER = "help@support.invalid"


def serve(
    engine: Engine, platform_engine: Engine, support: str, token: str = TOKEN
) -> tuple[FastAPI, Any]:
    settings = Settings(_env_file=None, support_email=support)
    container = container_for(settings, engine, platform_engine)
    app = create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=LogEmail())
    seeker = create_workspace(
        container.uow, container.platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER
    )
    publish(container.uow, seeker.id, page_for(container.uow, seeker.id, token=token))
    return app, seeker


def test_a_valid_address_makes_a_mailto_with_the_pages_own_address(
    engine: Engine, platform_engine: Engine, ws: str
) -> None:
    app, seeker = serve(engine, platform_engine, PLACEHOLDER)
    got = TestClient(app).get(f"/p/{seeker.slug}/{TOKEN}")
    assert got.status_code == 200 and "Report this page" in got.text
    href = got.text.split('class="report" href="')[1].split('"')[0].replace("&amp;", "&")
    parsed = urlparse(href)
    assert parsed.scheme == "mailto" and parsed.path == PLACEHOLDER
    query = parse_qs(parsed.query)
    assert query["subject"] == ["Report a page"]
    assert query["body"][0].endswith(f"/p/{seeker.slug}/{TOKEN}")  # the page, and nothing else
    assert "testclient" not in unquote(href)


def test_blank_gives_no_link_and_the_404_never_has_one(
    engine: Engine, platform_engine: Engine, ws: str
) -> None:
    app, seeker = serve(engine, platform_engine, "")
    assert "Report this page" not in TestClient(app).get(f"/p/{seeker.slug}/{TOKEN}").text
    app, seeker = serve(engine, platform_engine, PLACEHOLDER, "tok-" + "b" * 28)
    gone = TestClient(app).get(f"/p/{seeker.slug}/not-the-token")
    assert gone.status_code == 404 and "Report this page" not in gone.text


@pytest.mark.parametrize(
    "bad",
    [
        "not an address",
        "a@b",
        "a@b.invalid, c@d.invalid",
        'a"onmouseover="x@b.invalid',
        "a@b.invalid?bcc=c@d.invalid",
        "a@b.invalid\nBcc: c@d.invalid",
        "<script>@b.invalid",
        "javascript:alert(1)",
    ],
)
def test_an_invalid_or_hostile_setting_gives_no_link(bad: str) -> None:
    assert report_link(bad, "https://x.invalid/p/a/b") == ""


def test_the_address_is_percent_encoded_and_html_escaped() -> None:
    link = report_link(PLACEHOLDER, 'https://x.invalid/p/a/b?x=1&y="<z>')
    assert "<z>" not in link and '"<' not in link
    assert "%3C" in link and "%22" in link and "%26" in link
    assert link.count('"') == 4  # class and href only: nothing broke out of the attribute
