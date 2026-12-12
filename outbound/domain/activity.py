# [hydrogen] Pure domain rules for activity events, sanitization, and lifecycle segmentation.
"""Pure domain helpers for tracking user activity without storing PII or secrets."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Final

MAX_PROP_STR_LEN: Final[int] = 200
MAX_PROP_ITEMS: Final[int] = 20
MAX_PROP_DEPTH: Final[int] = 3
AT_RISK_DAYS: Final[int] = 14

_DROP: Final[object] = object()


class ActivityEvent(StrEnum):
    """Canonical event names recorded in ``user_activity``."""

    USER_SIGNED_IN = "user_signed_in"
    USER_SIGN_IN_FAILED = "user_sign_in_failed"
    USER_SIGNED_OUT = "user_signed_out"
    PASSWORD_RESET_REQUESTED = "password_reset_requested"  # noqa: S105  (an event name, not a secret)
    PASSWORD_RESET_COMPLETED = "password_reset_completed"  # noqa: S105  (an event name, not a secret)
    PASSWORD_CHANGED = "password_changed"  # noqa: S105  (an event name, not a secret)
    INVITATION_ACCEPTED = "invitation_accepted"
    WORKSPACE_CREATED = "workspace_created"
    WORKSPACE_JOINED = "workspace_joined"
    MEMBER_INVITED = "member_invited"
    MARKETING_PREFERENCE_CHANGED = "marketing_preference_changed"
    ACCOUNT_DELETED = "account_deleted"
    INVITE_REQUESTED = "invite_requested"
    INVITE_REQUEST_APPROVED = "invite_request_approved"
    INVITE_REQUEST_DISMISSED = "invite_request_dismissed"
    PROFILE_DRAFTED = "profile_drafted"
    SENDER_PROFILE_SAVED = "sender_profile_saved"
    SEEKER_PREFERENCES_SAVED = "seeker_preferences_saved"
    CANDIDATE_SOURCE_ADDED = "candidate_source_added"
    CANDIDATE_SOURCE_REMOVED = "candidate_source_removed"
    ONBOARDING_COMPLETED = "onboarding_completed"
    SETUP_REOPENED = "setup_reopened"
    CAMPAIGN_CREATED = "campaign_created"
    CAMPAIGN_UPDATED = "campaign_updated"
    CAMPAIGN_BRIEF_DRAFTED = "campaign_brief_drafted"
    TARGET_ADDED = "target_added"
    TARGETS_UPLOADED = "targets_uploaded"
    CANDIDATE_PROMOTED = "candidate_promoted"
    RUN_STARTED = "run_started"
    RUN_CANCELLED = "run_cancelled"
    ENGINE_TOGGLED = "engine_toggled"
    DRAFT_APPROVED = "draft_approved"
    DRAFT_REVISED = "draft_revised"
    DRAFT_REJECTED = "draft_rejected"
    PROOF_PAGE_EDITED = "proof_page_edited"
    PROOF_PAGE_PUBLISHED = "proof_page_published"
    PROOF_PAGE_WITHDRAWN = "proof_page_withdrawn"
    JOB_SEARCH_REPORT_DOWNLOADED = "job_search_report_downloaded"
    LINKEDIN_DRAFT_WRITTEN = "linkedin_draft_written"
    LINKEDIN_DRAFT_EDITED = "linkedin_draft_edited"
    LINKEDIN_MARKED_SENT = "linkedin_marked_sent"
    LINKEDIN_SKIPPED = "linkedin_skipped"
    LEAD_RETRIED = "lead_retried"
    LEADS_RETRIED_BATCH = "leads_retried_batch"
    LEAD_ARCHIVED = "lead_archived"
    LEAD_PLAN_SET = "lead_plan_set"
    LEAD_OUTCOME_SET = "lead_outcome_set"
    RULE_OUT_ADDED = "rule_out_added"
    MAILBOX_OAUTH_STARTED = "mailbox_oauth_started"
    MAILBOX_CONNECTED = "mailbox_connected"
    MAILBOX_DISCONNECTED = "mailbox_disconnected"
    WEBHOOK_SECRET_ROTATED = "webhook_secret_rotated"  # noqa: S105  (an event name, not a secret)
    MCP_TOKEN_CREATED = "mcp_token_created"  # noqa: S105  (an event name, not a secret)
    MCP_TOKEN_REVOKED = "mcp_token_revoked"  # noqa: S105  (an event name, not a secret)
    MCP_APP_AUTHORIZED = "mcp_app_authorized"
    MCP_APP_DISCONNECTED = "mcp_app_disconnected"
    MCP_TOOL_CALLED = "mcp_tool_called"
    CREDITS_REQUESTED = "credits_requested"
    TARGET_CONFIRMED = "target_confirmed"
    LEAD_EDITED = "lead_edited"
    LEAD_RESEARCHED_AGAIN = "lead_researched_again"
    LEAD_REQUALIFIED = "lead_requalified"
    LEAD_HOLD_RELEASED = "lead_hold_released"
    OPEN_ROLES_REFRESHED = "open_roles_refreshed"
    RULE_OUT_UNDONE = "rule_out_undone"
    PEOPLE_SEARCH_STARTED = "people_search_started"
    PERSON_ADDED = "person_added"
    PERSON_EDITED = "person_edited"
    PERSON_REMOVED = "person_removed"
    PERSON_CONFIRMED = "person_confirmed"
    PERSON_NOT_HERE = "person_not_here"
    PEOPLE_CHECKED = "people_checked"
    LINKEDIN_LOOKUP_STARTED = "linkedin_lookup_started"
    EMAIL_SEARCH_AGAIN = "email_search_again"
    RECIPIENT_CHANGED = "recipient_changed"
    DIRECTORY_REPORTED = "directory_reported"
    DIRECTORY_SKIPPED = "directory_skipped"
    SETUP_FILLED_FROM_FINDINGS = "setup_filled_from_findings"
    CAMPAIGN_DRAFTED = "campaign_drafted"
    CAMPAIGN_ACTIVATED = "campaign_activated"
    CAMPAIGN_PAUSED = "campaign_paused"
    PROFILE_VERSION_RESTORED = "profile_version_restored"
    LEADS_RESUMED = "leads_resumed"
    TARGETS_RECEIVED = "targets_received"
    POLICY_SKIPPED = "policy_skipped"
    POLICY_SKIP_REVOKED = "policy_skip_revoked"
    POLICY_HOLDS_RELEASED = "policy_holds_released"
    EMAIL_VERIFICATION_SKIPPED = "email_verification_skipped"
    EMAIL_VERIFICATION_RESTORED = "email_verification_restored"
    CONSENT_RECORDED = "consent_recorded"
    LINKEDIN_DRAFT_RESTORED = "linkedin_draft_restored"
    DRAFT_REWRITE_REQUESTED = "draft_rewrite_requested"
    LEAD_DELETED = "lead_deleted"
    DATA_FORGOTTEN = "data_forgotten"
    CONTACT_SUPPRESSED = "contact_suppressed"
    COMPANY_SUPPRESSED = "company_suppressed"
    SUPPRESSION_ADDED = "suppression_added"
    WORKSPACE_SETTINGS_CHANGED = "workspace_settings_changed"
    COUNTRY_POLICY_SAVED = "country_policy_saved"
    COUNTRY_POLICY_REMOVED = "country_policy_removed"
    INVITATION_RESENT = "invitation_resent"
    INVITATION_REVOKED = "invitation_revoked"
    MEMBER_ROLE_CHANGED = "member_role_changed"
    MEMBER_REMOVED = "member_removed"
    JOIN_REQUEST_APPROVED = "join_request_approved"
    JOIN_REQUEST_REJECTED = "join_request_rejected"
    JOIN_CODE_CHANGED = "join_code_changed"
    WORKSPACE_REQUESTED = "workspace_requested"
    JOIN_REQUESTED = "join_requested"
    MAILBOX_TESTED = "mailbox_tested"
    MAILBOX_PAUSED = "mailbox_paused"
    MAILBOX_RESUMED = "mailbox_resumed"
    MAILBOX_DEFAULT_SET = "mailbox_default_set"
    MAILBOX_SENDER_CHANGED = "mailbox_sender_changed"
    DNS_CHECKED = "dns_checked"
    NUDGE_CLICKED = "nudge_clicked"
    FEEDBACK_SENT = "feedback_sent"
    REQUEST_SENT = "request_sent"
    CONVERSATION_REPLIED = "conversation_replied"


USER_SIGNED_IN: Final[str] = ActivityEvent.USER_SIGNED_IN.value
USER_SIGN_IN_FAILED: Final[str] = ActivityEvent.USER_SIGN_IN_FAILED.value
USER_SIGNED_OUT: Final[str] = ActivityEvent.USER_SIGNED_OUT.value
PASSWORD_RESET_REQUESTED: Final[str] = ActivityEvent.PASSWORD_RESET_REQUESTED.value
PASSWORD_RESET_COMPLETED: Final[str] = ActivityEvent.PASSWORD_RESET_COMPLETED.value
PASSWORD_CHANGED: Final[str] = ActivityEvent.PASSWORD_CHANGED.value
INVITATION_ACCEPTED: Final[str] = ActivityEvent.INVITATION_ACCEPTED.value
WORKSPACE_CREATED: Final[str] = ActivityEvent.WORKSPACE_CREATED.value
WORKSPACE_JOINED: Final[str] = ActivityEvent.WORKSPACE_JOINED.value
MEMBER_INVITED: Final[str] = ActivityEvent.MEMBER_INVITED.value
MARKETING_PREFERENCE_CHANGED: Final[str] = ActivityEvent.MARKETING_PREFERENCE_CHANGED.value
ACCOUNT_DELETED: Final[str] = ActivityEvent.ACCOUNT_DELETED.value
INVITE_REQUESTED: Final[str] = ActivityEvent.INVITE_REQUESTED.value
INVITE_REQUEST_APPROVED: Final[str] = ActivityEvent.INVITE_REQUEST_APPROVED.value
INVITE_REQUEST_DISMISSED: Final[str] = ActivityEvent.INVITE_REQUEST_DISMISSED.value
PROFILE_DRAFTED: Final[str] = ActivityEvent.PROFILE_DRAFTED.value
SENDER_PROFILE_SAVED: Final[str] = ActivityEvent.SENDER_PROFILE_SAVED.value
SEEKER_PREFERENCES_SAVED: Final[str] = ActivityEvent.SEEKER_PREFERENCES_SAVED.value
CANDIDATE_SOURCE_ADDED: Final[str] = ActivityEvent.CANDIDATE_SOURCE_ADDED.value
CANDIDATE_SOURCE_REMOVED: Final[str] = ActivityEvent.CANDIDATE_SOURCE_REMOVED.value
ONBOARDING_COMPLETED: Final[str] = ActivityEvent.ONBOARDING_COMPLETED.value
SETUP_REOPENED: Final[str] = ActivityEvent.SETUP_REOPENED.value
CAMPAIGN_CREATED: Final[str] = ActivityEvent.CAMPAIGN_CREATED.value
CAMPAIGN_UPDATED: Final[str] = ActivityEvent.CAMPAIGN_UPDATED.value
CAMPAIGN_BRIEF_DRAFTED: Final[str] = ActivityEvent.CAMPAIGN_BRIEF_DRAFTED.value
TARGET_ADDED: Final[str] = ActivityEvent.TARGET_ADDED.value
TARGETS_UPLOADED: Final[str] = ActivityEvent.TARGETS_UPLOADED.value
CANDIDATE_PROMOTED: Final[str] = ActivityEvent.CANDIDATE_PROMOTED.value
RUN_STARTED: Final[str] = ActivityEvent.RUN_STARTED.value
RUN_CANCELLED: Final[str] = ActivityEvent.RUN_CANCELLED.value
ENGINE_TOGGLED: Final[str] = ActivityEvent.ENGINE_TOGGLED.value
DRAFT_APPROVED: Final[str] = ActivityEvent.DRAFT_APPROVED.value
DRAFT_REVISED: Final[str] = ActivityEvent.DRAFT_REVISED.value
DRAFT_REJECTED: Final[str] = ActivityEvent.DRAFT_REJECTED.value
PROOF_PAGE_EDITED: Final[str] = ActivityEvent.PROOF_PAGE_EDITED.value
PROOF_PAGE_PUBLISHED: Final[str] = ActivityEvent.PROOF_PAGE_PUBLISHED.value
PROOF_PAGE_WITHDRAWN: Final[str] = ActivityEvent.PROOF_PAGE_WITHDRAWN.value
JOB_SEARCH_REPORT_DOWNLOADED: Final[str] = ActivityEvent.JOB_SEARCH_REPORT_DOWNLOADED.value
LINKEDIN_DRAFT_WRITTEN: Final[str] = ActivityEvent.LINKEDIN_DRAFT_WRITTEN.value
LINKEDIN_DRAFT_EDITED: Final[str] = ActivityEvent.LINKEDIN_DRAFT_EDITED.value
LINKEDIN_MARKED_SENT: Final[str] = ActivityEvent.LINKEDIN_MARKED_SENT.value
LINKEDIN_SKIPPED: Final[str] = ActivityEvent.LINKEDIN_SKIPPED.value
LEAD_RETRIED: Final[str] = ActivityEvent.LEAD_RETRIED.value
LEADS_RETRIED_BATCH: Final[str] = ActivityEvent.LEADS_RETRIED_BATCH.value
LEAD_ARCHIVED: Final[str] = ActivityEvent.LEAD_ARCHIVED.value
LEAD_PLAN_SET: Final[str] = ActivityEvent.LEAD_PLAN_SET.value
LEAD_OUTCOME_SET: Final[str] = ActivityEvent.LEAD_OUTCOME_SET.value
RULE_OUT_ADDED: Final[str] = ActivityEvent.RULE_OUT_ADDED.value
MAILBOX_OAUTH_STARTED: Final[str] = ActivityEvent.MAILBOX_OAUTH_STARTED.value
MAILBOX_CONNECTED: Final[str] = ActivityEvent.MAILBOX_CONNECTED.value
MAILBOX_DISCONNECTED: Final[str] = ActivityEvent.MAILBOX_DISCONNECTED.value
WEBHOOK_SECRET_ROTATED: Final[str] = ActivityEvent.WEBHOOK_SECRET_ROTATED.value
MCP_TOKEN_CREATED: Final[str] = ActivityEvent.MCP_TOKEN_CREATED.value
MCP_TOKEN_REVOKED: Final[str] = ActivityEvent.MCP_TOKEN_REVOKED.value
MCP_APP_AUTHORIZED: Final[str] = ActivityEvent.MCP_APP_AUTHORIZED.value
MCP_APP_DISCONNECTED: Final[str] = ActivityEvent.MCP_APP_DISCONNECTED.value
MCP_TOOL_CALLED: Final[str] = ActivityEvent.MCP_TOOL_CALLED.value
CREDITS_REQUESTED: Final[str] = ActivityEvent.CREDITS_REQUESTED.value
TARGET_CONFIRMED: Final[str] = ActivityEvent.TARGET_CONFIRMED.value
LEAD_EDITED: Final[str] = ActivityEvent.LEAD_EDITED.value
LEAD_RESEARCHED_AGAIN: Final[str] = ActivityEvent.LEAD_RESEARCHED_AGAIN.value
LEAD_REQUALIFIED: Final[str] = ActivityEvent.LEAD_REQUALIFIED.value
LEAD_HOLD_RELEASED: Final[str] = ActivityEvent.LEAD_HOLD_RELEASED.value
OPEN_ROLES_REFRESHED: Final[str] = ActivityEvent.OPEN_ROLES_REFRESHED.value
RULE_OUT_UNDONE: Final[str] = ActivityEvent.RULE_OUT_UNDONE.value
PEOPLE_SEARCH_STARTED: Final[str] = ActivityEvent.PEOPLE_SEARCH_STARTED.value
PERSON_ADDED: Final[str] = ActivityEvent.PERSON_ADDED.value
PERSON_EDITED: Final[str] = ActivityEvent.PERSON_EDITED.value
PERSON_REMOVED: Final[str] = ActivityEvent.PERSON_REMOVED.value
PERSON_CONFIRMED: Final[str] = ActivityEvent.PERSON_CONFIRMED.value
PERSON_NOT_HERE: Final[str] = ActivityEvent.PERSON_NOT_HERE.value
PEOPLE_CHECKED: Final[str] = ActivityEvent.PEOPLE_CHECKED.value
LINKEDIN_LOOKUP_STARTED: Final[str] = ActivityEvent.LINKEDIN_LOOKUP_STARTED.value
EMAIL_SEARCH_AGAIN: Final[str] = ActivityEvent.EMAIL_SEARCH_AGAIN.value
RECIPIENT_CHANGED: Final[str] = ActivityEvent.RECIPIENT_CHANGED.value
DIRECTORY_REPORTED: Final[str] = ActivityEvent.DIRECTORY_REPORTED.value
DIRECTORY_SKIPPED: Final[str] = ActivityEvent.DIRECTORY_SKIPPED.value
SETUP_FILLED_FROM_FINDINGS: Final[str] = ActivityEvent.SETUP_FILLED_FROM_FINDINGS.value
CAMPAIGN_DRAFTED: Final[str] = ActivityEvent.CAMPAIGN_DRAFTED.value
CAMPAIGN_ACTIVATED: Final[str] = ActivityEvent.CAMPAIGN_ACTIVATED.value
CAMPAIGN_PAUSED: Final[str] = ActivityEvent.CAMPAIGN_PAUSED.value
PROFILE_VERSION_RESTORED: Final[str] = ActivityEvent.PROFILE_VERSION_RESTORED.value
LEADS_RESUMED: Final[str] = ActivityEvent.LEADS_RESUMED.value
TARGETS_RECEIVED: Final[str] = ActivityEvent.TARGETS_RECEIVED.value
POLICY_SKIPPED: Final[str] = ActivityEvent.POLICY_SKIPPED.value
POLICY_SKIP_REVOKED: Final[str] = ActivityEvent.POLICY_SKIP_REVOKED.value
POLICY_HOLDS_RELEASED: Final[str] = ActivityEvent.POLICY_HOLDS_RELEASED.value
EMAIL_VERIFICATION_SKIPPED: Final[str] = ActivityEvent.EMAIL_VERIFICATION_SKIPPED.value
EMAIL_VERIFICATION_RESTORED: Final[str] = ActivityEvent.EMAIL_VERIFICATION_RESTORED.value
CONSENT_RECORDED: Final[str] = ActivityEvent.CONSENT_RECORDED.value
LINKEDIN_DRAFT_RESTORED: Final[str] = ActivityEvent.LINKEDIN_DRAFT_RESTORED.value
DRAFT_REWRITE_REQUESTED: Final[str] = ActivityEvent.DRAFT_REWRITE_REQUESTED.value
LEAD_DELETED: Final[str] = ActivityEvent.LEAD_DELETED.value
DATA_FORGOTTEN: Final[str] = ActivityEvent.DATA_FORGOTTEN.value
CONTACT_SUPPRESSED: Final[str] = ActivityEvent.CONTACT_SUPPRESSED.value
COMPANY_SUPPRESSED: Final[str] = ActivityEvent.COMPANY_SUPPRESSED.value
SUPPRESSION_ADDED: Final[str] = ActivityEvent.SUPPRESSION_ADDED.value
WORKSPACE_SETTINGS_CHANGED: Final[str] = ActivityEvent.WORKSPACE_SETTINGS_CHANGED.value
COUNTRY_POLICY_SAVED: Final[str] = ActivityEvent.COUNTRY_POLICY_SAVED.value
COUNTRY_POLICY_REMOVED: Final[str] = ActivityEvent.COUNTRY_POLICY_REMOVED.value
INVITATION_RESENT: Final[str] = ActivityEvent.INVITATION_RESENT.value
INVITATION_REVOKED: Final[str] = ActivityEvent.INVITATION_REVOKED.value
MEMBER_ROLE_CHANGED: Final[str] = ActivityEvent.MEMBER_ROLE_CHANGED.value
MEMBER_REMOVED: Final[str] = ActivityEvent.MEMBER_REMOVED.value
JOIN_REQUEST_APPROVED: Final[str] = ActivityEvent.JOIN_REQUEST_APPROVED.value
JOIN_REQUEST_REJECTED: Final[str] = ActivityEvent.JOIN_REQUEST_REJECTED.value
JOIN_CODE_CHANGED: Final[str] = ActivityEvent.JOIN_CODE_CHANGED.value
WORKSPACE_REQUESTED: Final[str] = ActivityEvent.WORKSPACE_REQUESTED.value
JOIN_REQUESTED: Final[str] = ActivityEvent.JOIN_REQUESTED.value
MAILBOX_TESTED: Final[str] = ActivityEvent.MAILBOX_TESTED.value
MAILBOX_PAUSED: Final[str] = ActivityEvent.MAILBOX_PAUSED.value
MAILBOX_RESUMED: Final[str] = ActivityEvent.MAILBOX_RESUMED.value
MAILBOX_DEFAULT_SET: Final[str] = ActivityEvent.MAILBOX_DEFAULT_SET.value
MAILBOX_SENDER_CHANGED: Final[str] = ActivityEvent.MAILBOX_SENDER_CHANGED.value
DNS_CHECKED: Final[str] = ActivityEvent.DNS_CHECKED.value
NUDGE_CLICKED: Final[str] = ActivityEvent.NUDGE_CLICKED.value
FEEDBACK_SENT: Final[str] = ActivityEvent.FEEDBACK_SENT.value
REQUEST_SENT: Final[str] = ActivityEvent.REQUEST_SENT.value
CONVERSATION_REPLIED: Final[str] = ActivityEvent.CONVERSATION_REPLIED.value


class NudgeSource(StrEnum):
    """Where a person clicked a suggestion to connect a chat app (``nudge_clicked``)."""

    DESK_CARD = "desk_card"
    NETWORK_HINT = "network_hint"
    ACCOUNT_MENU = "account_menu"
    SETTINGS_TAB = "settings_tab"
    ONBOARDING = "onboarding"


SAFE_PROP_KEYS: Final[frozenset[str]] = frozenset(
    {
        "utm_campaign",
        "utm_source",
        "utm_medium",
        "utm_term",
        "utm_content",
        "client_name",
        "gateway",
        "method",
        "reason",
        "mode",
        "outcome",
        "kind",
        "step",
        "tool",
        "choice",
        "has_workspace",
        "edited",
        "read_only",
        "opt_in",
        "source",
        "chip",
        "has_text",
        "has_screenshot",
        "from_staff",
    }
)

BLOCKED_PROP_KEYS: Final[frozenset[str]] = frozenset(
    {
        "email",
        "name",
        "full_name",
        "person_name",
        "first_name",
        "last_name",
        "body",
        "edited_body",
        "generated_body",
        "final_body",
        "subject",
        "password",
        "passwd",
        "token",
        "secret",
        "api_key",
        "apikey",
        "domain",
        "website",
        "linkedin_url",
        "address",
        "postal_address",
        "phone",
    }
)

_BLOCKED_KEY_SUBSTRINGS: Final[tuple[str, ...]] = (
    "email",
    "name",
    "full_name",
    "person_name",
    "first_name",
    "last_name",
    "body",
    "subject",
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "domain",
    "website",
    "linkedin",
    "address",
    "phone",
)

ALLOWED_ATTRIBUTION_KEYS: Final[tuple[str, ...]] = (
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "referrer",
    "landing_path",
    "intent",
)


def _is_blocked_prop_key(key: str) -> bool:
    lowered = key.strip().lower()
    if lowered in SAFE_PROP_KEYS:
        return False
    if lowered in BLOCKED_PROP_KEYS:
        return True
    return any(part in lowered for part in _BLOCKED_KEY_SUBSTRINGS)


def _sanitize_value(value: Any, *, depth: int) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else _DROP
    if isinstance(value, StrEnum):
        return value.value[:MAX_PROP_STR_LEN]
    if isinstance(value, str):
        return value[:MAX_PROP_STR_LEN]
    if depth >= MAX_PROP_DEPTH:
        return _DROP
    if isinstance(value, list | tuple):
        items: list[Any] = []
        for item in value[:MAX_PROP_ITEMS]:
            cleaned = _sanitize_value(item, depth=depth + 1)
            if cleaned is not _DROP:
                items.append(cleaned)
        return items
    if isinstance(value, Mapping):
        return _sanitize_mapping(value, depth=depth + 1)
    return _DROP


def _sanitize_mapping(mapping: Mapping[str, Any], *, depth: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for raw_key, raw_val in mapping.items():
        if len(out) >= MAX_PROP_ITEMS:
            break
        if not isinstance(raw_key, str):
            continue
        key = raw_key.strip()
        if not key or _is_blocked_prop_key(key):
            continue
        cleaned = _sanitize_value(raw_val, depth=depth)
        if cleaned is not _DROP:
            out[key[:64]] = cleaned
    return out


def sanitize_properties(props: Mapping[str, Any] | None) -> dict[str, Any]:
    """Strip PII/secret keys, truncate long strings, and keep only JSON-safe values."""
    if not props:
        return {}
    return _sanitize_mapping(props, depth=0)


def sanitize_attribution(raw: Mapping[str, Any] | None) -> dict[str, str] | None:
    """Keep only allowlisted first-touch attribution keys, stripped and truncated, or None."""
    if not raw:
        return None
    out: dict[str, str] = {}
    for key in ALLOWED_ATTRIBUTION_KEYS:
        val = raw.get(key)
        if not isinstance(val, str):
            continue
        cleaned = val.strip()
        if cleaned:
            out[key] = cleaned[:MAX_PROP_STR_LEN]
    return out or None


def _to_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def lifecycle_stage(
    *,
    onboarding_completed_at: datetime | None,
    runs_started: int,
    drafts_approved: int,
    proof_pages_published: int,
    last_active_at: datetime | None,
    remaining_credits_milli: int | None,
    now: datetime | None = None,
) -> str:
    """Derive a deterministic lifecycle segment for marketing/admin segmentation.

    Precedence order:
    1. ``"credit_limited"``: out of credits (``<= 0``) while already onboarded or active.
    2. ``"at_risk"``: ``last_active_at`` is strictly more than 14 days older than ``now``.
    3. ``"power_user"``: ``drafts_approved >= 5`` or ``proof_pages_published >= 3``.
    4. ``"activated"``: ``drafts_approved >= 1``, ``runs_started >= 1``, or
       ``proof_pages_published >= 1``.
    5. ``"onboarded"``: ``onboarding_completed_at`` is set.
    6. ``"signed_up"``: default for newly registered accounts.
    """
    reference_now = _to_utc(now) if now is not None else datetime.now(UTC)
    engaged = (
        onboarding_completed_at is not None
        or runs_started >= 1
        or drafts_approved >= 1
        or proof_pages_published >= 1
    )
    if remaining_credits_milli is not None and remaining_credits_milli <= 0 and engaged:
        return "credit_limited"
    if last_active_at is not None and (reference_now - _to_utc(last_active_at)) > timedelta(
        days=AT_RISK_DAYS
    ):
        return "at_risk"
    if drafts_approved >= 5 or proof_pages_published >= 3:
        return "power_user"
    if drafts_approved >= 1 or runs_started >= 1 or proof_pages_published >= 1:
        return "activated"
    if onboarding_completed_at is not None:
        return "onboarded"
    return "signed_up"
