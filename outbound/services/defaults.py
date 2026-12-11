"""Starting values for a new workspace. Edit them in the app afterwards; creating a workspace
never overwrites what is already there.

A new workspace starts **empty**: the company's name and website, and nothing else. What the
writer may say about the company, who signs, the legal footer and the ideal customer are all
written by the customer and confirmed before any email is drafted (the copy stage refuses until
the profile is confirmed). Never ship claims, numbers or another company's wording as defaults.
"""

from __future__ import annotations

from typing import Any

from outbound.domain.enums import WorkspaceKind

DEFAULT_WORKSPACE_NAME = "default"
DEFAULT_CAMPAIGN_NAME = "default"


def campaign_name(
    current: str,
    kind: WorkspaceKind,
    profile: dict[str, Any],
) -> str | None:
    """A name for the starting campaign nobody has named yet (still ``default``): a job
    seeker's roles sought, else a seller's company and "outreach". None when the campaign has a
    name of its own, or nothing is known to name it by. A person's own name is never replaced."""
    if current.strip().casefold() != DEFAULT_CAMPAIGN_NAME:
        return None
    if kind is WorkspaceKind.JOB_SEEKER:
        # Not the campaign's titles: for a job seeker those are the people written to.
        roles = [str(r).strip() for r in profile.get("roles_sought") or [] if str(r).strip()]
        return " or ".join(roles[:2])[:80] or None
    company = str(profile.get("company_name") or "").strip()
    return f"{company} outreach"[:80] if company else None


def blank_sender_profile(company_name: str = "", website: str = "") -> dict[str, Any]:
    """The profile of a workspace that has not set itself up yet."""
    return {
        "company_name": company_name.strip(),
        "domain": website.strip(),
        "industry": "",
        "mission": "",
        "value_propositions": [],
        "technologies": [],
        "target_verticals": [],
        "case_studies": [],
        # How the emails are written: how they open, what you want from them, and emails you
        # have sent that show your voice (reference only; see the copy prompt).
        "greeting": "Hi",
        "outreach_goal": "",
        "style_examples": [],
        "geographic_focus": "",
        "signature_name": "",
        "signature_title": "",
        # Needed by the country footers. Fill these in before drafting.
        "legal_name": "",
        "postal_address": "",
        "registration_details": "",
        "contact_info": "",
        "narrative": "",
    }


def default_workspace_settings(kind: WorkspaceKind = WorkspaceKind.SELLER) -> dict[str, Any]:
    settings = _seller_settings()
    if kind is WorkspaceKind.JOB_SEEKER:  # a cover note is shorter than a sales email
        settings["email_min_words"] = 50
        settings["email_max_words"] = 125
    return settings


def _seller_settings() -> dict[str, Any]:
    return {
        "send_enabled": False,  # automatic sending stays off until Phase 5's gate passes
        "safe_to_send_only": True,
        "budget_per_prospect_credits": 50,  # AI credits a lead may use at most
        "breaker": {"hard_per_100": 3, "hard_per_24h": 2},
        "catch_all_resolver": "scrubby",
        "reply_webhook_url": None,
        "few_shot_examples": 5,
        "timezone": "UTC",
        "country_policy_enabled": True,
        "footer_enabled": True,
        "email_min_words": 50,  # the first email's length, set under Settings → Limits
        "email_max_words": 90,  # standard §2.2; a workspace that saved its own keeps it
        "auto_discovery": True,  # the worker searches for a campaign's customers once a day
        # Off: every email waits for a person. On: a cold lead's email (fit 75 or lower) is
        # approved, and saved as a draft, without one. Nothing is ever sent by the engine.
        "auto_approve_cold": False,
        # On: with no known email format, the commonest few are tried and an address is used
        # only if a verifier proves the mailbox exists. Off: finders only.
        "guess_verified_addresses": True,
        "auto_discovery_per_day": 4,  # searches a day (about every six hours)
        "auto_discovery_review_limit": 50,  # none while this many drafts wait in Review
    }
