"""What goes over the wire. Plain models, kept apart from the domain so either can change."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    computed_field,
    field_validator,
)

from outbound.db.repositories.reports import WritingStats
from outbound.domain.activity import NudgeSource
from outbound.domain.enums import (
    CandidateSourceKind,
    CandidateVerdict,
    CompanyStatus,
    ConsentBasis,
    CountryRulesOverride,
    EngineStop,
    FailureKind,
    HoldReason,
    LeadOutcome,
    PlanChoice,
    PolicyRule,
    PolicyStage,
    Provenance,
    RunPhase,
    SuppressionKind,
    SuppressionReason,
    Track,
    WorkspaceKind,
)
from outbound.domain.outcomes import Bucket, bucket_of, tries_allowed
from outbound.domain.qualification import is_hot
from outbound.domain.vendors import MAX_KEYS_PER_ADD
from outbound.runner.failures import customer_error, readable_event_data
from outbound.services.journey import StageState
from outbound.services.runs import RunMode

StepName = Literal["discovery", "manual", "research", "email", "copy", "deliver", "rewrite"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    # Nothing legitimate is longer than this; it keeps one request from being enormous.
    model_config = ConfigDict(extra="forbid", str_max_length=10_000)


# ------------------------------------------------------------------ auth


class AttributionIn(In):
    """Where a person first came from (first touch), saved once on their account."""

    utm_source: str | None = Field(default=None, max_length=200)
    utm_medium: str | None = Field(default=None, max_length=200)
    utm_campaign: str | None = Field(default=None, max_length=200)
    utm_term: str | None = Field(default=None, max_length=200)
    utm_content: str | None = Field(default=None, max_length=200)
    referrer: str | None = Field(default=None, max_length=500)
    landing_path: str | None = Field(default=None, max_length=500)
    intent: str | None = Field(default=None, max_length=50)


class LoginIn(In):
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)
    attribution: AttributionIn | None = None


class UserOut(Out):
    id: str
    email: str
    name: str
    platform_role: Literal["admin", "superadmin"] | None = None
    marketing_opt_in: bool = False


class MarketingPreferenceIn(In):
    marketing_opt_in: bool


class NudgeClickIn(In):
    """Which suggestion to connect a chat app was clicked; nothing else is sent or kept."""

    source: NudgeSource


class MyWorkspace(Out):
    id: str
    slug: str
    name: str
    status: str
    role: Literal["admin", "member"] | None  # None: a superadmin viewing, read-only
    kind: WorkspaceKind = WorkspaceKind.SELLER


class Me(Out):
    user: UserOut
    workspaces: list[MyWorkspace]
    # A workspace of theirs was deleted: they ask the staff for a new one instead of making one.
    needs_new_workspace: bool = False


class RemovalIn(In):
    email: str


class RemovalConfirmIn(In):
    token: str


class ForgotIn(In):
    email: str = Field(max_length=320)


class SignInLinkIn(In):
    email: str = Field(max_length=320)


class SignInLinkUseIn(In):
    token: str = Field(max_length=200)
    attribution: AttributionIn | None = None


class ResetCheckOut(Out):
    valid: bool  # only whether the link can still be used; never who it is for


class ResetIn(In):
    token: str = Field(max_length=200)
    password: str = Field(max_length=256)


class ChangePasswordIn(In):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class DeleteAccountIn(In):
    password: str = Field(max_length=256)


class InvitationOut(Out):
    email: str
    workspace_name: str | None  # None: an invitation to Outbound itself, not to a workspace
    role: Literal["admin", "member"] | None
    has_account: bool
    workspace_kind: WorkspaceKind | None = None  # None: an invitation to Outbound itself
    first_person: bool = False  # the workspace has no member yet, so this person opens it


class AcceptIn(In):
    name: str = Field(default="", max_length=200)
    password: str | None = Field(default=None, max_length=256)
    accept_terms: bool = False
    marketing_opt_in: bool = False
    attribution: AttributionIn | None = None


class MemberOut(Out):
    user_id: str
    email: str
    name: str
    role: Literal["admin", "member"]
    last_login_at: datetime | None


class AccessStateOut(Out):
    """One admin of a customer, for staff: an account or an invitation, and what state it is in."""

    kind: Literal["account", "invitation"]
    id: str
    email: str
    state: str
    can_send: bool


class PendingInviteOut(Out):
    id: str
    email: str
    role: Literal["admin", "member"]
    expires_at: datetime


class JoinRequestOut(Out):
    id: str
    user_id: str
    email: str
    name: str
    requested_at: datetime


class TeamOut(Out):
    members: list[MemberOut]
    invitations: list[PendingInviteOut]
    requests: list[JoinRequestOut]
    join_code: str | None


class JoinCodeOut(Out):
    join_code: str


class DecideJoinIn(In):
    role: Literal["admin", "member"] = "member"


class CreateWorkspaceIn(In):
    name: str = Field(min_length=1, max_length=200)
    website: str = Field(default="", max_length=255)
    kind: WorkspaceKind = WorkspaceKind.SELLER


class WorkspaceRequestIn(In):
    name: str = Field(min_length=1, max_length=200)
    website: str = Field(default="", max_length=255)
    note: str = Field(default="", max_length=1000)
    kind: WorkspaceKind | None = None  # seller or job seeker; None: the staff decide


class MyWorkspaceRequestOut(Out):
    name: str
    created_at: datetime
    kind: WorkspaceKind | None = None


class JoinIn(In):
    code: str = Field(min_length=1, max_length=40)


class MyJoinRequestOut(Out):
    id: str
    workspace_name: str
    status: Literal["pending", "approved", "rejected"]
    created_at: datetime


class NotificationOut(Out):
    id: str
    kind: Literal[
        "join_requested",
        "join_approved",
        "join_rejected",
        "drafts_ready",
        "hot_lead",
        "needs_attention",
        "auto_approved",
        "run_finished",
        "run_failed",
        "discovery_paused",
        "account",
        "platform_alert",
        "staff_reply",
    ]
    workspace_id: str | None
    data: dict[str, Any]
    read: bool
    created_at: datetime

    @field_validator("data")
    @classmethod
    def _readable(cls, value: dict[str, Any], info: ValidationInfo) -> dict[str, Any]:
        if info.data.get("kind") == "platform_alert":  # for staff, who need the detail
            return value
        return readable_event_data(value)


class NotificationsOut(Out):
    items: list[NotificationOut]
    unread: int


class ReadIn(In):
    id: str | None = None  # one notification; none means all of them


class PlatformInviteIn(In):
    email: str = Field(max_length=320)


class InviteRequestIn(In):
    """Public. ``company_hp`` is a hidden field only a bot fills in."""

    email: str = Field(max_length=320)
    name: str = Field(max_length=500)
    kind: str = Field(max_length=40)
    website: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=2000)
    company_hp: str | None = Field(default=None, max_length=2000)


class InviteRequestOut(Out):
    id: str
    email: str
    name: str
    kind: str
    website: str | None
    note: str | None
    status: str
    dismiss_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    already_user: bool
    already_invited: bool


class InviteRequestDismissIn(In):
    reason: str | None = Field(default=None, max_length=300)


class PlatformInvitationOut(Out):
    id: str
    email: str
    expires_at: datetime


class InviteIn(In):
    email: str = Field(max_length=320)
    role: Literal["admin", "member"] = "member"


class RoleIn(In):
    role: Literal["admin", "member"]


class CustomerIn(In):
    name: str = Field(min_length=1, max_length=200)
    website: str = Field(default="", max_length=255)
    admin_email: str = Field(max_length=320)
    kind: WorkspaceKind = WorkspaceKind.SELLER


class CustomerOut(Out):
    workspace_id: str
    slug: str
    invited: str


# ------------------------------------------------------------------ leads


class CompanyOut(Out):
    id: str
    domain: str
    name: str | None
    source: str
    status: CompanyStatus
    hold_reason: HoldReason | None
    failed_stage: str | None
    last_error: str | None
    failure_kind: FailureKind | None = None
    attempts: int = 0
    credit_wait_step: StepName | None = None  # waiting, in place, for a credit on this step
    country_code: str | None
    legal_entity_type: str
    priority: int
    fit_score: int | None
    fit_reason: str | None
    campaign_id: str | None
    research: dict[str, Any] | None
    research_answers: dict[str, Any] | None
    policy_decision: dict[str, Any] | None
    policy_skip_from: str | None = None
    manual_fields: list[str]
    next_action_at: datetime | None
    row_version: int
    created_at: datetime | None
    updated_at: datetime | None
    # A LinkedIn message is written (or sent) for someone here, so a stopped lead still has a way
    # in. Filled by the routes that list leads and open one; false elsewhere.
    has_linkedin: bool = False
    # A corporate job seeker's lead (LinkedIn first); only decides ``bucket``, never sent.
    linkedin_first: bool = Field(default=False, exclude=True)
    # A job seeker's open roles that match what they look for (0: read, none match). Left out
    # when the roles were never read, so a seller's answers are what they were.
    matching_roles: int | None = Field(default=None, exclude_if=lambda v: v is None)
    # When a person archived the lead. Left out while it is not archived, likewise.
    archived_at: datetime | None = Field(default=None, exclude_if=lambda v: v is None)

    @field_validator("last_error")
    @classmethod
    def _readable_error(cls, value: str | None) -> str | None:
        return customer_error(value)  # an old row may hold a raw exception text

    @computed_field  # type: ignore[prop-decorator]
    @property
    def hot(self) -> bool:
        """A fit score above 75: shown with a flame, and never approved automatically."""
        return is_hot(self.fit_score)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def max_tries(self) -> int:
        """How many tries a failed lead gets in all (shown as "try 2 of 5")."""
        return tries_allowed(self.failure_kind)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def bucket(self) -> Bucket:
        """Where the lead stands for a person: ready, working, needs a decision, screened out."""
        return bucket_of(
            self.status,
            hold_reason=self.hold_reason,
            failure_kind=self.failure_kind,
            attempts=self.attempts,
            fit_score=self.fit_score,
            waiting_for_credit=self.credit_wait_step is not None,
            has_linkedin=self.has_linkedin,
            linkedin_first=self.linkedin_first,
        )


class PlanOut(Out):
    """A person's own next step for a lead: a note for them and their team, never read by the
    engine."""

    choice: PlanChoice
    note: str
    until: datetime | None
    updated_at: datetime | None


class OutcomeOut(Out):
    """What came of a company, as a job seeker recorded it. Never read by the engine."""

    outcome: LeadOutcome
    updated_at: datetime | None


class OutcomeIn(In):
    outcome: LeadOutcome | None  # None clears it


class OutcomeAnswer(Out):
    outcome: OutcomeOut | None


class PlanIn(In):
    choice: PlanChoice | None  # None clears it
    note: str = Field(default="", max_length=500)
    until: datetime | None = None  # e.g. "skip until 1 March"


class TriageRowOut(Out):
    """One hot lead and the one thing to do next (``mcp.present.triage_row``)."""

    n: int
    id: str
    name: str | None = None
    domain: str | None = None  # the company's website, for its logo
    fit_score: int | None = None
    kind: Literal[
        "approve", "fix_flagged", "linkedin", "add_person", "retry", "wait", "skip", "done"
    ]
    action: str  # in words, e.g. "Approve the email"
    why: str | None = None
    state: str | None = None
    contact: str | None = None
    email: str | None = None  # the address's state: Proven, Not proven, …
    email_waiting: bool | None = None
    linkedin_ready: bool | None = None
    linkedin_to: str | None = None
    message_id: str | None = None
    linkedin_id: str | None = None
    do_it_at: str | None = None  # the page (path) where the action is done
    lead_url: str | None = None
    your_plan: str | None = None


class TriageOut(Out):
    items: list[TriageRowOut]
    counts: dict[str, int]  # how many hot leads have each action, by its words


class LeadSummaryOut(Out):
    contact_name: str | None
    contact_title: str | None
    email_status: str | None
    credits_milli: int  # AI credits used on the lead, in thousandths


class CompanyRowOut(CompanyOut):
    summary: LeadSummaryOut | None = None  # only with ``include=summary``
    plan: PlanOut | None = None  # a person's own next step, if one is set
    # A job seeker's record of what came of it; left out when none, so a seller's list is as it was.
    outcome: OutcomeOut | None = Field(default=None, exclude_if=lambda v: v is None)


class OpenRoleItemOut(Out):
    company_id: str | None  # None: the company is not a lead (found by discovery, screened out)
    company_name: str
    domain: str
    title: str
    place: str
    remote: Literal["yes", "no", "unknown"]
    team: str
    published: str
    url: str
    source: Literal["board", "page", "search_link"]
    closeness: Literal["close", "related"]
    # Someone to write to at the company: found, still being looked for, or nobody.
    contact: Literal["ready", "searching", "none"] = "none"
    why: str = ""  # why the role suits the person ("Same line of work: AI application engineering")
    # the board page that listed it: the link when it has none of its own; left out unless set
    listed_on: str = Field(default="", exclude_if=lambda v: not v)


class SignalOut(Out):
    company_id: str
    company_name: str
    domain: str
    kind: Literal["news", "trigger", "hiring", "tech", "hook"]
    headline: str
    detail: str = ""
    matters: str = ""  # why it matters to the sale, when research said
    url: str = ""
    date: str = ""  # YYYY-MM-DD; empty when research gave none
    seen: str = ""  # when the company's research last changed


class SignalsListOut(Out):
    items: list[SignalOut]
    total: int
    companies: int
    # Counts per kind under the text and date filters, before the kind filter; all kinds present.
    by_kind: dict[str, int]


class YcJobsOut(Out):
    company_id: str
    company_name: str
    domain: str
    url: str  # the company's jobs page on Y Combinator: linked, never read


class OpenRolesListOut(Out):
    items: list[OpenRoleItemOut]
    total: int
    close: int
    related: int
    companies: int
    read_at: str | None = None
    # Leads the Y Combinator directory found, with their jobs page there to open.
    yc_jobs: list[YcJobsOut] = []


class CompanyPage(Out):
    items: list[CompanyRowOut]
    total: int


class EmailOut(Out):
    id: str
    email: str | None
    status: str
    provenance: Provenance
    is_primary: bool
    found_by: str | None
    verified_by: str | None
    verified_at: datetime | None = None
    verification_skipped: bool = False


class ContactOut(Out):
    id: str
    rank: int
    full_name: str | None
    title: str | None
    seniority: str | None
    linkedin_url: str | None
    source: str
    status: str
    created_at: datetime | None = None
    refresh_email: bool = False  # "Find email again" is waiting for the next run
    placement_note: str | None = None  # why they are unconfirmed or not here
    emails: list[EmailOut]


class MessageOut(Out):
    id: str
    contact_id: str
    step: int
    state: str
    subject: str
    generated_body: str
    final_body: str | None
    edit_distance: float | None
    lint_report: dict[str, Any] | None
    snippets: dict[str, Any] | None
    sent_at: datetime | None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int


class NoteOut(Out):
    id: str
    body: str
    source: str
    author: str | None
    created_at: datetime | None


class LeadOut(Out):
    company: CompanyOut
    contacts: list[ContactOut]
    messages: list[MessageOut]
    notes: list[NoteOut]
    plan: PlanOut | None = None  # a person's own next step, if one is set
    outcome: OutcomeOut | None = Field(default=None, exclude_if=lambda v: v is None)
    held_at: str | None = None  # the stage whose country check held the lead
    # A job seeker's: the company's jobs page on Y Combinator, to open (never read by us).
    # Left out when there is none, so a seller's answer is what it was.
    yc_jobs_url: str | None = Field(default=None, exclude_if=lambda v: v is None)


class TimelineOut(Out):
    at: datetime
    entity_type: str
    entity_id: str
    type: str
    actor: str
    data: dict[str, Any]

    @field_validator("data")
    @classmethod
    def _readable_errors(cls, value: dict[str, Any]) -> dict[str, Any]:
        return readable_event_data(value)


class WaterfallOut(Out):
    at: datetime
    provider: str
    operation: str
    outcome: str
    credits_milli: int
    latency_ms: int | None
    contact_id: str | None
    asked: str = ""
    got: str = ""


class FactOut(Out):
    label: str
    value: str


class CallOut(Out):
    at: datetime
    provider: str
    operation: str
    outcome: str
    credits_milli: int
    asked: str = ""
    got: str = ""


class IncidentOut(Out):
    at: datetime
    text: str


class StageOut(Out):
    key: str
    label: str
    state: StageState
    reached_at: datetime | None
    summary: str
    facts: list[FactOut]
    incidents: list[IncidentOut]
    calls: list[CallOut]
    credits_milli: int


class OriginOut(Out):
    how: str
    at: datetime | None
    by: str | None
    facts: list[FactOut]


class JourneyOut(Out):
    company_id: str
    headline: str
    next_step: str
    origin: OriginOut
    stages: list[StageOut]
    # Everything the lead used: its lead charges plus the credits of calls made before them.
    total_credits_milli: int
    # Of the total, the lead's flat price (ADR 0045); a stage's credits_milli counts its calls.
    lead_charges_milli: int = 0


class CompanyPatch(In):
    row_version: int
    name: str | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    priority: int | None = Field(default=None, ge=1, le=9)
    campaign_id: str | None = None


class ReleaseIn(In):
    resume_to: CompanyStatus | None = None


class RecipientIn(In):
    contact_id: str


class SkipCheckIn(In):
    reason: str = Field(min_length=1, max_length=1000)


class PolicySkipIn(In):
    from_stage: PolicyStage
    reason: str = Field(min_length=1, max_length=1000)


class PersonIn(In):
    full_name: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    # Both, or neither: consent without evidence is not recorded.
    consent_basis: ConsentBasis | None = None
    consent_evidence: str | None = Field(default=None, max_length=2000)


class PersonPatch(In):
    full_name: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    # A LinkedIn profile address; "" removes the one held. Left out: unchanged.
    linkedin_url: str | None = Field(default=None, max_length=500)


class ConsentIn(In):
    basis: ConsentBasis
    evidence: str


class ConsentOut(Out):
    id: str
    basis: ConsentBasis
    evidence: str


# ------------------------------------------------------------------ targets


class TargetIn(In):
    company: str | None = None
    website: str | None = None
    email: str | None = None
    person: str | None = None
    title: str | None = None
    linkedin: str | None = None
    country: str | None = None
    notes: str | None = None
    priority: int | None = Field(default=None, ge=1, le=9)
    campaign_id: str | None = None
    validate_only: bool = False


class RowOut(Out):
    row_number: int | None
    status: str
    domain: str | None
    reason: str | None
    row_id: str | None

    @field_validator("reason")
    @classmethod
    def _readable(cls, value: str | None) -> str | None:
        return customer_error(value)


class IntakeOut(Out):
    batch_id: str | None
    validate_only: bool
    rows: list[RowOut]


class WaitingRowOut(Out):
    id: str
    row_number: int | None
    raw: dict[str, Any]
    resolved_domain: str | None
    resolution_confidence: float | None
    reason: str | None

    @field_validator("reason")
    @classmethod
    def _readable(cls, value: str | None) -> str | None:
        return customer_error(value)


class ConfirmIn(In):
    domain: str


# ------------------------------------------------------------------ review


class SkipOut(Out):
    kind: str
    text: str


class ProofLinkOut(Out):
    label: str
    url: str
    detail: str = ""


class ProofFigureOut(Out):
    value: str
    label: str


class ProofHowOut(Out):
    problem: str = ""
    did: str = ""
    tradeoff: str = ""


class ProofDoneOut(Out):
    title: str
    text: str
    source: ProofLinkOut | None = None  # chosen by code, or an address the person typed
    match: str = ""
    metric: ProofFigureOut | None = None
    how: ProofHowOut | None = None
    source_kind: Literal["code", "write_up", "none"] = "none"


class ProofFactOut(Out):
    key: str
    text: str


class ProofNoticedSourceOut(Out):
    text: str  # host plus date
    url: str
    host: str
    date: str | None = None


class ProofRecordItemOut(Out):
    label: str
    value: str


class ProofRecordOut(Out):
    unit: str
    items: list[ProofRecordItemOut]
    source: ProofLinkOut | None = None


class ProofOpenRoleOut(Out):
    title: str
    url: str


class ProofContentOut(Out):
    person: str
    headline: str
    company: str
    noticed: str
    done: list[ProofDoneOut]
    facts: list[ProofFactOut]  # built by code from the profile and GitHub
    links: list[ProofLinkOut]  # code-built, or typed by the person
    facts_hidden: list[str]  # fact keys the person left out
    figures: list[ProofFigureOut] = []
    noticed_sources: list[ProofNoticedSourceOut] = []
    shared_tech: list[str] = []
    record: ProofRecordOut | None = None
    looking_for: str = ""
    open_roles: list[ProofOpenRoleOut] = []
    ask: str = ""
    edited: list[str] = []  # the top-level parts the person changed; a rewrite keeps them


class ProofWarningOut(Out):
    field: str
    text: str


class ProofPageOut(Out):
    """A job seeker's public page for a company. ``address`` is where it is (or will be) public;
    it is empty when the app has no https address, and then the note has no link. ``live`` is true
    while the page is published: an edit then changes the public page at once. ``warnings`` is
    filled only in the answer to an edit. ``limits`` is the one place the edit form reads its
    limits from; ``can_restore`` says the engine's version is stored beside the edited one."""

    state: Literal["draft", "published", "withdrawn"]
    content: ProofContentOut
    address: str | None = None
    views: int = 0
    published_at: datetime | None = None
    withdrawn_at: datetime | None = None
    row_version: int
    live: bool = False
    can_restore: bool = False
    warnings: list[ProofWarningOut] = []
    limits: dict[str, Any] = {}


class ProofFigureIn(In):
    value: str = Field(max_length=100)
    label: str = Field(max_length=500)


class ProofHowIn(In):
    problem: str = Field(default="", max_length=1000)
    did: str = Field(default="", max_length=1000)
    tradeoff: str = Field(default="", max_length=1000)


class ProofLinkIn(In):
    label: str = Field(default="", max_length=200)
    url: str = Field(max_length=1000)
    detail: str | None = Field(default=None, max_length=500)


class ProofDoneEdit(In):
    """One piece of work in an edit. ``index`` names an item of the current page (its metric, how
    and source are kept unless given); without it the item is new: ``achievement`` (a number from
    the choices) fills the title and text, or both are written by hand. ``source`` null removes
    the link; a new one is an https address the person types."""

    index: int | None = Field(default=None, ge=0, le=3)
    achievement: int | None = Field(default=None, ge=0)
    title: str | None = Field(default=None, max_length=500)
    text: str | None = Field(default=None, max_length=1500)
    match: str | None = Field(default=None, max_length=500)
    metric: ProofFigureIn | None = None
    how: ProofHowIn | None = None
    source: ProofLinkIn | None = None


class ProofRoleIn(In):
    title: str = Field(max_length=500)
    url: str = Field(max_length=1000)


class ProofRecordItemIn(In):
    label: str = Field(max_length=500)
    value: str = Field(max_length=100)


class ProofRecordIn(In):
    unit: str = Field(max_length=500)
    items: list[ProofRecordItemIn] = Field(max_length=10)
    source: ProofLinkIn | None = None


class ProofPageEditIn(In):
    """Replace the parts that are present; a part that is absent stays. A list is replaced as a
    whole, in the order given (that is how items are removed, reordered and added); null or an
    empty list empties an optional part. Always allowed: ``restore`` alone brings the engine's
    version back. ``row_version`` makes a second tab's edit fail with 409."""

    noticed: str | None = Field(default=None, max_length=2000)
    looking_for: str | None = Field(default=None, max_length=500)
    ask: str | None = Field(default=None, max_length=500)
    done: list[ProofDoneEdit] | None = Field(default=None, max_length=8)
    figures: list[ProofFigureIn] | None = Field(default=None, max_length=6)
    shared_tech: list[str] | None = Field(default=None, max_length=12)
    record: ProofRecordIn | None = None
    open_roles: list[ProofRoleIn] | None = Field(default=None, max_length=6)
    links: list[ProofLinkIn] | None = Field(default=None, max_length=30)
    facts_hidden: list[str] | None = Field(default=None, max_length=10)
    restore: bool = False
    row_version: int | None = None


class ProofAchievementOut(Out):
    n: int
    title: str
    text: str


class ProofChoicesOut(Out):
    """What a person may add to this company's page: the profile's confirmed achievements, cut to
    the page's limits, and the limits themselves."""

    achievements: list[ProofAchievementOut]
    limits: dict[str, Any]


class BestRoleOut(Out):
    """The open role that best matches the person, for the line above a note."""

    title: str
    place: str
    url: str
    listed_on: str = Field(default="", exclude_if=lambda v: not v)


class ReviewItemOut(Out):
    message: MessageOut
    company: CompanyOut
    contact: ContactOut
    flagged: bool
    skips: list[SkipOut] = []
    proof_page: ProofPageOut | None = None  # a job seeker's page beside the note
    # Why a job seeker's note has no page: no_https, nothing_to_show, not_supported,
    # failed_check or removed (the person took the link out). None when there is a page.
    # A seller's answers are what they were: the key is there only when there is a reason.
    proof_page_reason: (
        Literal["no_https", "nothing_to_show", "not_supported", "failed_check", "removed"] | None
    ) = Field(default=None, exclude_if=lambda v: v is None)
    # A job seeker's best matching open role at this company; left out when there is none.
    best_role: BestRoleOut | None = Field(default=None, exclude_if=lambda v: v is None)


class HistoryOut(Out):
    at: datetime
    what: str  # written, edited, approved, drafted, sent, ...
    actor: str
    detail: str | None = None


class ReviewDetailOut(Out):
    item: ReviewItemOut
    notes: list[str]
    history: list[HistoryOut] = []


class ApproveIn(In):
    edited_body: str | None = None
    row_version: int | None = None
    acknowledge_skips: bool = False  # required when the email relies on skipped checks
    acknowledge_flag: bool = False  # required when the checker flagged it (unless edited)


class ReviseIn(In):
    instructions: str = Field(min_length=1, max_length=4000)
    # The text in the editor, with the operator's edits so far; blank means the engine's text.
    current_body: str | None = Field(default=None, max_length=20000)


class RevisionOut(Out):
    body: str
    lint_report: dict[str, Any]


class RejectIn(In):
    reason: str


class WorkspaceSettingsIn(In):
    """Only the settings an operator may change, each with its real type."""

    safe_to_send_only: bool | None = None
    # AI credits a lead may use. null means "no ceiling"; 0 means "no paid calls at all". The
    # screen sends null when blank.
    budget_per_prospect_credits: int | None = Field(default=None, ge=0, le=1_000_000)
    few_shot_examples: int | None = Field(default=None, ge=0, le=20)
    timezone: str | None = Field(default=None, max_length=64)
    country_policy_enabled: bool | None = None
    footer_enabled: bool | None = None
    email_min_words: int | None = Field(default=None, ge=40, le=500)
    email_max_words: int | None = Field(default=None, ge=40, le=600)
    auto_discovery: bool | None = None
    auto_approve_cold: bool | None = None
    guess_verified_addresses: bool | None = None
    auto_discovery_per_day: int | None = Field(default=None, ge=1, le=6)
    auto_discovery_review_limit: int | None = Field(default=None, ge=1, le=500)


class PrivateTermIn(In):
    """A word from an employer that must not be written, and what to write instead. The limits
    are checked on save, with a message that names the row."""

    term: str = Field(max_length=500)
    safe_phrase: str = Field(max_length=500)
    quote: str = Field(default="", max_length=2000)  # the résumé line it came from


class AvoidCompanyIn(In):
    """An employer; ticked (``avoid``), its domain is on the do-not-contact list."""

    name: str = Field(max_length=500)
    domain: str = Field(default="", max_length=500)
    relation: Literal["current", "former"]
    avoid: bool


class SenderProfileIn(In):
    """The sender profile. ``reviewed_at`` is accepted and ignored: only the server sets it."""

    company_name: str | None = Field(default=None, max_length=200)
    domain: str | None = Field(default=None, max_length=200)
    industry: str | None = Field(default=None, max_length=200)
    mission: str | None = Field(default=None, max_length=1000)
    geographic_focus: str | None = Field(default=None, max_length=500)
    signature_name: str | None = Field(default=None, max_length=200)
    signature_title: str | None = Field(default=None, max_length=200)
    legal_name: str | None = Field(default=None, max_length=300)
    postal_address: str | None = Field(default=None, max_length=500)
    registration_details: str | None = Field(default=None, max_length=500)
    contact_info: str | None = Field(default=None, max_length=500)
    # A seller's privacy policy page (https), shown in the footer of emails to the UK and EU.
    privacy_url: str | None = Field(default=None, max_length=300)
    narrative: str | None = Field(default=None, max_length=8000)
    value_propositions: list[str] | None = Field(default=None, max_length=30)
    technologies: list[str] | None = Field(default=None, max_length=30)
    target_verticals: list[str] | None = Field(default=None, max_length=30)
    case_studies: list[str] | None = Field(default=None, max_length=30)
    # A seller's answer to "company size served" (e.g. "50-500 staff"); feeds the brief draft.
    size_served: list[Annotated[str, StringConstraints(max_length=80)]] | None = Field(
        default=None, max_length=10
    )
    greeting: Literal["Hi", "Hello", "Dear"] | None = None
    outreach_goal: str | None = Field(default=None, max_length=500)
    # Emails the operator has sent: reference for voice and substance, not a template.
    style_examples: list[str] | None = Field(default=None, max_length=6)
    # A job seeker's profile only: a seller sending one is refused as an unknown field.
    years: int | None = Field(default=None, ge=0, le=60)
    notice_period: str | None = Field(default=None, max_length=200)
    overlap_hours: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)  # where they live now
    timezone: str | None = Field(default=None, max_length=64)  # IANA name; shown, never searched on
    roles_sought: list[str] | None = Field(default=None, max_length=10)
    private_terms: list[PrivateTermIn] | None = Field(default=None, max_length=200)
    avoid_companies: list[AvoidCompanyIn] | None = Field(default=None, max_length=200)
    reviewed_at: str | None = None


class SeekerPreferencesIn(In):
    """What a job seeker types on the search step; saved without confirming the profile."""

    roles_sought: list[Annotated[str, StringConstraints(max_length=120)]] | None = Field(
        default=None, max_length=10
    )
    notice_period: str | None = Field(default=None, max_length=80)
    overlap_hours: str | None = Field(default=None, max_length=80)
    geographic_focus: str | None = Field(default=None, max_length=500)
    timezone: str | None = Field(default=None, max_length=64)


# ------------------------------------------------------------------ privacy


class DeleteLeadIn(In):
    confirm_domain: str = Field(min_length=1, max_length=255)
    also_suppress_domain: bool = False


class DeleteLeadOut(Out):
    domain: str
    contacts_removed: int
    messages_removed: int
    drafts_deleted: int
    drafts_left: list[str]
    domain_suppressed: bool


class ForgetIn(In):
    email: str = Field(min_length=3, max_length=320)


class PrivacyOut(Out):
    found: bool
    messages_cancelled: int
    drafts_deleted: int
    drafts_left: list[str]


# ------------------------------------------------------------------ runs and reports


class RunIn(In):
    limit: int = Field(default=50, ge=1, le=500)
    only: list[str] = Field(default_factory=list)
    mode: RunMode = RunMode.MANUAL
    discover: int = Field(default=10, ge=1, le=50)
    campaign: str = "default"
    skip_directory: bool = False  # needs the directory_bypass ability
    # Where this run looks ("Germany", "Remote"); empty: the job search's own places.
    places: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=8
    )


class RunOut(Out):
    id: str
    kind: str
    status: str
    params: dict[str, Any] | None
    counts: dict[str, Any] | None
    credits_milli: int  # AI credits the run used, in thousandths
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    # What a running discovery run is doing now (looking, screening, researching); None for a
    # run that is not running or did no discovery.
    phase: RunPhase | None = None
    # One run's page only (ADR 0045): leads it took to an email or LinkedIn message (10 credits
    # each, less what they paid before), and leads it researched without reaching (4 each).
    leads_reached: int = 0
    leads_researched: int = 0

    @field_validator("counts")
    @classmethod
    def _readable(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if value is None else readable_event_data(value)

    @field_validator("params")
    @classmethod
    def _without_directory(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        """The shared directory is not the customer's to see (ADR 0057)."""
        return None if value is None else {k: v for k, v in value.items() if k != "skip_directory"}


class EngineOut(Out):
    """Whether the workspace's engine (its automatic work) runs, and who stopped it."""

    running: bool
    stopped_by: EngineStop | None  # workspace: an admin; platform: Outbound's staff
    stopped_at: datetime | None


class EngineIn(In):
    running: bool
    note: str = Field(default="", max_length=500)


class EmptyLeadsIn(In):
    confirm: str = Field(max_length=200)  # the workspace's slug, typed by staff
    note: str = Field(default="", max_length=500)


class EmptyLeadsOut(Out):
    removed: dict[str, int]  # rows removed per table
    companies: int


class ReopenSetupIn(In):
    note: str = Field(default="", max_length=500)


class AutoDiscoveryOut(Out):
    reason: (
        Literal[
            "off",
            "engine_stopped",
            "idle",
            "no_campaign",
            "setup_not_done",
            "no_credits",
            "run_in_progress",
            "recent_run",
            "review_full",
            "backlog",
            "not_yet",
        ]
        | None
    )  # why nothing is queued now; None: a search is due
    campaign: str | None
    last_search: datetime | None
    next_search: datetime | None
    per_day: int
    review_limit: int
    waiting_for_review: int


class RunStepOut(Out):
    at: datetime
    kind: str
    from_status: str | None
    to_status: str | None
    detail: str | None


class RunLeadOut(Out):
    company_id: str
    domain: str
    name: str | None
    status: str
    outcome: str
    steps: list[RunStepOut]


class DiscoverySearchOut(Out):
    query: str
    new_leads: int
    already_leads: int
    source: str
    angle: str
    found: int
    pages: list[str]


class CandidateOut(Out):
    id: str
    run_id: str | None
    name: str
    domain: str | None
    sources: list[str]
    source_urls: list[str]
    description: str
    evidence: str
    screen_score: int | None
    rank_score: int | None
    verdict: CandidateVerdict
    reason: str
    company_id: str | None
    # What became of the lead it was added as: research's fit can differ from the screen's.
    lead_status: CompanyStatus | None = None
    lead_fit: int | None = None


class PromoteIn(In):
    domain: str | None = Field(default=None, max_length=255)


class RunCallOut(Out):
    provider: str
    operation: str
    calls: int
    found: int
    nothing: int
    reused: int
    errors: int
    blocked: int
    credits_milli: int
    avg_latency_ms: int | None


class StatusOut(Out):
    by_status: dict[str, int]
    held: dict[str, int]
    waiting_for_review: int
    waiting_hot: int  # of those, the ones whose lead scores above 75
    buckets: dict[str, int]  # ready, working, decision, screened_out, done


class OutcomeCountsOut(Out):
    contacted: int  # companies reached by a sent email or LinkedIn message, or with an outcome
    waiting: int  # contacted, no outcome yet
    replied: int
    no: int
    # A job seeker's two and a seller's two; the other kind's are left out of the answer.
    interview: int | None = Field(default=None, exclude_if=lambda v: v is None)
    not_here: int | None = Field(default=None, exclude_if=lambda v: v is None)
    meeting: int | None = Field(default=None, exclude_if=lambda v: v is None)
    not_now: int | None = Field(default=None, exclude_if=lambda v: v is None)


class QualityOut(Out):
    written: int
    flagged: int
    sent: int
    unedited: int
    companies: int
    holds: dict[str, int]
    unedited_share: float | None
    flag_rate: float | None
    catch_all_share: float | None
    # The outcomes of the workspace's kind, in companies.
    outcomes: OutcomeCountsOut | None = Field(default=None, exclude_if=lambda v: v is None)


class WritingQualityOut(Out):
    window_days: int
    drafts: int  # first emails (notes for a job seeker) written in the window
    measured: int  # of those, drafts with a recorded attempt count (first_try_rate's base)
    first_try: int  # of the measured, written right at the first attempt (no rewrite)
    first_try_rate: float | None  # first_try / drafts with a recorded attempt count; null: none
    flagged: int  # of those, how many reached Review flagged
    flagged_rate: float | None  # flagged / drafts; null: no drafts


def writing_quality(stats: WritingStats, days: int) -> WritingQualityOut:
    """The figures for a window. Drafts written before attempts were recorded count in
    ``drafts`` but are unknown: they are left out of the first-try rate, never counted as wins."""
    return WritingQualityOut(
        window_days=days,
        drafts=stats.drafts,
        measured=stats.measured,
        first_try=stats.first_try,
        first_try_rate=round(stats.first_try / stats.measured, 3) if stats.measured else None,
        flagged=stats.flagged,
        flagged_rate=round(stats.flagged / stats.drafts, 3) if stats.drafts else None,
    )


class SourceYieldOut(Out):
    source: str
    found: int  # companies it named
    leads: int  # of those, how many became leads
    qualified: int  # of those, how many passed the fit gate
    rate: float  # qualified / found
    days: int  # the window counted


class VendorErrorsOut(Out):
    provider: str
    calls: int  # calls that reached the vendor
    errors: int
    error_rate: float


class FunnelOut(Out):
    days: int
    named: int  # companies discovery named
    judged: int  # of those, scored by the model
    judged_share: float | None
    lead_share: float | None  # companies that became leads, of those named
    verdicts: dict[str, int]  # what screening decided, by verdict
    leads: int  # companies added in the period, by any route (hand-added ones too)
    outcomes: dict[str, int]  # where they are now: waiting, failed:<stage>, held:<reason>, status
    vendors: list[VendorErrorsOut]
    became_leads: int = (
        0  # of those named, accepted and still a lead; lead_share is this over named
    )


class CostOut(Out):
    """AI credits used, in thousandths."""

    # Everything used in the period, as Settings → Plan counts "used": lead charges plus the
    # per-call credits of calls made before per-lead pricing (ADR 0045).
    total: int
    per_prospect: int | None
    prospects: int
    by_provider: dict[str, int]  # per-call credits only: calls since ADR 0045 carry none
    calls_by_provider: dict[str, int]
    outcomes: dict[str, int]
    paid_calls: int
    # Of the total, what no run made: LinkedIn writing, finding people, brief drafting and
    # rewrites. A run's own credits plus this equal the total.
    outside_runs: int = 0
    # Of the total, the flat price of leads researched (4) or reached (10), charged per lead
    # rather than per call, so no provider carries it. by_provider plus this equal the total.
    lead_charges: int = 0


# ------------------------------------------------------------------ settings


class CampaignOut(Out):
    id: str
    name: str
    target_titles: list[str]
    icp_description: str | None
    min_fit_score: int
    research_questions: list[str]
    cadence_days: list[int]
    icp_brief: dict[str, Any] | None = None
    status: Literal["active", "paused", "archived"] = "active"
    brief_gaps: list[str] = []  # what the brief leaves out that weakens discovery and scoring
    title_warnings: list[str] = []  # wanted "job titles" that are not jobs
    # The profile changed after the brief was drafted, and the suggestion is not dismissed.
    brief_profile_changed: bool = False


class CampaignIn(In):
    name: str
    target_titles: list[str]
    icp_description: str | None = None
    min_fit_score: int = Field(default=60, ge=0, le=100)
    research_questions: list[str] = Field(default_factory=list, max_length=3)
    cadence_days: list[int] = Field(default_factory=lambda: [0, 3, 8])


class CampaignPatch(In):
    name: str | None = None
    target_titles: list[str] | None = None
    icp_description: str | None = None
    min_fit_score: int | None = Field(default=None, ge=0, le=100)
    research_questions: list[str] | None = Field(default=None, max_length=3)
    cadence_days: list[int] | None = None
    icp_brief: dict[str, Any] | None = None  # cleaned by ``domain.brief.Brief``


class PolicyOut(Out):
    country_code: str
    rule: PolicyRule
    requires_corporate_subscriber: bool
    allowed_provenance: list[Provenance] | None
    footer_template: str | None
    version: int
    reviewed_by: str | None


class PolicyIn(In):
    rule: PolicyRule
    requires_corporate_subscriber: bool = False
    allowed_provenance: list[Provenance] | None = None
    footer_template: str | None = None
    reviewed_by: str | None = None


class SuppressionIn(In):
    kind: SuppressionKind
    value: str
    reason: SuppressionReason = SuppressionReason.MANUAL


class SuppressionOut(Out):
    kind: SuppressionKind
    reason: SuppressionReason
    fingerprint: str
    created_at: datetime


class MailboxOut(Out):
    id: str
    address: str
    gateway: Literal["imap", "gmail", "graph", "emailengine", "smartlead", "instantly"]
    sending_domain: str
    daily_cap: int
    status: Literal["active", "paused", "error", "needs_reconnect"]
    dns_check: dict[str, Any] | None
    owner_user_id: str | None = None
    is_default: bool = False
    sender: dict[str, Any] | None = None
    connection: dict[str, Any] | None = None  # host, port, user name, folders; never a secret
    last_checked_at: datetime | None = None


class MailboxOptionsOut(Out):
    gateways: list[Literal["imap", "gmail", "graph"]]  # what this server can connect


class OAuthStartIn(In):
    gateway: Literal["gmail", "graph"]
    login_hint: str | None = Field(default=None, max_length=320)


class OAuthStartOut(Out):
    url: str


class OAuthFinishIn(In):
    code: str = Field(max_length=4000)
    state: str = Field(max_length=200)


class OAuthFinishOut(Out):
    slug: str  # the workspace the mailbox was connected to, where the page goes back to
    mailbox: MailboxOut


class ImapIn(In):
    address: str = Field(max_length=320)
    host: str = Field(max_length=255)
    port: Literal[993, 143] = 993
    username: str | None = Field(default=None, max_length=320)
    password: str = Field(min_length=1, max_length=500)
    drafts_folder: str | None = Field(default=None, max_length=200)
    sent_folder: str | None = Field(default=None, max_length=200)


class SenderIn(In):
    signature_name: str = Field(default="", max_length=200)
    signature_title: str = Field(default="", max_length=200)
    greeting: Literal["", "Hi", "Hello", "Dear"] = ""
    style_examples: list[str] = Field(default_factory=list, max_length=4)


class MailboxCheckOut(Out):
    ok: bool
    status: str
    detail: str


class WebhookInfoOut(Out):
    path: str  # where other systems POST, on this server
    configured: bool  # whether a signing secret exists


class WebhookSecretOut(Out):
    path: str
    secret: str  # shown once


class McpTokenIn(In):
    name: str = Field(min_length=1, max_length=100)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)  # none: until revoked
    read_only: bool = False  # reads only: the MCP server refuses its actions


class McpTokenOut(Out):
    id: str
    name: str
    last4: str  # the token's last four characters, to tell tokens apart
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    read_only: bool


class McpAppOut(Out):
    client_id: str
    name: str  # as the chat app registered itself
    connected_at: datetime
    last_used_at: datetime | None
    read_only: bool


class McpOut(Out):
    enabled: bool
    url: str  # what a chat app connects to
    oauth: bool  # whether chat apps can connect by signing in (needs an https address)
    tokens: list[McpTokenOut]  # the signed-in person's own
    apps: list[McpAppOut]  # chat apps signed in as this person


class SignInWorkspaceOut(Out):
    slug: str
    name: str


class SignInOut(Out):
    """What the consent page shows before a chat app gets in."""

    client_name: str
    redirect_host: str  # where the browser goes back to
    workspaces: list[SignInWorkspaceOut]  # what the app will reach: the person's admin ones
    read_only_requested: bool  # the app asked only to read; approving gives only that
    verified_host: str | None  # the site publishing the app's metadata document, if it has one


class SignInAnswerIn(In):
    approve: bool
    read_only: bool = False  # approve reading only: the app's actions are refused


class SignInDoneOut(Out):
    redirect_url: str  # the chat app's address, with the code (or access_denied)


class McpTokenMadeOut(Out):
    token: str  # shown once
    item: McpTokenOut


class SetupItemOut(Out):
    key: str
    title: str
    status: Literal["ok", "warning", "missing"]
    detail: str
    where: str  # settings:profile | settings:mailboxes | campaigns | compliance | targets


class SetupOut(Out):
    items: list[SetupItemOut]
    done: bool  # nothing is missing: the engine can draft
    next: SetupItemOut | None
    # A job seeker's track, for the lists and words the web app shows. Left out for a seller.
    track: Track | None = Field(default=None, exclude_if=lambda v: v is None)
    # The person reopened the guided setup (job seekers). Left out unless true, so a
    # seller's answers do not change.
    reopened: bool = Field(default=False, exclude_if=lambda v: not v)
    # While reopened: keep (build on what is saved) or fresh (steps open blank). Left out
    # otherwise.
    reopen_mode: Literal["keep", "fresh"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class ReopenModeIn(In):
    mode: Literal["keep", "fresh"]


class ProfileVersionOut(Out):
    id: str
    kind: Literal["sender_profile", "campaign"]
    campaign_id: str | None = None
    replaced_at: datetime
    data: dict[str, Any]  # the sender profile as shown, or the campaign's who-we-look-for part


class BriefOwnAnswersIn(In):
    """A seller's own answers about their ideal customer, sent with a brief draft. Each is kept
    in the brief word for word."""

    example_customers: list[Annotated[str, StringConstraints(max_length=120)]] = Field(
        default_factory=list, max_length=5
    )
    never_sell_to: list[Annotated[str, StringConstraints(max_length=120)]] = Field(
        default_factory=list, max_length=5
    )
    buying_trigger: list[Annotated[str, StringConstraints(max_length=120)]] = Field(
        default_factory=list, max_length=5
    )


class ProfileDraftIn(In):
    website: str = Field(default="", max_length=300)


class CandidateSourceIn(In):
    url: str = Field(max_length=500)  # a website or LinkedIn address, or a GitHub username


class ResumeGlanceOut(Out):
    """What code read from a résumé at a glance (no model); any part may be empty."""

    name: str = ""
    role: str = ""
    employer: str = ""  # where the role is held, without its legal form (LLC, Ltd)
    years: int | None = None
    skills: list[str] = Field(default_factory=list)


class CandidateSourceOut(Out):
    id: str  # to remove this one source
    kind: CandidateSourceKind
    url: str | None
    filename: str | None
    characters: int  # how much text was read; the text itself is never returned
    facts: dict[str, Any]  # GitHub's public facts
    read_at: datetime | None
    error: str | None  # a short reason it could not be read
    counted: bool
    glance: ResumeGlanceOut | None = None  # a résumé only: name, latest role, years, skills
    about: str | None = None  # a website only: its first sentence, read by code from the text


class SuggestedLinkOut(Out):
    kind: Literal["github", "website", "linkedin"]
    url: str
    label: str


class CandidateSourcesOut(Out):
    sources: list[CandidateSourceOut]  # every source, by kind, oldest first within a kind
    counted: int  # how many of the four kinds count (two GitHub accounts are one)
    needed: int
    ready: bool
    counted_kinds: list[CandidateSourceKind]  # which of the four count; never "document"
    limits: dict[str, int]  # how many of each kind may be kept
    # Links found in the résumé that are not sources yet (never fetched); at most 3 websites.
    suggested_links: list[SuggestedLinkOut] = Field(default_factory=list)


class StoredProfileDraftOut(Out):
    """The newest drafted profile fields, kept on the server for 24 hours (job seekers only)."""

    fields: dict[str, Any]
    drafted_at: datetime
    sources_signature: str  # sorted "<source id>:<read_at>" joined by "|"


class FoundSourceRefOut(Out):
    """Where a fact was read: the quote really occurs in that source (checked by code)."""

    kind: CandidateSourceKind
    label: str  # the GitHub login, the site host or the file name
    quote: str  # at most 160 characters, verbatim from the source


class FoundOptionOut(Out):
    value: Any  # text, a whole number (years) or a list of lines
    sources: list[FoundSourceRefOut]


class FoundSourceOut(Out):
    kind: CandidateSourceKind
    label: str
    facts: int  # how many facts it gives


class FindingOut(Out):
    key: str  # a sender-profile field, or "github:<login>" (information only)
    label: str
    section: Literal["you", "work"]
    status: Literal["agrees", "choose", "missing", "single"]
    value: Any | None = None  # agrees and single
    options: list[FoundOptionOut] | None = None  # choose: best-supported first
    sources: list[FoundSourceRefOut] | None = None  # agrees and single


class FindingsCountsOut(Out):
    ready: int  # agrees and single
    choose: int
    missing: int


class FindingsOut(Out):
    sources: list[FoundSourceOut]
    fields: list[FindingOut]
    counts: FindingsCountsOut
    drafted_at: datetime
    sources_signature: str


class SuggestionOut(Out):
    value: Any  # text, a whole number (years), a place, a company size, a job title ...
    sources: list[FoundSourceRefOut]  # where it was read, each with a verified quote; may be empty
    reason: str | None = None  # for a worked-out value: "You live in Pune, India"
    # roles_sought only: which group the screen shows it under; current (the role the person
    # holds), same (the same line of work), related, resume (another role their sources name)
    group: Literal["current", "same", "related", "resume"] | None = None


class QuickAnswerOut(Out):
    value: Any
    label: str
    group: str | None = None  # overlap hours: "UK time", "EU time", "US time"


class SuggestionOptionOut(Out):
    value: str
    label: str


class SuggestionFieldOut(Out):
    key: str
    label: str
    required: bool
    kind: Literal["text", "list", "choice"]
    options: list[SuggestionOptionOut] | None = None  # choice: the values the search accepts
    suggestions: list[SuggestionOut]  # best first; a list field's item each; empty if none
    missing: bool  # nothing to suggest and nothing saved: the screen asks this one
    current: Any | None = None  # what is saved now (profile or job search)
    quick_answers: list[QuickAnswerOut] | None = None  # when missing: the one-tap choices
    allow_other: bool = False  # the person may type their own instead


class SuggestionSectionOut(Out):
    key: Literal["you", "work", "search"]
    label: str
    fields: list[SuggestionFieldOut]


class SuggestionsOut(Out):
    sources: list[FoundSourceOut]
    sections: list[SuggestionSectionOut]
    drafted_at: datetime
    sources_signature: str
    track: Track  # which role options, people and research questions to offer


class QuickAnswersOut(Out):
    track: Track
    answers: dict[str, list[QuickAnswerOut]]  # years, kind, avoid


class RegionsForOut(Out):
    location: str  # as the person typed it
    # The places to look that suit it, best first (values the job search accepts, as in the
    # regions field's options), each with its reason; empty when the place is not recognised.
    suggestions: list[SuggestionOut]


class FindingsFillIn(In):
    # key -> an option's number (choose) or the value to use; unlisted choose keys take option 0
    choices: dict[str, str | int | list[str]] = Field(default_factory=dict)
    include: dict[str, bool] = Field(default_factory=dict)  # false leaves that field out


class FindingsFillOut(Out):
    fields: dict[str, Any]  # sender-profile values for the Your profile form; nothing is saved


class RunScreeningOut(Out):
    looked_at: int  # companies the run screened
    # Counts by reason a company did not become a lead: not_a_fit, already_known, no_website,
    # over_limit, not_judged. Every key is always present.
    left_out: dict[str, int]


class SearchReasonOut(Out):
    code: Literal["too_narrow", "none_in_region", "all_contacted", "over_limit", "not_judged"]
    count: int = 0
    text: str  # plain words for the person


class RunExplanationOut(Out):
    """A seller's search that added nothing: what it looked at and the likely reasons."""

    looked_at: int
    added: int
    left_out: dict[str, int]  # same keys as RunScreeningOut.left_out
    reasons: list[SearchReasonOut]


class ProfileDraftOut(Out):
    drafted: bool
    reason: (
        Literal[
            "no_model",
            "no_search",
            "bad_website",
            "site_unreadable",
            "model_failed",
            "daily_limit",
            "nothing_readable",
            "model_unavailable",
        ]
        | None
    )
    fields: dict[str, Any]
    pages: list[str]


class CampaignDraftOut(Out):
    drafted: bool
    reason: Literal["no_model", "profile_empty", "model_failed"] | None
    target_titles: list[str]
    icp_description: str
    research_questions: list[str]


class CreditsOut(Out):
    """A workspace's AI credits this period. Whole credits, except the ``_milli`` counts."""

    monthly: int | None  # from the plan (and any override); None: unlimited
    granted: int  # from active grants
    allowance: int | None  # monthly plus granted; None: unlimited
    used_milli: int  # used this period, in thousandths
    remaining_milli: int | None  # None: unlimited


class GrantOut(Out):
    id: str
    step: str | None  # only on grants made before AI credits
    amount: int  # AI credits
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    note: str


class CreditGroupOut(Out):
    """One line of "Where your credits went"; the lines add up to ``credits.used_milli``."""

    group: Literal["reached", "researched", "per_call"]
    credits_milli: int
    leads: int  # leads in the group; 0 for earlier per-call charges


class LeadPriceOut(Out):
    """The flat price of a lead in whole AI credits (ADR 0045): what screens and messages state."""

    researched: int  # research done, whatever it found
    reached: int  # the part added when it first gets an email draft or LinkedIn message
    total: int  # researched + reached


class UsageOut(Out):
    plan_code: str
    plan_name: str
    period_start: datetime
    period_end: datetime  # when the allowances renew
    access: Literal["full", "read_only", "locked"]
    access_until: datetime | None
    engine: bool  # the worker may work for this workspace
    credits: CreditsOut
    grants: list[GrantOut]
    waiting_leads: dict[str, int]  # leads parked for AI credits, per step they wait at
    waiting_rows: int  # manual rows waiting to become leads
    seats: int | None
    mailboxes: int | None
    active_campaigns: int | None
    features: list[str]
    announcement: str
    breakdown: list[CreditGroupOut] = []  # where this period's credits went
    lead_price: LeadPriceOut


class RequestCreditsIn(In):
    amount: int | None = Field(default=None, ge=1, le=10_000_000)  # AI credits wanted
    note: str = Field(default="", max_length=500)


class ResumedOut(Out):
    leads: int
    rows: int


# ----------------------------------------------------------------------- admin console (6d)


class AdminCreditsOut(Out):
    plan_monthly: int | None  # the plan's own AI credits a month; None: unlimited
    monthly: int | None  # after this customer's overrides
    granted: int
    allowance: int | None  # monthly plus granted
    used_milli: int  # this period, in thousandths
    remaining_milli: int | None


class OverrideOut(Out):
    id: str
    key: str
    value: int | bool | None
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    note: str


class CustomerRowOut(Out):
    id: str
    name: str
    slug: str
    kind: WorkspaceKind = WorkspaceKind.SELLER
    status: str
    deletion_due_at: datetime | None = None  # set while it waits to be deleted
    plan_code: str
    plan_name: str
    access: Literal["full", "read_only", "locked"]
    access_until: datetime | None
    period_start: datetime
    period_end: datetime
    engine_stop: EngineStop | None = None  # who stopped its automatic work; null: it runs
    country_rules: CountryRulesOverride | None = None  # staff's choice; null: the platform's
    review_limit: int  # no automatic search while this many drafts wait in Review
    credits: AdminCreditsOut
    credits_milli: int  # AI credits used this calendar month, in thousandths
    cost_micro_usd: int  # what those calls cost the platform (staff only)
    leads: int
    members: int
    mailboxes: int
    mailbox_problems: int
    waiting: int
    last_active: datetime | None
    open_request: bool
    near_limit: bool
    features: list[str]
    seats: int | None  # after this customer's overrides; None: unlimited
    mailbox_limit: int | None
    active_campaigns: int | None
    max_leads_per_run: int | None
    max_prospect_budget_credits: int | None


class AdminMailboxOut(Out):
    id: str
    address: str
    gateway: str
    status: str
    last_checked_at: datetime | None
    dns_ok: bool | None


class ActivityOut(Out):
    id: str
    occurred_at: datetime
    user_id: str | None
    user_email: str | None
    user_name: str | None
    marketing_opt_in: bool
    attribution: dict[str, str] | None
    workspace_id: str | None
    workspace_name: str | None
    workspace_kind: WorkspaceKind | None
    actor_role: str | None
    category: str
    event: str
    channel: str
    properties: dict[str, Any]


class ActivitySourceOut(Out):
    source: str
    medium: str
    campaign: str
    signups: int
    activated: int


class ActivityPropertyOut(Out):
    key: str
    label: str
    value: str


class ActivityRowOut(ActivityOut):
    label: str
    group: str
    properties_labelled: list[ActivityPropertyOut]


class ActivityPageOut(Out):
    items: list[ActivityRowOut]
    total: int
    offset: int
    limit: int
    counts: dict[str, int]  # per group key


class ActivityPersonOut(Out):
    id: str
    name: str
    email: str


class ActivityCustomerOut(Out):
    id: str
    name: str


class ActivityFacetsOut(Out):
    people: list[ActivityPersonOut]
    customers: list[ActivityCustomerOut]
    groups: list[list[str]]  # [key, label] in chip order
    channels: list[str]


class InsightKpisOut(Out):
    active_people: int
    new_signups: int
    stickiness_pct: int
    median_seconds_to_first_approval: int | None
    quiet_customers: int


class InsightTrendOut(Out):
    day: str
    daily: int
    weekly: int


class InsightAdoptionOut(Out):
    feature: str
    label: str
    pct: int
    previous_pct: int


class InsightCohortOut(Out):
    week_start: str
    users: int
    weeks: list[int | None]


class InsightStepOut(Out):
    step: str
    label: str
    reached: int
    pct: int
    median_seconds: int | None


class InsightTimeToValueOut(Out):
    steps: list[InsightStepOut]
    biggest_drop: str | None


class InsightChannelOut(Out):
    day: str
    web: int
    chat_apps: int


class InsightEngagedOut(Out):
    user_id: str
    name: str
    email: str
    workspace_id: str | None
    workspace_name: str | None
    active_days: int
    top_feature_label: str | None


class InsightQuietOut(Out):
    workspace_id: str
    name: str
    slug: str
    last_active_at: datetime
    days_quiet: int


class ActivityInsightsOut(Out):
    kpis: InsightKpisOut
    previous: InsightKpisOut
    trend: list[InsightTrendOut]
    heatmap: list[list[int]]
    adoption: list[InsightAdoptionOut]
    retention: list[InsightCohortOut]
    time_to_value: InsightTimeToValueOut
    channels: list[InsightChannelOut]
    engaged: list[InsightEngagedOut]
    going_quiet: list[InsightQuietOut]
    sources: list[ActivitySourceOut]


class AuditChangeOut(Out):
    field: str
    label: str
    before: str
    after: str


class AuditOut(Out):
    id: str
    at: datetime
    actor: str
    workspace: str
    workspace_id: str | None
    action: str
    target_type: str | None
    target_id: str | None
    note: str | None
    data: dict[str, Any]
    # Plain words for the staff page (all derived from `action` and `data`).
    category: str = "other"
    destructive: bool = False
    summary: str = ""
    changes: list[AuditChangeOut] = []
    actor_user_id: str | None = None
    actor_name: str = ""
    workspace_slug: str | None = None


class AuditPageOut(Out):
    items: list[AuditOut]
    total: int
    offset: int
    limit: int
    counts: dict[str, int]  # per chip key, including "destructive"


class AuditActorOut(Out):
    id: str
    name: str
    email: str


class AuditCustomerOut(Out):
    id: str
    name: str


class AuditFacetsOut(Out):
    actors: list[AuditActorOut]
    customers: list[AuditCustomerOut]
    categories: list[list[str]]  # [key, label] in chip order


class CustomerDetailOut(Out):
    row: CustomerRowOut
    overrides: list[OverrideOut]
    grants: list[GrantOut]
    members: list[MemberOut]
    mailboxes: list[AdminMailboxOut]
    requests: list[AuditOut]
    activity: list[AuditOut]
    plan_started_at: datetime | None
    plan_note: str


class CustomerProgressOut(Out):
    """How a new customer is getting on (staff only): counts and times, never lead content."""

    workspace_id: str
    slug: str
    created_at: datetime | None
    setup_done: int
    setup_total: int
    first_run_at: datetime | None
    first_run_status: str | None
    candidates: int  # companies discovery found
    leads: int
    in_review: int  # emails waiting in Review
    approved: int  # emails a person approved, ever
    last_active: datetime | None
    credits_remaining_milli: int | None  # None: no limit
    stage: Literal["day0", "day1", "day3", "day5"]  # which playbook message fits now
    pages_live: int | None = None  # public proof pages standing now; None for a seller
    next_step: str | None = None  # title of the next missing setup step; None: nothing missing


class AttentionOut(Out):
    kind: Literal["credit_request", "access_ending", "mailbox", "deletion_due", "workspace_request"]
    workspace_id: str
    workspace_name: str
    detail: str
    user_id: str | None = None


class DeleteCustomerIn(In):
    confirm: str = Field(max_length=200)  # the customer's name, typed again
    now: bool = False  # skip the grace period
    note: str = Field(default="", max_length=500)


class WorkspaceRequestOut(Out):
    user_id: str
    email: str
    name: str
    website: str
    note: str
    created_at: datetime
    # What the person chose; else the kind of their last deleted workspace; else None.
    kind: WorkspaceKind | None = None


class ApproveWorkspaceIn(In):
    name: str = Field(min_length=1, max_length=200)
    website: str = Field(default="", max_length=255)
    kind: WorkspaceKind = WorkspaceKind.SELLER  # the kind the staff choose


class WorkerOut(Out):
    alive: bool  # reported within the last three minutes
    last_beat_at: datetime | None
    threads: int | None  # workspaces it can work on at once
    busy: int | None  # workspaces it was working on at its last report
    overdue_ticks: int | None  # workspaces whose 15-minute pass is more than half an interval late
    queued: int  # runs waiting for it, now
    oldest_queued_seconds: int | None  # how long the longest-waiting one has waited


class OverviewOut(Out):
    customers: int
    sellers: int = 0  # of the active customers
    job_seekers: int = 0
    expiring: int
    leads_added: int
    drafts_made: int
    credits_milli: int  # AI credits used this month, all customers, in thousandths
    credits_by_provider: dict[str, int]
    cost_micro_usd: int  # what those calls cost the platform
    cost_by_provider: dict[str, int]
    waiting: int
    waiting_customers: int
    writing: WritingQualityOut  # the last 30 days, all customers
    worker: WorkerOut
    attention: list[AttentionOut]
    activity: list[AuditOut]


class AdminUserOut(Out):
    id: str
    email: str
    name: str
    platform_role: Literal["admin", "superadmin"] | None
    status: Literal["active", "disabled"]
    last_login_at: datetime | None
    workspaces: list[str]  # "Acme (admin)"
    workspace_kinds: list[WorkspaceKind] = []  # each workspace's kind, in the same order


class PlanChangeIn(In):
    plan: str = Field(max_length=60)
    note: str = Field(default="", max_length=500)


class ExtendAccessIn(In):
    days: int | None = Field(default=None, ge=1, le=3650)
    until: datetime | None = None
    note: str = Field(default="", max_length=500)


class StatusChangeIn(In):
    status: Literal["active", "paused", "suspended"]
    note: str = Field(default="", max_length=500)


class TakeDownIn(In):
    address: str = Field(min_length=1, max_length=600)  # the page's link, its path or its token


class TakenDownOut(Out):
    company_id: str
    company_name: str | None
    state: Literal["draft", "published", "withdrawn"]


class OverrideIn(In):
    key: str = Field(max_length=80)
    value: int | bool | None  # null: unlimited
    expires_at: datetime | None = None
    note: str = Field(default="", max_length=500)


class GrantIn(In):
    amount: int = Field(ge=1, le=10_000_000)  # AI credits
    expires_at: datetime | None = None
    note: str = Field(default="", max_length=500)
    resume_now: bool = True


class GrantedOut(Out):
    grant: GrantOut
    resumed_leads: int
    resumed_rows: int


class PlanDefinition(Out):
    code: str
    name: str
    monthly_credits: int | None  # AI credits a month; None: unlimited
    seats: int | None
    mailboxes: int | None
    active_campaigns: int | None
    max_leads_per_run: int | None
    max_prospect_budget_credits: int | None
    features: list[str]
    access_days: int | None
    customers: int  # how many are on it now


class PlansOut(Out):
    plans: list[PlanDefinition]
    default_plan: str
    credit_value_micro_usd: int  # the vendor and model cost one AI credit stands for
    can_edit: bool  # superadmins define plans; other staff see them
    version: int


class PlanSaveIn(In):
    name: str = Field(min_length=1, max_length=100)
    monthly_credits: int | None = Field(default=100, ge=0, le=100_000_000)
    seats: int | None = Field(default=3, ge=0)
    mailboxes: int | None = Field(default=1, ge=0)
    active_campaigns: int | None = Field(default=2, ge=0)
    max_leads_per_run: int | None = Field(default=None, ge=0)
    max_prospect_budget_credits: int | None = Field(default=50, ge=0)
    features: list[str] = Field(default_factory=lambda: ["discovery"])
    access_days: int | None = Field(default=30, ge=1)
    version: int


class DefaultPlanIn(In):
    plan: str
    version: int


class CreditValueIn(In):
    credit_value_micro_usd: int = Field(ge=1, le=100_000_000)
    version: int


class ReviewLimitIn(In):
    limit: int = Field(ge=1, le=500)  # as the workspace's own setting
    note: str = Field(default="", max_length=500)


class CountryRulesIn(In):
    choice: CountryRulesOverride | None  # null: follow the platform setting
    note: str = Field(default="", max_length=500)


class PlatformSettingsOut(Out):
    kill_runs: bool
    kill_drafts: bool
    superadmin_enabled: bool
    country_rules_enabled: bool
    announcement: str
    version: int


class PlatformSettingsIn(In):
    version: int
    kill_runs: bool | None = None
    kill_drafts: bool | None = None
    superadmin_enabled: bool | None = None
    country_rules_enabled: bool | None = None
    announcement: str | None = Field(default=None, max_length=1000)


class PlatformRoleIn(In):
    role: Literal["admin", "superadmin"] | None


class VendorKeyOut(Out):
    slot: int
    key: str  # masked, never the key
    version: int
    set_at: datetime
    set_by: str | None
    state: Literal["ok", "empty", "refused", "unknown"] = "unknown"  # what the vendor says of it
    balance: str = ""  # that key's own balance, or "refused by the vendor" / "out of credit"


class VendorOut(Out):
    code: str
    name: str
    role: str
    key: str  # masked, never the key
    source: str  # database, environment or none
    version: int
    set_at: datetime | None
    set_by: str | None
    paused: bool
    credits_milli: int  # AI credits used this month, in thousandths
    cost_micro_usd: int  # what those calls cost the platform this month
    cap_credits: int | None
    key_refusals: int
    can_test: bool
    keys: list[VendorKeyOut]  # every live key; one is used until it fails, then the next
    balance: float | None = None  # what the vendor says the account has left, if it can say
    balance_unit: str = ""  # "searches" or "credits"
    balance_note: str = ""  # for example "resets 2026-12-16"
    paused_for_credit: bool = False  # paused by itself: it ran out, and resumes when it has more
    note: str = ""  # what to know before adding a key


class LlmChargeOut(Out):
    model: str
    per_million_input: float  # AI credits
    per_million_output: float


class LlmProviderOut(Out):
    """A kind of model endpoint the engine can call, for the Add a model form."""

    code: str
    needs_key: bool
    needs_base_url: bool
    default_base_url: str


class LlmModelOut(Out):
    code: str
    label: str
    provider: str
    model: str
    base_url: str
    temperature: float | None
    max_tokens: int
    reasoning_effort: str
    input_usd: float  # what a million input tokens cost us, in dollars
    output_usd: float
    key: str  # masked, or "" when it has none (it then uses the Language model vendor's key)


class LlmModelIn(In):
    label: str = Field(min_length=1, max_length=100)
    provider: Literal[
        "openai_compatible", "openai", "anthropic", "gemini", "ollama", "github_copilot"
    ]
    model: str = Field(min_length=1, max_length=200)
    base_url: str = Field(default="", max_length=500)
    temperature: float | None = Field(default=0.7, ge=0, le=2)  # None: send none
    max_tokens: int = Field(default=4_000, ge=16, le=200_000)
    reasoning_effort: Literal["", "low", "medium", "high"] = ""
    # What a million tokens cost us, in dollars (stored as whole micro-USD, ADR 0065).
    input_usd: float = Field(default=0, ge=0, le=10_000)
    output_usd: float = Field(default=0, ge=0, le=10_000)
    # None keeps the stored key; "" removes it; anything else replaces it. Never echoed back.
    api_key: str | None = Field(default=None, max_length=2_000)
    # A copy: use this model's stored key (never sent to the browser). Only with no api_key, and
    # only for the same provider and address, so a key never goes to another host.
    key_from: str | None = Field(default=None, max_length=60)


class NoticeOut(Out):
    id: str
    kind: str
    title: str  # what happened, in plain words
    advice: str  # what to do about it
    model: str
    step: str
    count: int
    first_at: datetime
    last_at: datetime


class ChooseModelsIn(In):
    default_model: str = Field(default="", max_length=60)  # "": the LLM_* settings
    writer_model: str = Field(default="", max_length=60)  # "": the default model writes too
    extract_model: str = Field(default="", max_length=60)  # "": the default reads sites and news
    draft_model: str = Field(default="", max_length=60)  # "": the default drafts the profile too
    screening_model: str = Field(default="", max_length=60)  # "": the default screens
    planning_model: str = Field(default="", max_length=60)  # "": the default writes searches
    brief_model: str = Field(default="", max_length=60)  # "": the default drafts briefs


class FreeServiceOut(Out):
    """A service that costs nothing and has no key to manage here, with its last day's calls."""

    name: str  # its name on the cost ledger: github, job_boards, yc_directory, techeu, directory
    calls_24h: int
    errors_24h: int


class VendorsOut(Out):
    vendors: list[VendorOut]
    free_services: list[FreeServiceOut] = []
    llm: dict[str, str | int | float]
    llm_charges: list[LlmChargeOut]  # legacy: charges in AI credits; nothing bills from them
    models: list[LlmModelOut]
    default_model: str
    writer_model: str
    extract_model: str
    draft_model: str
    screening_model: str
    planning_model: str
    brief_model: str
    providers: list[LlmProviderOut]


class VendorKeyIn(In):
    key: str


class VendorKeysIn(In):
    """Keys to add to a vendor, each in a new slot (pasted one per line in the console)."""

    keys: list[str] = Field(min_length=1, max_length=MAX_KEYS_PER_ADD)


class KeysAddedOut(VendorsOut):
    added: int
    already_there: int  # live already, or given twice: not added again


class VendorPauseIn(In):
    paused: bool


class LlmChargeIn(In):
    model: str = Field(min_length=1, max_length=200)
    per_million_input: float = Field(ge=0, le=1_000_000)  # AI credits per million tokens
    per_million_output: float = Field(ge=0, le=1_000_000)


class LlmSettingsIn(In):
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_copy_model: str | None = None
    llm_extract_model: str | None = None
    llm_temperature: float | None = None
    llm_max_tokens: int | None = None
    # Replaces every model's charge when given; omitted: the charges stay as they are.
    charges: list[LlmChargeIn] | None = None


class RevealedKeyOut(Out):
    key: str


class VendorCapIn(In):
    cap_credits: int | None = Field(default=None, ge=0)  # AI credits a month; null: no cap


class DirectoryBadgeOut(Out):
    in_directory: bool
    verified_month: str | None  # YYYY-MM; never a day
    can_skip: bool
    skipping: bool


class DirectoryReportIn(In):
    field: str
    reason: str = ""


class DirectorySkipIn(In):
    skip: bool


class DirectoryFlagOut(Out):
    id: str
    target_type: str
    target_key: str
    field: str
    reason: str
    created_at: datetime


class DirectoryFiguresOut(Out):
    companies: int
    people: int
    emails: int
    open_reports: int
    unfolded: int
    lookups: int
    hits: int
    saved_credits_milli: int  # AI credits the hits saved, at a finder call's price


class DirectoryOverviewOut(Out):
    figures: DirectoryFiguresOut
    flags: list[DirectoryFlagOut]


class DirectoryResolveIn(In):
    accept: bool
    note: str = ""


class DirectorySyncIn(In):
    """Share what one customer (or, with no ``workspace_id``, every customer) already holds."""

    workspace_id: str | None = None
    full: bool = False  # everything again, not only what changed since the last sync


class DirectorySyncRequestOut(Out):
    workspace_id: str | None
    full: bool
    at: str


class DirectorySyncResultOut(Out):
    workspace_id: str | None
    full: bool
    finished_at: str
    workspaces: int
    emails: int
    profiles: int
    companies: int
    candidates: int
    answers: int
    failed: int


class DirectorySyncOut(Out):
    pending: list[DirectorySyncRequestOut]
    last: DirectorySyncResultOut | None


class DirectoryHistoryOut(Out):
    at: datetime
    target: str
    source: str


class AdminRoleIn(In):
    role: Literal["admin", "member"]


class LinkedInOut(Out):
    url: str | None  # None: nothing clearly fit, so nothing was saved


class PeopleCheckOut(Out):
    checked: int
    works_here: int
    not_here: int
    unsure: int


class FindPeopleIn(In):
    """Roles to look for (blank: the campaign's job titles) and what to do with who is found."""

    roles: list[str] = Field(default_factory=list, max_length=4)
    reach: Literal["none", "email", "linkedin", "both"] = "none"


class ReachedPersonOut(Out):
    contact_id: str
    name: str
    title: str | None
    linkedin_url: str | None
    confirmed: bool  # placed at the company; the rest wait for you to confirm them
    email: str  # "asked", or why not; blank when not asked for
    linkedin: str  # "written", or why not; blank when not asked for


class PeopleFoundOut(Out):
    found: int  # profiles the search returned
    added: int  # new people at the lead (the rest were already there)
    works_here: int  # of those added, placed at the company
    unsure: int  # of those added, waiting for you to confirm
    retried: bool  # the lead had failed for want of a person and goes back to the people step
    people: list[ReachedPersonOut] = []  # who was added, and what was done for each
    queued_run_id: str | None = None  # a run is looking for the email addresses asked for


class FindPeopleManyIn(FindPeopleIn):
    company_ids: list[str] = Field(min_length=1, max_length=20)


class FoundForLeadOut(Out):
    company_id: str
    found: int
    added: int
    people: list[ReachedPersonOut]
    email_asked: int
    error: str  # the search failed for this lead


class FindPeopleManyOut(Out):
    leads: list[FoundForLeadOut]
    queued_run_id: str | None = None


class NotHereIn(In):
    note: str = ""


class RetryEmailOut(Out):
    queued_run_id: str


class FindEmailAgainIn(In):
    company_ids: list[str] = Field(min_length=1, max_length=200)


class RetryManyIn(In):
    company_ids: list[str] = Field(min_length=1, max_length=200)


class ArchiveManyIn(In):
    company_ids: list[str] = Field(min_length=1, max_length=200)


class ArchiveManyOut(Out):
    changed: int  # leads archived (or restored) by this request
    skipped: int  # not in this workspace, or already that way


class FilterCountsOut(Out):
    total: int  # what GET /api/companies gives for the same parameters
    # Each: the total with that one parameter set so, and the others as given.
    hot: int  # hot=true
    min_fit_70: int  # min_fit=70
    source_discovery: int  # source=discovery
    matching_roles: int  # matching_roles=true
    buckets: dict[Bucket, int]  # bucket=<each>


class RuleOutIn(In):
    reason: str = Field(min_length=1, max_length=1000)


class RuleOutUndoIn(In):
    text: str = Field(min_length=1, max_length=1000)


class RuleOutOut(Out):
    campaign_id: str
    rule_out: str  # as stored (or as removed)
    disqualifiers: list[str]  # the brief's rule-outs now


class RetryManyOut(Out):
    queued_run_id: str | None  # None: nothing was retried, so no run was queued
    retried: int
    skipped: int


class FindEmailAgainOut(Out):
    queued_run_id: str | None  # None: nothing was asked for, so no run was queued
    asked: int
    skipped: int


class DirectoryEntryOut(Out):
    id: str
    email: str
    status: str
    provenance: str
    source: str
    verified_at: datetime
    person_id: str
    full_name: str
    first_name: str
    last_name: str
    title: str | None
    linkedin_url: str | None
    company_domain: str
    employment_status: str


class DirectoryEntriesOut(Out):
    entries: list[DirectoryEntryOut]
    total: int


class DirectoryEntryIn(In):
    email: str = Field(max_length=320)
    first_name: str = Field(max_length=150)
    last_name: str = Field(max_length=150)
    company_domain: str = Field(max_length=253)
    title: str | None = Field(default=None, max_length=300)
    linkedin_url: str | None = Field(default=None, max_length=500)


class DirectoryEntryPatch(In):
    email: str | None = Field(default=None, max_length=320)
    first_name: str | None = Field(default=None, max_length=150)
    last_name: str | None = Field(default=None, max_length=150)
    title: str | None = Field(default=None, max_length=300)
    linkedin_url: str | None = Field(default=None, max_length=500)
    status: Literal["verified", "disputed", "invalid"] | None = None
    employment_status: Literal["current", "left", "unknown"] | None = None


class DirectoryCompanyOut(Out):
    id: str
    domain: str
    name: str | None
    country_code: str | None
    email_pattern: str | None
    pattern_confidence: int
    status: str


class DirectoryCompaniesOut(Out):
    companies: list[DirectoryCompanyOut]
    total: int


class DirectoryCompanyIn(In):
    name: str | None = Field(default=None, max_length=300)
    country_code: str | None = Field(default=None, max_length=2)
    email_pattern: str | None = Field(default=None, max_length=100)


class KeyCheckOut(Out):
    ok: bool | None  # None: this vendor cannot be tested from here
    message: str


# ------------------------------------------------------------------ LinkedIn messages


class ConnectionEmailOut(Out):
    """The email that stands for one person: the one waiting for approval, else the furthest
    along. ``state`` is the message's state."""

    message_id: str
    state: str
    step: int
    sent_at: datetime | None = None


class ConnectionLinkedInOut(Out):
    """The LinkedIn message written for one person."""

    draft_id: str
    state: str
    sent_at: datetime | None = None


class PersonConnectionOut(Out):
    contact_id: str
    name: str
    title: str
    status: str
    email: ConnectionEmailOut | None = None
    linkedin: ConnectionLinkedInOut | None = None


class ConnectionRoleOut(Out):
    title: str
    url: str
    closeness: Literal["close", "related"]


class ConnectionSignalOut(Out):
    kind: Literal["news", "trigger", "hiring", "tech", "hook"]
    headline: str
    date: str = ""


class ConnectionRunOut(Out):
    """The search that found a lead: its page is ``/runs/{run_id}``."""

    run_id: str
    kind: str
    started_at: datetime | None = None


class ConnectionCampaignOut(Out):
    """The campaign a lead belongs to (its brief: an ideal customer or an ideal role)."""

    id: str
    name: str
    active: bool


class ConnectionPlanOut(Out):
    """A person's own next step for a lead (see ``PlanOut``): the choice and its date."""

    choice: PlanChoice
    until: datetime | None = None


class ConnectionsOut(Out):
    """One lead and how its parts connect: each person with their email and LinkedIn message,
    and the lead's matching open roles (a job seeker's) or buying signals (a seller's), the
    first few of each with the total."""

    company_id: str
    company_name: str
    domain: str
    people: list[PersonConnectionOut]
    roles: list[ConnectionRoleOut] = []
    roles_total: int = 0
    signals: list[ConnectionSignalOut] = []
    signals_total: int = 0
    found_by: ConnectionRunOut | None = None  # None for a lead added by hand
    campaign: ConnectionCampaignOut | None = None
    plan: ConnectionPlanOut | None = None


class LinkedInDraftOut(Out):
    id: str
    company_id: str
    contact_id: str
    note: str
    message: str
    state: str
    issues: list[str]
    edited: bool
    sent_at: datetime | None = None
    created_at: datetime | None = None


class LinkedInDraftRowOut(Out):
    """A message with who it is for, for the LinkedIn page."""

    item: LinkedInDraftOut
    company_name: str | None
    domain: str
    person: str | None
    title: str | None
    profile: str | None
    fit_score: int | None = None
    company_bucket: Bucket = Bucket.WORKING
    company_status: CompanyStatus = CompanyStatus.NEW
    failure_kind: FailureKind | None = None
    country_code: str | None = None
    fit_reason: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def hot(self) -> bool:
        return is_hot(self.fit_score)


class LinkedInDraftPage(Out):
    items: list[LinkedInDraftRowOut]
    total: int


class LinkedInEditIn(In):
    note: str
    message: str


class LinkedInSentOut(Out):
    item: LinkedInDraftOut
    email_held: bool


# ---------------------------------------------------------------- read models for the web app


class DayOut(Out):
    day: date
    leads: int
    approved: int
    reviewed: int
    sent: int
    credits_milli: int  # AI credits used that day (lead charges + old per-call), thousandths
    outside_runs_milli: int = 0  # of those, the part no run made


class DailyOut(Out):
    days: list[DayOut]
    review_streak: int  # consecutive days, ending today or yesterday, with a review by a person


class FitBandOut(Out):
    start: int  # 0, 10, ... 90 (90 holds 90 to 100)
    count: int


class FitOut(Out):
    campaign_id: str | None
    campaign: str | None
    min_fit_score: int | None
    bands: list[FitBandOut]
    scored: int
    unscored: int


class PlannedSourceOut(Out):
    source: str
    suited: bool
    why_not: str | None
    share: float
    found: int | None  # its 90-day record, when it has one
    qualified: int | None
    rate: float | None


class DiscoveryPlanOut(Out):
    campaign: str | None
    sources: list[PlannedSourceOut]
    # The places a run may be pointed at (the brief's own, and Remote), and the ones this plan
    # is for: the places asked for, else all of the brief's.
    # Both a job seeker's only: left out of a seller's answer.
    places: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)
    looking_in: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)


class CheckIn(In):
    body: str = Field(max_length=20000)


class CheckOut(Out):
    passes: bool
    reasons: list[str]


# ------------------------------------------------------------------ staff analytics (ADR 0057)


class AnalyticsPeriodOut(Out):
    days: int
    since: datetime
    workspace_id: str | None = None
    kind: str | None = None


class CallFiguresOut(Out):
    calls: int  # really made: not cache hits, not blocked
    hits: int
    misses: int
    cache_hits: int
    errors: int
    blocked: int  # refused by a spending cap
    cost_micro_usd: int
    credits_milli: int
    p50_ms: int | None = None
    p95_ms: int | None = None


class VendorDayOut(CallFiguresOut):
    day: str
    provider: str
    operation: str


class VendorTotalOut(CallFiguresOut):
    provider: str
    operation: str


class AnalyticsVendorsOut(AnalyticsPeriodOut):
    series: list[VendorDayOut]
    totals: list[VendorTotalOut]


class WaterfallDayOut(Out):
    day: str
    found_by: dict[str, int]  # addresses found, by finder (the directory is one)
    directory_hit_share: float | None = None
    verifier_outcomes: dict[str, int]
    catch_all_share: float | None = None
    verified: int
    cost_micro_usd: int
    cost_per_verified_micro_usd: int | None = None


class AnalyticsWaterfallOut(AnalyticsPeriodOut):
    series: list[WaterfallDayOut]
    found_by: dict[str, int]
    verifier_outcomes: dict[str, int]
    verified: int
    cost_micro_usd: int
    cost_per_verified_micro_usd: int | None = None


class SourceFiguresOut(Out):
    named: int
    leads: int
    passed_gate: int
    rate: float


class SourceDayOut(SourceFiguresOut):
    day: str
    source: str


class SourceTotalOut(SourceFiguresOut):
    source: str


class FunnelStepOut(Out):
    step: str
    count: int


class AnalyticsSourcesOut(AnalyticsPeriodOut):
    series: list[SourceDayOut]
    totals: list[SourceTotalOut]
    funnel: list[FunnelStepOut]
    verdicts: dict[str, int]


class ModelFiguresOut(Out):
    calls: int
    errors: int
    blocked: int
    cache_hits: int
    tokens_in: int
    tokens_out: int
    cost_micro_usd: int
    p50_ms: int | None = None
    p95_ms: int | None = None


class ModelDayOut(ModelFiguresOut):
    day: str
    model: str
    provider: str = ""  # who serves the model (anthropic, openai_compatible…); never a model


class ModelTotalOut(ModelFiguresOut):
    model: str
    provider: str = ""


class AnalyticsModelsOut(AnalyticsPeriodOut):
    series: list[ModelDayOut]
    totals: list[ModelTotalOut]


class KeyDayOut(CallFiguresOut):
    day: str


class KeyStatusDayOut(Out):
    day: str
    status: Literal["working", "refusing", "idle"]


class KeyAnalyticsOut(Out):
    vendor: str
    vendor_name: str
    slot: int
    key: str  # masked, never the key
    state: Literal["ok", "empty", "refused", "unknown"] = "unknown"
    balance: str = ""
    paused: bool
    last_used: datetime | None = None
    series: list[KeyDayOut]
    total: CallFiguresOut
    daily_status: list[KeyStatusDayOut]  # working, refusing or idle, per day
    refusing_since: str | None = None  # the day the current refusal streak began
    working_since: str | None = None  # the day it last started working after refusing


class AnalyticsKeysOut(AnalyticsPeriodOut):
    keys: list[KeyAnalyticsOut]


class CostWorkspaceOut(Out):
    workspace_id: str
    name: str
    researched: int  # leads whose research was charged in the period
    reached: int
    credits_milli: int  # charged to the workspace, thousandths
    model_micro_usd: int
    vendor_micro_usd: int
    total_micro_usd: int
    per_lead_micro_usd: int | None = None  # total over leads researched


class CostProviderOut(Out):
    provider: str
    is_model: bool
    paid_calls: int
    cache_hits: int
    cost_micro_usd: int
    unpriced_calls: int  # model calls paid for with no price recorded


class AnalyticsCostsOut(AnalyticsPeriodOut):
    model_micro_usd: int
    vendor_micro_usd: int
    total_micro_usd: int
    leads_researched: int
    leads_reached: int
    credits_milli: int
    per_researched_micro_usd: int | None = None
    per_reached_micro_usd: int | None = None
    outside_leads_micro_usd: int  # discovery, setup, brief: calls with no lead
    unpriced_model_calls: int
    unpriced_model_tokens: int
    credit_value_micro_usd: int
    list_value_micro_usd: int  # credits charged at the credit's list value
    workspaces: list[CostWorkspaceOut]
    providers: list[CostProviderOut]


# ----------------------------------------------------------------------- conversations (0064)


class FeedbackErrorIn(In):
    """A recent failed request: its id and status code only, never a body."""

    request_id: str = Field(default="", max_length=64)
    status: int = Field(ge=100, le=599)


class FeedbackContextIn(In):
    app_version: str = Field(default="", max_length=40)
    browser: str = Field(default="", max_length=200)
    viewport: str = Field(default="", max_length=20)
    errors: list[FeedbackErrorIn] = Field(default_factory=list, max_length=10)


class HighlightIn(In):
    """The box the person drew on the screenshot, as fractions of its width and height."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(ge=0, le=1)
    h: float = Field(ge=0, le=1)


class FeedbackIn(In):
    # The screenshot arrives as a data URL, so this body may be larger than the usual limit; the
    # server answers 413 for one over 1.5 MB.
    model_config = ConfigDict(extra="forbid", str_max_length=8_000_000)

    chip: str | None = Field(default=None, max_length=40)
    text: str | None = Field(default=None, max_length=4000)
    page: str = Field(max_length=500)
    context: FeedbackContextIn = Field(default_factory=FeedbackContextIn)
    screenshot: str | None = None  # data:image/webp|jpeg|png;base64,...
    highlight: HighlightIn | None = None


class ConversationCreatedOut(Out):
    id: str


class RequestIn(In):
    kind: Literal["credits", "more_time", "question"]
    text: str | None = Field(default=None, max_length=4000)
    credits: int | None = Field(default=None, ge=1, le=10_000_000)


class MessageBodyIn(In):
    body: str = Field(min_length=1, max_length=4000)


class ConversationItemOut(Out):
    """One row of a person's Messages list, or of the staff's notice board."""

    type: Literal["conversation", "issue", "invite"]
    id: str
    kind: str  # credits, more_time, new_workspace, feedback, question; for an issue its kind
    title: str  # plain words, made by the server
    workspace_id: str | None
    workspace_name: str | None
    status: str  # waiting, answered, done; an issue is open
    created_at: datetime
    updated_at: datetime
    age_seconds: int  # since it was created
    advice: str | None = None  # an issue's "what to do about it"
    count: int | None = None  # how many times an issue happened
    has_screenshot: bool = False
    messages: int = 0
    credits: int | None = None  # a credits request: the amount asked for


class BoardCountsOut(Out):
    people_waiting: int  # conversations waiting on staff plus pending invite requests
    platform_open: int  # platform issues not dismissed


class ConversationMessageOut(Out):
    id: str
    from_staff: bool
    body: str
    created_at: datetime


class ConversationOut(Out):
    """A conversation with its messages, as the person who started it reads it."""

    id: str
    kind: str
    title: str
    status: str
    workspace_id: str | None
    workspace_name: str | None
    created_at: datetime
    updated_at: datetime
    has_screenshot: bool
    messages: list[ConversationMessageOut]


class AdminConversationOut(ConversationOut):
    """The same for staff: the person, the context and where the screenshot is."""

    person: str | None  # the account's email; null once the account is gone
    workspace_slug: str | None
    data: dict[str, Any]  # credits asked, or the feedback's page, chip, context and highlight
    screenshot_url: str | None
    closed_at: datetime | None
    closed_by: str | None
    dismiss_reason: str | None


class DismissConversationIn(In):
    reason: str | None = Field(default=None, max_length=500)


class GrantConversationIn(In):
    amount: int = Field(ge=1, le=10_000_000)


class ExtendConversationIn(In):
    until: datetime


class ApproveConversationIn(In):
    """Optional changes to what the person asked for; empty uses their request."""

    name: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=255)
    kind: WorkspaceKind | None = None
