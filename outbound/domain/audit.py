"""What each audit action means, for the staff's audit log: its group, whether it destroyed or
took something away, and the words a person reads. Pure: no I/O.

Writers may put ``changes`` in an audit row's ``data``: a list of
``{"field": str, "before": scalar, "after": scalar}``, never personal data or secrets.
:func:`changes` reads it back tolerantly, since rows written before decision 109 have none.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final


class AuditCategory(StrEnum):
    SIGN_INS = "sign_ins"
    ACCESS_ROLES = "access_roles"
    PLANS_CREDITS = "plans_credits"
    VENDOR_KEYS = "vendor_keys"
    MAILBOXES = "mailboxes"
    PAGES = "pages"
    PRIVACY = "privacy"
    SENDING_RULES = "sending_rules"
    DIRECTORY = "directory"
    ENGINE_SETTINGS = "engine_settings"
    OTHER = "other"


@dataclass(frozen=True)
class AuditKind:
    category: AuditCategory
    destructive: bool
    words: str  # what happened, as a person says it: "Changed the plan"


@dataclass(frozen=True)
class Change:
    field: str
    before: Any
    after: Any


def _k(category: AuditCategory, words: str, *, destructive: bool = False) -> AuditKind:
    return AuditKind(category, destructive, words)


_S, _A, _P = AuditCategory.SIGN_INS, AuditCategory.ACCESS_ROLES, AuditCategory.PLANS_CREDITS
_V, _M, _PG = AuditCategory.VENDOR_KEYS, AuditCategory.MAILBOXES, AuditCategory.PAGES
_PR, _R, _D = AuditCategory.PRIVACY, AuditCategory.SENDING_RULES, AuditCategory.DIRECTORY
_E = AuditCategory.ENGINE_SETTINGS

CATALOGUE: Final[Mapping[str, AuditKind]] = {
    # Sign-ins and tokens
    "signed_in_by_link": _k(_S, "Signed in with an emailed link"),
    "password_changed": _k(_S, "Changed their password"),
    "password_reset": _k(_S, "Reset their password"),
    "password_reset_sent_by_staff": _k(_S, "Sent a password reset link"),
    "sessions_revoked": _k(_S, "Signed out of other devices"),
    "sessions_revoked_by_admin": _k(_S, "Signed a person out everywhere", destructive=True),
    "api_token_created": _k(_S, "Created a personal token"),
    "api_token_revoked": _k(_S, "Revoked a personal token"),
    "mcp_app_authorized": _k(_S, "Connected a chat app"),
    "mcp_app_disconnected": _k(_S, "Disconnected a chat app"),
    "superadmin_viewed_workspace": _k(_S, "Viewed a workspace as superadmin"),
    # People, roles and workspaces
    "member_invited": _k(_A, "Invited a member"),
    "member_joined": _k(_A, "Joined the workspace"),
    "member_removed": _k(_A, "Removed a member", destructive=True),
    "role_changed": _k(_A, "Changed a member's role"),
    "platform_role_set": _k(_A, "Changed a staff role"),
    "platform_invited": _k(_A, "Invited a staff member"),
    "invite_request_approved": _k(_A, "Approved an invitation request"),
    "invite_request_dismissed": _k(_A, "Dismissed an invitation request"),
    "platform_invitation_accepted": _k(_A, "Accepted a staff invitation"),
    "invitation_revoked": _k(_A, "Revoked an invitation"),
    "invitation_resent_by_staff": _k(_A, "Resent an invitation"),
    "join_requested": _k(_A, "Asked to join"),
    "join_approved": _k(_A, "Approved a join request"),
    "join_rejected": _k(_A, "Turned down a join request"),
    "join_code_changed": _k(_A, "Made a new join code"),
    "join_code_failed": _k(_A, "Tried a wrong join code"),
    "user_added": _k(_A, "Added a user"),
    "user_disabled": _k(_A, "Disabled a user", destructive=True),
    "user_enabled": _k(_A, "Enabled a user"),
    "user_deleted": _k(_A, "Deleted a user", destructive=True),
    "account_deleted": _k(_A, "Deleted their account", destructive=True),
    "deletion_scheduled": _k(_A, "Scheduled a workspace for deletion", destructive=True),
    "deletion_cancelled": _k(_A, "Cancelled a workspace deletion"),
    "workspace_created": _k(_A, "Created a workspace"),
    "workspace_requested": _k(_A, "Asked for a workspace"),
    "workspace_request_approved": _k(_A, "Approved a workspace request"),
    "workspace_request_dismissed": _k(_A, "Dismissed a workspace request"),
    "customer_created": _k(_A, "Created a customer"),
    "customer_deleted": _k(_A, "Deleted a customer", destructive=True),
    "status_changed": _k(_A, "Changed a workspace's status"),
    "access_extended": _k(_A, "Extended access"),
    # Plans and credits
    "plan_changed": _k(_P, "Changed the plan"),
    "plan_saved": _k(_P, "Edited a plan"),
    "default_plan_set": _k(_P, "Set the default plan"),
    "credit_value_set": _k(_P, "Set the credit value"),
    "credits_granted": _k(_P, "Granted credits"),
    "credits_requested": _k(_P, "Asked for more credits"),
    "credits_dismissed": _k(_P, "Dismissed a credit request"),
    "grant_revoked": _k(_P, "Revoked a credit grant", destructive=True),
    "review_limit_changed": _k(_P, "Changed the review limit"),
    "override_set": _k(_P, "Set a limit override"),
    "override_revoked": _k(_P, "Removed a limit override"),
    "llm_charges_changed": _k(_P, "Changed model charges"),
    # Vendor keys and models
    "vendor_keys_imported": _k(_V, "Imported vendor keys"),
    "vendor_keys_added": _k(_V, "Added vendor keys"),
    "vendor_keys_restored": _k(_V, "Restored vendor keys"),
    "vendor_key_removed": _k(_V, "Removed a vendor key", destructive=True),
    "vendor_key_replaced": _k(_V, "Replaced a vendor key"),
    "vendor_key_revealed": _k(_V, "Revealed a vendor key"),
    "vendor_key_tested": _k(_V, "Tested a vendor key"),
    "vendor_cap_set": _k(_V, "Set a vendor cap"),
    "vendor_paused": _k(_V, "Paused a vendor"),
    "vendor_paused_by_cap": _k(_V, "A vendor reached its cap and paused"),
    "vendor_resumed": _k(_V, "Resumed a vendor"),
    "model_saved": _k(_V, "Saved an AI model"),
    "model_removed": _k(_V, "Removed an AI model", destructive=True),
    "model_tested": _k(_V, "Tested an AI model"),
    "models_chosen": _k(_V, "Chose the AI models"),
    "llm_settings_changed": _k(_V, "Changed the AI settings"),
    # Mailboxes and integrations
    "mailbox_connected": _k(_M, "Connected a mailbox"),
    "mailbox_disconnected": _k(_M, "Disconnected a mailbox", destructive=True),
    "mailbox_paused": _k(_M, "Paused a mailbox"),
    "mailbox_resumed": _k(_M, "Resumed a mailbox"),
    "mailbox_default_set": _k(_M, "Made a mailbox the default"),
    "mailbox_sender_changed": _k(_M, "Changed a mailbox's sender"),
    "mailbox_reconnect_forced": _k(_M, "Asked for a mailbox to be reconnected"),
    "webhook_secret_rotated": _k(_M, "Made a new webhook secret"),
    # Public pages
    "proof_page_taken_down": _k(_PG, "Took a public page down", destructive=True),
    "job_search_report_downloaded_by_staff": _k(
        AuditCategory.OTHER, "Downloaded a job seeker's search report"
    ),
    # Data and privacy
    "data_forgotten": _k(_PR, "Forgot a person's data", destructive=True),
    "lead_deleted": _k(_PR, "Deleted a lead", destructive=True),
    "contact_suppressed": _k(_PR, "Suppressed a contact"),
    "company_suppressed": _k(_PR, "Suppressed a company"),
    "suppression_added": _k(_PR, "Added a suppression"),
    "consent_recorded": _k(_PR, "Recorded consent"),
    "leads_emptied": _k(_PR, "Emptied a workspace's leads", destructive=True),
    "leads_empty_failed": _k(_PR, "Could not empty a workspace's leads"),
    # Sending rules and safety gates
    "country_rules_switched": _k(_R, "Switched country rules"),
    "country_policy_saved": _k(_R, "Saved a country rule"),
    "country_policy_removed": _k(_R, "Removed a country rule"),
    "policy_skipped": _k(_R, "Let one lead skip a country rule"),
    "policy_skip_revoked": _k(_R, "Took back a country rule skip"),
    "policy_holds_released": _k(_R, "Released leads held by country rules"),
    "email_verification_skipped": _k(_R, "Skipped checking an address"),
    "email_verification_restored": _k(_R, "Asked for an address to be checked again"),
    "recipient_changed": _k(_R, "Changed who an email goes to"),
    # Lead directory
    "directory_entry_added": _k(_D, "Added a directory entry"),
    "directory_entry_changed": _k(_D, "Edited a directory entry"),
    "directory_entry_removed": _k(_D, "Removed a directory entry", destructive=True),
    "directory_company_saved": _k(_D, "Saved a directory company"),
    "directory_company_removed": _k(_D, "Removed a directory company", destructive=True),
    "directory_removal_confirmed": _k(_D, "Removed data on a person's request", destructive=True),
    "directory_report_accepted": _k(_D, "Accepted a directory report"),
    "directory_report_rejected": _k(_D, "Rejected a directory report"),
    "directory_sync_requested": _k(_D, "Asked for a directory sync"),
    # Engine and settings
    "engine_started": _k(_E, "Started the engine"),
    "engine_stopped": _k(_E, "Stopped the engine"),
    "work_resumed": _k(_E, "Resumed waiting work"),
    "workspace_settings_changed": _k(_E, "Changed workspace settings"),
    "platform_settings_changed": _k(_E, "Changed platform settings"),
    "setup_reopened": _k(_E, "Reopened setup"),
    "notice_sent": _k(_E, "Sent a notice"),
    "platform_issue_dismissed": _k(_E, "Dismissed a platform issue"),
    # Conversations with customers (the notice board)
    "conversation_replied": _k(_A, "Replied to a customer"),
    "conversation_done": _k(_A, "Marked a conversation done"),
    "conversation_dismissed": _k(_A, "Dismissed a conversation"),
    "conversation_action": _k(_A, "Acted on a customer's request"),
}


DESTRUCTIVE_KEY: Final[str] = "destructive"

# Chip order for the audit page: (key, label). ``destructive`` is a flag across groups, not a
# category of its own; :func:`categories_of` understands it.
CATEGORIES: Final[tuple[tuple[str, str], ...]] = (
    (DESTRUCTIVE_KEY, "Destructive"),
    (AuditCategory.VENDOR_KEYS.value, "Vendor keys"),
    (AuditCategory.ACCESS_ROLES.value, "Access and roles"),
    (AuditCategory.PLANS_CREDITS.value, "Plans and credits"),
    (AuditCategory.SIGN_INS.value, "Sign-ins"),
    (AuditCategory.MAILBOXES.value, "Mailboxes"),
    (AuditCategory.PAGES.value, "Pages"),
    (AuditCategory.PRIVACY.value, "Data and privacy"),
    (AuditCategory.SENDING_RULES.value, "Sending rules"),
    (AuditCategory.DIRECTORY.value, "Directory"),
    (AuditCategory.ENGINE_SETTINGS.value, "Engine and settings"),
    (AuditCategory.OTHER.value, "Other"),
)

# What a person reads for a ``changes`` field. A field not listed reads as its words.
FIELD_LABELS: Final[Mapping[str, str]] = {
    "plan": "Plan",
    "role": "Role",
    "status": "Status",
    "access_until": "Access until",
    "review_limit": "Review limit",
    "credit_value_micro_usd": "Credit value (micro-USD)",
    "monthly_credits": "Monthly credits",
    "auto_approve_cold": "Approve cold drafts automatically",
    "country_rules": "Country rules",
    "cap_credits": "Cap (credits)",
    "is_default": "Default mailbox",
    "paused": "Paused",
    "engine": "Engine",
}

# Old rows (and simple writers) store ``{"from": x, "to": y}``: the field each action changes.
_FROM_TO_FIELD: Final[Mapping[str, str]] = {
    "plan_changed": "plan",
    "role_changed": "role",
    "status_changed": "status",
    "access_extended": "access_until",
    "review_limit_changed": "review_limit",
    "credit_value_set": "credit_value_micro_usd",
}

# Actions whose summary names one value from ``data``: (key, template with ``{}``).
_VALUE_SUMMARY: Final[Mapping[str, tuple[str, str]]] = {
    "credits_granted": ("amount", "Granted {} AI credits"),
    "vendor_cap_set": ("cap_credits", "Set a vendor cap of {} credits"),
    "platform_role_set": ("role", "Changed a staff role to {}"),
    "policy_holds_released": ("count", "Released {} leads held by country rules"),
    "country_policy_saved": ("country_code", "Saved the country rule for {}"),
    "country_policy_removed": ("country_code", "Removed the country rule for {}"),
}


def entry(action: str) -> AuditKind:
    """The meaning of ``action``; an action not in the catalogue still reads as words."""
    known = CATALOGUE.get(action)
    if known is not None:
        return known
    return AuditKind(AuditCategory.OTHER, False, action.replace("_", " ").capitalize())


def categories_of(category: str) -> frozenset[str]:
    """The catalogued actions in a chip's group (``destructive`` included), for ``IN (...)``.
    ``other`` also matches any action not catalogued, which a query must add itself."""
    if category == DESTRUCTIVE_KEY:
        return DESTRUCTIVE
    return frozenset(a for a, k in CATALOGUE.items() if k.category.value == category)


DESTRUCTIVE: Final[frozenset[str]] = frozenset(a for a, k in CATALOGUE.items() if k.destructive)

_SCALAR = (str, int, float, bool, type(None))


def label(field: str) -> str:
    return FIELD_LABELS.get(field) or field.replace("_", " ").capitalize()


def changes(action: str, data: Mapping[str, Any] | None) -> list[Change]:
    """What the row changed: ``data["changes"]``, or an old row's ``from``/``to``. Malformed
    entries are skipped; values stay plain scalars."""
    data = data or {}
    raw = data.get("changes")
    out: list[Change] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, Mapping) or not isinstance(item.get("field"), str):
                continue
            before, after = item.get("before"), item.get("after")
            if isinstance(before, _SCALAR) and isinstance(after, _SCALAR):
                out.append(Change(item["field"], before, after))
        return out
    field = _FROM_TO_FIELD.get(action)
    frm, to = data.get("from"), data.get("to")
    if field and "to" in data and isinstance(frm, _SCALAR) and isinstance(to, _SCALAR):
        out.append(Change(field, frm, to))
    return out


def show(value: Any) -> str:
    """A ``changes`` value as a person reads it."""
    if value is None or value == "":
        return "none"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, str):
        if len(value) >= 10 and value[4:5] == "-" and value[7:8] == "-":
            return value[:10]  # an ISO date or time: the day is enough here
        if value.replace("_", "").isalpha() and value.islower():
            return value.replace("_", " ").capitalize()
    return str(value)


def summary(action: str, data: Mapping[str, Any] | None) -> str:
    """One plain sentence: "Changed the plan from Starter to Pro", "Granted 500 AI credits";
    the action's words alone when the row carries nothing to add."""
    words = entry(action).words
    data = data or {}
    if action in _VALUE_SUMMARY:
        key, template = _VALUE_SUMMARY[action]
        value = data.get(key)
        if isinstance(value, _SCALAR) and value not in (None, ""):
            return template.format(show(value) if not isinstance(value, int) else f"{value:,}")
    found = changes(action, data)
    if len(found) == 1:
        one = found[0]
        name = label(one.field)
        spans = f"from {show(one.before)} to {show(one.after)}"
        if name.lower() in words.lower():
            return f"{words} {spans}"
        return f"{words}: {name.lower()} {spans}"
    if found:
        return f"{words}: " + ", ".join(label(c.field).lower() for c in found)
    return words


def change(field: str, before: Any, after: Any) -> dict[str, Any]:
    """One ``changes`` entry, for writers. Never personal data or secrets."""
    return {"field": field, "before": before, "after": after}
