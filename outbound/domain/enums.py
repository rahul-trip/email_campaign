"""Every closed value set in the schema.

The database models use these same enums, so the ``CHECK`` constraints in the schema are
generated from them and can never drift from the code. Values are lowercase snake_case.
"""

from __future__ import annotations

from enum import StrEnum


class CompanyStatus(StrEnum):
    NEW = "new"
    RESEARCHED = "researched"
    QUALIFIED = "qualified"
    DISQUALIFIED = "disqualified"
    CONTACTS_FOUND = "contacts_found"
    EMAIL_READY = "email_ready"
    HELD = "held"
    COPY_READY = "copy_ready"
    APPROVED = "approved"
    REJECTED = "rejected"
    IN_SEQUENCE = "in_sequence"
    REPLIED = "replied"
    COMPLETED = "completed"
    SUPPRESSED = "suppressed"
    FAILED = "failed"


class HoldReason(StrEnum):
    CATCH_ALL_UNVERIFIED = "catch_all_unverified"
    CATCH_ALL_RESOLVING = "catch_all_resolving"
    CONSENT_REQUIRED = "consent_required"
    COUNTRY_UNKNOWN = "country_unknown"
    ENTITY_UNKNOWN = "entity_unknown"
    NEEDS_OPERATOR = "needs_operator"
    # The operator messaged the person on LinkedIn: the email waits until they release it.
    LINKEDIN_CONTACTED = "linkedin_contacted"


class FailureKind(StrEnum):
    """Why a lead is in ``failed``: a broken step, or a normal answer of "nobody to write to"."""

    ERROR = "error"  # a step broke (a timeout, a refused key, a bug): worth retrying soon
    NO_PERSON = "no_person"  # no decision-maker could be found or confirmed
    NO_EMAIL = "no_email"  # people were found, but no address could be proven


class PlanChoice(StrEnum):
    """What a person decided to do next with a lead (``lead_plans``). It is a note to
    themselves and their team: the engine works the same whatever it says."""

    APPROVE = "approve"  # approve its email
    LINKEDIN = "linkedin"  # send the LinkedIn message
    ADD_PERSON = "add_person"  # find or add the right person
    RETRY = "retry"  # retry it (when credits allow)
    WAIT = "wait"  # wait for something (an answer, a date)
    SKIP = "skip"  # leave it, for now or for good


class LeadOutcome(StrEnum):
    """What came of a company (``lead_outcomes``). A note the person keeps; nothing reads it but
    the reports. A job seeker records ``SEEKER_OUTCOMES``, a seller ``SELLER_OUTCOMES``."""

    REPLIED = "replied"  # they answered
    INTERVIEW = "interview"  # a job seeker: an interview was set up
    NOT_HERE = "not_here"  # a job seeker: not hiring in my country
    NO = "no"  # a no
    MEETING = "meeting"  # a seller: a meeting was booked
    NOT_NOW = "not_now"  # a seller: not now, maybe later


SEEKER_OUTCOMES: tuple[LeadOutcome, ...] = (
    LeadOutcome.REPLIED,
    LeadOutcome.INTERVIEW,
    LeadOutcome.NOT_HERE,
    LeadOutcome.NO,
)
SELLER_OUTCOMES: tuple[LeadOutcome, ...] = (
    LeadOutcome.REPLIED,
    LeadOutcome.MEETING,
    LeadOutcome.NOT_NOW,
    LeadOutcome.NO,
)


class LinkedInState(StrEnum):
    DRAFTED = "drafted"  # written, waiting for the operator to copy it into LinkedIn
    SENT = "sent"  # the operator says they sent it (nothing is ever sent from here)
    SKIPPED = "skipped"  # the operator will not use it


class CompanySource(StrEnum):
    MANUAL = "manual"
    DISCOVERY = "discovery"
    IMPORT = "import"
    REFERRAL = "referral"


class LegalEntityType(StrEnum):
    CORPORATE_SUBSCRIBER = "corporate_subscriber"
    SOLE_TRADER_OR_PARTNERSHIP = "sole_trader_or_partnership"
    UNKNOWN = "unknown"


class ContactStatus(StrEnum):
    # Found by a public search whose employer could not be confirmed. Never worked on (no paid
    # lookups, no email) until the operator confirms the person works there.
    UNCONFIRMED = "unconfirmed"
    # A search found them but they work somewhere else (the profile or the operator says so).
    # Kept so a rerun of research does not add them back; never worked on.
    NOT_HERE = "not_here"
    CANDIDATE = "candidate"
    ACTIVE = "active"
    BOUNCED = "bounced"
    REFERRED_AWAY = "referred_away"
    OPTED_OUT = "opted_out"
    FORGOTTEN = "forgotten"


WORKABLE_CONTACT_STATUSES = (ContactStatus.CANDIDATE, ContactStatus.ACTIVE)


class ContactSource(StrEnum):
    OPERATOR = "operator"
    SITE = "site"
    SEARCH = "search"
    DATABASE = "database"
    REFERRAL = "referral"
    OOO_ALTERNATE = "ooo_alternate"


class EmailStatus(StrEnum):
    UNVERIFIED = "unverified"
    VALID = "valid"
    CATCH_ALL_RESOLVED = "catch_all_resolved"
    CATCH_ALL_PENDING = "catch_all_pending"
    CATCH_ALL_UNVERIFIED = "catch_all_unverified"
    UNKNOWN = "unknown"
    INVALID = "invalid"


class Provenance(StrEnum):
    OPERATOR_GIVEN = "operator_given"
    PUBLICLY_PUBLISHED = "publicly_published"
    API_DATABASE = "api_database"
    PATTERN_INFERRED = "pattern_inferred"
    REFERRAL = "referral"


class ConsentBasis(StrEnum):
    EXPRESS = "express"
    CONSPICUOUS_PUBLICATION = "conspicuous_publication"
    VOLUNTARY_DISCLOSURE = "voluntary_disclosure"
    EXISTING_RELATIONSHIP = "existing_relationship"


class NoteSource(StrEnum):
    OPERATOR = "operator"
    IMPORT = "import"
    REFERRAL = "referral"
    REPLY = "reply"
    SYSTEM = "system"


class MessageState(StrEnum):
    GENERATED = "generated"
    APPROVED = "approved"
    REJECTED = "rejected"
    DRAFTED = "drafted"
    SENT = "sent"
    BOUNCED = "bounced"
    CANCELLED = "cancelled"


class InboundCategory(StrEnum):
    POSITIVE = "positive"
    QUESTION = "question"
    REFERRAL = "referral"
    OUT_OF_OFFICE = "out_of_office"
    UNSUBSCRIBE = "unsubscribe"
    HARD_BOUNCE = "hard_bounce"
    SOFT_BOUNCE = "soft_bounce"
    OTHER = "other"


class PolicyRule(StrEnum):
    ALLOW = "allow"
    ALLOW_WITH_FOOTER = "allow_with_footer"
    CONSENT_REQUIRED = "consent_required"
    BLOCK = "block"


class SuppressionKind(StrEnum):
    EMAIL = "email"
    DOMAIN = "domain"
    LINKEDIN = "linkedin"  # a person's LinkedIn profile: an opt-out with no address (0061)


class SuppressionReason(StrEnum):
    OPT_OUT = "opt_out"
    MANUAL = "manual"
    HARD_BOUNCE = "hard_bounce"
    COMPLAINT = "complaint"
    FORGET = "forget"


class ImportSource(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"
    CLI = "cli"
    UI = "ui"
    WEBHOOK = "webhook"
    LEGACY_XLSX = "legacy_xlsx"


class ImportAnchor(StrEnum):
    DOMAIN = "domain"
    COMPANY_NAME = "company_name"
    EMAIL = "email"
    PERSON_COMPANY = "person_company"
    LINKEDIN_URL = "linkedin_url"


class ImportRowStatus(StrEnum):
    PENDING = "pending"
    NEEDS_CONFIRMATION = "needs_confirmation"
    ACCEPTED = "accepted"
    MERGED = "merged"
    REJECTED = "rejected"


class CampaignStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class MailboxGateway(StrEnum):
    IMAP = "imap"  # any IMAP account, with an app password
    GMAIL = "gmail"  # Google Workspace or Gmail, through the Gmail API (OAuth)
    GRAPH = "graph"  # Microsoft 365 or Outlook, through Microsoft Graph (OAuth)
    EMAILENGINE = "emailengine"
    SMARTLEAD = "smartlead"
    INSTANTLY = "instantly"


class MailboxStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ERROR = "error"
    NEEDS_RECONNECT = "needs_reconnect"  # access expired or was revoked: sign in again


class CandidateVerdict(StrEnum):
    """What discovery decided about a company it found (``discovery_candidates.verdict``)."""

    ACCEPTED = "accepted"  # added as a lead
    REJECTED = "rejected"  # screened out: it does not fit the brief
    UNRESOLVED = "unresolved"  # it fits, but its website could not be found with confidence
    ALREADY_LEAD = "already_lead"  # the workspace has it already
    OVER_LIMIT = "over_limit"  # it fits, but the run had found enough (or credits ran out)
    UNSCREENED = "unscreened"  # the model could not judge it; a later run screens it again


class UsageStep(StrEnum):
    """What a plan limits and a customer is charged for, once per lead (Phase 6d)."""

    DISCOVERY = "discovery"  # a discovered company accepted as a new lead
    MANUAL = "manual"  # a company a person added, accepted as a new lead
    RESEARCH = "research"  # new -> researched
    EMAIL = "email"  # contacts found -> email ready
    COPY = "copy"  # email ready -> copy ready
    DELIVER = "deliver"  # approved -> in sequence (the draft is in the mailbox)
    REWRITE = "rewrite"  # each "write it again" or "ask for changes": the only step that repeats


class LeadChargePart(StrEnum):
    """The two parts of a lead's flat price (``lead_charges``, ADR 0045): each charged once."""

    RESEARCHED = "researched"  # research finished with a result
    REACHED = "reached"  # the lead's first email draft or LinkedIn message


class CredentialPurpose(StrEnum):
    MAILBOX_OAUTH = "mailbox_oauth"  # access and refresh tokens
    MAILBOX_PASSWORD = "mailbox_password"  # noqa: S105  (a purpose name, not a password)
    INTAKE_WEBHOOK = "intake_webhook"  # the workspace's webhook signing secret


class RunKind(StrEnum):
    PIPELINE = "pipeline"
    SYNC = "sync"
    IMPORT = "import"
    BAKEOFF = "bakeoff"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunPhase(StrEnum):
    """What a running discovery run is doing now. Not a column: kept under ``phase`` in the
    run's counts until it finishes."""

    LOOKING = "looking"  # asking the sources for companies
    SCREENING = "screening"  # checking their fit with the brief
    RESEARCHING = "researching"  # the pipeline works the leads it added


class CallOutcome(StrEnum):
    HIT = "hit"
    MISS = "miss"
    ERROR = "error"
    CACHE_HIT = "cache_hit"
    BLOCKED_BY_CAP = "blocked_by_cap"


class EntityType(StrEnum):
    COMPANY = "company"
    CONTACT = "contact"
    CONTACT_EMAIL = "contact_email"
    MESSAGE = "message"
    MAILBOX = "mailbox"
    WORKSPACE = "workspace"
    IMPORT_ROW = "import_row"
    LINKEDIN_MESSAGE = "linkedin_message"


class PolicyStage(StrEnum):
    """The stages that check the country policy, in pipeline order.

    The operator can skip the policy for a lead *from* one of them onward
    (``companies.policy_skip_from``); a tail cannot contradict itself the way an arbitrary set
    could (copy skipped but deliver not would write an email deliver then withdraws).
    """

    GATE = "gate"
    CONTACTS = "contacts"
    EMAIL = "email"
    COPY = "copy"
    DELIVER = "deliver"


class WorkspaceStatus(StrEnum):
    """Whether a workspace may be used. Billing access (Phase 6d) is separate."""

    ACTIVE = "active"
    PAUSED = "paused"  # a platform admin stopped its engine; people can still sign in and read
    SUSPENDED = "suspended"  # a platform admin closed it; nobody can use it
    PENDING_DELETION = "pending_deletion"  # deletion asked for; can be restored until it is due
    DELETED = "deleted"  # purged; the row stays as a tombstone so cost history keeps its key


class MembershipRole(StrEnum):
    """A person's role in one workspace (Phase 6b)."""

    ADMIN = "admin"
    MEMBER = "member"


class PlatformRole(StrEnum):
    """Staff of the platform itself, separate from any workspace role."""

    ADMIN = "admin"  # runs the admin console; never sees lead content
    SUPERADMIN = "superadmin"  # alpha only: may also read every workspace


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class JoinRequestStatus(StrEnum):
    """A signed-in person's request to join a workspace, decided by its admins."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class InviteRequestStatus(StrEnum):
    """A stranger's request for an invitation, decided by platform staff."""

    OPEN = "open"
    APPROVED = "approved"
    DISMISSED = "dismissed"


class NotificationKind(StrEnum):
    """What an in-app notification is about."""

    JOIN_REQUESTED = "join_requested"  # to the admins: someone asks to join
    JOIN_APPROVED = "join_approved"  # to the person who asked
    JOIN_REJECTED = "join_rejected"  # to the person who asked
    # What the engine has to tell everyone in a workspace (``services.activity_notices``):
    DRAFTS_READY = "drafts_ready"  # emails are waiting in Review
    HOT_LEAD = "hot_lead"  # a lead scored above 75
    NEEDS_ATTENTION = "needs_attention"  # leads wait on a person: a hold, or a step that broke
    AUTO_APPROVED = "auto_approved"  # cold leads' emails approved without a person
    RUN_FINISHED = "run_finished"  # a run a person started
    RUN_FAILED = "run_failed"
    DISCOVERY_PAUSED = "discovery_paused"  # Review is full, so no search by itself
    ACCOUNT = "account"  # credits running out, access ending
    # To platform staff (``services.staff_alerts``): a vendor key refused or out of credit, a
    # crash in a run, the worker or the server.
    PLATFORM_ALERT = "platform_alert"
    # To a person: the platform staff replied in one of their conversations (0064).
    STAFF_REPLY = "staff_reply"


class AuthTokenPurpose(StrEnum):
    INVITE = "invite"
    RESET = "reset"
    REMOVE_DATA = "remove_data"  # confirms a request to be removed from the lead directory
    SIGN_IN = "sign_in"  # signs an existing person in from their email (never platform staff)


class EngineStop(StrEnum):
    """Who stopped a workspace's engine (its automatic work); none means it runs."""

    WORKSPACE = "workspace"  # a workspace admin; any workspace admin may start it again
    PLATFORM = "platform"  # the platform's staff; only they may start it again


class Track(StrEnum):
    """A job seeker's line of work, which decides role families, matching and who is written
    to. Kept in the profile JSON (``domain.track``), not a column."""

    ENGINEERING = "engineering"
    CORPORATE = "corporate"


class WorkspaceKind(StrEnum):
    """What a workspace is for, fixed when it is made (phase 6j)."""

    SELLER = "seller"  # a company writing to prospective customers (the original product)
    JOB_SEEKER = "job_seeker"  # a person writing to employers about a job


class CandidateSourceKind(StrEnum):
    """Where a job seeker's profile is read from (``candidate_sources``, phase 6j)."""

    RESUME = "resume"  # an uploaded PDF or DOCX
    WEBSITE = "website"  # their own site or portfolio
    LINKEDIN = "linkedin"  # a profile address, or LinkedIn's "Save to PDF" export; never fetched
    GITHUB = "github"  # a public GitHub profile
    DOCUMENT = "document"  # any other paper about the person (never counts toward the two)


class ProofPageState(StrEnum):
    """Where a job seeker's public proof-of-work page is (``proof_pages``, phase 6j)."""

    DRAFT = "draft"  # written and waiting beside the note; nobody but the person can see it
    PUBLISHED = "published"  # public at its address; the person approved the note that links it
    WITHDRAWN = "withdrawn"  # taken down; its address answers 404 for good


class CountryRulesOverride(StrEnum):
    """What the platform's staff set for one workspace's country rules, over the setting for
    every workspace; none means that setting applies."""

    ON = "on"  # the rules apply, unless the workspace switched its own off
    OFF = "off"  # no country rule applies, whatever the workspace chose


class ApiTokenKind(StrEnum):
    """A bearer token for the MCP server: one a person made in Settings, or one a chat app got
    by OAuth (an access token and the refresh token that renews it)."""

    PERSONAL = "personal"
    OAUTH_ACCESS = "oauth_access"
    OAUTH_REFRESH = "oauth_refresh"


class DirectoryStatus(StrEnum):
    """Whether the verified lead directory may serve a fact."""

    VERIFIED = "verified"
    DISPUTED = "disputed"  # someone reported it wrong; not served until reconfirmed
    INVALID = "invalid"  # confirmed wrong; kept so it is not learned again


class EmploymentStatus(StrEnum):
    CURRENT = "current"
    LEFT = "left"
    UNKNOWN = "unknown"


class FlagStatus(StrEnum):
    OPEN = "open"
    CONFIRMED = "confirmed"  # the report was right
    REJECTED = "rejected"  # the report was wrong; the fact is served again


class DirectoryTarget(StrEnum):
    EMAIL = "email"
    PERSON = "person"
    COMPANY = "company"
    PATTERN = "pattern"  # a company's email pattern


class ProfileVersionKind(StrEnum):
    """What an earlier version (``profile_versions``) holds."""

    SENDER_PROFILE = "sender_profile"  # workspaces.sender_profile
    CAMPAIGN = "campaign"  # a campaign's who-we-look-for part (CAMPAIGN_PROFILE_FIELDS)


# Activity taxonomy for cross-workspace admin user activity feed.
class ActivityCategory(StrEnum):
    AUTH = "auth"
    ACCOUNT = "account"
    ONBOARDING = "onboarding"
    DISCOVERY = "discovery"
    REVIEW = "review"
    OUTREACH = "outreach"
    INTEGRATIONS = "integrations"
    MCP = "mcp"
    BILLING = "billing"
    ADMIN = "admin"


# Surface through which a user activity event originated.
class ActivityChannel(StrEnum):
    WEB = "web"
    MCP = "mcp"
    API = "api"
    CLI = "cli"
    WEBHOOK = "webhook"
    SYSTEM = "system"


class ConversationKind(StrEnum):
    """What a conversation between a person and the platform staff is about (0064)."""

    CREDITS = "credits"  # asked for more AI credits
    MORE_TIME = "more_time"  # asked for more access time
    NEW_WORKSPACE = "new_workspace"  # asked for a new workspace (after one was deleted)
    FEEDBACK = "feedback"  # in-app feedback, with its page and context
    QUESTION = "question"  # any other question for the team


class ConversationStatus(StrEnum):
    WAITING = "waiting"  # the person spoke last: staff owe a reply
    ANSWERED = "answered"  # staff spoke last
    DONE = "done"  # closed by staff (answered, or dismissed with a reason)
