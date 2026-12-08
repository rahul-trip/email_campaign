"""Provider ports: the only interfaces the stages know about.

Each port is a small ``Protocol`` with one to three methods. Adapters in
``outbound.providers.adapters`` implement them and map vendor JSON into the models below,
so vendor payloads never reach a stage. Swapping a vendor means writing one adapter.

Results carry two audit fields for every call:

* ``raw_status``: the vendor's own label, kept for the waterfall inspector.
* ``billed``: whether the vendor charged for the call, because some vendors do not
  charge for ``unknown`` answers. The cost guard uses it to record the true cost.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from outbound.domain.enums import Track
from outbound.domain.job_boards import BoardRef


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# --------------------------------------------------------------------------- email finding


class PersonQuery(_Model):
    """A known person whose email we want. Names are required; the rest sharpens the match."""

    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    company_name: str | None = None
    linkedin_url: str | None = None


class FinderResult(_Model):
    email: str | None  # None means the vendor looked and found nothing
    provider: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    raw_status: str = ""
    billed: bool = True


class EmailFinder(Protocol):
    name: str

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        """Look up one person's email at ``domain``. Never guesses several addresses."""
        ...


# --------------------------------------------------------------------------- verification


class VerificationStatus(StrEnum):
    VALID = "valid"
    CATCH_ALL = "catch_all"  # the server accepts every address, so the mailbox is unproven
    UNKNOWN = "unknown"
    INVALID = "invalid"


class VerificationResult(_Model):
    email: str
    status: VerificationStatus
    provider: str
    raw_status: str = ""
    billed: bool = True


class EmailVerifier(Protocol):
    name: str

    def verify(self, email: str) -> VerificationResult: ...


# --------------------------------------------------------------------------- catch-all resolution


class ResolutionStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    UNRESOLVED = "unresolved"  # the resolver finished but could not decide


class ResolutionResult(_Model):
    email: str
    status: ResolutionStatus
    provider: str
    raw_status: str = ""
    billed: bool = True


class ResolutionTicket(_Model):
    """Handle for a resolution in progress.

    Real-time resolvers answer at once and set ``result``. Asynchronous ones leave it
    ``None``; the caller stores ``ref`` and calls ``poll`` later.
    """

    ref: str
    email: str
    provider: str
    result: ResolutionResult | None = None


class CatchAllResolver(Protocol):
    name: str

    def submit(self, email: str) -> ResolutionTicket: ...

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        """Return the result, or ``None`` while the vendor is still working."""
        ...


# --------------------------------------------------------------------------- search and extract


class SearchHit(_Model):
    url: str
    title: str = ""
    snippet: str = ""
    score: float | None = None
    published_date: str | None = None  # as the vendor gives it; news searches only


class PageLink(_Model):
    """A link on a page: what it says and where it goes."""

    text: str
    url: str


class PageText(_Model):
    url: str
    text: str
    links: tuple[PageLink, ...] = ()  # only when the page was fetched ``links=True``


class SearchProvider(Protocol):
    name: str

    def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        topic: str = "general",
        days: int | None = None,
    ) -> list[SearchHit]:
        """Web search. ``topic="news"`` searches news sources and dates each hit; ``days`` keeps
        only what was published in the last that many days."""
        ...

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        """Fetch page text. URLs the vendor could not fetch are left out, not raised. With
        ``links``, each page also lists the links on it (``PageText.links``); its text then has
        the link addresses removed, the words kept."""
        ...


# --------------------------------------------------------------------------- legal groups


class GroupMember(_Model):
    """A company in the same legal group as an employer. A register gives no website."""

    name: str
    group: str


class GroupRegistry(Protocol):
    name: str

    def members(self, legal_name: str) -> list[GroupMember]:
        """The other companies of the group that ``legal_name`` belongs to; empty unless the
        name picks out one company."""
        ...


# --------------------------------------------------------------------------- company sources


class SourceQuery(_Model):
    """What discovery asks a company source for, taken from the campaign's brief."""

    keywords: tuple[str, ...] = ()
    segments: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    founded_after: int | None = None
    industry_codes: tuple[str, ...] = ()
    text: str = ""  # a free-text search, for sources that take one
    seed_domains: tuple[str, ...] = ()  # example customers, for lookalike sources
    # Websites already known (leads, earlier candidates): a source leaves them out before it
    # applies its limit, so each run brings companies not seen before.
    exclude_domains: tuple[str, ...] = ()
    # Only companies the source says are hiring (a job seeker's discovery). Left out of the
    # metered request while off, so a seller's cached queries still match.
    hiring_only: bool = False
    # The size classes a job seeker accepts (empty: any). Left out of the metered request
    # while empty, so every earlier request key is unchanged.
    sizes: tuple[str, ...] = ()
    # A job seeker wants remote roles. Left out of the metered request while off.
    remote: bool = False
    # A job seeker's track: which job titles count. Left out of the metered request while
    # engineering.
    track: Track = Track.ENGINEERING


class CompanyMention(_Model):
    """One company a source names, with what it says about it. ``domain`` may be unknown (an
    article that names a company without linking it)."""

    name: str
    domain: str | None = None
    description: str = ""
    tags: tuple[str, ...] = ()
    country: str = ""
    founded: int | None = None
    size: str = ""
    stage: str = ""
    source: str  # the source's name, e.g. "yc_directory"
    source_url: str = ""
    evidence: str = ""  # what the source says about the company, in its words
    # Open roles the source confirmed at the company (a job seeker's; stored role dicts with the
    # title, place, own posting link and the board they were read from).
    roles: tuple[dict[str, Any], ...] = ()


class LeadSource(Protocol):
    name: str

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        """Companies matching the query, best first, at most ``limit``."""
        ...


# --------------------------------------------------------------------------- code host


class CodeRepo(_Model):
    name: str
    description: str = ""
    language: str = ""
    stars: int = 0
    pushed_at: AwareDatetime | None = None
    url: str = ""


class CodeProfile(_Model):
    """A person's public profile on a code host and their most recently pushed own repositories."""

    username: str
    created_at: AwareDatetime | None = None
    public_repos: int = 0
    bio: str = ""
    blog: str = ""
    repos: tuple[CodeRepo, ...] = ()


class CodeHost(Protocol):
    name: str

    def profile(self, username: str) -> CodeProfile | None:
        """The public profile and up to 30 recently pushed non-fork repositories, or ``None``
        when there is no such user."""
        ...


# --------------------------------------------------------------------------- job board


class JobPosting(_Model):
    """One open role as a public job board lists it (title and where, never the posting text)."""

    title: str
    place: str = ""
    remote: str = "unknown"  # "yes", "no" or "unknown"
    team: str = ""
    published: str = ""  # YYYY-MM-DD, or empty
    url: str = ""


class JobBoard(Protocol):
    name: str

    def postings(self, board: BoardRef) -> list[JobPosting]:
        """The board's listed open roles (at most a thousand). A board that does not exist or
        cannot be read is a ``ProviderError``; a board with no open roles is an empty list."""
        ...

    def careers_links(self, url: str) -> list[PageLink]:
        """The links on a company's own careers page (its words and absolute address), read
        once the way a browser does: https, public addresses only, at most two redirects on the
        same site. Used to give a role read off that page its own posting link. A page that
        cannot be read is a ``ProviderError``."""
        ...


# --------------------------------------------------------------------------- language model


class LlmResult(_Model):
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class LlmClient(Protocol):
    name: str
    model: str

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        """One chat completion. ``json_mode`` asks for a JSON object where the vendor allows."""
        ...


# --------------------------------------------------------------------------- company registry


class RegistryEntry(_Model):
    name: str
    number: str
    status: str  # the registry's own word, for example "active" or "dissolved"
    company_type: str  # for example "ltd", "plc", "llp", "private-unlimited"
    address: str = ""


class CompanyRegistry(Protocol):
    name: str

    def search(self, company_name: str, *, max_results: int = 5) -> list[RegistryEntry]:
        """Registered companies whose name matches, best match first. Empty when none do."""
        ...


# --------------------------------------------------------------------------- mailbox


class OutgoingDraft(_Model):
    """An email for the mailbox to hold as a draft. The mailbox supplies the From address."""

    to_address: str = Field(min_length=3)
    subject: str
    body: str
    in_reply_to: str | None = None  # a follow-up threads under the previous touch
    references: str | None = None
    # A fixed Message-ID (with angle brackets) makes saving idempotent: ask ``draft_exists`` first.
    message_id: str | None = None


class SentMessage(_Model):
    rfc_message_id: str
    to_address: str
    subject: str
    sent_at: AwareDatetime
    body: str


class InboundMessage(_Model):
    rfc_message_id: str
    from_address: str
    subject: str
    received_at: AwareDatetime
    body: str
    in_reply_to: str | None = None
    references: str | None = None


class Mailbox(Protocol):
    """One operator mailbox: where drafts are saved and where sent and received mail is read."""

    address: str

    def append_draft(self, draft: OutgoingDraft) -> str:
        """Save a draft and return its ``Message-ID``, which is the handle for ``delete_draft``."""
        ...

    def draft_exists(self, remote_draft_id: str) -> bool: ...

    def delete_draft(self, remote_draft_id: str) -> int:
        """Remove drafts with this Message-ID; returns how many were removed."""
        ...

    def list_sent(self, since: datetime) -> list[SentMessage]: ...

    def list_inbox(self, since: datetime) -> list[InboundMessage]: ...


class AccessTokens(Protocol):
    """A connected mailbox's OAuth access token, kept fresh by whoever stores it (Phase 6c).

    ``current`` gives a token that is valid now, refreshing it first when it is about to run
    out. ``renew`` refreshes at once, for when the provider refused one that looked valid. Both
    raise ``ReconnectNeeded`` when the person must connect the mailbox again.
    """

    def current(self) -> str: ...

    def renew(self) -> str: ...


class OutgoingEmail(_Model):
    """A message the platform itself sends: an invitation, a password reset, a notice."""

    to: str
    subject: str
    text: str
    html: str = ""  # the same message as HTML; blank sends the text alone
    reply_to: str = ""  # a monitored address, when one is set up


class TransactionalEmail(Protocol):
    """The platform's own email (Phase 6b), never a customer's mailbox."""

    def send(self, email: OutgoingEmail) -> None: ...
