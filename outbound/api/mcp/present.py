"""How the MCP server words a lead for a person: outcomes first, as the web app does.

The engine records what broke in its own terms (``BudgetExceeded: tavily: ...``, ``failed``,
``attempts`` past the limit, a retry time already gone). The web app never shows those raw: a
lead "stopped at research" because "a data provider's limit was reached", with what happens next
(``web4/src/lib/status.ts::companyStatus``, ``web4/src/pages/NeedsYou.tsx``). Concise MCP
answers use the same words, so a chat app tells the person what the web app would; a detailed
answer still carries every raw field.

Everything here works on the JSON the routes already return (``dump(...)``), so it cannot
change what the web app or the engine sees.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from outbound.domain.enums import Track, WorkspaceKind
from outbound.domain.ranking import is_hiring_role
from outbound.domain.vendor_words import LLM_CODES, MAILBOX_CODES
from outbound.domain.words import say

# The step a lead stopped at, as the Failed leads page names it.
STEPS = {
    "research": "research",
    "gate": "qualification",
    "contacts": "finding people",
    "email": "finding the email address",
    "copy": "writing the email",
    "deliver": "the mailbox",
}
STEPS_SEEKER = {"copy": "writing the note"}  # the same, where a job seeker's word differs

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

# A job seeker's words for the statuses that differ (the web app's ``SEEKER_LABEL``).
STATUSES_SEEKER = {
    "qualified": "Fits",
    "email_ready": "Address found",
    "copy_ready": "Note ready",
    "in_sequence": "Draft in your mailbox",
    "disqualified": "Does not fit",
    "suppressed": "Do not contact",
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

# A hold as a job seeker reads it, where it differs: (name, why, fix).
HOLDS_SEEKER: dict[str, tuple[str, str, str]] = {
    "country_unknown": (
        "Country unknown",
        "The country could not be worked out, and the rules depend on it.",
        "Set the country on the company page, then release the hold.",
    ),
    "entity_unknown": (
        "Company type unknown",
        "UK rules allow a first note only to incorporated companies, and nothing proved this "
        "one is.",
        "Add a person who agreed to be contacted, or release it in the web app if you know "
        "it is a company.",
    ),
    "consent_required": (
        "Consent required",
        "The country or company type needs the person's consent before any note.",
        "Add the person who agreed to be contacted, with where their consent came from.",
    ),
    "catch_all_resolving": (
        "Checking the address",
        "The address is on a server that accepts anything; it is being checked (1 to 3 days).",
        "Nothing to do: the company goes on by itself when the check answers.",
    ),
    "catch_all_unverified": (
        "Address not proven",
        "The address is on a server that accepts anything, and it could not be proven; an "
        "unproven address risks a bounce.",
        "Use Find email again on the company page, add another person, or leave it held.",
    ),
    "linkedin_contacted": (
        "Messaged on LinkedIn",
        "You messaged this person on LinkedIn, so the note waits instead of reaching them at "
        "the same time.",
        "Release the hold on the company page when you want the note written as well.",
    ),
    "needs_operator": (
        "Needs you",
        "The rules for this country are missing or incomplete.",
        "Review the country's rules in Settings, then choose where to resume on the company page.",
    ),
}

# ``Name: `` and ``vendor: `` prefixes the engine puts before a message.
_PREFIX = re.compile(
    r"^\s*(?:[A-Z][A-Za-z]*(?:Error|Exception|Failure|Exceeded|Conflict)|[a-z_]+)\s*:\s*"
)
_TECH = re.compile(r"\b(?:http[s]?://\S+|status \d{3}|\d{3} [A-Z][a-z]+ Error)\b")


def _vendor_limit(raw: str) -> bool:
    """A stop caused by a vendor's own limit (or the platform's monthly cap for it)."""
    text = raw.lower()
    return any(
        words in text
        for words in ("vendorlimitreached", "budgetexceeded", "limit reached", "limit is reached",
                      "usage limit was reached", "pay-as-you-go", "out of credits",
                      "platform's monthly limit")
    )  # fmt: skip


_RESETS = re.compile(r"\(resets (\d{4}-\d{2}-\d{2})\)")


def limit_resets(raw: str) -> str | None:
    """The day a limit lifts, when the stored message says so (``(resets 2027-01-01)``)."""
    found = _RESETS.search(raw or "")
    return found.group(1) if found else None


def tries_again(next_action_at: str | None, now: datetime) -> str:
    """When a lead the engine is waiting on tries again, in words."""
    if not next_action_at:
        return "It checks again every few hours."
    when = _future(next_action_at, now)
    return (
        f"It tries again at {when[:16].replace('T', ' ')} UTC."
        if when
        else ("It is due to try again now.")
    )


def plain_reason(raw: str | None) -> str | None:
    """A stored failure message in plain words: no exception names, vendors or codes."""
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    low = text.lower()
    if _vendor_limit(text):
        day = limit_resets(text)
        return "A data provider's usage limit was reached, so this step could not run" + (
            f"; it lifts on {day}." if day else "."
        )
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


NO_CREDITS = " (Not until AI credits renew: none are left now, so a retry would only wait.)"


def outcome(
    row: dict[str, Any],
    now: datetime,
    credits_left: int | None = None,
    workspace_kind: WorkspaceKind | None = None,
) -> dict[str, Any]:
    """Where a lead stands, why, and what happens next, in the web app's words.
    ``credits_left`` (whole credits, None: unlimited or unknown) tells whether a retry could
    run now."""
    status = row.get("status") or ""
    bucket = row.get("bucket") or ""
    seeker = workspace_kind is WorkspaceKind.JOB_SEEKER
    stage = row.get("failed_stage") or ""
    step = (STEPS_SEEKER if seeker else {}).get(stage) or STEPS.get(stage, "a step")
    retry_at = _future(row.get("next_action_at"), now)
    kind = row.get("failure_kind")
    if row.get("credit_wait_step"):
        return {
            "state": "Waiting for AI credits",
            "why": "The workspace has no AI credits left this month.",
            "next_step": "It goes on by itself when credits renew or more are added.",
        }
    if status == "held" and bucket == "ready":  # a corporate seeker's unproven catch-all
        return {
            "state": "LinkedIn message ready",
            "why": "The address could not be proven, so write on LinkedIn first.",
            "next_step": "Send the LinkedIn message yourself, then mark it sent.",
        }
    if status == "held":
        reason = row.get("hold_reason") or ""
        label, why, fix = (HOLDS_SEEKER.get(reason) if seeker else None) or HOLDS.get(
            reason,
            (
                "Held",
                "",
                say(
                    workspace_kind,
                    "Open the lead page and decide.",
                    "Open the company page and decide.",
                ),
            ),
        )
        return {"state": f"Held: {label}", "why": why or None, "next_step": fix}
    if status != "failed":
        said_status = (STATUSES_SEEKER if seeker else {}).get(status) or STATUSES.get(
            status, status.replace("_", " ").capitalize()
        )
        return {"state": said_status}
    if bucket == "ready":  # stopped, but a LinkedIn message is written for someone here
        return {
            "state": "LinkedIn message ready",
            "why": "No email could be sent, but a LinkedIn message is written for someone here.",
            "next_step": "Send the LinkedIn message yourself, then mark it sent.",
        }
    raw = row.get("last_error") or ""
    retry_helps = True
    if kind == "no_person":
        why = say(
            workspace_kind,
            "No decision-maker could be found or confirmed at this company.",
            "Nobody right to write to could be found or confirmed at this company.",
        )
        fix = (
            "A retry alone will not help: add a person you know on the "
            + say(workspace_kind, "lead", "company")
            + " page, or use Find more people there."
        )
        state = say(workspace_kind, "No decision-maker found", "Nobody right to write to")
        retry_helps = False
    elif kind == "no_email":
        why = "People were found, but none of their addresses could be proven."
        fix = (
            "Use Find email again on the "
            + say(workspace_kind, "lead", "company")
            + " page, or add a person you know."
        )
        state = say(workspace_kind, "No email we could prove", "No address we could prove")
        retry_helps = False
    elif "add a person" in raw.lower() or "works at another company" in raw.lower():
        why = plain_reason(raw) or "The people found could not be confirmed to work here."
        fix = (
            "A retry alone will not help: add a person you know on the "
            + say(workspace_kind, "lead", "company")
            + " page."
        )
        state, retry_helps = f"Stopped at {step}", False
    else:
        why = plain_reason(raw) or f"The step {step} broke."
        state = f"Stopped at {step}"
        fix = (
            "Nothing is wrong with the "
            + say(workspace_kind, "lead", "company")
            + ". It can be retried once the provider's limit "
            + (
                f"lifts on {limit_resets(raw)}"
                if limit_resets(raw)
                else "resets (no date is known)"
            )
            + ", after asking the person."
            if _vendor_limit(raw)
            else "A retry can fix it, after asking the person, or open it in the web app."
        )
        if credits_left == 0:
            fix += NO_CREDITS
    if bucket == "screened_out":
        return {"state": state, "why": why, "next_step": "Nothing to do; this is an outcome."}
    if bucket == "working" and _vendor_limit(raw):  # a vendor's limit: the engine waits (R-58)
        return {
            "state": "Waiting for a data provider",
            "why": plain_reason(raw),
            "next_step": "Nothing to do: it goes on by itself once the provider's limit lifts. "
            + tries_again(row.get("next_action_at"), now),
            **({"next_try_at": retry_at} if retry_at else {}),
        }
    if bucket == "working" and retry_at:
        return {
            "state": f"Trying again (try {tries(row)})",
            "why": why,
            "next_step": "It tries again by itself.",
            "next_try_at": retry_at,
        }
    return {
        "state": state, "why": why, "next_step": fix, "retry_helps": retry_helps,
        "tries": tries(row),
    }  # fmt: skip


def lead_row(row: dict[str, Any], now: datetime, credits_left: int | None = None) -> dict[str, Any]:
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
        **outcome(row, now, credits_left),
        "hot": row.get("hot") or None,
        "fit_score": row.get("fit_score"),
        "fit_reason": row.get("fit_reason"),
        "contact": f"{contact}, {title}" if contact and title else contact,
        "email": EMAIL_STATES.get(summary.get("email_status") or ""),
        "linkedin_ready": row.get("has_linkedin") or None,
        "your_plan": plan_text(row.get("plan")),
        "plan_due": plan_is_due(row.get("plan"), now) or None,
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


def flag_reason(message: dict[str, Any]) -> str:
    """Why the copy checker flagged a draft, in its own words."""
    issues = [i.get("message") for i in (message.get("lint_report") or {}).get("issues") or []]
    said = "; ".join(i for i in issues if i)
    return f"Flagged: {said}" if said else "The checker flagged something; read it first."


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
        "check_this": flag_reason(message) if row.get("flagged") else None,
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
    "techeu": "Tech.eu Funding Explorer",
    "role_search": "Open roles found by web search",
    "hn_hiring": "HN Who is hiring",
    "hiring_boards": "Company job boards",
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
    decision = VERDICTS.get(row.get("verdict") or "", row.get("verdict"))
    if row.get("lead_status") == "disqualified":
        fit = row.get("lead_fit")
        decision = "Added, then did not fit after research" + (
            f" (fit {fit})" if fit is not None else ""
        )
    found = {
        "id": row.get("id"),
        "name": row.get("name"),
        "domain": row.get("domain"),
        "decision": decision,
        "why": reason or None,
        "score": row.get("screen_score"),
        "found_in": [SOURCES.get(s, s.replace("_", " ")) for s in row.get("sources") or []] or None,
        "about": plain_text(row.get("description")),
        "lead_id": row.get("company_id"),
        "lead_now": (
            f"{STATUSES.get(row['lead_status'], row['lead_status'])}"
            + (f", fit {row['lead_fit']} after research" if row.get("lead_fit") is not None else "")
        )
        if row.get("lead_status")
        else None,
    }
    return {k: v for k, v in found.items() if v is not None}


def credits(raw: dict[str, Any]) -> dict[str, Any]:
    """AI credits as whole numbers a person reads: used, left, allowance."""
    used = round((raw.get("used_milli") or 0) / 1000)
    left = raw.get("remaining_milli")
    allowance = raw.get("allowance")
    over = used - allowance if allowance is not None and used > allowance else 0
    return {
        "used": used,
        "left": None if left is None else max(0, left // 1000),
        "allowance": allowance,
        "over_allowance": over or None,
        "unlimited": allowance is None or None,
    }


CREDIT_GROUPS = {
    "reached": "Leads reached (an email or LinkedIn message), 10 credits each",
    "researched": "Leads researched but not reached, 4 credits each",
    "per_call": "Earlier per-call charges, before per-lead pricing",
}


def credit_groups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Where this period's credits went, in words; the groups add up to ``used``."""
    return [
        {
            "what": CREDIT_GROUPS.get(r.get("group") or "", r.get("group")),
            "credits": round((r.get("credits_milli") or 0) / 1000, 1),
            **({"leads": r["leads"]} if r.get("leads") else {}),
        }
        for r in rows
    ]


def credits_left(raw: dict[str, Any]) -> int | None:
    left = raw.get("remaining_milli")
    return None if left is None else max(0, left // 1000)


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
    "setup_not_done": "Setup is not finished yet; discovery starts once it is.",
    "no_credits": "No AI credits are left this month; discovery waits for them.",
    "run_in_progress": "A run is going now; the next search waits for it.",
    "recent_run": "Someone started a search a few hours ago; the next automatic one waits.",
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
            "evidence": preview(c.get("evidence"), 140)
            if c.get("verdict") in ("met", "not_met")
            else None,
        }
        for c in qualification.get("criteria") or []
    ]
    checks = [{k: v for k, v in c.items() if v is not None} for c in checks]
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
        {"at": n.get("created_at"), "note": preview(plain_note(n.get("body")), 300)}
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
        "your_plan": plan_text(lead.get("plan")),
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
    if kind == "lead_plan_set":
        said = PLAN_LABELS.get(str(data.get("choice")), str(data.get("choice")))
        until = f" until {str(data['until'])[:10]}" if data.get("until") else ""
        return f"Plan saved: {said}{until}"
    if kind == "lead_plan_cleared":
        return "Plan cleared"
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


QUIET_FACTS = frozenset({"Input", "Country policy", "Policy version"})
_CHANNELS = re.compile(r"\s+(?:via|from|through) the (?:command line|CLI|API)\b")


def plain_origin(text: str | None) -> str | None:
    """How a lead came in, without the channel the engine was driven through."""
    return (
        _CHANNELS.sub("", text).replace("the engine's search for companies", "discovery")
        if text
        else None
    )


def plain_note(text: str | None) -> str | None:
    """A note with source and vendor codes named as a person would."""
    if not text:
        return text
    return re.sub(
        r"\(([a-z_]+)\)",
        lambda m: f"({SOURCES.get(m.group(1)) or PROVIDERS.get(m.group(1)) or m.group(1)})",
        text,
    )


_LINK = re.compile(r"\(?https?://\S+\)?")


def no_links(text: str) -> str:
    """A fact without raw web links (tracking redirects and the like); the lead page has them."""
    return " ".join(_LINK.sub("", text).split()).strip(" ,;|")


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
    credits: int | None = None,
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
                    "facts": {
                        f["label"]: no_links(f["value"])
                        for f in stage.get("facts") or []
                        if "switched off" not in f["value"]
                        and f["label"] not in QUIET_FACTS
                        and no_links(f["value"])
                    }
                    or None,
                    "searches": {
                        "made": len(lookups),
                        "answered": sum(c.get("outcome") in ("hit", "cache_hit") for c in lookups),
                    }
                    if lookups
                    else None,
                    "ai_credits": round(spent, 1) if spent else None,
                }.items()
                if v is not None
            }
        )
    found_by_engine = lead.get("source") == "discovery"
    lines = _fold(
        [
            {
                "at": e.get("at"),
                "what": _event_text(e),
                "by": "the engine"
                if found_by_engine and e.get("type") == "created"
                else actor(e.get("actor")),
            }
            for e in timeline
        ]
    )
    origin = journey.get("origin") or {}
    found = {
        "company": lead.get("name") or lead.get("domain"),
        "company_id": lead.get("id"),
        **outcome(lead, now, credits),
        "came_in": plain_origin(origin.get("how")),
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
    "gate": "judged for fit",
    "contacts": "searched for people",
    "email": "through the email step",
    "copy": "email written",
    "deliver": "put in the mailbox",
}


def run_outcome(counts: dict[str, Any] | None) -> tuple[str | None, int]:
    """A run's counts as one sentence, and how many leads stopped."""
    if not counts:
        return None, 0
    parts, stopped = [], 0
    discovery = counts.get("discovery") or {}
    found = discovery.get("new leads")
    if found:
        earlier = discovery.get("kept from earlier runs") or 0
        how = (
            " (all kept from earlier runs, so no new search)"
            if earlier >= found
            else f" ({earlier} kept from earlier runs)"
            if earlier
            else ""
        )
        parts.append(f"{found} new lead{'s' if found != 1 else ''} found{how}")
    for step, words in RUN_STEPS.items():
        tally = counts.get(step) or {}
        if tally.get("advanced"):
            parts.append(f"{tally['advanced']} {words}")
        stopped += tally.get("failed") or 0
    waiting = sum((counts.get(s) or {}).get("waiting") or 0 for s in RUN_STEPS)
    if waiting:
        parts.append(f"{waiting} waiting for AI credits")
    if stopped:
        parts.append(f"{stopped} stopped")
    return ("; ".join(parts) or "Nothing to do") + ".", stopped


# What a running discovery run is doing now, as the Runs page says it.
RUN_PHASES = {
    "looking": "looking for companies",
    "screening": "checking fit",
    "researching": "researching the leads",
}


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
        "now": RUN_PHASES.get(row.get("phase") or ""),
        "outcome": summary,
        "ai_credits": round((row.get("credits_milli") or 0) / 1000, 1),
        "leads_reached": row.get("leads_reached") or None,  # 10 credits each (ADR 0045)
        "leads_researched": row.get("leads_researched") or None,  # 4 each, not reached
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
    "mojeek": "Web search",
    "gleif": "Company register",
    "exa": "Company search",
    "companies_house": "Companies House",
    "yc_directory": "Y Combinator directory",
    "techeu": "Tech.eu Funding Explorer",
    "role_search": "Open roles found by web search",
    "hn_hiring": "HN Who is hiring",
    "hiring_boards": "Company job boards",
    "directory": "Verified lead directory (free)",
    "zerobounce": "Email finder and checker",
    **dict.fromkeys(LLM_CODES, "AI research and writing"),
    "job_boards": "Company job boards",
    "github": "GitHub",
    "client_metadata": "Chat app sign-in",
    **dict.fromkeys(MAILBOX_CODES, "Your mailbox"),
    **dict.fromkeys(
        ("hunter", "icypeas", "anymailfinder", "enrichley", "generect", "prospeo"),
        "Email finder",
    ),
    **dict.fromkeys(
        ("myemailverifier", "orbisearch", "millionverifier", "bounceban", "scrubby"),
        "Email checker",
    ),
}  # fmt: skip


def provider(code: str) -> str:
    return PROVIDERS.get(code, "Other service")  # never an unknown vendor code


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
        merged: dict[str, list[int]] = {}
        for v in raw.get("vendors") or []:
            if v.get("errors"):
                tally = merged.setdefault(provider(v["provider"]), [0, 0])
                tally[0] += v["calls"]
                tally[1] += v["errors"]
        vendors = [
            {"service": name, "calls": calls, "failed": _pct(errors / calls if calls else 0)}
            for name, (calls, errors) in merged.items()
        ]
        return {
            "period": f"the last {raw.get('days')} days",
            "companies_found": raw.get("named"),
            "judged_against_the_brief": raw.get("judged"),
            "became_leads_from_discovery": raw.get("became_leads"),
            "became_leads_share": _pct(raw.get("lead_share")),
            "leads_added_by_any_route": raw.get("leads"),
            "screening": _merge(raw.get("verdicts") or {}, lambda k: VERDICTS.get(k, k)),
            "where_the_leads_are_now": _merge(raw.get("outcomes") or {}, outcome_key),
            "services_with_failures": vendors or None,
        }
    if kind == "cost":

        def credits_of(milli: int | None) -> float | None:
            return None if milli is None else round(milli / 1000, 1)

        return {
            "period": f"the last {raw.get('days') or 30} days (usage counts this month only)",
            "unit": "AI credits",
            "total": credits_of(raw.get("total")),
            "per_lead": credits_of(raw.get("per_prospect")),
            "leads": raw.get("prospects"),
            "of_which_outside_runs": credits_of(raw.get("outside_runs") or 0),
            "outside_runs_means": "LinkedIn writing, finding people, brief drafting and email "
            "rewrites: work that belongs to no run, so run totals plus this equal the total",
            "per_lead_charges": credits_of(raw.get("lead_charges") or 0),
            "per_lead_charges_means": "the flat price of leads: 10 credits a lead reached, 4 one "
            "researched but not reached; by_service plus this equal the total",
            "by_service": {
                k: credits_of(v) for k, v in _merge(raw.get("by_provider") or {}, provider).items()
            },
            "by_service_means": "per-call credits, which only work from before per-lead pricing "
            "carries",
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
            "period": "since the workspace began (this report has no date range)",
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
    if kind == "discovery_plan":
        found = dict(raw)
        for key in ("items", "sources"):
            if isinstance(found.get(key), list):
                found[key] = [
                    {**i, "source": SOURCES.get(str(i.get("source")), i.get("source"))}
                    if isinstance(i, dict)
                    else i
                    for i in found[key]
                ]
        found["share_means"] = "how much of each day's searching a source gets, relative"
        return found
    return raw


# ------------------------------------------------------------------ notifications


def _n(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def notice_text(kind: str, d: dict[str, Any]) -> str:
    """A notification as the bell says it (``web4/src/lib/notices.ts::describe``)."""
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


def by_reason(
    leads: list[dict[str, Any]], now: datetime, credits_left: int | None = None
) -> list[dict[str, Any]]:
    """Leads grouped by where they stopped and why, biggest group first, with what to do."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for lead in leads:
        said = outcome(lead, now, credits_left)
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


_SITE = re.compile(r"^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/.*)?$", re.I)


def _row_reason(reason: str | None, sent: dict[str, Any]) -> str | None:
    if not reason:
        return None
    low = reason.lower()
    if "validate-only" in low or "validate_only" in low:
        return "its website would be looked up when it is added"
    if "already a target" in low:
        return "it was added before and is waiting to become a lead"
    if "nothing to go on" in low or "no company, website" in low:
        site = (sent.get("website") or "").strip()
        if site and not _SITE.match(site):
            return f"“{site}” is not a website; give a domain such as acme.com"
        return "give a website, or a company name and country"
    return clause(reason)


def intake_rows(
    rows: list[dict[str, Any]], check_only: bool, sent: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Each company given, in the order given (row 1 is the first), with what happened or
    would happen, a repeat within the same list said as one."""
    words = _WOULD if check_only else _ADDED
    sent = sent or [{} for _ in rows]
    seen: dict[str, int] = {}
    shown = []
    for n, (row, given) in enumerate(zip(rows, sent, strict=False), start=1):
        status = row.get("status") or ""
        reason = row.get("reason")
        if status == "pending" and reason and "credit" in reason:
            reason = None  # said by the result itself
        site = (row.get("domain") or given.get("website") or "").lower()
        repeat = seen.get(site) if site else None
        if site and repeat is None:
            seen[site] = n
        found = {
            "row": n,
            "company": given.get("company"),
            "website": row.get("domain") or given.get("website"),
            "person": ", ".join(p for p in (given.get("person"), given.get("title")) if p) or None,
            "result": f"Same as row {repeat}" if repeat else words.get(status, status),
            "why": None if repeat else _row_reason(reason, given),
        }
        shown.append({k: v for k, v in found.items() if v is not None})
    return shown


# ------------------------------------------------------------------ blockers, drafts, candidates


def blockers(setup: dict[str, Any]) -> list[str] | None:
    """What stops work reaching anyone, said first (setup's own list says what to do)."""
    said = []
    for item in setup.get("items") or []:
        if item.get("key") == "mailbox" and item.get("status") == "missing":
            said.append(
                "No mailbox is connected: approved emails wait and nothing reaches anyone "
                "until one is (Settings → Mailboxes)."
            )
    return said or None


PROVENANCE = {
    "operator_given": "typed by a person",
    "publicly_published": "published on the web",
    "api_database": "from an email finder",
    "pattern_inferred": "guessed from the company's format, then checked",
    "referral": "from a referral",
}


def _plain_record(value: Any) -> Any:
    """A draft's record with vendors, actors and raw codes said plainly."""
    if isinstance(value, list):
        return [_plain_record(v) for v in value]
    if not isinstance(value, dict):
        return value
    out: dict[str, Any] = {}
    for key, item in value.items():
        if key in (
            "row_version",
            "lint_report",
            "snippets",
            "manual_fields",
            "research",
            "research_answers",
            "policy_decision",
            "edit_distance",
        ):
            continue  # fmt: skip
        if key in ("found_by", "verified_by") and isinstance(item, str):
            out[key] = provider(item)
        elif key == "provenance" and isinstance(item, str):
            out[key] = PROVENANCE.get(item, item)
        elif key == "actor" and isinstance(item, str):
            out[key] = actor(item)
        elif key == "status" and isinstance(item, str) and item in EMAIL_STATES:
            out[key] = EMAIL_STATES[item]
        else:
            out[key] = _plain_record(item)
    return out


def draft(found: dict[str, Any]) -> dict[str, Any]:
    """One draft in Review: the email whole, who it is to, why it was flagged, its history."""
    item = found.get("item") or {}
    message = item.get("message") or {}
    plain = _plain_record(found)
    notes = [
        s.get("text")
        for s in item.get("skips") or []
        if s.get("text") and not any(q in s["text"] for q in _QUIET_SKIPS)
    ]
    company = item.get("company") or {}
    contact = item.get("contact") or {}
    address = next(
        (e for e in contact.get("emails") or [] if e.get("is_primary")),
        (contact.get("emails") or [None])[0],
    )
    title = contact.get("title")
    if title and company.get("name") and title.strip().lower() == company["name"].lower():
        title = None
    plain["item"] = {
        k: v
        for k, v in {
            "message": {
                k: v
                for k, v in (plain["item"].get("message") or {}).items()
                if k in ("id", "subject", "generated_body", "final_body", "state", "step",
                         "created_at", "sent_at")
            },
            "company": {k: company.get(k) for k in ("id", "name", "domain", "fit_score", "hot")},
            "to": {
                "name": contact.get("full_name"),
                "title": title,
                "linkedin": contact.get("linkedin_url"),
                "address": EMAIL_STATES.get(address.get("status") or "") if address else None,
            },
            "flagged": item.get("flagged") or None,
        }.items()
        if v is not None
    }  # fmt: skip
    if notes:
        plain["item"]["notes"] = notes
    page = item.get("proof_page")
    if page:  # a job seeker's page: that it exists, where, and how it stands (read only)
        plain["item"]["proof_page"] = {
            k: page[k] for k in ("state", "address", "views") if page.get(k) is not None
        }
    if item.get("flagged"):
        plain["item"]["check_this"] = flag_reason(message)
    plain["notes"] = [plain_note(n) for n in found.get("notes") or []]
    return plain  # type: ignore[no-any-return]


REJECTING = ("rejected",)


def candidate_summary(rows: list[dict[str, Any]]) -> str | None:
    """How many of each decision, and the commonest reasons for rejecting."""
    if not rows:
        return None
    counts: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for row in rows:
        label = VERDICTS.get(row.get("verdict") or "", row.get("verdict") or "")
        counts[label] = counts.get(label, 0) + 1
        if row.get("lead_status") == "disqualified":
            label = "added, then did not fit after research"
            counts[VERDICTS.get(row.get("verdict") or "", "")] -= 1
            counts[label] = counts.get(label, 0) + 1
        if row.get("verdict") in REJECTING and row.get("reason"):
            reason = str(row["reason"]).strip().rstrip(".")
            reasons[reason] = reasons.get(reason, 0) + 1
    said = "; ".join(f"{n} {label.lower()}" for label, n in counts.items() if n)
    top = sorted(reasons.items(), key=lambda r: -r[1])[:3]
    if top:
        said += ". Commonest reasons for not fitting: " + "; ".join(
            f"{reason} ({n})" for reason, n in top
        )
    return (
        said + ". The screen is a quick read of each description; research then scores the "
        "lead against the campaign's minimum, so a company kept by the screen can still not fit."
    )


# ------------------------------------------------------------------ follow-up questions


def _first(items: Any, *keys: str) -> str | None:
    for item in items or []:
        if isinstance(item, dict):
            for key in keys:
                if item.get(key):
                    return str(item[key])
    return None


def _more(answer: dict[str, Any]) -> list[str]:
    nxt = answer.get("next_offset")
    return [f"Show the next {answer.get('limit') or 10}"] if nxt else []


def follow_ups(tool: str, answer: dict[str, Any], asked: dict[str, Any]) -> list[str]:
    """Two or three things the person is likely to ask next, in their words, built from what
    this answer shows. Chat apps offer them as suggestions; a card shows them as buttons."""
    items = answer.get("items") or []
    said: list[str] = []
    if tool == "get_briefing":
        counts = answer.get("counts") or {}
        if counts.get("to_approve_hot") or counts.get("to_approve"):
            said.append("Go through my hot leads, one action each")
        group = (answer.get("decisions_by_reason") or [{}])[0]
        if group.get("examples"):
            said.append(f"Why did {group['examples'][0]} stop?")
        if counts.get("linkedin_to_send"):
            said.append("Which LinkedIn messages should I send today, one per company?")
        if (answer.get("credits") or {}).get("left") == 0:
            said.append("What is waiting for AI credits?")
    elif tool == "triage_hot_leads":
        first = items[0] if items else {}
        if first.get("name"):
            said.append(f"Tell me more about {first['name']}")
        if not asked.get("action") and (answer.get("counts") or {}).get("Approve the email"):
            said.append("Only the ones whose email I can approve")
        said += _more(answer)
    elif tool == "get_overview":
        said += ["What needs me today?", "Show the leads that need a decision",
                 "How many AI credits are left?"]  # fmt: skip
    elif tool == "search_leads":
        name = _first(items, "name", "domain")
        if name:
            stopped = any("Stopped" in str(i.get("state", "")) for i in items[:1])
            said.append(f"Why did {name} stop?" if stopped else f"Tell me more about {name}")
        said += _more(answer)
        if asked.get("bucket") != "decision":
            said.append("Which leads need a decision, grouped by reason?")
    elif tool == "get_lead":
        name = answer.get("name") or answer.get("domain") or "this lead"
        person = _first(answer.get("people"), "name")
        if answer.get("emails"):
            said.append(f"Show me the email to {person}" if person else "Show me its email")
        if answer.get("linkedin"):
            said.append("Show the LinkedIn note for this lead")
        said.append(f"What happened to {name}, step by step?")
    elif tool == "get_lead_activity":
        name = answer.get("company") or "this lead"
        if answer.get("retry_helps") and "Stopped" in str(answer.get("state", "")):
            said.append(f"What would a retry of {name} do?")
        elif answer.get("retry_helps") is False:
            said.append(f"How do I add a person I know at {name}?")
        said.append(f"Tell me about {name}")
    elif tool == "list_review_queue":
        who = _first(items, "company")
        if who:
            said.append(f"Show the email to {who} in full")
        if not asked.get("flagged"):
            said.append("Only the flagged ones, and why")
        said += _more(answer)
    elif tool == "get_draft":
        said += ["Show the lead behind this email", "What else is waiting in Review?"]
    elif tool == "list_linkedin_messages":
        if not asked.get("one_per_company"):
            said.append("Only one person per company")
        if any(i.get("email_waiting") for i in items):
            said.append("Which of these also have an email waiting?")
        said += _more(answer)
    elif tool == "list_runs":
        said += ["What did the latest run find?", "Which sources bring the best leads?"]
    elif tool == "get_run":
        said += ["Why were companies rejected in this run?", "Which leads did it move?"]
    elif tool == "list_run_candidates":
        if asked.get("decision") != "rejected":
            said.append("Show only the rejected ones")
        said += _more(answer)
    elif tool == "get_usage":
        said += ["What used the most credits?", "What is waiting for AI credits?"]
    elif tool == "get_report":
        kind = answer.get("report")
        said += {
            "funnel": ["Which sources bring the best leads?", "What did it cost?"],
            "cost": ["How many AI credits are left?", "What did the latest run find?"],
            "sources": ["What will the next discovery run search?", "Show the funnel"],
        }.get(str(kind), ["What needs me today?"])
    elif tool in ("update_sender_profile", "update_campaign", "create_campaign"):
        # Never a one-tap yes: a change is said in the person's own words.
        said.append("Show the campaign and its brief")
    elif tool == "add_targets" and answer.get("checked_only"):
        said += ["How many AI credits are left?", "Which leads are already in the workspace?"]
    elif tool == "list_notifications":
        said.append("What needs me today?")
    return said[:3]


OPERATIONS = {
    "find": "Email finder",
    "verify": "Email checker",
    "resolve": "Email checker",
    "search": "Web search",
    "extract": "Page reading",
    "complete": "AI research and writing",
    "lookup": "Company registry",
}


def call_row(row: dict[str, Any]) -> dict[str, Any]:
    """A group of a run's calls, by the job done, not the vendor."""
    job = OPERATIONS.get(str(row.get("operation")), provider(str(row.get("provider"))))
    found = {
        "service": job,
        "calls": row.get("calls"),
        "found": row.get("found"),
        "found_nothing": row.get("nothing") or None,
        "failed": row.get("errors") or None,
        "reused_free": row.get("reused") or None,
        "ai_credits": round((row.get("credits_milli") or 0) / 1000, 1),
    }
    return {k: v for k, v in found.items() if v is not None}


PERSONAL = frozenset(
    {"contact_info", "postal_address", "registration_details", "legal_name", "phone",
     "email", "personal_email", "address"}
)  # fmt: skip


LONG_PROFILE = ("narrative", "case_studies", "style_examples", "technologies", "value_propositions")


def sender_profile(raw: dict[str, Any]) -> dict[str, Any]:
    """Who the emails are from, short: the sender, the company, what it offers (the first
    three points) and how much more there is; never the sender's own contact details and
    address (they are in the web app, and in each email's footer)."""
    kept = {k: v for k, v in raw.items() if k not in PERSONAL and k not in LONG_PROFILE}
    for key in LONG_PROFILE:
        value = raw.get(key)
        if isinstance(value, list) and value:
            kept[key] = [preview(str(v), 160) for v in value[:3]]
            if len(value) > 3:
                kept[f"{key}_more"] = len(value) - 3
        elif isinstance(value, str) and value:
            kept[key] = preview(value, 300)
    hidden = sorted(k for k in raw if k in PERSONAL and raw.get(k))
    if hidden:
        kept["contact_details"] = (
            "Set (" + ", ".join(h.replace("_", " ") for h in hidden) + "); shown in the web app "
            "and in each email's footer, not here."
        )
    return kept


def money_blockers(credits_raw: dict[str, Any], renews: str | None) -> list[str]:
    left = credits_left(credits_raw)
    if left == 0:
        day = (renews or "")[:10]
        return [
            "No AI credits are left"
            + (f" until {day}" if day else "")
            + ": research, finding addresses and writing wait; approving and LinkedIn do not."
        ]
    return []


def country_blocker(settings: dict[str, Any]) -> list[str]:
    if settings.get("country_rules") == "off_by_workspace":
        return [
            "Country rules are switched off: emails are not checked against each country's "
            "rules before they are drafted (Compliance page)."
        ]
    return []


def stale(kind: str, at: datetime, now: datetime) -> bool:
    """A count-type notice older than a day is history, not the state now."""
    return kind in ("needs_attention", "drafts_ready", "discovery_paused", "account") and (
        (now - at).total_seconds() > 86_400
    )


def leads_now(leads: list[dict[str, Any]]) -> str | None:
    """Where a run's leads stand now, counted by state: the run's step counts say what it did,
    this says where that left them."""
    counts: dict[str, int] = {}
    for lead in leads:
        label = STATUSES.get(str(lead.get("status")), str(lead.get("status")))
        counts[label] = counts.get(label, 0) + 1
    if not counts:
        return None
    return (
        "; ".join(
            f"{n} {label.lower()}" for label, n in sorted(counts.items(), key=lambda c: -c[1])
        )
        + "."
    )


def on_renewal(usage: dict[str, Any]) -> str:
    """What renewing does: the monthly allowance starts again; grants keep their own dates."""
    monthly = (usage.get("credits") or {}).get("monthly")
    grants = [g for g in usage.get("grants") or [] if not g.get("revoked_at")]
    said = (
        f"The plan's {monthly} monthly AI credits start again"
        if monthly is not None
        else "The monthly allowance starts again"
    ) + "; leads waiting for credits go on by themselves."
    if grants:
        ends = sorted(g["expires_at"][:10] for g in grants if g.get("expires_at"))
        total = sum(int(g.get("amount") or 0) for g in grants)
        said += f" Granted credits ({total}) are not part of the monthly allowance" + (
            f"; they expire on {ends[0]}." if ends else " and do not expire."
        )
    return said


# ------------------------------------------------------------------ hot-lead triage

# The next action for a hot lead, most useful first; the order the summary lists them in.
ACTIONS = (
    "Approve the email",
    "Fix the flagged email, then approve",
    "Send the LinkedIn message",
    "Add a person",
    "Retry",
    "Wait",
    "Skip (your plan)",
    "Done",
)

# A short code per action, for the web page's colours and filters.
ACTION_KINDS = {
    "Approve the email": "approve",
    "Fix the flagged email, then approve": "fix_flagged",
    "Send the LinkedIn message": "linkedin",
    "Add a person": "add_person",
    "Retry": "retry",
    "Wait": "wait",
    "Skip (your plan)": "skip",
    "Done": "done",
}

PLAN_LABELS = {
    "approve": "Approve the email",
    "linkedin": "Send the LinkedIn message",
    "add_person": "Add a person",
    "retry": "Retry",
    "wait": "Wait",
    "skip": "Skip",
}


def plan_text(
    plan: dict[str, Any] | None, workspace_kind: WorkspaceKind | None = None
) -> str | None:
    """A person's plan for a lead in one line: "Skip until 2027-03-01: call back in March"."""
    if not plan:
        return None
    said = PLAN_LABELS.get(str(plan.get("choice")), str(plan.get("choice")))
    if plan.get("choice") == "approve":
        said = say(workspace_kind, said, "Approve the note")
    if plan.get("until"):
        said += f" until {str(plan['until'])[:10]}"
    if plan.get("note"):
        said += f": {plan['note']}"
    if plan.get("updated_at"):
        said += f" (saved {str(plan['updated_at'])[:10]})"
    return said


def _plan_holds(plan: dict[str, Any] | None, now: datetime) -> str | None:
    """The triage action a plan sets: skip, or wait while its date is still to come."""
    if not plan:
        return None
    until = _future(plan.get("until"), now) if plan.get("until") else None
    if plan.get("choice") == "skip" and (until or not plan.get("until")):
        return "Skip (your plan)"
    if plan.get("choice") == "wait" and until:
        return "Wait"
    return None


DONE = frozenset({"approved", "in_sequence", "replied", "completed"})


def triage_row(
    lead: dict[str, Any],
    email: dict[str, Any] | None,
    linkedin: dict[str, Any] | None,
    now: datetime,
    credits: int | None,
    workspace_kind: WorkspaceKind | None = None,
) -> dict[str, Any]:
    """One hot lead: who, what is ready, and the one thing to do next with where to do it.
    ``email`` is its draft waiting in Review (a review row), ``linkedin`` its best LinkedIn
    message still to send (a LinkedIn row)."""
    said = outcome(lead, now, credits, workspace_kind)
    status = lead.get("status") or ""
    plan = lead.get("plan") or {}
    held = _plan_holds(plan, now)
    # The person's own choice of channel wins over the default (email first).
    prefer_linkedin = plan.get("choice") == "linkedin" and linkedin is not None
    if held:
        action, why, where = (
            held,
            plan_text(lead.get("plan"), workspace_kind),
            lead.get("lead_url") or lead.get("web_url"),
        )
    elif prefer_linkedin and linkedin is not None:
        action, where = "Send the LinkedIn message", linkedin.get("web_url")
        why = f"Your plan: LinkedIn to {linkedin.get('person') or 'someone here'}."
    elif email is not None:
        flagged = bool(email.get("check_this"))
        action = "Fix the flagged email, then approve" if flagged else "Approve the email"
        why = email.get("check_this") if flagged else f"“{email.get('subject')}” waits in Review."
        where = email.get("web_url")
    elif linkedin is not None:
        action, where = "Send the LinkedIn message", linkedin.get("web_url")
        why = f"A note to {linkedin.get('person') or 'someone here'} is ready to paste."
    elif status in DONE:
        action, why, where = "Done", said.get("state"), lead.get("web_url")
    elif said.get("retry_helps") is False:
        action, why, where = "Add a person", said.get("why"), lead.get("web_url")
    elif status == "failed" and said.get("retry_helps") and "Stopped" in str(said.get("state")):
        action, why, where = "Retry", said.get("why"), lead.get("web_url")
        if credits == 0:
            action = "Wait"
            why = f"{said.get('why')} A retry must wait for AI credits."
    else:
        action, where = "Wait", lead.get("web_url")
        why = said.get("next_step") or said.get("state")
    summary = lead.get("summary") or {}
    same_person = (
        email is not None
        and linkedin is not None
        and bool(email.get("to"))
        and str(email.get("to")).split(",")[0].strip() == (linkedin.get("person") or "")
    )
    found = {
        "id": lead.get("id"),
        "name": lead.get("name") or lead.get("domain"),
        "fit_score": lead.get("fit_score"),
        "action": action,
        "one_channel": say(
            workspace_kind,
            "An email and a LinkedIn note are both ready for the same person: send "
            "one, not both (save your choice as a plan).",
            "A note and a LinkedIn message are both ready for the same person: send "
            "one, not both (save your choice as a plan).",
        )
        if same_person
        else None,
        "why": why,
        "state": said.get("state"),
        "contact": summary.get("contact_name"),
        "email": EMAIL_STATES.get(summary.get("email_status") or ""),
        "email_waiting": email is not None or None,
        "linkedin_ready": linkedin is not None or None,
        "linkedin_to": linkedin.get("person") if linkedin else None,
        "message_id": email.get("message_id") if email else None,
        "linkedin_id": linkedin.get("linkedin_id") if linkedin else None,
        "do_it_at": where,
        "your_plan": plan_text(lead.get("plan"), workspace_kind),
        "plan_due": plan_is_due(lead.get("plan"), now) or None,
        "lead_url": lead.get("web_url"),
    }
    return {k: v for k, v in found.items() if v is not None}


def plan_is_due(plan: dict[str, Any] | None, now: datetime) -> bool:
    """A plan whose date has come: time for the person to look again."""
    return bool(plan and plan.get("until") and not _future(plan.get("until"), now))


def triage_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = dict.fromkeys(ACTIONS, 0)
    for row in rows:
        counts[row["action"]] = counts.get(row["action"], 0) + 1
    return {k: v for k, v in counts.items() if v}


def hiring_role(title: str | None) -> bool:
    """A recruiter, talent or HR title: rarely the person to pitch."""
    return bool(title and is_hiring_role(title))


_RECRUITER = re.compile(
    r"\b(?:recruit\w*|talent (?:acquisition|sourc\w*)|sourcer|staffing)\b", re.I
)


def better_contact(
    current: dict[str, Any] | None,
    other: dict[str, Any],
    theirs: str | None,
    track: Track = Track.ENGINEERING,
) -> bool:
    """Whether ``other`` (a LinkedIn row) is a better person to write to than ``current``: the
    lead's own contact first, then anyone not in a hiring role. For a corporate job seeker HR
    and people titles are their own function, so only a recruiter gives way."""
    if current is None:
        return True
    if theirs and other.get("person") == theirs and current.get("person") != theirs:
        return True
    if current.get("person") == theirs:
        return False
    if track is Track.CORPORATE:

        def gives_way(title: str | None) -> bool:
            return bool(title and _RECRUITER.search(title))

    else:
        gives_way = hiring_role
    return gives_way(current.get("title")) and not gives_way(other.get("title"))


SETTING_WORDS = {
    "email_min_words": "Shortest email (words)",
    "email_max_words": "Longest email (words)",
    "auto_approve_cold": "Cold emails approved without a person",
    "safe_to_send_only": "Only proven addresses",
    "country_policy_enabled": "Country rules on",
    "footer_enabled": "Footer added to emails",
    "auto_discovery": "Automatic discovery on",
    "auto_discovery_per_day": "Discovery searches a day",
    "auto_discovery_review_limit": "Discovery pauses when Review holds",
    "budget_per_prospect_credits": "Most AI credits per lead",
    "timezone": "Time zone",
    "send_enabled": "Automatic sending",
    "min_fit_score": "Minimum fit",
    "guess_verified_addresses": "Try common address formats (kept only if proven)",
}


def workspace_settings(raw: dict[str, Any]) -> dict[str, Any]:
    """The settings a person sets, under the names the Settings page uses; internal tuning is
    left out, and any web address is said as set or not set."""
    shown: dict[str, Any] = {}
    for key, label in SETTING_WORDS.items():
        if key in raw:
            shown[label] = raw[key]
    if raw.get("country_rules") == "off_by_platform":
        shown[SETTING_WORDS["country_policy_enabled"]] = "No (Outbound has them off)"
    for key, value in raw.items():
        if key.endswith("_url"):
            shown[key.replace("_", " ").capitalize()] = "set" if value else "not set"
    return shown


def country_rules(policies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each country's rule in a line: the country and what it allows."""
    return [
        {k: v for k, v in {"country": p.get("country_code") or p.get("country"),
                           "rule": p.get("action") or p.get("decision") or p.get("rule"),
                           "reviewed": p.get("reviewed_by") or None}.items() if v}
        for p in policies
    ]  # fmt: skip
