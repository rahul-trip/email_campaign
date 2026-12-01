"""How the MCP server words a lead for a person: outcomes first, as the web app does.

The engine records what broke in its own terms (``BudgetExceeded: tavily: ...``, ``failed``,
``attempts`` past the limit, a retry time already gone). The web app never shows those raw: a
lead "stopped at research" because "a data provider's limit was reached", with what happens next
(``web3/src/lib/status.ts::companyStatus``, ``web3/src/pages/Attention.tsx``). Concise MCP
answers use the same words, so a chat app tells the person what the web app would; a detailed
answer still carries every raw field.

Everything here works on the JSON the routes already return (``dump(...)``), so it cannot
change what the web app or the engine sees.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

# The step a lead stopped at, as the Failed leads page names it.
STEPS = {
    "research": "research",
    "gate": "qualification",
    "contacts": "finding people",
    "email": "finding the email address",
    "copy": "writing the email",
    "deliver": "the mailbox",
}

# What each status means to a person (``leadStatus`` in the web app).
STATUSES = {
    "new": "New",
    "researched": "Researched",
    "qualified": "Qualified",
    "contacts_found": "People found",
    "email_ready": "Email address ready",
    "copy_ready": "Email ready to approve",
    "held": "Held",
    "approved": "Approved",
    "in_sequence": "Emailed",
    "replied": "Replied",
    "completed": "Completed",
    "disqualified": "Did not fit",
    "rejected": "Rejected",
    "suppressed": "Opted out",
    "failed": "Stopped",
}

BUCKETS = {
    "ready": "Ready for you",
    "working": "The engine is on it",
    "decision": "Needs a decision",
    "screened_out": "Screened out",
    "done": "Done",
}

# A hold: its name, why it happened and what resolves it (``holdReason`` in the web app).
HOLDS: dict[str, tuple[str, str, str]] = {
    "country_unknown": (
        "Country unknown",
        "The country could not be worked out, and the rules depend on it.",
        "Set the country on the lead page, then release the hold.",
    ),
    "entity_unknown": (
        "Company type unknown",
        "UK rules allow cold email only to incorporated companies, and nothing proved this one is.",
        "Add a person who agreed to be contacted, or release it in the web app if you know "
        "it is a company.",
    ),
    "consent_required": (
        "Consent required",
        "The country or company type needs the person's consent before any email.",
        "Add the person who agreed to be contacted, with where their consent came from.",
    ),
    "catch_all_resolving": (
        "Checking the address",
        "The address is on a server that accepts anything; it is being checked (1 to 3 days).",
        "Nothing to do: the lead goes on by itself when the check answers.",
    ),
    "catch_all_unverified": (
        "Address not proven",
        "The address is on a server that accepts anything, and it could not be proven; an "
        "unproven address risks a bounce.",
        "Use Find email again on the lead page, add another person, or leave it held.",
    ),
    "linkedin_contacted": (
        "Messaged on LinkedIn",
        "You messaged this person on LinkedIn, so the email waits instead of reaching them at "
        "the same time.",
        "Release the hold on the lead page when you want the email written as well.",
    ),
    "needs_operator": (
        "Needs you",
        "The rules for this country are missing or incomplete.",
        "Review the country's rules in Settings, then choose where to resume on the lead page.",
    ),
}

# ``Name: `` and ``vendor: `` prefixes the engine puts before a message.
_PREFIX = re.compile(
    r"^\s*(?:[A-Z][A-Za-z]*(?:Error|Exception|Failure|Exceeded|Conflict)|[a-z_]+)\s*:\s*"
)
_TECH = re.compile(r"\b(?:http[s]?://\S+|status \d{3}|\d{3} [A-Z][a-z]+ Error)\b")


def _vendor_limit(raw: str) -> bool:
    text = raw.lower()
    return "budgetexceeded" in text or "limit reached" in text or "pay-as-you-go" in text


def plain_reason(raw: str | None) -> str | None:
    """A stored failure message in plain words: no exception names, vendors or codes."""
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    low = text.lower()
    if _vendor_limit(text):
        return "A data provider's usage limit was reached, so this step could not run."
    if "timed out" in low or "timeout" in low:
        return "A website or data provider did not answer in time."
    if "rate limit" in low or " 429" in low or "too many requests" in low:
        return "A data provider asked us to slow down."
    if "unauthorized" in low or " 401" in low or " 403" in low or "api key" in low:
        return "A data provider refused the request; the Outbound team has been told."
    while (stripped := _PREFIX.sub("", text, count=1)) != text:
        text = stripped
    text = _TECH.sub("", text).strip(" .;:")
    return (text[:1].upper() + text[1:] + ".") if text else "A step broke."


def clause(raw: str | None) -> str:
    """``plain_reason`` without its full stop, to sit inside a sentence."""
    return (plain_reason(raw) or "").rstrip(".")


def _future(at: str | None, now: datetime) -> str | None:
    if not at:
        return None
    try:
        when = datetime.fromisoformat(at)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return at if when > now else None


def tries(row: dict[str, Any]) -> str | None:
    """``"3 of 5"``, never more tries than allowed."""
    allowed = row.get("max_tries") or 0
    if not allowed or row.get("status") != "failed":
        return None
    return f"{min(row.get('attempts') or 0, allowed)} of {allowed}"


def outcome(row: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Where a lead stands, why, and what happens next, in the web app's words."""
    status = row.get("status") or ""
    bucket = row.get("bucket") or ""
    step = STEPS.get(row.get("failed_stage") or "", "a step")
    retry_at = _future(row.get("next_action_at"), now)
    kind = row.get("failure_kind")
    if row.get("credit_wait_step"):
        return {
            "state": "Waiting for AI credits",
            "why": "The workspace has no AI credits left this month.",
            "next_step": "It goes on by itself when credits renew or more are added.",
        }
    if status == "held":
        label, why, fix = HOLDS.get(
            row.get("hold_reason") or "", ("Held", "", "Open the lead page and decide.")
        )
        return {"state": f"Held: {label}", "why": why or None, "next_step": fix}
    if status != "failed":
        return {"state": STATUSES.get(status, status.replace("_", " ").capitalize())}
    if bucket == "ready":  # stopped, but a LinkedIn message is written for someone here
        return {
            "state": "LinkedIn message ready",
            "why": "No email could be sent, but a LinkedIn message is written for someone here.",
            "next_step": "Send it from LinkedIn (outbound_list_linkedin_messages), then say so.",
        }
    if kind == "no_person":
        why = "No decision-maker could be found or confirmed at this company."
        fix = "Add a person you know on the lead page, or use Find more people there."
        state = "No decision-maker found"
    elif kind == "no_email":
        why = "People were found, but none of their addresses could be proven."
        fix = "Use Find email again on the lead page, or add a person you know."
        state = "No email we could prove"
    else:
        raw = row.get("last_error") or ""
        why = plain_reason(raw) or f"The step {step} broke."
        state = f"Stopped at {step}"
        fix = (
            "Nothing is wrong with the lead. Retry it once the provider's limit resets "
            "(outbound_retry_lead, after asking the person)."
            if _vendor_limit(raw)
            else "Retry it (outbound_retry_lead, after asking the person) or open it in the "
            "web app."
        )
    if bucket == "screened_out":
        return {"state": state, "why": why, "next_step": "Nothing to do; this is an outcome."}
    if bucket == "working" and retry_at:
        return {
            "state": f"Trying again (try {tries(row)})",
            "why": why,
            "next_step": "It tries again by itself.",
            "next_try_at": retry_at,
        }
    return {"state": state, "why": why, "next_step": fix, "tries": tries(row)}


def lead_row(row: dict[str, Any], now: datetime) -> dict[str, Any]:
    """A lead on one line, for lists and the briefing."""
    summary = row.get("summary") or {}
    contact = summary.get("contact_name")
    title = summary.get("contact_title")
    if title and row.get("name") and title.strip().lower() == row["name"].strip().lower():
        title = None  # some sources give the company's name as the job
    found = {
        "id": row.get("id"),
        "name": row.get("name") or row.get("domain"),
        "domain": row.get("domain"),
        "bucket": BUCKETS.get(row.get("bucket") or "", row.get("bucket")),
        **outcome(row, now),
        "hot": row.get("hot") or None,
        "fit_score": row.get("fit_score"),
        "fit_reason": row.get("fit_reason"),
        "contact": f"{contact}, {title}" if contact and title else contact,
        "email": EMAIL_STATES.get(summary.get("email_status") or ""),
        "linkedin_ready": row.get("has_linkedin") or None,
        "country": row.get("country_code"),
        "web_url": row.get("web_url"),
    }
    return {k: v for k, v in found.items() if v is not None}


EMAIL_STATES = {
    "valid": "Proven",
    "catch_all_resolved": "Proven",
    "catch_all_pending": "Being checked",
    "catch_all_unverified": "Not proven",
    "unverified": "Not checked",
    "unknown": "Unknown",
    "invalid": "Invalid",
}

PREVIEW = 240


def preview(text: str | None, size: int = PREVIEW) -> str | None:
    """The start of a text, cut at a word, for a list row."""
    if not text:
        return None
    flat = " ".join(text.split())
    if len(flat) <= size:
        return flat
    return flat[:size].rsplit(" ", 1)[0] + "…"


# Notes about a draft that matter to the person; the rest is the engine talking to itself.
_QUIET_SKIPS = ("switched off", "you confirmed it")


def review_row(row: dict[str, Any]) -> dict[str, Any]:
    """An email waiting in Review, on one line: who, the subject and a preview."""
    message = row.get("message") or {}
    company = row.get("company") or {}
    contact = row.get("contact") or {}
    title = contact.get("title")
    if title and company.get("name") and title.strip().lower() == company["name"].lower():
        title = None
    notes = [
        s.get("text")
        for s in row.get("skips") or []
        if s.get("text") and not any(q in s["text"] for q in _QUIET_SKIPS)
    ]
    found = {
        "message_id": message.get("id"),
        "company_id": company.get("id"),
        "company": company.get("name") or company.get("domain"),
        "domain": company.get("domain"),
        "to": ", ".join(p for p in (contact.get("full_name"), title) if p) or None,
        "subject": message.get("subject"),
        "preview": preview(message.get("final_body") or message.get("generated_body")),
        "follow_up": (message.get("step") or 0) > 1 or None,
        "fit_score": company.get("fit_score"),
        "hot": company.get("hot") or None,
        "check_this": "The checker flagged something; read it before approving."
        if row.get("flagged")
        else None,
        "notes": notes or None,
        "written_at": message.get("created_at"),
        "web_url": row.get("web_url"),
    }
    return {k: v for k, v in found.items() if v is not None}


def linkedin_row(row: dict[str, Any]) -> dict[str, Any]:
    """A LinkedIn message to send, on one line."""
    item = row.get("item") or {}
    title = row.get("title")
    if title and row.get("company_name") and title.strip().lower() == row["company_name"].lower():
        title = None
    found = {
        "linkedin_id": item.get("id"),
        "company_id": item.get("company_id"),
        "person": row.get("person"),
        "title": title,
        "company": row.get("company_name") or row.get("domain"),
        "profile": row.get("profile"),
        "note": item.get("note"),
        "message_preview": preview(item.get("message")),
        "state": item.get("state"),
        "sent_at": item.get("sent_at"),
        "fit_score": row.get("fit_score"),
        "hot": row.get("hot") or None,
        "issues": item.get("issues") or None,
        "web_url": row.get("web_url"),
    }
    return {k: v for k, v in found.items() if v is not None}


VERDICTS = {
    "accepted": "Added as a lead",
    "over_limit": "Fits; kept for the next run (this run had found enough)",
    "unresolved": "Fits; no website found yet",
    "already_lead": "Already a lead",
    "rejected": "Does not fit the brief",
    "unscreened": "Not judged yet; checked again next run",
}

SOURCES = {
    "yc_directory": "Y Combinator directory",
    "companies_house": "Companies House",
    "exa": "Company search",
    "articles": "Lists and articles",
    "tavily": "Lists and articles",
}

_MARKDOWN = re.compile(r"(^|\s)#{1,6}\s+|\*\*|__|`|\[([^\]]+)\]\([^)]*\)")


def plain_text(text: str | None, size: int = 160) -> str | None:
    """Markdown flattened to a short line."""
    if not text:
        return None
    flat = _MARKDOWN.sub(lambda m: m.group(2) or (m.group(1) or " "), text)
    return preview(flat, size)


def candidate_row(row: dict[str, Any]) -> dict[str, Any]:
    """A company a discovery run found, and what was decided about it."""
    reason = row.get("reason") or ""
    if reason == "fits; the run had found enough":
        reason = ""
    found = {
        "id": row.get("id"),
        "name": row.get("name"),
        "domain": row.get("domain"),
        "decision": VERDICTS.get(row.get("verdict") or "", row.get("verdict")),
        "why": reason or None,
        "score": row.get("screen_score"),
        "found_in": [SOURCES.get(s, s.replace("_", " ")) for s in row.get("sources") or []] or None,
        "about": plain_text(row.get("description")),
        "lead_id": row.get("company_id"),
    }
    return {k: v for k, v in found.items() if v is not None}


def credits(raw: dict[str, Any]) -> dict[str, Any]:
    """AI credits as whole numbers a person reads: used, left, allowance."""
    used = round((raw.get("used_milli") or 0) / 1000)
    left = raw.get("remaining_milli")
    return {
        "used": used,
        "left": None if left is None else max(0, left // 1000),
        "allowance": raw.get("allowance"),
        "unlimited": raw.get("allowance") is None or None,
    }


ACTORS = {"system": "the engine", "worker": "the engine", "operator": "you"}


def actor(name: str | None) -> str:
    if not name:
        return "the engine"
    if name.startswith("user:"):
        return "a person on your team"
    return ACTORS.get(name, "the engine")


def now() -> datetime:
    return datetime.now(UTC)


DISCOVERY_PAUSED = {
    "off": "Automatic discovery is switched off in Settings.",
    "engine_stopped": "The engine is stopped, so discovery does not run by itself.",
    "no_campaign": "There is no active campaign ready to search for.",
    "no_credits": "No AI credits are left this month; discovery waits for them.",
    "run_in_progress": "A run is going now; the next search waits for it.",
    "review_full": "Review is full; discovery waits until some emails are approved or rejected.",
    "backlog": "Enough leads are still waiting to be worked; discovery waits for them.",
    "not_yet": "It is not time for the next search yet.",
}


def discovery(raw: dict[str, Any]) -> dict[str, Any]:
    """Automatic discovery in plain words: when it next searches, or why it does not."""
    reason = raw.get("reason")
    found = {
        "searches_next": raw.get("next_search") if reason in (None, "not_yet") else None,
        "paused_because": DISCOVERY_PAUSED.get(reason) if reason not in (None, "not_yet") else None,
        "last_search": raw.get("last_search"),
        "campaign": raw.get("campaign"),
        "per_day": raw.get("per_day"),
    }
    return {k: v for k, v in found.items() if v is not None}


def engine(raw: dict[str, Any]) -> dict[str, Any]:
    if raw.get("running"):
        return {"running": True}
    by = raw.get("stopped_by")
    who = "the Outbound team" if by == "platform" else "an admin of this workspace"
    return {
        "running": False,
        "stopped": f"Stopped by {who}; runs you start by hand still work.",
        "since": raw.get("stopped_at"),
    }


def buckets(raw: dict[str, int]) -> dict[str, int]:
    """Lead counts by bucket, under the names a person reads."""
    return {BUCKETS.get(k, k): v for k, v in raw.items()}


MET = {"met": "met", "not_met": "not met", "unknown": "not known"}


def lead_detail(
    lead: dict[str, Any], linkedin: list[dict[str, Any]], now: datetime
) -> dict[str, Any]:
    """One lead as its page reads at the top: who they are, why they fit, who we would write
    to and what is written. The full record is in a detailed answer."""
    company = lead.get("company") or {}
    research = company.get("research") or {}
    qualification = research.get("qualification") or {}
    checks = [
        {
            "check": c.get("criterion"),
            "kind": {"must": "must-have", "signal": "signal", "rule_out": "rule-out"}.get(
                c.get("kind") or "", c.get("kind")
            ),
            "result": MET.get(c.get("verdict") or "", c.get("verdict")),
            "evidence": preview(c.get("evidence"), 200),
        }
        for c in qualification.get("criteria") or []
    ]
    people = []
    for person in lead.get("contacts") or []:
        if person.get("status") == "not_here":
            continue
        title = person.get("title")
        if title and company.get("name") and title.strip().lower() == company["name"].lower():
            title = None
        best = next(
            (e for e in person.get("emails") or [] if e.get("is_primary")),
            (person.get("emails") or [None])[0],
        )
        people.append(
            {
                k: v
                for k, v in {
                    "name": person.get("full_name"),
                    "title": title,
                    "linkedin": person.get("linkedin_url"),
                    "email": best.get("email") if best else None,
                    "email_state": EMAIL_STATES.get(best.get("status") or "") if best else None,
                }.items()
                if v
            }
        )
    emails = [
        {
            k: v
            for k, v in {
                "message_id": m.get("id"),
                "subject": m.get("subject"),
                "state": MESSAGE_STATES.get(m.get("state") or "", m.get("state")),
                "preview": preview(m.get("final_body") or m.get("generated_body")),
                "follow_up": (m.get("step") or 0) > 1 or None,
                "sent_at": m.get("sent_at"),
            }.items()
            if v is not None
        }
        for m in lead.get("messages") or []
    ]
    notes = [
        {"at": n.get("created_at"), "note": preview(n.get("body"), 300)}
        for n in lead.get("notes") or []
    ]
    found = {
        **{k: v for k, v in lead_row(company, now).items() if k not in ("contact", "email")},
        "what_they_do": preview(research.get("summary"), 500),
        "sector": research.get("sector") or None,
        "why_now": qualification.get("why_now") or None,
        "risks": qualification.get("risks") or None,
        "fit_checks": checks or None,
        "people": people or None,
        "emails": emails or None,
        "linkedin": [linkedin_row({"item": i}) for i in linkedin] or None,
        "notes": notes or None,
    }
    return {k: v for k, v in found.items() if v is not None}


MESSAGE_STATES = {
    "generated": "Waiting for approval",
    "approved": "Approved",
    "rejected": "Rejected",
    "drafted": "In the mailbox as a draft",
    "sent": "Sent",
    "bounced": "Bounced",
    "cancelled": "Cancelled",
}


# ------------------------------------------------------------------ activity


def _event_text(event: dict[str, Any]) -> str:
    data = event.get("data") or {}
    kind = event.get("type") or ""
    if kind == "status_changed":
        to, before = data.get("to"), data.get("from")
        if to == "failed":
            step = STEPS.get(data.get("failed_stage") or "", "a step")
            return f"Stopped at {step}: {plain_reason(data.get('error')) or 'a step broke.'}"
        if before == "failed":
            return "Tried again"
        if to == "held":
            return f"Held: {HOLDS.get(data.get('reason') or '', ('waiting',))[0].lower()}"
        reason = data.get("reason")
        words = f"{STATUSES.get(before or '', before)} → {STATUSES.get(to or '', to)}"
        return f"{words} ({clause(reason)})" if reason else words
    detail = data.get("reason") or data.get("detail")
    label = kind.replace("_", " ").capitalize()
    return f"{label}: {clause(str(detail))}" if detail else label


RETRIED = "Tried again"


def _fold(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repeats of the same line as one line with a count, including the engine's retry loop
    ("Stopped at research", "Tried again", "Stopped at research", ... reads as one stop, 5
    times)."""
    folded: list[dict[str, Any]] = []
    held: dict[str, Any] | None = None  # a "Tried again" that may be part of a loop
    for line in lines:
        if line["what"] == RETRIED and held is None:
            held = line
            continue
        last = folded[-1] if folded else None
        if last and last["what"] == line["what"] and last["by"] == line["by"]:
            last["times"] = last.get("times", 1) + 1
            last["last_at"] = line["at"]
            held = None  # the retry between two identical stops is part of the count
            continue
        if held is not None:
            folded.append(dict(held))
            held = None
            if line["what"] == RETRIED:
                held = line
                continue
        folded.append(dict(line))
    if held is not None:
        folded.append(dict(held))
    return folded


def _plain_summary(text: str | None) -> str | None:
    if not text:
        return None
    if text.startswith("Failed: "):
        return "Stopped: " + (plain_reason(text[8:]) or "a step broke.")
    return text


def activity(
    lead: dict[str, Any],
    journey: dict[str, Any],
    timeline: list[dict[str, Any]],
    events: int,
    now: datetime,
) -> dict[str, Any]:
    """What happened to a lead, as its Journey tab tells it."""
    reached, pending = [], []
    for stage in journey.get("stages") or []:
        if stage.get("state") == "pending":
            pending.append(stage.get("label"))
            continue
        spent = (stage.get("credits_milli") or 0) / 1000
        lookups = stage.get("calls") or []
        reached.append(
            {
                k: v
                for k, v in {
                    "step": stage.get("label"),
                    "state": stage.get("state"),
                    "at": stage.get("reached_at"),
                    "summary": _plain_summary(stage.get("summary")),
                    "facts": {f["label"]: f["value"] for f in stage.get("facts") or []} or None,
                    "lookups": {
                        "made": len(lookups),
                        "found": sum(c.get("outcome") in ("hit", "cache_hit") for c in lookups),
                    }
                    if lookups
                    else None,
                    "ai_credits": round(spent, 1) if spent else None,
                }.items()
                if v is not None
            }
        )
    lines = _fold(
        [{"at": e.get("at"), "what": _event_text(e), "by": actor(e.get("actor"))} for e in timeline]
    )
    origin = journey.get("origin") or {}
    found = {
        "company": lead.get("name") or lead.get("domain"),
        "company_id": lead.get("id"),
        **outcome(lead, now),
        "came_in": origin.get("how"),
        "came_in_at": origin.get("at"),
        "steps": reached,
        "not_reached": pending or None,
        "ai_credits_spent": round((journey.get("total_credits_milli") or 0) / 1000, 1),
        "recent": lines[-events:],
        "recent_total": len(lines),
    }
    return {k: v for k, v in found.items() if v is not None}


# ------------------------------------------------------------------ runs

RUN_STEPS = {
    "research": "researched",
    "gate": "qualified",
    "contacts": "people found",
    "email": "email found",
    "copy": "email written",
    "deliver": "put in the mailbox",
}


def run_outcome(counts: dict[str, Any] | None) -> tuple[str | None, int]:
    """A run's counts as one sentence, and how many leads stopped."""
    if not counts:
        return None, 0
    parts, stopped = [], 0
    found = (counts.get("discovery") or {}).get("new leads")
    if found:
        parts.append(f"{found} new lead{'s' if found != 1 else ''} found")
    for step, words in RUN_STEPS.items():
        tally = counts.get(step) or {}
        if tally.get("advanced"):
            parts.append(f"{tally['advanced']} {words}")
        stopped += tally.get("failed") or 0
    waiting = sum((counts.get(s) or {}).get("waiting") or 0 for s in RUN_STEPS)
    if waiting:
        parts.append(f"{waiting} waiting")
    if stopped:
        parts.append(f"{stopped} stopped")
    return ("; ".join(parts) or "Nothing to do") + ".", stopped


def run_row(row: dict[str, Any]) -> dict[str, Any]:
    params = row.get("params") or {}
    summary, stopped = run_outcome(row.get("counts"))
    moved = sum((row.get("counts") or {}).get(s, {}).get("advanced") or 0 for s in RUN_STEPS)
    status = row.get("status")
    if status == "succeeded" and stopped and not moved:
        status = "finished, but every lead stopped"
    elif status == "succeeded":
        status = "finished"
    found = {
        "id": row.get("id"),
        "what": "Discovery and pipeline run"
        if params.get("mode") == "discovery"
        else "Pipeline run",
        "campaign": params.get("campaign"),
        "status": status,
        "outcome": summary,
        "ai_credits": round((row.get("credits_milli") or 0) / 1000, 1),
        "started_at": row.get("started_at") or row.get("created_at"),
        "finished_at": row.get("finished_at"),
        "web_url": row.get("web_url"),
    }
    return {k: v for k, v in found.items() if v is not None}


def search_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": SOURCES.get(row.get("source") or "", row.get("source")),
        "looked_for": row.get("query") or row.get("angle"),
        "found": row.get("found"),
        "new_leads": row.get("new_leads"),
        "already_leads": row.get("already_leads"),
    }


_QUIET_DETAIL = ("switched off",)
RUN_LEAD_OUTCOMES = {"advanced": "moved on", "failed": "stopped", "held": "held",
                     "deferred": "waiting", "waiting": "waiting"}  # fmt: skip


def run_lead_row(row: dict[str, Any]) -> dict[str, Any]:
    steps = []
    for s in row.get("steps") or []:
        detail = s.get("detail") or ""
        if any(q in detail for q in _QUIET_DETAIL):
            continue
        to = s.get("to_status")
        what = (
            f"Stopped: {plain_reason(detail) or 'a step broke.'}"
            if to == "failed"
            else STATUSES.get(to or "", to or s.get("kind"))
        )
        if detail and to != "failed":
            what = f"{what} ({clause(detail)})"
        steps.append({"at": s.get("at"), "what": what})
    return {
        "company_id": row.get("company_id"),
        "company": row.get("name") or row.get("domain"),
        "domain": row.get("domain"),
        "now": STATUSES.get(row.get("status") or "", row.get("status")),
        "outcome": RUN_LEAD_OUTCOMES.get(row.get("outcome") or "", row.get("outcome")),
        "steps": _fold([{**s, "by": ""} for s in steps]),
    }


# ------------------------------------------------------------------ reports

# What each vendor does for the workspace; reports name the job, not the company behind it.
PROVIDERS = {
    "tavily": "Web search and page reading",
    "exa": "Company search",
    "companies_house": "Companies House",
    "yc_directory": "Y Combinator directory",
    "directory": "Verified lead directory (free)",
    "openai_compatible": "AI research and writing",
    "llm": "AI research and writing",
    **dict.fromkeys(
        ("hunter", "icypeas", "anymailfinder", "enrichley", "generect", "prospeo"),
        "Email finder",
    ),
    **dict.fromkeys(
        ("zerobounce", "myemailverifier", "orbisearch", "millionverifier", "bounceban",
         "scrubby"),
        "Email checker",
    ),
}  # fmt: skip


def provider(code: str) -> str:
    return PROVIDERS.get(code, code.replace("_", " ").capitalize())


def _merge(counts: dict[str, int], label: Any) -> dict[str, int]:
    merged: dict[str, int] = {}
    for key, value in counts.items():
        name = label(key)
        merged[name] = merged.get(name, 0) + value
    return merged


def outcome_key(key: str) -> str:
    """A funnel outcome key (``failed:research``, ``held:catch_all_resolving``) in words."""
    if key == "waiting":
        return "Waiting to start"
    if key == "screened:no_person":
        return "Screened out: no decision-maker found"
    if key == "screened:no_email":
        return "Screened out: no email we could prove"
    if key.startswith("failed:"):
        return f"Stopped at {STEPS.get(key[7:], key[7:])}"
    if key.startswith("held:"):
        return f"Held: {HOLDS.get(key[5:], (key[5:],))[0].lower()}"
    return STATUSES.get(key, key.replace("_", " ").capitalize())


def _pct(share: float | None) -> str | None:
    return None if share is None else f"{round(share * 100)}%"


def report(kind: str, raw: dict[str, Any]) -> dict[str, Any]:
    """A report in a person's words: plain labels, whole AI credits, percentages."""
    if kind == "funnel":
        vendors = [
            {"service": provider(v["provider"]), "calls": v["calls"],
             "failed": _pct(v["error_rate"])}
            for v in raw.get("vendors") or [] if v.get("errors")
        ]  # fmt: skip
        return {
            "days": raw.get("days"),
            "companies_found": raw.get("named"),
            "judged_against_the_brief": raw.get("judged"),
            "became_leads": raw.get("leads"),
            "became_leads_share": _pct(raw.get("lead_share")),
            "screening": _merge(raw.get("verdicts") or {}, lambda k: VERDICTS.get(k, k)),
            "where_the_leads_are_now": _merge(raw.get("outcomes") or {}, outcome_key),
            "services_with_failures": vendors or None,
        }
    if kind == "cost":

        def credits_of(milli: int | None) -> float | None:
            return None if milli is None else round(milli / 1000, 1)

        return {
            "unit": "AI credits",
            "total": credits_of(raw.get("total")),
            "per_lead": credits_of(raw.get("per_prospect")),
            "leads": raw.get("prospects"),
            "by_service": {
                k: credits_of(v) for k, v in _merge(raw.get("by_provider") or {}, provider).items()
            },
            "calls_by_service": _merge(raw.get("calls_by_provider") or {}, provider),
            "paid_calls": raw.get("paid_calls"),
        }
    if kind == "sources":
        return {
            "columns": {
                "found": "companies this source named",
                "leads": "of those, how many became leads",
                "qualified": "of those, how many passed the fit check",
                "qualified_share": "qualified out of found",
            },
            "items": [
                {"source": SOURCES.get(i["source"], provider(i["source"])), "found": i["found"],
                 "leads": i["leads"], "qualified": i["qualified"],
                 "qualified_share": _pct(i["rate"]), "days": i["days"]}
                for i in raw.get("items") or []
            ],
        }  # fmt: skip
    if kind == "quality":
        return {
            "emails_written": raw.get("written"),
            "emails_sent": raw.get("sent"),
            "sent_unedited": raw.get("unedited"),
            "sent_unedited_share": _pct(raw.get("unedited_share"))
            or "nothing sent yet, so no share",
            "flagged_by_the_checker": raw.get("flagged"),
            "flag_rate": _pct(raw.get("flag_rate")),
            "held": {HOLDS.get(k, (k,))[0]: v for k, v in (raw.get("holds") or {}).items() if v},
            "addresses_on_catch_all_servers": _pct(raw.get("catch_all_share")),
        }
    return raw


# ------------------------------------------------------------------ notifications


def _n(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def notice_text(kind: str, d: dict[str, Any]) -> str:
    """A notification as the bell says it (``web3/src/app/Bell.tsx::describe``)."""
    place = d.get("workspace_name") or "a workspace"
    if kind == "join_requested":
        return f"{d.get('name') or 'Someone'} asks to join {place}"
    if kind == "join_approved":
        return f"You can now open {place}"
    if kind == "join_rejected":
        return f"{place} did not accept your request"
    if kind == "drafts_ready":
        hot = _n(d.get("hot"))
        return f"{_plural(_n(d.get('drafts')), 'draft')} waiting for review" + (
            f" ({hot} hot)" if hot else ""
        )
    if kind == "hot_lead":
        return f"Hot lead: {d.get('company') or 'a company'} (fit {_n(d.get('fit'))})"
    if kind == "needs_attention":
        held, failed = _n(d.get("held")), _n(d.get("failed"))
        parts = ", ".join(p for p in (f"{held} held" if held else "",
                                      f"{failed} failed" if failed else "") if p)  # fmt: skip
        return f"{_plural(held + failed, 'lead')} needed you then: {parts}"
    if kind == "auto_approved":
        return (
            f"{_plural(_n(d.get('approved')), 'cold draft')} approved automatically and saved "
            "to your mailbox"
        )
    if kind == "run_finished":
        return (
            f"Your run finished: {_plural(_n(d.get('moved')), 'lead')} moved, "
            f"{_plural(_n(d.get('drafts')), 'draft')} written"
        )
    if kind == "run_failed":
        reason = plain_reason(d.get("reason"))
        return f"A run failed: {reason}" if reason else "A run failed"
    if kind == "discovery_paused":
        return f"Automatic discovery paused: Review held {_n(d.get('waiting'))} drafts"
    return str(d.get("text") or "A notice about your account")


def ago(at: datetime, now: datetime) -> str:
    seconds = max(0, int((now - at).total_seconds()))
    if seconds < 3600:
        return f"{max(1, seconds // 60)} min ago"
    if seconds < 86400:
        return _plural(seconds // 3600, "hour") + " ago"
    return _plural(seconds // 86400, "day") + " ago"


def by_reason(leads: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Leads grouped by where they stopped and why, biggest group first, with what to do."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for lead in leads:
        said = outcome(lead, now)
        key = (said.get("state") or "", said.get("why") or "")
        group = groups.setdefault(
            key,
            {"state": key[0], "why": key[1] or None, "next_step": said.get("next_step"),
             "count": 0, "examples": []},
        )  # fmt: skip
        group["count"] += 1
        if len(group["examples"]) < 3:
            group["examples"].append(lead.get("name") or lead.get("domain"))
    ordered = sorted(groups.values(), key=lambda g: -g["count"])
    return [{k: v for k, v in g.items() if v is not None} for g in ordered]


# ------------------------------------------------------------------ adding targets

_ADDED = {
    "accepted": "Added as a lead",
    "pending": "Added; waits for AI credits before research starts",
    "merged": "Already a lead",
    "needs_confirmation": "Needs its website confirmed (Targets page in the web app)",
    "rejected": "Not added",
}
_WOULD = {
    "accepted": "Would be added as a lead",
    "pending": "Would be added; research would wait for AI credits (none left this month)",
    "merged": "Already a lead",
    "needs_confirmation": "Would need its website confirmed (Targets page in the web app)",
    "rejected": "Would not be added",
}


def intake_rows(rows: list[dict[str, Any]], check_only: bool) -> list[dict[str, Any]]:
    words = _WOULD if check_only else _ADDED
    shown = []
    for row in rows:
        status = row.get("status") or ""
        reason = row.get("reason")
        if status == "pending" and reason and "credit" in reason:
            reason = None  # said by the result itself
        found = {
            "row": row.get("row_number"),
            "website": row.get("domain"),
            "result": words.get(status, status),
            "why": clause(reason) if reason else None,
        }
        shown.append({k: v for k, v in found.items() if v is not None})
    return shown
