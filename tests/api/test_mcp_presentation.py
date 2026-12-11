"""Concise MCP answers tell a person what the web app would, never the engine's raw errors.

A stopped lead reads "Stopped at research: a data provider's usage limit was reached", with
what to do; it never shows an exception name, a vendor, "(system)", more tries than allowed or
a retry time already gone. Detailed answers keep every raw field (``test_mcp.py`` checks they
equal the web routes).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.api.mcp import present
from outbound.domain.enums import CompanySource, CompanyStatus, FailureKind, WorkspaceKind
from tests.api.conftest import ADMIN
from tests.api.test_mcp import call, token_for

LIMIT = "BudgetExceeded: tavily: vendor plan or pay-as-you-go limit reached"
BROKE = "StageFailure: the site could not be read"
# What must never reach a person in a concise answer.
LEAKS = ("BudgetExceeded", "tavily", "StageFailure", "(system)", "new to failed", "6 of 5")


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def stopped_lead(app: FastAPI, ws: str, domain: str, error: str, tries: int = 6) -> str:
    """A lead that failed at research ``tries`` times, its retry time long gone."""
    with app.state.container.uow(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.DISCOVERY)
        version = company.row_version
        for n in range(tries):
            if n:
                version = uow.companies.transition(
                    company.id, CompanyStatus.NEW, expected_version=version,
                    reason="retry after research failed",
                ).row_version  # fmt: skip
            version = uow.companies.transition(
                company.id, CompanyStatus.FAILED, expected_version=version,
                failed_stage="research", last_error=error, failure_kind=FailureKind.ERROR,
                next_action_at=datetime.now(UTC) - timedelta(days=3),
            ).row_version  # fmt: skip
        uow.commit()
        return str(company.id)


def leaks(answer: Any) -> list[str]:
    text = json.dumps(answer)
    return [word for word in LEAKS if word in text]


def test_a_stopped_lead_reads_as_the_app_says_it_in_every_concise_answer(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    stopped_lead(app, ws, "greptile.com", BROKE)
    token = token_for(app, ADMIN, ws)
    [row] = call(client, token, "search_leads", bucket="decision")["items"]
    assert row["state"] == "Stopped at research", row
    assert row["why"] == "The site could not be read."
    assert "A retry can fix it" in row["next_step"] and row["tries"] == "5 of 5"
    assert not {"last_error", "failure_kind", "failed_stage", "next_action_at", "attempts"} & set(
        row
    )
    briefing = call(client, token, "get_briefing")
    [group] = briefing["decisions_by_reason"]
    assert group["count"] == 1 and group["state"] == "Stopped at research"
    activity = call(client, token, "get_lead_activity", company="greptile.com")
    assert activity["state"] == "Stopped at research"
    stops = [line for line in activity["recent"] if line["what"].startswith("Stopped")]
    assert stops and stops[-1].get("times", 1) >= 2  # five identical failures, folded
    assert all(line["by"] == "the engine" for line in activity["recent"])
    lead = call(client, token, "get_lead", company="greptile.com")
    for answer in (row, briefing, activity, lead):
        assert leaks(answer) == [], leaks(answer)


def test_the_raw_record_is_still_there_when_asked_for_in_detail(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    stopped_lead(app, ws, "greptile.com", LIMIT)
    token = token_for(app, ADMIN, ws)
    [row] = call(client, token, "search_leads", response_format="detailed")["items"]
    assert "usage limit" in row["last_error"] and "tavily" not in row["last_error"]
    assert row["attempts"] == 5  # never past the limit
    activity = call(
        client, token, "get_lead_activity", company="greptile.com", response_format="detailed"
    )
    assert "timeline" in activity and "email_search" in activity


# ------------------------------------------------------------------ the wording itself

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("raw", "plain"),
    [
        (LIMIT, "A data provider's usage limit was reached, so this step could not run."),
        (
            "StageFailure: no valid email found for 2 contact(s)",
            "No valid email found for 2 contact(s).",
        ),
        ("TimeoutError: read timed out", "A website or data provider did not answer in time."),
        ("ValueError: describe the ideal customer first", "Describe the ideal customer first."),
        (None, None),
    ],
)
def test_failure_messages_lose_their_exception_and_vendor_names(
    raw: str | None, plain: str | None
) -> None:
    assert present.plain_reason(raw) == plain


def lead(**fields: Any) -> dict[str, Any]:
    return {"id": "1", "domain": "a.com", "name": "A", "attempts": 0, "max_tries": 5, **fields}


def test_what_a_lead_shows_for_each_way_it_can_stand() -> None:
    no_person = lead(status="failed", failure_kind="no_person", bucket="screened_out")
    assert present.outcome(no_person, NOW)["state"] == "No decision-maker found"
    assert "outcome" in present.outcome(no_person, NOW)["next_step"]
    retrying = lead(
        status="failed", failure_kind="error", bucket="working", attempts=2,
        failed_stage="email", next_action_at=(NOW + timedelta(hours=1)).isoformat(),
    )  # fmt: skip
    said = present.outcome(retrying, NOW)
    assert said["state"] == "Trying again (try 2 of 5)" and "next_try_at" in said
    linkedin = lead(status="failed", failure_kind="no_email", bucket="ready", has_linkedin=True)
    assert present.outcome(linkedin, NOW)["state"] == "LinkedIn message ready"
    held = lead(status="held", hold_reason="catch_all_unverified", bucket="decision")
    assert present.outcome(held, NOW)["state"] == "Held: Address not proven"
    waiting = lead(status="qualified", credit_wait_step="contacts", bucket="working")
    assert present.outcome(waiting, NOW)["state"] == "Waiting for AI credits"
    assert present.outcome(lead(status="copy_ready"), NOW) == {"state": "Email ready to approve"}


def test_a_job_title_that_is_only_the_company_name_is_left_out() -> None:
    row = present.lead_row(
        lead(status="copy_ready", summary={"contact_name": "Ian", "contact_title": "Zep AI"},
             name="Zep AI"),
        NOW,
    )  # fmt: skip
    assert row["contact"] == "Ian"


def test_review_rows_carry_a_preview_and_only_notes_that_matter() -> None:
    body = "word " * 200
    row = present.review_row(
        {
            "message": {"id": "m", "subject": "Hi", "generated_body": body, "step": 1},
            "company": {"id": "c", "name": "A", "domain": "a.com"},
            "contact": {"full_name": "Ian", "title": "CTO"},
            "flagged": False,
            "skips": [{"kind": "policy", "text": "country rules are switched off"}],
        }
    )
    assert len(row["preview"]) <= present.PREVIEW + 1 and row["preview"].endswith("…")
    assert "notes" not in row and "check_this" not in row and row["to"] == "Ian, CTO"


def test_candidates_reports_and_credits_use_plain_words() -> None:
    candidate = present.candidate_row(
        {"id": "x", "name": "ForceAI", "verdict": "over_limit", "sources": ["yc_directory"],
         "reason": "fits; the run had found enough", "description": "# ForceAI\n## About\n**AI**"}
    )  # fmt: skip
    assert candidate["decision"].startswith("Fits; kept for the next run")
    assert "found_in" not in candidate and "#" not in candidate["about"]
    assert "why" not in candidate
    funnel = present.report(
        "funnel",
        {"days": 7, "named": 10, "judged": 9, "leads": 5, "lead_share": 0.5,
         "verdicts": {"accepted": 5, "rejected": 4}, "outcomes": {"failed:research": 3},
         "vendors": [{"provider": "tavily", "calls": 10, "errors": 7, "error_rate": 0.7}]},
    )  # fmt: skip
    assert funnel["where_the_leads_are_now"] == {"Stopped at research": 3}
    assert "services_with_failures" not in funnel and "tavily" not in json.dumps(funnel)
    cost = present.report("cost", {"total": 611052, "by_provider": {"hunter": 1000}})
    assert cost["unit"] == "AI credits" and cost["total"] == 611.1
    assert "by_service" not in cost and "hunter" not in json.dumps(cost)
    assert present.credits({"used_milli": 307185, "remaining_milli": 0, "allowance": 300}) == {
        "used": 307, "left": 0, "allowance": 300, "over_allowance": 7, "unlimited": None,
    }  # fmt: skip


def test_discovery_that_cannot_run_does_not_promise_a_time() -> None:
    paused = present.discovery({"reason": "no_credits", "next_search": NOW.isoformat()})
    assert "searches_next" not in paused and "AI credits" in paused["paused_because"]
    due = present.discovery({"reason": None, "next_search": NOW.isoformat()})
    assert due["searches_next"] == NOW.isoformat()


def test_a_run_whose_every_lead_stopped_does_not_read_as_a_success() -> None:
    row = present.run_row(
        {"id": "r", "status": "succeeded", "params": {"mode": "discovery"},
         "counts": {"research": {"failed": 10}, "discovery": {"new leads": 10}},
         "credits_milli": 0}
    )  # fmt: skip
    assert row["status"] == "finished, but every lead stopped"
    assert row["outcome"] == "10 new leads found; 10 stopped."


# ------------------------------------------------------------------ from the long chat tests


def test_every_answer_suggests_what_to_ask_next(client: TestClient, app: FastAPI, ws: str) -> None:
    stopped_lead(app, ws, "greptile.com", LIMIT)
    token = token_for(app, ADMIN, ws)
    leads = call(client, token, "search_leads")
    assert leads["follow_ups"] and leads["follow_ups"][0] == "Why did greptile.com stop?"
    briefing = call(client, token, "get_briefing")
    assert "Why did greptile.com stop?" in briefing["follow_ups"]
    assert call(client, token, "get_overview")["follow_ups"]


def test_a_search_that_matches_nothing_says_what_to_do(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    found = call(client, token, "search_leads", query="lumen labz")
    assert found["total"] == 0 and "Check the spelling" in found["note"]


def test_adding_says_each_row_plainly_in_the_order_given(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    rows = [
        {"website": "lumenlabs.com", "person": "Ana Diaz", "title": "CTO"},
        {"website": "http//bad"},
        {"website": "lumenlabs.com"},
        {"company": "Acme", "country": "US"},
    ]
    checked = call(client, token, "add_targets", targets=rows, check_only=True)["rows"]
    assert [r["row"] for r in checked] == [1, 2, 3, 4]
    assert checked[0]["person"] == "Ana Diaz, CTO"
    assert "not a website" in checked[1]["why"], checked[1]
    assert checked[2]["result"] == "Same as row 1"
    assert "validate" not in json.dumps(checked)


def test_retrying_is_offered_only_when_it_can_help() -> None:
    no_person = lead(
        status="failed", failure_kind="error", bucket="decision", failed_stage="contacts",
        last_error="StageFailure: everyone a search found works at another company: add a "
        "person you know on the lead page",
    )  # fmt: skip
    said = present.outcome(no_person, NOW)
    assert said["retry_helps"] is False and "add a person" in said["next_step"]
    broke = lead(status="failed", failure_kind="error", bucket="decision", last_error=LIMIT)
    assert present.outcome(broke, NOW, credits_left=0)["next_step"].endswith(
        present.NO_CREDITS.strip()
    )
    assert "outbound_" not in json.dumps(present.outcome(broke, NOW))


def test_a_missing_mailbox_is_said_first() -> None:
    setup = {"items": [{"key": "mailbox", "status": "missing", "title": "A mailbox connected"}]}
    [said] = present.blockers(setup) or []
    assert "No mailbox is connected" in said
    assert present.blockers({"items": [{"key": "mailbox", "status": "ok"}]}) is None


def test_a_draft_names_services_and_people_plainly() -> None:
    found = {
        "item": {
            "message": {"id": "m", "lint_report": {"flagged": True, "issues": [
                {"rule": "length", "message": "Too long: 180 words"}]}},
            "company": {"name": "A", "research": {"summary": "x"}},
            "contact": {"emails": [{"found_by": "hunter", "verified_by": "myemailverifier",
                                    "provenance": "api_database", "status": "valid"}]},
            "flagged": True,
            "skips": [{"kind": "policy", "text": "country rules are switched off"}],
        },
        "notes": ["Found by discovery (yc_directory)"],
        "history": [{"what": "written", "actor": "system"}],
    }  # fmt: skip
    plain = present.draft(found)
    text = json.dumps(plain)
    assert not {"hunter", "myemailverifier", "yc_directory", "api_database", "research"} & {
        w
        for w in ("hunter", "myemailverifier", "yc_directory", "api_database", "research")
        if w in text
    }
    assert plain["item"]["check_this"] == "Flagged: Too long: 180 words"
    assert plain["history"][0]["actor"] == "the engine" and "notes" not in plain["item"]


def test_candidates_say_why_most_were_rejected() -> None:
    rows = [
        {"verdict": "rejected", "reason": "Not US-based"},
        {"verdict": "rejected", "reason": "Not US-based."},
        {"verdict": "accepted", "reason": ""},
    ]
    said = present.candidate_summary(rows) or ""
    assert "2 does not fit the brief" in said and "Not US-based (2)" in said


def test_a_days_linkedin_list_has_one_person_per_company(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    from outbound.domain.enums import ContactSource

    with app.state.container.uow(ws) as uow:
        for domain, people in (("a.com", ("Pat", "Sam")), ("b.com", ("Lee",))):
            company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
            for rank, name in enumerate(people, start=1):
                contact = uow.contacts.add(
                    company.id, rank=rank, source=ContactSource.OPERATOR, full_name=name
                )
                uow.linkedin.create(
                    company_id=company.id, contact_id=contact.id, note="Hi", message="Hello",
                    issues=[],
                )  # fmt: skip
        uow.commit()
    token = token_for(app, ADMIN, ws)
    assert call(client, token, "list_linkedin_messages")["total"] == 3
    daily = call(client, token, "list_linkedin_messages", one_per_company=True)
    assert daily["total"] == 2
    assert sorted(r.get("others_here", 0) for r in daily["items"]) == [0, 1]
    assert call(client, token, "list_review_queue", hot=True, flagged=True)["total"] == 0


# ------------------------------------------------------------------ after an update


def test_a_session_the_server_no_longer_knows_makes_the_app_start_again(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    """After a deploy the API forgets its sessions; the old id answers 404, which the protocol
    says makes the app initialize again, and so fetch the current tool list."""
    token = token_for(app, ADMIN, ws)
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}",
        "Mcp-Session-Id": "a-session-from-before-the-deploy",
        "MCP-Protocol-Version": "2025-11-25",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    assert client.post("/mcp", json=body, headers=headers).status_code == 404
    assert call(client, token, "list_workspaces")["items"]  # a fresh session works


def test_an_app_with_an_old_tool_list_is_told_to_reconnect(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    from tests.api.test_mcp import refusal

    token = token_for(app, ADMIN, ws)
    gone = refusal(client, token, "outbound_tool_from_last_month")
    assert "renamed or removed in an update" in gone and "Reconnect" in gone
    moved = call(client, token, "web_app_only", action="change_campaign")
    assert "outbound_update_campaign" in moved["message"] and moved["done"] is False
    unknown = call(client, token, "web_app_only", action="paint_the_logo")
    assert "not one of the requests" in unknown["message"]


def test_a_lead_waiting_on_a_providers_limit_reads_as_waiting() -> None:
    """R-58: the engine waits on a vendor's limit, so the lead is not "stopped"."""
    waiting = lead(
        status="failed", failure_kind="error", bucket="working", failed_stage="research",
        last_error="VendorLimitReached: tavily: vendor plan or pay-as-you-go limit reached",
        next_action_at=(NOW + timedelta(hours=2)).isoformat(),
    )  # fmt: skip
    said = present.outcome(waiting, NOW)
    assert said["state"] == "Waiting for a data provider"
    assert "goes on by itself" in said["next_step"] and "next_try_at" in said
    assert "tavily" not in json.dumps(said)


def test_a_provider_wait_says_when_it_tries_again_and_when_the_limit_lifts() -> None:
    capped = lead(
        status="failed", failure_kind="error", bucket="working", failed_stage="research",
        last_error="VendorLimitReached: the platform's monthly limit for tavily is reached "
        "(resets 2027-01-01)",
        next_action_at=(NOW + timedelta(hours=3)).isoformat(),
    )  # fmt: skip
    said = present.outcome(capped, NOW)
    assert "it lifts on 2027-01-01" in said["why"]
    assert "It tries again at 2026-12-01 15:00 UTC" in said["next_step"]
    overdue = present.outcome({**capped, "next_action_at": NOW.isoformat()}, NOW)
    assert "due to try again now" in overdue["next_step"]
    assert present.limit_resets("no date here") is None


def test_a_funnels_two_lead_counts_are_both_said() -> None:
    funnel = present.report(
        "funnel",
        {"days": 7, "named": 10, "judged": 9, "leads": 12, "became_leads": 8, "lead_share": 0.8,
         "verdicts": {}, "outcomes": {}, "vendors": []},
    )  # fmt: skip
    assert funnel["became_leads_from_discovery"] == 8 and funnel["leads_added_by_any_route"] == 12


# ------------------------------------------------------------------ from the eight longer chats


def test_suggestions_never_offer_a_change_in_one_tap() -> None:
    checked = present.follow_ups("add_targets", {"checked_only": True}, {})
    assert checked and not any(s.lower().startswith("yes") for s in checked)
    edit = present.follow_ups("update_campaign", {"saved": False}, {})
    assert not any("save" in s.lower() for s in edit)
    stopped = present.follow_ups(
        "get_lead_activity", {"company": "Greptile", "state": "Stopped at research",
                              "retry_helps": True}, {}
    )  # fmt: skip
    assert not any(s.startswith("Retry") for s in stopped)


def test_a_retry_with_no_credits_left_says_it_must_wait() -> None:
    broke = lead(status="failed", failure_kind="error", bucket="decision",
                 last_error="StageFailure: the site could not be read")  # fmt: skip
    said = present.outcome(broke, NOW, credits_left=0)
    assert said["retry_helps"] is True and "Not until AI credits renew" in said["next_step"]


def test_a_candidate_research_turned_away_counts_as_not_fitting() -> None:
    row = {"verdict": "accepted", "lead_status": "disqualified", "lead_fit": 50, "reason": ""}
    assert present.candidate_row(row)["decision"].startswith("Added, then did not fit")
    said = present.candidate_summary([row, {"verdict": "accepted", "reason": ""}]) or ""
    assert "1 added as a lead" in said and "1 added, then did not fit" in said


def test_the_senders_own_details_stay_out_of_a_concise_answer() -> None:
    shown = present.sender_profile(
        {"sender_name": "Rae", "company": "Acme", "postal_address": "1 Road",
         "contact_info": "rae@acme.example", "offer": "Agents"}
    )  # fmt: skip
    assert "postal_address" not in shown and "contact_info" not in shown
    assert shown["offer"] == "Agents" and "web app" in shown["contact_details"]


def test_facts_lose_their_raw_web_links() -> None:
    assert present.no_links("Raised $5M (https://www.google.com/url?q=x)") == "Raised $5M"


def test_a_misspelt_lead_gets_a_suggestion(client: TestClient, app: FastAPI, ws: str) -> None:
    stopped_lead(app, ws, "greptile.com", LIMIT)
    token = token_for(app, ADMIN, ws)
    found = call(client, token, "search_leads", query="greptle")
    assert found["total"] == 0 and "Did you mean greptile.com?" in found["note"], found["note"]


def test_honest_answers_for_what_outbound_cannot_do(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    remind = call(client, token, "web_app_only", action="reminder")
    assert "no reminders" in remind["message"]
    gone = call(client, token, "web_app_only", action="remove_my_data")
    assert gone["web_url"].endswith("/remove-my-data") and "/w/" not in gone["web_url"]


# ------------------------------------------------------------------ hot-lead triage


def test_each_hot_lead_gets_one_next_action() -> None:
    hot = lead(status="copy_ready", bucket="ready", web_url="L")
    email = {"subject": "Hi", "web_url": "R", "message_id": "m"}
    assert present.triage_row(hot, email, None, NOW, 10)["action"] == "Approve the email"
    flagged = {**email, "check_this": "Flagged: too long"}
    row = present.triage_row(hot, flagged, None, NOW, 10)
    assert row["action"].startswith("Fix the flagged") and row["why"] == "Flagged: too long"
    note = {"person": "Pat", "web_url": "K", "linkedin_id": "l1"}
    both = present.triage_row(hot, email, note, NOW, 10)
    assert both["action"] == "Approve the email" and both["linkedin_ready"]  # email first
    only = present.triage_row(lead(status="failed", failure_kind="no_email", bucket="ready",
                                   has_linkedin=True), None, note, NOW, 10)  # fmt: skip
    assert only["action"] == "Send the LinkedIn message" and only["do_it_at"] == "K"
    nobody = lead(status="failed", failure_kind="no_person", bucket="decision", web_url="L")
    assert present.triage_row(nobody, None, None, NOW, 10)["action"] == "Add a person"
    broke = lead(status="failed", failure_kind="error", bucket="decision", failed_stage="email",
                 last_error="StageFailure: the site could not be read")  # fmt: skip
    assert present.triage_row(broke, None, None, NOW, 10)["action"] == "Retry"
    assert present.triage_row(broke, None, None, NOW, 0)["action"] == "Wait"
    held = lead(status="held", hold_reason="catch_all_resolving", bucket="working")
    assert present.triage_row(held, None, None, NOW, 10)["action"] == "Wait"
    counts = present.triage_counts([{"action": "Wait"}, {"action": "Wait"}, {"action": "Retry"}])
    assert counts == {"Retry": 1, "Wait": 2}


def test_a_job_seekers_actions_say_note_not_email() -> None:
    seeker = WorkspaceKind.JOB_SEEKER
    hot = lead(status="copy_ready", bucket="ready", web_url="L")
    email = {"subject": "Hi", "web_url": "R", "message_id": "m"}
    row = present.triage_row(hot, email, None, NOW, 10, seeker)
    assert row["action"] == "Approve the note"
    flagged = present.triage_row(hot, {**email, "check_this": "Flagged"}, None, NOW, 10, seeker)
    assert flagged["action"] == "Fix the flagged note, then approve"
    assert present.triage_row(hot, email, None, NOW, 10, WorkspaceKind.SELLER)["action"] == (
        "Approve the email"
    )
    assert present.triage_counts([row]) == {"Approve the note": 1}
    assert present.seller_wording("Approve the note") == "Approve the email"


def test_the_triage_lists_hot_leads_with_counts(client: TestClient, app: FastAPI, ws: str) -> None:
    with app.state.container.uow(ws) as uow:
        company = uow.companies.create(domain="hot.example", source=CompanySource.MANUAL)
        version = uow.companies.update_fields(
            company.id, {"fit_score": 92}, actor="system", expected_version=company.row_version
        ).row_version
        uow.companies.transition(
            company.id, CompanyStatus.FAILED, expected_version=version, failed_stage="contacts",
            last_error="no decision-maker", failure_kind=FailureKind.NO_PERSON,
        )  # fmt: skip
        uow.companies.create(domain="cold.example", source=CompanySource.MANUAL)
        uow.commit()
    token = token_for(app, ADMIN, ws)
    found = call(client, token, "triage_hot_leads")
    assert found["total"] == 1 and found["counts"] == {"Add a person": 1}
    [row] = found["items"]
    assert (
        row["n"] == 1
        and row["name"] == "hot.example"
        and row["do_it_at"].endswith(f"/leads/{company.id}")
    )
    assert call(client, token, "triage_hot_leads", action="Retry")["total"] == 0


def test_a_saved_plan_reads_plainly_in_the_activity() -> None:
    said = present._event_text(
        {"type": "lead_plan_set", "data": {"choice": "skip", "until": "2027-03-01T00:00:00Z"}}
    )
    assert said == "Plan saved: Skip until 2027-03-01"
    assert present._event_text({"type": "lead_plan_cleared", "data": {}}) == "Plan cleared"
    assert present.plan_text({"choice": "wait", "note": "after the call"}) == (
        "Wait: after the call"
    )


# ------------------------------------------------------------------ fourth round of long chats


def test_a_plan_for_linkedin_steers_the_triage_and_one_person_gets_one_channel() -> None:
    hot = lead(status="copy_ready", bucket="ready", web_url="L")
    email = {"subject": "Hi", "web_url": "R", "to": "Pat Lee, CEO", "message_id": "m"}
    note = {"person": "Pat Lee", "web_url": "K", "linkedin_id": "l1"}
    row = present.triage_row(hot, email, note, NOW, 10)
    assert row["action"] == "Approve the email" and "send one, not both" in row["one_channel"]
    planned = present.triage_row({**hot, "plan": {"choice": "linkedin"}}, email, note, NOW, 10)
    assert planned["action"] == "Send the LinkedIn message" and planned["do_it_at"] == "K"


def test_a_recruiter_is_not_the_person_picked_to_write_to() -> None:
    recruiter = {"person": "Sam", "title": "Senior GTM Recruiter"}
    founder = {"person": "Ana", "title": "Co-founder & CEO"}
    assert present.better_contact(recruiter, founder, None) is True
    assert present.better_contact(founder, recruiter, None) is False
    assert present.better_contact(founder, {"person": "Lee", "title": "CTO"}, "Lee") is True


def test_a_plans_date_shows_when_it_is_due_and_when_it_was_saved() -> None:
    plan = {"choice": "wait", "until": "2020-01-01T00:00:00Z", "updated_at": "2019-12-01T09:00:00Z"}
    assert present.plan_is_due(plan, NOW) is True
    assert (present.plan_text(plan) or "").endswith("(saved 2019-12-01)")
    assert present.plan_is_due({"choice": "skip"}, NOW) is False


def test_settings_and_the_sender_profile_are_short_and_say_no_address() -> None:
    settings = present.workspace_settings(
        {"email_min_words": 120, "breaker": {"x": 1}, "few_shot_examples": True,
         "reply_webhook_url": "https://hooks.example/secret"}
    )  # fmt: skip
    assert settings == {"Shortest email (words)": 120, "Reply webhook url": "set"}
    profile = present.sender_profile(
        {"company_name": "Acme", "case_studies": ["a", "b", "c", "d"], "postal_address": "1 Rd"}
    )
    assert profile["case_studies"] == ["a", "b", "c"] and profile["case_studies_more"] == 1
    assert "postal_address" not in profile


def test_activity_advice_knows_there_are_no_credits() -> None:
    broke = lead(status="failed", failure_kind="error", bucket="decision", failed_stage="email",
                 last_error="StageFailure: the site could not be read")  # fmt: skip
    said = present.activity(broke, {"stages": []}, [], 5, NOW, 0)
    assert "Not until AI credits renew" in said["next_step"]
