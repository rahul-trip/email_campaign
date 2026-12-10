"""The hot-lead triage, shared by the web app's page and the chat tool: every hot lead, best
first, with the one thing to do next and where to do it (``mcp.present.triage_row``).

One function builds it for both, so the page and the chat never disagree. ``link`` turns a
path inside the workspace (``/leads/<id>``) into what the caller shows: the web app keeps the
path, the chat tool makes a full link.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from outbound.api.deps import Services
from outbound.api.mcp import present
from outbound.api.routers import leads as lead_routes
from outbound.api.routers import linkedin as linkedin_routes
from outbound.api.routers import review as review_routes
from outbound.api.routers import usage as usage_routes
from outbound.domain.enums import LinkedInState

MAX_HOT = 2000  # hot leads read for one triage


def _dump(value: Any) -> Any:
    if isinstance(value, list):
        return [_dump(v) for v in value]
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else value


def hot_lead_triage(
    svc: Services, link: Callable[[str], str], *, with_domain: bool = False
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Every hot lead's triage row, numbered, best fit first, and how many have each action.
    ``with_domain`` adds each company's website (the web app's logos); the chat's rows and a
    caller that does not ask are unchanged."""
    hot = _dump(
        lead_routes.companies(
            svc, status=None, hold_reason=None, campaign_id=None, q=None,
            waiting_for_credits=None, min_fit=None, hot=True, source=None,
            country=None, bucket=None, sort="fit", direction=None,
            include="summary", limit=MAX_HOT, offset=0,
        ).items
    )  # fmt: skip
    for row in hot:
        row["web_url"] = link(f"/leads/{quote(row['id'])}")
    emails: dict[str, dict[str, Any]] = {}
    for row in _dump(review_routes.queue(svc, limit=MAX_HOT, best=True, slim=True)):
        row["web_url"] = link(f"/review?message={quote(row['message']['id'])}")
        emails.setdefault(row["company"]["id"], present.review_row(row))
    contact = {r["id"]: (r.get("summary") or {}).get("contact_name") for r in hot}
    linkedin: dict[str, dict[str, Any]] = {}
    for row in _dump(
        linkedin_routes.drafts(
            svc, state=LinkedInState.DRAFTED, hot=True, q=None, min_fit=None,
            no_email=None, country=None, sort=None, direction=None,
            limit=MAX_HOT, offset=0,
        ).items
    ):  # fmt: skip
        row["web_url"] = link(f"/leads/{quote(row['item']['company_id'])}")
        shown = present.linkedin_row(row)
        key = row["item"]["company_id"]
        if present.better_contact(linkedin.get(key), shown, contact.get(key)):
            linkedin[key] = shown  # the lead's own contact, else not a recruiter
    credits = present.credits_left(_dump(usage_routes.usage(svc))["credits"])
    now = present.now()
    workspace_kind = svc.leads.workspace_kind()
    rows = [
        present.triage_row(
            r, emails.get(r["id"]), linkedin.get(r["id"]), now, credits, workspace_kind
        )
        for r in hot
    ]
    numbered = [
        {"n": i + 1, "kind": present.ACTION_KINDS.get(r["action"], "wait"), **r}
        for i, r in enumerate(rows)
    ]
    if with_domain:
        sites = {r["id"]: r.get("domain") for r in hot}
        for row in numbered:
            row["domain"] = sites.get(row["id"])
    return numbered, present.triage_counts(rows)
