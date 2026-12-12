"""What each user-activity event means, for the staff's Activity insights page: a plain
past-tense label, a group and the product feature it belongs to. Pure: no I/O.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class ActivityKind:
    label: str
    group: str
    feature: str | None


GROUPS: Final[tuple[tuple[str, str], ...]] = (
    ("sign_in", "Sign-in"),
    ("onboarding", "Onboarding"),
    ("campaigns", "Campaigns"),
    ("review", "Review and drafts"),
    ("linkedin", "LinkedIn"),
    ("leads", "Leads"),
    ("mailboxes", "Mailboxes"),
    ("integrations", "Integrations and chat apps"),
    ("other", "Other"),
)

FEATURES: Final[tuple[tuple[str, str], ...]] = (
    ("review_drafts", "Review drafts"),
    ("discovery_runs", "Discovery runs"),
    ("linkedin_messages", "LinkedIn messages"),
    ("mailbox_connect", "Mailbox connect"),
    ("find_people", "Find people"),
    ("campaign_edits", "Campaign edits"),
    ("proof_pages", "Proof pages"),
    ("chat_apps", "Chat apps"),
)

CATALOGUE: Final[Mapping[str, ActivityKind]] = {
    "user_signed_in": ActivityKind("Signed in", "sign_in", None),
    "user_sign_in_failed": ActivityKind("Failed to sign in", "sign_in", None),
    "user_signed_out": ActivityKind("Signed out", "sign_in", None),
    "password_reset_requested": ActivityKind("Asked for a password reset", "sign_in", None),
    "password_reset_completed": ActivityKind("Reset a password", "sign_in", None),
    "password_changed": ActivityKind("Changed a password", "sign_in", None),
    "invitation_accepted": ActivityKind("Accepted an invitation", "sign_in", None),
    "account_deleted": ActivityKind("Deleted an account", "sign_in", None),
    "invite_requested": ActivityKind("Asked for an invitation", "sign_in", None),
    "invite_request_approved": ActivityKind("Approved an invitation request", "sign_in", None),
    "invite_request_dismissed": ActivityKind("Dismissed an invitation request", "sign_in", None),
    "workspace_created": ActivityKind("Created a workspace", "other", None),
    "workspace_joined": ActivityKind("Joined a workspace", "other", None),
    "member_invited": ActivityKind("Invited a team member", "other", None),
    "marketing_preference_changed": ActivityKind(
        "Changed the marketing email choice", "other", None
    ),
    "profile_drafted": ActivityKind("Drafted a profile", "onboarding", None),
    "sender_profile_saved": ActivityKind("Saved the sender profile", "onboarding", None),
    "seeker_preferences_saved": ActivityKind("Saved job search preferences", "onboarding", None),
    "candidate_source_added": ActivityKind("Added a profile source", "onboarding", None),
    "candidate_source_removed": ActivityKind("Removed a profile source", "onboarding", None),
    "onboarding_completed": ActivityKind("Finished onboarding", "onboarding", None),
    "setup_reopened": ActivityKind("Reopened setup", "onboarding", None),
    "setup_filled_from_findings": ActivityKind(
        "Filled setup from research findings", "onboarding", None
    ),
    "campaign_drafted": ActivityKind("Drafted a campaign during setup", "onboarding", None),
    "profile_version_restored": ActivityKind(
        "Restored an earlier profile version", "onboarding", None
    ),
    "campaign_created": ActivityKind("Created a campaign", "campaigns", "campaign_edits"),
    "campaign_updated": ActivityKind("Updated a campaign", "campaigns", "campaign_edits"),
    "campaign_brief_drafted": ActivityKind(
        "Drafted a campaign brief", "campaigns", "campaign_edits"
    ),
    "campaign_activated": ActivityKind("Activated a campaign", "campaigns", "campaign_edits"),
    "campaign_paused": ActivityKind("Paused a campaign", "campaigns", "campaign_edits"),
    "rule_out_added": ActivityKind("Added a rule-out", "campaigns", "campaign_edits"),
    "rule_out_undone": ActivityKind("Undid a rule-out", "campaigns", "campaign_edits"),
    "target_added": ActivityKind("Added a target company", "leads", None),
    "targets_uploaded": ActivityKind("Uploaded a list of targets", "leads", None),
    "candidate_promoted": ActivityKind("Made a lead from a candidate", "leads", None),
    "run_started": ActivityKind("Started a discovery run", "leads", "discovery_runs"),
    "run_cancelled": ActivityKind("Cancelled a run", "leads", None),
    "engine_toggled": ActivityKind("Stopped or started the engine", "leads", None),
    "draft_approved": ActivityKind("Approved a draft email", "review", "review_drafts"),
    "draft_revised": ActivityKind("Edited a draft email", "review", "review_drafts"),
    "draft_rejected": ActivityKind("Rejected a draft email", "review", "review_drafts"),
    "draft_rewrite_requested": ActivityKind(
        "Asked for a draft to be rewritten", "review", "review_drafts"
    ),
    "proof_page_edited": ActivityKind("Edited a proof page", "review", "proof_pages"),
    "proof_page_published": ActivityKind("Published a proof page", "review", "proof_pages"),
    "proof_page_withdrawn": ActivityKind("Withdrew a proof page", "review", "proof_pages"),
    "job_search_report_downloaded": ActivityKind("Downloaded the job search report", "other", None),
    "linkedin_draft_written": ActivityKind(
        "Wrote a LinkedIn message", "linkedin", "linkedin_messages"
    ),
    "linkedin_draft_edited": ActivityKind(
        "Edited a LinkedIn message", "linkedin", "linkedin_messages"
    ),
    "linkedin_marked_sent": ActivityKind(
        "Marked a LinkedIn message as sent", "linkedin", "linkedin_messages"
    ),
    "linkedin_skipped": ActivityKind("Skipped a LinkedIn message", "linkedin", "linkedin_messages"),
    "linkedin_draft_restored": ActivityKind(
        "Restored a LinkedIn message draft", "linkedin", "linkedin_messages"
    ),
    "linkedin_lookup_started": ActivityKind("Looked up a LinkedIn profile", "linkedin", None),
    "lead_retried": ActivityKind("Retried a lead", "leads", None),
    "leads_retried_batch": ActivityKind("Retried several leads", "leads", None),
    "lead_archived": ActivityKind("Archived leads", "leads", None),
    "lead_plan_set": ActivityKind("Saved a plan for a lead", "leads", None),
    "lead_outcome_set": ActivityKind("Recorded a lead outcome", "leads", None),
    "lead_edited": ActivityKind("Edited a lead", "leads", None),
    "lead_researched_again": ActivityKind("Researched a lead again", "leads", None),
    "lead_requalified": ActivityKind("Requalified a lead", "leads", None),
    "lead_hold_released": ActivityKind("Released a held lead", "leads", None),
    "leads_resumed": ActivityKind("Resumed waiting leads", "leads", None),
    "lead_deleted": ActivityKind("Deleted a lead", "leads", None),
    "target_confirmed": ActivityKind("Confirmed a target", "leads", None),
    "open_roles_refreshed": ActivityKind("Refreshed open roles", "leads", None),
    "people_search_started": ActivityKind("Searched for more people", "leads", "find_people"),
    "person_added": ActivityKind("Added a person", "leads", None),
    "person_edited": ActivityKind("Edited a person", "leads", None),
    "person_removed": ActivityKind("Removed a person", "leads", None),
    "person_confirmed": ActivityKind("Confirmed a person", "leads", None),
    "person_not_here": ActivityKind("Marked a person as not at the company", "leads", None),
    "people_checked": ActivityKind("Checked the people at a company", "leads", None),
    "email_search_again": ActivityKind("Searched for an email again", "leads", None),
    "recipient_changed": ActivityKind("Changed a recipient", "leads", None),
    "directory_reported": ActivityKind("Reported a directory entry", "leads", None),
    "directory_skipped": ActivityKind("Skipped the directory", "leads", None),
    "targets_received": ActivityKind("Received targets from a webhook", "leads", None),
    "policy_skipped": ActivityKind("Skipped a policy check", "leads", None),
    "policy_skip_revoked": ActivityKind("Revoked a skipped policy check", "leads", None),
    "policy_holds_released": ActivityKind("Released policy holds", "leads", None),
    "email_verification_skipped": ActivityKind("Skipped email verification", "leads", None),
    "email_verification_restored": ActivityKind("Restored email verification", "leads", None),
    "consent_recorded": ActivityKind("Recorded consent", "leads", None),
    "data_forgotten": ActivityKind("Erased a person's data", "leads", None),
    "contact_suppressed": ActivityKind("Suppressed a contact", "leads", None),
    "company_suppressed": ActivityKind("Suppressed a company", "leads", None),
    "suppression_added": ActivityKind("Added a suppression", "leads", None),
    "mailbox_oauth_started": ActivityKind(
        "Started connecting a mailbox", "mailboxes", "mailbox_connect"
    ),
    "mailbox_connected": ActivityKind("Connected a mailbox", "mailboxes", "mailbox_connect"),
    "mailbox_disconnected": ActivityKind("Disconnected a mailbox", "mailboxes", None),
    "mailbox_tested": ActivityKind("Tested a mailbox", "mailboxes", None),
    "mailbox_paused": ActivityKind("Paused a mailbox", "mailboxes", None),
    "mailbox_resumed": ActivityKind("Resumed a mailbox", "mailboxes", None),
    "mailbox_default_set": ActivityKind("Chose the default mailbox", "mailboxes", None),
    "mailbox_sender_changed": ActivityKind("Changed a mailbox sender", "mailboxes", None),
    "dns_checked": ActivityKind("Checked a domain's DNS", "mailboxes", None),
    "webhook_secret_rotated": ActivityKind("Rotated the webhook secret", "integrations", None),
    "mcp_token_created": ActivityKind("Created a chat app token", "integrations", "chat_apps"),
    "mcp_token_revoked": ActivityKind("Revoked a chat app token", "integrations", "chat_apps"),
    "mcp_app_authorized": ActivityKind("Authorised a chat app", "integrations", "chat_apps"),
    "mcp_app_disconnected": ActivityKind("Disconnected a chat app", "integrations", "chat_apps"),
    "mcp_tool_called": ActivityKind("Used a chat app tool", "integrations", "chat_apps"),
    # A click on a suggestion to connect one, not use of the feature: no feature.
    "nudge_clicked": ActivityKind("Clicked a chat app suggestion", "integrations", None),
    "feedback_sent": ActivityKind("Sent feedback", "other", None),
    "request_sent": ActivityKind("Sent a request to the team", "other", None),
    "conversation_replied": ActivityKind("Replied in a conversation", "other", None),
    "credits_requested": ActivityKind("Asked for more credits", "other", None),
    "workspace_settings_changed": ActivityKind("Changed workspace settings", "other", None),
    "country_policy_saved": ActivityKind("Saved a country rule", "other", None),
    "country_policy_removed": ActivityKind("Removed a country rule", "other", None),
    "invitation_resent": ActivityKind("Resent an invitation", "other", None),
    "invitation_revoked": ActivityKind("Revoked an invitation", "other", None),
    "member_role_changed": ActivityKind("Changed a member's role", "other", None),
    "member_removed": ActivityKind("Removed a member", "other", None),
    "join_request_approved": ActivityKind("Approved a join request", "other", None),
    "join_request_rejected": ActivityKind("Rejected a join request", "other", None),
    "join_code_changed": ActivityKind("Changed the join code", "other", None),
    "workspace_requested": ActivityKind("Asked for a workspace", "other", None),
    "join_requested": ActivityKind("Asked to join a workspace", "other", None),
}

PROP_LABELS: Final[Mapping[str, str]] = {
    "count": "How many",
    "fields": "Fields changed",
    "kind": "Kind",
    "mode": "Mode",
    "gateway": "Mailbox type",
    "outcome": "Outcome",
    "choice": "Choice",
    "restore": "Restored an earlier version",
    "archived": "Archived",
    "words": "Words in note",
    "tool": "Tool used",
    "provider": "Provider",
    "channel": "Channel",
    "source": "Source",
    "step": "Step",
    "reason": "Reason",
    "role": "Role",
    "skipped": "Skipped",
    "found": "Found",
    "retried": "Retried",
    "drafted": "Drafted",
    "rows": "Rows",
    "leads": "Leads",
}


def _words(key: str) -> str:
    text = key.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def entry(event: str) -> ActivityKind:
    found = CATALOGUE.get(event)
    return found if found is not None else ActivityKind(_words(event), "other", None)


def events_in_group(key: str) -> frozenset[str]:
    return frozenset(e for e, k in CATALOGUE.items() if k.group == key)


def events_for_feature(key: str) -> frozenset[str]:
    return frozenset(e for e, k in CATALOGUE.items() if k.feature == key)


def prop_label(key: str) -> str:
    return PROP_LABELS.get(key) or _words(key)
