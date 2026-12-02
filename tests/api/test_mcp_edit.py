"""Editing the sender profile and campaigns from a chat app: the same checks as the web app,
a preview with check_only, only the fields given change, and the usual refusals."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.domain.enums import MembershipRole
from tests.api.conftest import ADMIN, add_user, sign_in
from tests.api.test_mcp import PEER, call, refusal, token_for


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def profile(app: FastAPI, ws: str) -> dict[str, Any]:
    return sign_in(app, ADMIN, ws).get("/api/settings/sender-profile").json()  # type: ignore[no-any-return]


def campaigns(app: FastAPI, ws: str) -> list[dict[str, Any]]:
    return sign_in(app, ADMIN, ws).get("/api/settings/campaigns").json()  # type: ignore[no-any-return]


def test_check_only_shows_the_profile_changes_and_saves_nothing(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    before = profile(app, ws)
    answer = call(
        client, token, "update_sender_profile",
        changes={"signature_name": "Ada Lovelace", "outreach_goal": "a 15-minute call"},
        check_only=True,
    )  # fmt: skip
    assert answer["saved"] is False
    assert {c["field"] for c in answer["changes"]} == {"signature_name", "outreach_goal"}
    signature = next(c for c in answer["changes"] if c["field"] == "signature_name")
    assert signature["after"] == "Ada Lovelace"
    assert answer["web_url"].endswith("/settings?tab=profile")
    assert profile(app, ws) == before


def test_saving_the_profile_changes_only_the_fields_given(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    call(client, token, "update_sender_profile",
         changes={"company_name": "Acme", "mission": "We fix ledgers."})  # fmt: skip
    answer = call(
        client, token, "update_sender_profile",
        changes={"value_propositions": ["Close the books in a day"]},
    )  # fmt: skip
    assert answer["saved"] is True
    saved = profile(app, ws)
    assert saved["company_name"] == "Acme" and saved["mission"] == "We fix ledgers."
    assert saved["value_propositions"] == ["Close the books in a day"]
    assert saved["reviewed_at"]  # every save is a review, as in the web app
    same = call(client, token, "update_sender_profile", changes={"company_name": "Acme"})
    assert same["changes"] == [] and same["saved"] is False


def test_an_empty_or_invalid_profile_change_is_refused_plainly(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    assert "Say what to change" in refusal(client, token, "update_sender_profile", changes={})
    refused = refusal(client, token, "update_sender_profile", changes={"greeting": "Yo"})
    assert "greeting" in refused and "Traceback" not in refused


def make_campaign(client: TestClient, token: str, name: str = "Fintech CFOs") -> dict[str, Any]:
    return call(
        client, token, "create_campaign", name=name, target_titles=["CFO"],
        brief={"summary": "UK fintechs", "must_haves": [{"text": "Regulated", "weight": 2}]},
    )  # fmt: skip


def test_a_campaign_is_created_paused_when_another_is_active(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    planned = call(client, token, "create_campaign", name="Plan", target_titles=["CTO"],
                   check_only=True)  # fmt: skip
    assert planned["saved"] is False
    assert all(c["name"] != "Plan" for c in campaigns(app, ws))
    had_active = any(c["status"] == "active" for c in campaigns(app, ws))
    first = make_campaign(client, token)
    assert first["saved"] is True
    assert first["campaign"]["icp_brief"]["must_haves"] == [{"text": "Regulated", "weight": 2}]
    if not had_active:
        assert first["campaign"]["status"] == "active"
    second = make_campaign(client, token, "Second")
    assert second["campaign"]["status"] == "paused" and "paused" in second["starts"]
    assert "already exists" in refusal(
        client, token, "create_campaign", name="second", target_titles=["CFO"]
    )


def test_a_campaign_and_its_brief_change_only_where_asked(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    made = make_campaign(client, token, "Brief test")["campaign"]
    preview = call(client, token, "update_campaign", campaign_id=made["id"], min_fit_score=70,
                   brief={"disqualifiers": ["Banks"]}, check_only=True)  # fmt: skip
    assert preview["saved"] is False
    assert {c["field"] for c in preview["changes"]} == {"min_fit_score", "brief.disqualifiers"}
    stored = next(c for c in campaigns(app, ws) if c["id"] == made["id"])
    assert stored["min_fit_score"] == 60
    saved = call(client, token, "update_campaign", campaign_id=made["id"], min_fit_score=70,
                 brief={"disqualifiers": ["Banks"]})  # fmt: skip
    assert saved["saved"] is True
    stored = next(c for c in campaigns(app, ws) if c["id"] == made["id"])
    assert stored["min_fit_score"] == 70
    brief = stored["icp_brief"]
    assert brief["disqualifiers"] == ["Banks"] and brief["summary"] == "UK fintechs"
    assert brief["must_haves"] == [{"text": "Regulated", "weight": 2}]
    assert "brief_gaps" in saved["campaign"]


def test_a_campaign_change_needs_a_campaign_and_a_field(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    assert "No campaign with that id" in refusal(
        client, token, "update_campaign", campaign_id="nope", name="x"
    )
    made = make_campaign(client, token, "Needs a field")["campaign"]
    assert "Say what to change" in refusal(client, token, "update_campaign", campaign_id=made["id"])


def test_a_read_only_token_cannot_edit(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws, read_only=True)
    for tool, arguments in (
        ("update_sender_profile", {"changes": {"company_name": "X"}}),
        ("update_campaign", {"name": "X"}),
        ("create_campaign", {"name": "X", "target_titles": ["CEO"]}),
    ):
        refused = refusal(client, token, tool, **arguments)
        assert "read-only" in refused, refused


def test_a_member_cannot_edit(client: TestClient, app: FastAPI, ws: str) -> None:
    peer = add_user(app, PEER, ws)
    token = token_for(app, PEER, ws)
    with app.state.container.identity() as ids:
        ids.memberships.set_role(ws, peer, MembershipRole.MEMBER)
        ids.commit()
    refused = refusal(client, token, "update_sender_profile", changes={"company_name": "X"})
    assert "admin" in refused


def test_switching_campaigns_stays_in_the_web_app(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    answer = call(client, token, "web_app_only", action="switch_campaign")
    assert answer["web_url"].endswith("/campaigns")
    assert "outbound_update_campaign" in answer["message"]


# ------------------------------------------------------------------ clearer previews


def test_a_preview_uses_the_web_apps_names_and_hides_the_senders_details(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    answer = call(
        client, token, "update_sender_profile",
        changes={"signature_title": "Founder", "contact_info": "new@example.com"},
        check_only=True,
    )  # fmt: skip
    rows = {c["field"]: c for c in answer["changes"]}
    assert rows["signature_title"]["label"] == "Signature title"
    assert rows["signature_title"]["after"] == "Founder"
    contact = rows["contact_info"]
    assert contact["label"] == "Contact details" and "before" not in contact
    assert "after" not in contact and "new@example.com" not in str(answer)


def test_a_campaign_preview_warns_about_the_proposed_titles_and_brief(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    made = make_campaign(client, token, "Warnings")["campaign"]
    preview = call(
        client, token, "update_campaign", campaign_id=made["id"],
        target_titles=["CFO", "Senior Recruiter"], brief={"keywords": ["fintech"]},
        check_only=True,
    )  # fmt: skip
    labels = {c["label"] for c in preview["changes"]}
    assert {"Job titles", "Brief → Keywords"} <= labels
    assert any("Senior Recruiter" in w and "recruiters" in w for w in preview["title_warnings"])
    created = call(client, token, "create_campaign", name="Plan B",
                   target_titles=["Talent Partner"], check_only=True)  # fmt: skip
    assert created["title_warnings"] and created["brief_gaps"]


def test_raising_the_minimum_fit_says_which_leads_it_affects(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    from outbound.domain.enums import CompanySource

    token = token_for(app, ADMIN, ws)
    made = make_campaign(client, token, "Impact")["campaign"]
    with app.state.container.uow(ws) as uow:
        for domain, fit in (("low.com", 50), ("edge.com", 62), ("high.com", 80)):
            company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
            uow.companies.update_fields(company.id, {"fit_score": fit}, actor="system",
                                        expected_version=company.row_version)  # fmt: skip
        uow.commit()
    preview = call(client, token, "update_campaign", campaign_id=made["id"], min_fit_score=70,
                   check_only=True)  # fmt: skip
    impact = preview["impact"]
    assert impact["leads"] == 1 and impact["examples"] == ["edge.com"]
    assert "fall below" in impact["means"] and "keep their emails" in impact["means"]


def test_a_new_plan_says_what_it_replaced(client: TestClient, app: FastAPI, ws: str) -> None:
    from outbound.domain.enums import CompanySource

    with app.state.container.uow(ws) as uow:
        company = uow.companies.create(domain="plan.com", source=CompanySource.MANUAL)
        uow.commit()
    token = token_for(app, ADMIN, ws)
    first = call(client, token, "set_lead_plan", company_id=company.id, choice="wait")
    assert first["replaced"] is None
    second = call(client, token, "set_lead_plan", company_id=company.id, choice="skip",
                  note="not now")  # fmt: skip
    assert second["replaced"] == "Wait" and second["your_plan"] == "Skip: not now"


def test_hiring_titles_are_told_apart_from_decision_makers() -> None:
    from outbound.domain.ranking import is_hiring_role

    for title in ("Recruiter", "Senior GTM Recruiter", "Head of Talent", "HR Director",
                  "Technical Sourcer", "People Partner"):  # fmt: skip
        assert is_hiring_role(title), title
    for title in ("CTO", "Head of Engineering", "Founder", "VP Sales", "Chief People Officer"):
        assert not is_hiring_role(title), title


def test_the_campaign_page_warns_about_a_recruiter_title(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    made = make_campaign(client, token, "Web warning")["campaign"]
    call(client, token, "update_campaign", campaign_id=made["id"],
         target_titles=["CTO", "recruiters"])  # fmt: skip
    stored = next(c for c in campaigns(app, ws) if c["id"] == made["id"])
    assert any("recruiters" in w for w in stored["title_warnings"])
