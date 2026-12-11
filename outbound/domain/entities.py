"""Immutable snapshots of rows. Stages and policies work on these, never on ORM objects.

Field names match the database columns exactly, which is what lets a repository build one
from a row without a mapping table.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    ApiTokenKind,
    AuthTokenPurpose,
    CallOutcome,
    CampaignStatus,
    CandidateSourceKind,
    CandidateVerdict,
    CompanySource,
    CompanyStatus,
    ConsentBasis,
    ContactSource,
    ContactStatus,
    ConversationKind,
    ConversationStatus,
    CountryRulesOverride,
    EmailStatus,
    EngineStop,
    EntityType,
    FailureKind,
    HoldReason,
    InviteRequestStatus,
    JoinRequestStatus,
    LeadOutcome,
    LegalEntityType,
    LinkedInState,
    MembershipRole,
    MessageState,
    NoteSource,
    NotificationKind,
    PlanChoice,
    PlatformRole,
    PolicyRule,
    PolicyStage,
    ProfileVersionKind,
    ProofPageState,
    Provenance,
    SuppressionKind,
    SuppressionReason,
    UsageStep,
    UserStatus,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.outcomes import Bucket


@dataclass(frozen=True)
class CountryPolicy:
    country_code: str
    rule: PolicyRule
    version: int = 1
    requires_corporate_subscriber: bool = False
    allowed_provenance: tuple[Provenance, ...] | None = None
    footer_template: str | None = None
    reviewed_by: str | None = None

    def __post_init__(self) -> None:
        if self.allowed_provenance is not None:
            object.__setattr__(
                self, "allowed_provenance", tuple(Provenance(p) for p in self.allowed_provenance)
            )


@dataclass(frozen=True)
class Company:
    id: str
    workspace_id: str
    domain: str
    source: CompanySource
    status: CompanyStatus
    row_version: int
    campaign_id: str | None = None
    name: str | None = None
    country_code: str | None = None
    legal_entity_type: LegalEntityType = LegalEntityType.UNKNOWN
    priority: int = 5
    hold_reason: HoldReason | None = None
    failed_stage: str | None = None
    last_error: str | None = None
    failure_kind: FailureKind | None = None
    attempts: int = 0
    credit_wait_step: UsageStep | None = None  # waiting, in place, for a credit (Phase 6d)
    next_action_at: datetime | None = None
    fit_score: int | None = None
    fit_reason: str | None = None
    email_pattern: str | None = None
    research: dict[str, Any] | None = None
    research_answers: dict[str, Any] | None = None
    policy_decision: dict[str, Any] | None = None
    policy_skip_from: PolicyStage | None = None  # the operator skipped the country rule from here
    skip_directory: bool = False  # find emails with the vendors, not the shared directory
    matching_roles: int | None = None  # open roles that match a job seeker; None: never read
    manual_fields: tuple[str, ...] = field(default=())
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Set aside by a person: out of the lists and counts, and not worked on. Not a status.
    archived_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "manual_fields", tuple(self.manual_fields))


@dataclass(frozen=True)
class FilterCounts:
    """How many leads match the chosen filters, and how many would with one filter set."""

    total: int
    hot: int
    min_fit_70: int
    source_discovery: int
    matching_roles: int
    buckets: dict[Bucket, int]


@dataclass(frozen=True)
class LeadPlan:
    """A person's own next step for a lead, with a note and an optional date (``lead_plans``)."""

    company_id: str
    choice: PlanChoice
    note: str = ""
    until: datetime | None = None  # e.g. "skip until 1 March"
    set_by: str = ""  # the actor who set it
    updated_at: datetime | None = None


@dataclass(frozen=True)
class LeadOutcomeRecord:
    """What came of a company, as the person recorded it (``lead_outcomes``)."""

    company_id: str
    outcome: LeadOutcome
    set_by: str = ""
    updated_at: datetime | None = None


@dataclass(frozen=True)
class CandidateSource:
    """One thing a job seeker gave to describe themselves (``candidate_sources``). ``text`` is
    what was read from it, never the file itself."""

    kind: CandidateSourceKind
    url: str | None = None
    filename: str | None = None
    text: str | None = None
    facts: dict[str, Any] = field(default_factory=dict)  # GitHub's structured facts
    read_at: datetime | None = None
    error: str | None = None  # a short plain-English reason it could not be read
    id: str = ""
    created_at: datetime | None = None

    @property
    def counted(self) -> bool:
        """It can count toward the two kinds a profile needs: a link or a file, and no error.
        Another document never does (``domain.candidate.kinds_counted`` does the counting)."""
        return (
            self.kind is not CandidateSourceKind.DOCUMENT
            and bool(self.url or self.filename)
            and not self.error
        )

    @property
    def usable(self) -> bool:
        """Something was read from it that a profile or a page may use (documents included)."""
        return bool(self.url or self.filename) and not self.error and bool(self.text or self.facts)


@dataclass(frozen=True)
class ProofPage:
    """A job seeker's public proof-of-work page for one company (``proof_pages``). ``token`` is
    the secret in its address; ``content`` is ``domain.proof_page.ProofPageContent`` as JSON."""

    company_id: str
    token: str
    content: dict[str, Any]
    state: ProofPageState = ProofPageState.DRAFT
    views: int = 0
    published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    row_version: int = 1
    updated_at: datetime | None = None


@dataclass(frozen=True)
class Contact:
    id: str
    workspace_id: str
    company_id: str
    rank: int
    source: ContactSource
    status: ContactStatus
    full_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    title: str | None = None
    seniority: str | None = None
    linkedin_url: str | None = None
    manual_fields: tuple[str, ...] = field(default=())
    created_at: datetime | None = None  # when the person was found or added
    refresh_email: bool = False  # "Find email again" was pressed and the step has not run yet
    placement_note: str | None = None  # why the person is unconfirmed or not here

    def __post_init__(self) -> None:
        object.__setattr__(self, "manual_fields", tuple(self.manual_fields))


@dataclass(frozen=True)
class ContactEmail:
    id: str
    workspace_id: str
    contact_id: str
    status: EmailStatus
    provenance: Provenance
    is_primary: bool
    email: str | None = None
    found_by: str | None = None
    verified_by: str | None = None
    resolution_ref: str | None = None
    verified_at: datetime | None = None
    # The operator chose to write to this address without (or despite) a verifier's answer.
    verification_skipped: bool = False


@dataclass(frozen=True)
class Message:
    id: str
    workspace_id: str
    company_id: str
    contact_id: str
    contact_email_id: str
    step: int
    subject: str
    generated_body: str
    state: MessageState
    row_version: int
    mailbox_id: str | None = None
    snippets: dict[str, Any] | None = None
    final_body: str | None = None
    edit_distance: float | None = None
    lint_report: dict[str, Any] | None = None
    remote_draft_id: str | None = None
    rfc_message_id: str | None = None
    in_reply_to: str | None = None
    scheduled_for: datetime | None = None
    sent_at: datetime | None = None
    updated_at: datetime | None = (
        None  # when it last changed; for a drafted message, the draft time
    )
    created_at: datetime | None = None  # when the engine wrote it


@dataclass(frozen=True)
class LinkedInMessage:
    """What to paste into LinkedIn for one person: a connection note and a follow-up message.
    Nothing here is ever sent by the engine."""

    id: str
    workspace_id: str
    company_id: str
    contact_id: str
    note: str
    message: str
    state: LinkedInState
    issues: tuple[str, ...] = ()  # what the check still objects to after the rewrite
    edited: bool = False
    sent_at: datetime | None = None
    sent_by: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "issues", tuple(self.issues))


@dataclass(frozen=True)
class Note:
    id: str
    workspace_id: str
    company_id: str
    body: str
    source: NoteSource
    contact_id: str | None = None
    author: str | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class Consent:
    id: str
    workspace_id: str
    contact_id: str
    basis: ConsentBasis
    evidence: str
    recorded_by: str
    withdrawn_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.withdrawn_at is None


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    slug: str
    status: WorkspaceStatus
    sender_profile: dict[str, Any]
    settings: dict[str, Any]
    deletion_due_at: datetime | None = None
    created_at: datetime | None = None
    join_code: str | None = None  # what a person types to ask to join; shared by the team
    engine_stop: EngineStop | None = None  # who stopped its automatic work; None: it runs
    engine_stopped_at: datetime | None = None
    engine_stopped_by: str | None = None  # the user who stopped it
    country_rules: CountryRulesOverride | None = None  # the staff's choice; None: the platform's
    kind: WorkspaceKind = WorkspaceKind.SELLER  # fixed when it is made
    last_used_at: datetime | None = None  # when a person last used it (hourly resolution)


@dataclass(frozen=True)
class Campaign:
    id: str
    workspace_id: str
    name: str
    target_titles: tuple[str, ...]
    min_fit_score: int
    research_questions: tuple[str, ...]
    cadence_days: tuple[int, ...]
    icp_description: str | None = None
    mailbox_id: str | None = None  # the sender; None means the workspace's default mailbox
    icp_brief: dict[str, Any] | None = None  # who it looks for (``domain.brief.Brief``)
    brief_profile_stamp: str | None = None  # the profile the brief was drafted from
    brief_refresh_dismissed: str | None = None  # the profile stamp whose suggestion was dismissed
    status: CampaignStatus = CampaignStatus.ACTIVE  # one campaign per workspace is active

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_titles", tuple(self.target_titles))
        object.__setattr__(self, "research_questions", tuple(self.research_questions))
        object.__setattr__(self, "cadence_days", tuple(self.cadence_days))


@dataclass(frozen=True)
class Event:
    """One line of history: a status change, a field change, a decision."""

    id: str
    entity_type: EntityType
    entity_id: str
    type: str
    actor: str
    data: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class ProviderCall:
    """One vendor call as recorded in the ledger (the response itself is not exposed)."""

    id: str
    provider: str
    operation: str
    outcome: CallOutcome
    cost_micro_usd: int  # the platform's own books; never shown to a customer
    latency_ms: int | None
    run_id: str | None
    company_id: str | None
    contact_id: str | None
    created_at: datetime
    detail: dict[str, Any] | None = None  # what it asked and got, in words
    credits_milli: int = 0  # AI credits it used, in thousandths


@dataclass(frozen=True)
class Suppression:
    """A do-not-contact entry. Only the hash of the value is ever held."""

    kind: SuppressionKind
    reason: SuppressionReason
    value_hash: str
    created_at: datetime


# ----------------------------------------------------------------------- identity (Phase 6b)


@dataclass(frozen=True)
class User:
    id: str
    email: str
    name: str
    platform_role: PlatformRole | None
    status: UserStatus
    last_login_at: datetime | None
    created_at: datetime
    # Marketing opt-in consent and first-touch attribution
    marketing_opt_in: bool = False
    marketing_updated_at: datetime | None = None
    attribution: dict[str, str] | None = None


@dataclass(frozen=True)
class Membership:
    id: str
    workspace_id: str
    user_id: str
    role: MembershipRole
    created_at: datetime


@dataclass(frozen=True)
class JoinRequest:
    id: str
    workspace_id: str
    user_id: str
    status: JoinRequestStatus
    role: MembershipRole | None  # the role granted, once approved
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class InviteRequest:
    id: str
    email: str
    name: str
    kind: WorkspaceKind
    website: str | None
    note: str | None
    status: InviteRequestStatus
    dismiss_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    decided_by: str | None


@dataclass(frozen=True)
class Notification:
    id: str
    user_id: str
    kind: NotificationKind
    workspace_id: str | None
    data: dict[str, Any]
    read_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class AuthToken:
    id: str
    purpose: AuthTokenPurpose
    email: str
    workspace_id: str | None
    role: MembershipRole | None
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    created_by: str | None
    created_at: datetime


@dataclass(frozen=True)
class LoginSession:
    id: str
    user_id: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    ip: str | None
    user_agent: str | None


@dataclass(frozen=True)
class ApiToken:
    """A bearer token for the MCP server. Only its hash is stored, so it is never in here."""

    id: str
    user_id: str
    kind: ApiTokenKind
    name: str
    last4: str
    client_id: str | None
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    read_only: bool  # may only read: the MCP server refuses its actions (0034)


@dataclass(frozen=True)
class OAuthClient:
    """A chat app that registered itself to sign people in by OAuth (dynamic registration)."""

    id: str  # the OAuth client_id
    name: str
    redirect_uris: list[str]
    details: dict[str, Any]  # the metadata it registered, as the SDK echoes it back
    secret: str | None  # None for a public client (PKCE only)
    created_at: datetime
    fetched_at: datetime | None  # a metadata-document client: when its document was read


@dataclass(frozen=True)
class OAuthGrant:
    """One OAuth sign-in: opened at /authorize, approved or refused on the consent page, and
    its code exchanged once for tokens. Only hashes of the request id and the code are kept."""

    id: str
    client_id: str
    user_id: str | None  # who approved it; None until then
    redirect_uri: str
    redirect_uri_explicit: bool
    code_challenge: str
    state: str | None
    scopes: str
    resource: str | None
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    read_only: bool  # the person approved reading only; its tokens inherit it (0034)


# Immutable snapshot of a user_activity row.
@dataclass(frozen=True)
class UserActivity:
    id: str
    occurred_at: datetime
    user_id: str | None
    workspace_id: str | None
    workspace_kind: WorkspaceKind | None
    actor_role: str | None
    category: ActivityCategory
    event: str
    channel: ActivityChannel
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DiscoveryCandidate:
    """A company discovery found for a campaign, and what it decided about it."""

    id: str
    workspace_id: str
    campaign_id: str
    run_id: str | None
    name: str
    name_key: str
    domain: str | None
    sources: tuple[str, ...]
    source_urls: tuple[str, ...]
    description: str
    evidence: str
    screen_score: int | None
    rank_score: int | None
    verdict: CandidateVerdict
    reason: str
    company_id: str | None
    created_at: datetime
    # Open roles a source confirmed at this company (a job seeker's), kept even when the company
    # is not a lead: each is a stored role dict (title, place, link, board).
    roles: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", tuple(self.sources))
        object.__setattr__(self, "source_urls", tuple(self.source_urls))


@dataclass(frozen=True)
class ProfileVersion:
    """What a sender profile or a campaign's who-we-look-for part held before a save."""

    id: str
    kind: ProfileVersionKind
    campaign_id: str | None
    data: dict[str, Any]
    replaced_at: datetime


@dataclass(frozen=True)
class Conversation:
    id: str
    workspace_id: str | None
    user_id: str | None
    kind: ConversationKind
    status: ConversationStatus
    data: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None
    closed_by: str | None
    dismiss_reason: str | None


@dataclass(frozen=True)
class ConversationMessage:
    id: str
    conversation_id: str
    author_user_id: str | None
    from_staff: bool
    body: str
    created_at: datetime
