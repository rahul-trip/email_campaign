"""The workspace routes write the activity log and, for what erases data, bypasses a safety gate
or changes who can send, the audit log; both are best-effort and carry no personal data."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import MembershipRole
from tests.api.conftest import ADMIN, Api, add_user
from tests.api.test_endpoints import seed_review
from tests.api.test_mailbox_routes import box


@pytest.fixture
def app(app_and_services: tuple[FastAPI, Services]) -> FastAPI:
    return app_and_services[0]


def activity(app: FastAPI, event: str) -> list[dict[str, Any]]:
    with app.state.container.identity() as ids:
        return [e for e in ids.activity.recent(limit=500) if e["event"] == event]


def audit(app: FastAPI, action: str) -> list[dict[str, Any]]:
    with app.state.container.identity() as ids:
        return list(ids.audit.recent(action=action, limit=50))


def test_suppressing_a_company_writes_both_logs_without_the_domain(
    api: Api, app: FastAPI, ws: str
) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)
    assert api.post(f"/api/companies/{company_id}/suppress").status_code == 200
    [event] = activity(app, "company_suppressed")
    [row] = audit(app, "company_suppressed")
    assert event["category"] == "account" and event["workspace_id"] == ws
    assert row["target_type"] == "company" and row["target_id"] == company_id
    assert row["workspace_id"] == ws and row["data"]["channel"] == "web"
    assert "acme.com" not in f"{event} {row}"


def test_an_audit_row_carries_the_request_id(api: Api, app: FastAPI, ws: str) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)
    response = api.post(f"/api/companies/{company_id}/suppress")
    [row] = audit(app, "company_suppressed")
    assert row["data"]["request_id"] == response.headers["X-Request-ID"]


def test_skipping_the_country_rule_is_audited_and_revoking_it_too(
    api: Api, app: FastAPI, ws: str
) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)
    skipped = api.post(
        f"/api/companies/{company_id}/policy-skip",
        json={"from_stage": "contacts", "reason": "agreed with counsel"},
    )
    assert skipped.status_code == 200, skipped.text
    assert activity(app, "policy_skipped") and audit(app, "policy_skipped")
    assert api.delete(f"/api/companies/{company_id}/policy-skip").status_code == 200
    assert activity(app, "policy_skip_revoked") and audit(app, "policy_skip_revoked")


def test_a_mailbox_pause_and_resume_write_both_logs(
    api: Api, services: Services, app: FastAPI
) -> None:
    mailbox_id = box(services, "sam@quantra.example")
    assert api.post(f"/api/mailboxes/{mailbox_id}/pause").status_code == 200
    assert api.post(f"/api/mailboxes/{mailbox_id}/resume").status_code == 200
    for name in ("mailbox_paused", "mailbox_resumed"):
        assert len(activity(app, name)) == 1
        [row] = audit(app, name)
        assert row["target_id"] == mailbox_id
        assert "quantra" not in str(row)


def test_changing_workspace_settings_records_field_names_and_plain_values(
    api: Api, app: FastAPI
) -> None:
    assert api.put("/api/settings/workspace", json={"few_shot_examples": 2}).status_code == 200
    [row] = audit(app, "workspace_settings_changed")
    assert row["data"]["fields"] == ["few_shot_examples"]
    [changed] = row["data"]["changes"]
    assert changed["field"] == "few_shot_examples" and changed["after"] == 2
    assert changed["before"] != 2
    [event] = activity(app, "workspace_settings_changed")
    assert event["properties"]["fields"] == ["few_shot_examples"]


def test_deleting_a_lead_is_audited_with_counts_only(api: Api, app: FastAPI, ws: str) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)
    done = api.post(f"/api/companies/{company_id}/delete", json={"confirm_domain": "acme.com"})
    assert done.status_code == 200, done.text
    [row] = audit(app, "lead_deleted")
    assert row["target_id"] == company_id and row["data"]["contacts_removed"] == 1
    assert "acme" not in str(row) and "jane" not in str(row).lower()
    assert activity(app, "lead_deleted")


def test_changing_a_members_role_records_the_activity(api: Api, app: FastAPI, ws: str) -> None:
    member_id = add_user(app, "pat@customer.example", ws, MembershipRole.MEMBER)
    assert api.patch(f"/api/team/members/{member_id}", json={"role": "admin"}).status_code == 200
    [event] = activity(app, "member_role_changed")
    assert event["workspace_id"] == ws and event["category"] == "account"
    assert audit(app, "role_changed")


def test_a_failing_audit_write_does_not_break_the_route(
    api: Api, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("audit table is gone")

    monkeypatch.setattr("outbound.db.identity.AuditRepository.record", fail)
    assert api.post(f"/api/companies/{company_id}/suppress").status_code == 200
    assert not audit_rows_for(app, "company_suppressed")


def audit_rows_for(app: FastAPI, action: str) -> list[dict[str, Any]]:
    return audit(app, action)


def test_a_signed_in_admin_is_the_actor_of_the_audit_row(api: Api, app: FastAPI, ws: str) -> None:
    company_id, _ = seed_review(app.state.container.uow, ws)
    api.post(f"/api/companies/{company_id}/suppress")
    [row] = audit(app, "company_suppressed")
    with app.state.container.identity() as ids:
        user = ids.users.by_email(ADMIN)
    assert user is not None and row["actor_user_id"] == user.id


# ------------------------------------------------------------------ the guard

ROUTERS = Path(__file__).parents[2] / "outbound" / "api" / "routers"

# Every other mutating workspace route calls ``record_activity(`` or ``record_audit(``.
EXEMPT: dict[str, str] = {
    "conversations": "the conversations service records feedback, requests and replies",
    "invite_requests": "the identity service records invite_requested",
    "auth": "the identity service records sign-in, reset, password and account events",
    "oauth": "the OAuth service records an app's authorisation",
    "integrations:create_mcp_token": "the identity service records the token",
    "integrations:revoke_mcp_token": "the identity service records the token",
    "integrations:disconnect_mcp_app": "the OAuth service records the disconnect",
    "team": "the identity service records every team change",
    "me:create_workspace": "the identity service records the workspace",
    "me:request_workspace": "the identity service records the request",
    "me:request_to_join": "the identity service records the request",
    "me:mark_read": "reading a notification is not an event worth keeping",
    "me:set_marketing": "the identity service records the consent change",
    "review:check": "a re-check of the text changes nothing",
    "usage:request_credits": "the usage service records credits_requested",
    "candidate:upload_source": "the source is recorded when it is saved",
    "setup:reopen_mode": "a view switch, not an action",
    "setup:finish_reopen": "recorded as setup_reopened when it was opened",
    "settings:dismiss_brief_refresh": "keeps the brief as it is; nothing changed",
}


def _unrecorded() -> list[str]:
    missing = []
    for path in sorted(ROUTERS.glob("*.py")):
        if path.name in ("admin.py", "__init__.py"):
            continue
        source = path.read_text()
        for node in ast.parse(source).body:
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            verbs = {
                d.func.attr
                for d in node.decorator_list
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
            }
            if not verbs & {"post", "put", "patch", "delete"}:
                continue
            body = ast.get_source_segment(source, node) or ""
            key = f"{path.stem}:{node.name}"
            if "record_activity(" in body or "record_audit(" in body or ".record(" in body:
                continue
            if key in EXEMPT or path.stem in EXEMPT:
                continue
            missing.append(key)
    return missing


def test_every_mutating_workspace_route_records_or_says_why_not() -> None:
    assert _unrecorded() == []
