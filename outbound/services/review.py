"""Stage 7: a person reads each generated email and approves, edits or rejects it.

Nothing reaches the mailbox without passing through here. An edit is stored next to the text the
engine wrote (``final_body`` beside ``generated_body``) with how far it moved, which is what
later teaches the copywriter. The country footer is legal text, so an edit that removes it is
refused.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from outbound.db.errors import ConcurrencyConflict, NotFound
from outbound.db.uow import UnitOfWork, UnitOfWorkFactory
from outbound.domain.actors import AUTO, OPERATOR
from outbound.domain.copy_lint import LintRules, core_of, lint
from outbound.domain.corporate_note_lint import (
    award_opener_issues,
    current_employer_issues,
    posting_level_issues,
    role_match_issues,
    stock_phrase_issues,
)
from outbound.domain.editing import edit_distance
from outbound.domain.entities import (
    Company,
    Contact,
    ContactEmail,
    Event,
    Message,
    ProofPage,
)
from outbound.domain.enums import (
    CompanyStatus,
    ContactStatus,
    EmailStatus,
    EntityType,
    MessageState,
    ProofPageState,
    Track,
    UsageStep,
    WorkspaceKind,
)
from outbound.domain.footer import split_footer
from outbound.domain.job_roles import roles_for_note
from outbound.domain.policies import CountryRules
from outbound.domain.private_terms import found_in, strings_of
from outbound.domain.profile_lists import (
    employer_issues,
    employer_names,
    for_prompt,
    terms_of,
    without_sensitive,
    written_before_profile_changed,
)
from outbound.domain.proof_edit import (
    Choice,
    ClaimWarning,
    apply_edit,
    choices,
    stored_after_edit,
    stored_restored,
)
from outbound.domain.proof_page import (
    DEAD_LINK_MESSAGE,
    DEAD_LINK_RULE,
    ProofPageContent,
    ProofPageError,
    dead_proof_link,
    proof_address,
)
from outbound.domain.sender_claims import claim_issues
from outbound.domain.track import track_of
from outbound.domain.words import say
from outbound.metering.metered import call_scope
from outbound.providers.ports import LlmClient
from outbound.services.voice import kind_in, say_in
from outbound.stages.copy.graph import Revision, revise_email
from outbound.stages.copy.stage import WRITER_FINGERPRINT_VERSION
from outbound.stages.policy import country_rules


class ReviewError(Exception):
    """The review action cannot be done; the message says why in plain words."""


@dataclass(frozen=True)
class Skip:
    """A check the operator chose to skip that this email relies on."""

    kind: str  # country_policy, email_verification or works_here
    text: str


@dataclass(frozen=True)
class QueueItem:
    message: Message
    company: Company
    contact: Contact
    address: ContactEmail
    skips: tuple[Skip, ...] = ()
    proof_page: ProofPage | None = None  # a job seeker's page for this company, if one exists
    proof_address: str | None = None  # where it is (or will be) public; None without https

    @property
    def flagged(self) -> bool:
        return bool((self.message.lint_report or {}).get("flagged"))


@dataclass(frozen=True)
class HistoryLine:
    at: datetime
    what: str
    actor: str
    detail: str | None


@dataclass(frozen=True)
class ReviewDetail:
    item: QueueItem
    notes: list[str]
    history: list[HistoryLine]


_STATE_WORDS = {
    "generated": "Written",
    "approved": "Approved",
    "rejected": "Rejected",
    "drafted": "Saved as a draft",
    "sent": "Sent",
    "bounced": "Bounced",
    "cancelled": "Cancelled",
}


def _history_line(event: Event, kind: WorkspaceKind | None = None) -> HistoryLine:
    """One line of an email's life, in words: written, edited, approved, drafted, sent."""
    data = event.data
    if event.type == "created":
        what = "Written"
    elif event.type == "status_changed":
        what = _STATE_WORDS.get(str(data.get("to")), str(data.get("to") or "Changed"))
    else:
        what = event.type.replace("_", " ").capitalize()
    detail = data.get("reason") or data.get("detail")
    if event.actor == AUTO and what == "Approved":
        what = say(kind, "Approved automatically (cold lead)", "Approved automatically")
    return HistoryLine(event.created_at, what, event.actor, str(detail) if detail else None)


def footer_of(body: str) -> str | None:
    _, mark, footer = split_footer(body)
    return footer.strip() if mark else None


def flag_texts(message: Message) -> list[str]:
    """What the copy checker said about a draft, one phrase per issue."""
    issues = (message.lint_report or {}).get("issues") or []
    return [str(i.get("message")) for i in issues if i.get("message")] or ["see the flag"]


# Issues a person may not wave through with "Keep": the note is rewritten or edited first.
BLOCKING_RULES = frozenset(
    {
        "reading_level",
        "jargon",
        "weak_opener",
        "sender_claim",
        "current_employer",
        "too_short",
        "proof_link_down",
    }
)


# A seller's blocking rules at review time, applied to an edit (``_edit_problems``): the edit
# must pass them before it is approved. The reading level is judged when the email is written
# and still blocks, as it always has (``BLOCKING_RULES``).
SELLER_BLOCKING_RULES = frozenset({"length", "placeholder", "footer", "banned_phrase"})


def blocking_issues(message: Message, seller: bool = False) -> list[str]:
    issues = (message.lint_report or {}).get("issues") or []
    rules = BLOCKING_RULES | SELLER_BLOCKING_RULES if seller else BLOCKING_RULES
    return [str(i.get("message")) for i in issues if i.get("rule") in rules and i.get("message")]


def _seller_issues(
    message: Message, text: str, settings: Mapping[str, Any]
) -> list[dict[str, str]]:
    """What a seller's email fails at review time, whether the engine or a person wrote it:
    the workspace's length band, placeholders, the footer and banned phrases, all blocking. The
    writer is not told: these are read at review time only."""
    low = int(settings.get("email_min_words") or 50)
    high = int(settings.get("email_max_words") or 90)
    report = lint(
        body=text,
        subject=message.subject,
        step=message.step,
        footer=footer_of(message.generated_body),
        rules=LintRules.with_length(low, max(low, high)),
    )
    found = [
        {"rule": i.rule, "message": i.message}
        for i in report.issues
        if i.rule in SELLER_BLOCKING_RULES
    ]
    return found


def _stale_checked(message: Message, profile: Mapping[str, Any], seeker: bool) -> Message:
    """A corporate seeker's note written before the profile (roles, about, voice) changed is
    flagged, never shown as ready; the person rewrites it. Sellers and engineers: never."""
    if not seeker or not written_before_profile_changed(
        profile, message.snippets, message.created_at
    ):
        return message
    report = dict(message.lint_report or {})
    issues = list(report.get("issues") or [])
    if any(i.get("rule") == "profile_changed" for i in issues):
        return message
    issues.append(
        {
            "rule": "profile_changed",
            "message": "This was written before your profile changed. Rewrite it so it uses"
            " what your profile says now.",
        }
    )
    return dataclasses.replace(message, lint_report={**report, "flagged": True, "issues": issues})


def _link_checked(message: Message, page: ProofPage | None) -> Message:
    """A note that links a proof page which is taken down is flagged, never shown as ready."""
    if page is None or not dead_proof_link(page.state.value, page.token, message.generated_body):
        return message
    return _flag(message, [{"rule": DEAD_LINK_RULE, "message": DEAD_LINK_MESSAGE}])


def _flag(message: Message, found: list[dict[str, str]]) -> Message:
    report = dict(message.lint_report or {})
    have = {(i.get("rule"), i.get("message")) for i in report.get("issues") or []}
    issues = list(report.get("issues") or [])
    issues += [i for i in found if (i["rule"], i["message"]) not in have]
    return dataclasses.replace(message, lint_report={**report, "flagged": True, "issues": issues})


def _corporate_checked(
    message: Message,
    profile: Mapping[str, Any],
    seeker: bool,
    research: Mapping[str, Any] | None,
) -> Message:
    """A corporate seeker's stored note gets the corporate lints again (the stock triad, an
    award opener, "my current employer", the wrong role against the posting), and a note written
    under older writing rules is flagged: both were only checked when a note was written.
    Sellers and engineers: never."""
    if not seeker or track_of(profile) is not Track.CORPORATE:
        return message
    body = core_of(message.generated_body)
    found = [
        *stock_phrase_issues(body),
        *award_opener_issues(body),
        *current_employer_issues(f"{message.subject}\n{body}"),
    ]
    roles = roles_for_note(research) if research else None
    found += role_match_issues(body, roles)
    given = " ".join(str(r) for r in profile.get("roles_sought") or [])
    given += f" {profile.get('signature_title') or ''}"
    found += posting_level_issues(f"{message.subject}\n{body}", roles, given)
    issues = [{"rule": i.rule, "message": i.message} for i in found]
    if (message.snippets or {}).get("writer_version") != WRITER_FINGERPRINT_VERSION:
        issues.append({"rule": "writer_old", "message": OLD_RULES_REASON})
    return _flag(message, issues) if issues else message


OLD_RULES_REASON = "Written under older writing rules. Rewrite this note."


def _checked(
    message: Message, workspace: Any, research: Mapping[str, Any] | None = None
) -> Message:
    profile = workspace.sender_profile if workspace else {}
    seeker = bool(workspace) and workspace.kind is WorkspaceKind.JOB_SEEKER
    checked = _stale_checked(_privacy_checked(message, profile), profile, seeker)
    return _corporate_checked(checked, profile, seeker, research)


def _privacy_checked(message: Message, profile: Mapping[str, Any]) -> Message:
    """A draft written before the person's privacy settings changed may still say what they now
    keep private, or name an employer of theirs: it is flagged, never shown as ready. Only a
    profile with private terms or (corporate seeker) employers is affected."""
    text = f"{message.subject}\n{message.generated_body}"
    named = [*found_in(text, terms_of(profile)), *employer_issues(text, employer_names(profile))]
    if not named:
        return message
    report = dict(message.lint_report or {})
    issues = list(report.get("issues") or [])
    issues.append(
        {
            "rule": "privacy_changed",
            "message": f"This was written before you asked to keep \u201c{named[0]}\u201d out."
            " Rewrite it, or edit that out, before approving.",
        }
    )
    return dataclasses.replace(message, lint_report={**report, "flagged": True, "issues": issues})


def _refuse_private(uow: UnitOfWork, content: Mapping[str, Any]) -> None:
    """A page that says one of the person's private terms is not published."""
    workspace = uow.workspace()
    terms = terms_of(workspace.sender_profile) if workspace else []
    shown = ProofPageContent.from_json(content).to_json()
    if found := found_in("\n".join(strings_of(shown)), terms):
        raise ProofPageError(
            f"This page still says \u201c{found[0]}\u201d, which you asked to keep private. "
            "Change it on the page, then try again. Nothing was published.",
            "private_term",
        )


class ReviewService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        workspace_id: str,
        writer: LlmClient | None = None,
        *,
        actor: str = OPERATOR,
        public_base_url: str = "",
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        self._writer = writer  # the metered writer model, for revisions the operator asks for
        self._actor = actor
        self._base_url = public_base_url  # where a job seeker's proof pages are public

    def queue(self, limit: int = 100, *, best_first: bool = False) -> list[QueueItem]:
        """The emails waiting for review: oldest first, or the best-fitting lead's first.

        Everything the items need is read in a fixed number of queries (the emails, then their
        leads, people and addresses together), not a few for each email: the database is a
        network away, and a long queue used to take ten seconds to open."""
        with self._uow(self._workspace_id) as uow:
            messages = uow.messages.in_state(MessageState.GENERATED, limit, best_first=best_first)
            workspace = uow.workspace()
            companies = uow.companies.get_many({m.company_id for m in messages})
            messages = [
                _checked(m, workspace, getattr(companies.get(m.company_id), "research", None))
                for m in messages
            ]
            contacts = uow.contacts.get_many({m.contact_id for m in messages})
            addresses = uow.emails.get_many({m.contact_email_id for m in messages})
            rules = country_rules(uow)
            confirmed = _confirmed_by_hand(uow, list(contacts))
            pages = uow.proof_pages.for_companies(set(companies))
            slug = self._slug(uow) if pages else ""
            try:
                return [
                    QueueItem(
                        m,
                        companies[m.company_id],
                        contacts[m.contact_id],
                        addresses[m.contact_email_id],
                        _skips(
                            companies[m.company_id],
                            addresses[m.contact_email_id],
                            rules=rules,
                            confirmed=m.contact_id in confirmed,
                        ),
                        pages.get(m.company_id),
                        self._address(slug, pages.get(m.company_id)),
                    )
                    for m in messages
                ]
            except KeyError as missing:  # a row the message points at is gone
                raise NotFound(f"waiting email refers to a missing row {missing}") from None

    def rewriting(self) -> list[QueueItem]:
        """The notes a person sent back to be written again whose new draft has not come yet,
        each shown with its earlier text. Review keeps them on screen as "Rewriting" across a
        reload; once the new draft (or the earlier note, restored) is waiting, it leaves here."""
        with self._uow(self._workspace_id) as uow:
            return [self._item(uow, m) for m in uow.messages.rewrites_waiting()]

    def resolve(self, ref: str) -> str:
        """A full message id, or a unique start of one, from what the operator typed."""
        with self._uow(self._workspace_id) as uow:
            matches = [
                m.id
                for state in (MessageState.GENERATED, MessageState.APPROVED)
                for m in uow.messages.in_state(state, 500)
                if m.id.startswith(ref)
            ]
        if len(matches) != 1:
            raise ReviewError(
                f"{ref!r} matches {len(matches)} messages waiting for review; use more characters"
                if matches
                else f"no message waiting for review starts with {ref!r}"
            )
        return matches[0]

    def show(self, message_id: str) -> ReviewDetail:
        with self._uow(self._workspace_id) as uow:
            item = self._item(uow, self._message(uow, message_id))
            notes = [n.body for n in uow.notes.for_company(item.company.id)]
            history = [
                _history_line(e, kind_in(uow))
                for e in uow.events.for_entity(EntityType.MESSAGE, message_id)
            ]
        return ReviewDetail(item, notes, history)

    def approve(
        self,
        message_id: str,
        *,
        edited_body: str | None = None,
        expected_version: int | None = None,
        acknowledge_skips: bool = False,
        acknowledge_flag: bool = False,
        actor: str | None = None,
    ) -> Message:
        """Approve an email. One that relies on a check you skipped (the country rule, the
        email check, or that the person works there) needs ``acknowledge_skips``: approval is
        where you confirm it, and what you confirmed is recorded. One the copy checker flagged
        needs ``acknowledge_flag`` (read what it says first), unless you edit the text yourself,
        which is reading it; the engine's own automatic approval never approves a flagged one."""
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            message = self._pending(uow, message_id)
            if expected_version is not None and message.row_version != expected_version:
                raise ConcurrencyConflict("the message changed since you opened it")
            item = self._item(uow, message)
            if item.company.archived_at is not None:
                raise ReviewError(
                    say_in(
                        uow,
                        "This lead is archived: restore it before approving.",
                        "This company is archived: restore it before approving.",
                    )
                )
            if item.address.email and uow.suppressions.blocks(item.address.email):
                raise ReviewError("that address or its domain is now on the do-not-contact list")
            if item.skips and not acknowledge_skips:
                raise ReviewError(
                    say_in(
                        uow,
                        "This email relies on checks you skipped: ",
                        "This note relies on checks you skipped: ",
                    )
                    + "; ".join(s.text for s in item.skips)
                    + ". Confirm that you know before approving."
                )
            fields: dict[str, object] = {}
            edited = edited_body.strip() if edited_body is not None else None
            changed = edited is not None and edited != message.generated_body.strip()
            page = item.proof_page
            if page is not None and dead_proof_link(
                page.state.value,
                page.token,
                edited if changed and edited else message.generated_body,
            ):
                raise ReviewError(DEAD_LINK_MESSAGE)
            if item.flagged and not (acknowledge_flag or changed):
                raise ReviewError(
                    say_in(
                        uow, "The checker flagged this email: ", "The checker flagged this note: "
                    )
                    + "; ".join(flag_texts(item.message))
                    + ". Read it, then confirm you know before approving (or edit it)."
                )
            if item.flagged and not changed and blocking_issues(item.message, self._is_seller(uow)):
                raise ReviewError(
                    say_in(
                        uow,
                        "The checker found a problem that cannot be kept as written: ",
                        "The checker found a problem that cannot be kept as written: ",
                    )
                    + "; ".join(blocking_issues(item.message, self._is_seller(uow)))
                    + ". Rewrite it, or edit the text, then approve."
                )
            if edited is not None and changed:
                problems = self._edit_problems(uow, message, edited)
                if problems:
                    raise ReviewError(
                        "Your edit still fails a check: "
                        + "; ".join(problems)
                        + ". Change that, then approve."
                    )
                self._check_footer(message, edited)
                fields = {
                    "final_body": edited,
                    "edit_distance": edit_distance(message.generated_body, edited),
                }
            approved = uow.messages.transition(
                message.id,
                MessageState.APPROVED,
                expected_version=message.row_version,
                actor=actor,
                set_fields=fields,
            )
            if fields:
                uow.events.append(
                    EntityType.MESSAGE,
                    message.id,
                    "edited",
                    actor,
                    {"edit_distance": fields["edit_distance"]},
                )
            if item.flagged and not changed:
                uow.events.append(
                    EntityType.MESSAGE,
                    message.id,
                    "approved_with_flag",
                    actor,
                    {
                        "rules": [
                            i.get("rule") for i in (message.lint_report or {}).get("issues", [])
                        ]
                    },
                )
            if item.skips:
                uow.events.append(
                    EntityType.MESSAGE,
                    message.id,
                    "approved_with_skips",
                    actor,
                    {"skips": [s.kind for s in item.skips]},
                )
            self._move_company(uow, message.company_id, CompanyStatus.APPROVED, actor, "approved")
            self._publish_page(uow, message, edited if changed and edited else None, actor)
            uow.commit()
            return approved

    def check_text(self, message_id: str, text: str) -> list[str]:
        """What a person's edited text still fails, in plain words: a job seeker's note rules,
        a seller's blocking rules. Nothing is saved: saving their words is never refused, only
        approving them."""
        with self._uow(self._workspace_id) as uow:
            return self._edit_problems(uow, self._pending(uow, message_id), text.strip())

    @staticmethod
    def _edit_problems(uow: UnitOfWork, message: Message, edited: str) -> list[str]:
        workspace = uow.workspace()
        if workspace is not None and workspace.kind is WorkspaceKind.SELLER:
            return [i["message"] for i in _seller_issues(message, edited, workspace.settings)]
        if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
            return []
        profile = workspace.sender_profile
        settings = workspace.settings
        low = int(settings.get("email_min_words") or 50)
        high = int(settings.get("email_max_words") or 125)
        report = lint(
            body=edited,
            subject=message.subject,
            step=0,
            footer=footer_of(message.generated_body),
            rules=LintRules.with_length(low, max(low, high), WorkspaceKind.JOB_SEEKER),
        )
        found = [i.message for i in report.issues if i.rule in BLOCKING_RULES]
        found += claim_issues(edited, profile)
        found += [
            f"it names \u201c{named}\u201d, which you keep private"
            for named in (
                *found_in(edited, terms_of(profile)),
                *employer_issues(edited, employer_names(profile)),
            )
        ]
        return found

    def revise(
        self,
        message_id: str,
        instructions: str,
        *,
        current: str | None = None,
        actor: str | None = None,
    ) -> Revision:
        """Rewrite an email waiting for review the way the operator asks (tone, length, facts).

        ``current`` is the text in the editor, with any edits already made; without it the
        engine's text is revised. Nothing is saved: the result goes back into the editor, and
        approving it stores it as the operator's version (so it teaches the writer like an edit).
        The request is kept in the message's history.
        """
        actor = actor or self._actor
        ask_for = " ".join(instructions.split())
        if not ask_for:
            raise ReviewError("say what to change: the tone, the length, something to add...")
        if self._writer is None:
            raise ReviewError("no writer model is configured (LLM_MODEL or LLM_COPY_MODEL)")
        with self._uow(self._workspace_id) as uow:
            message = self._pending(uow, message_id)
            company = uow.companies.get(message.company_id)
            workspace = uow.workspace()
            sender = dict(workspace.sender_profile) if workspace else {}
            settings = dict(workspace.settings) if workspace else {}
            kind = workspace.kind if workspace else WorkspaceKind.SELLER
            page = uow.proof_pages.get(message.company_id)
            page_url = self._address(workspace.slug if workspace else "", page)
        # A lead with a draft has paid its price: asking for changes is included (ADR 0045).
        seeker = kind is WorkspaceKind.JOB_SEEKER  # a note is shorter than a sales email
        low = int(settings.get("email_min_words") or 50)
        high = int(settings.get("email_max_words") or (125 if seeker else 90))
        with call_scope(company_id=message.company_id, contact_id=message.contact_id):
            revision = revise_email(
                self._writer,
                email=(current or message.generated_body).strip(),
                instructions=instructions.strip(),
                sender=sender,
                research=company.research or {},
                subject=message.subject,
                rules=dataclasses.replace(
                    LintRules.with_length(low, max(low, high), kind), allowed_url=page_url
                ),
                kind=kind,
                keep_line=page_url
                if page and page.token in (current or message.generated_body)
                else None,
            )
        footer = footer_of(message.generated_body)
        if footer and footer not in revision.body:  # code puts it back, but never trust that
            raise ReviewError("the revision lost the required footer; try again")
        with self._uow(self._workspace_id) as uow:
            uow.events.append(
                EntityType.MESSAGE, message.id, "revision_asked", actor, {"instructions": ask_for}
            )
            uow.usage.charge(UsageStep.REWRITE, message.company_id)
            uow.commit()
        return revision

    def rewrite(self, message_id: str, *, actor: str | None = None) -> Company:
        """Throw a waiting draft away and have the copy step write it again, now, under the
        profile's current rules (what is kept private, the roles wanted). The person and address
        stay; nothing is researched or searched again. The new draft replaces the old flag."""
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            message = self._pending(uow, message_id)
            company = uow.companies.get(message.company_id)
            if company.status is not CompanyStatus.COPY_READY:
                raise ReviewError(f"the company is {company.status.value}, not copy_ready")
            uow.usage.charge(UsageStep.REWRITE, message.company_id)
            uow.messages.transition(
                message.id,
                MessageState.CANCELLED,
                expected_version=message.row_version,
                actor=actor,
            )
            uow.messages.mark_rewrite_asked(message.id)
            uow.events.append(EntityType.MESSAGE, message.id, "rewrite_asked", actor, {})
            updated = uow.companies.transition(
                company.id,
                CompanyStatus.EMAIL_READY,
                expected_version=company.row_version,
                actor=actor,
                reason="rewrite",
                next_action_at=None,
            )
            uow.commit()
            return updated

    def reject(self, message_id: str, reason: str, *, actor: str | None = None) -> Message:
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            if not reason.strip():
                raise ReviewError(
                    say_in(
                        uow,
                        "say why it is rejected: the reason is kept with the lead",
                        "say why it is rejected: the reason is kept with the company",
                    )
                )
            message = self._pending(uow, message_id)
            rejected = uow.messages.transition(
                message.id,
                MessageState.REJECTED,
                expected_version=message.row_version,
                actor=actor,
            )
            uow.events.append(
                EntityType.MESSAGE, message.id, "rejected", actor, {"reason": reason.strip()}
            )
            self._move_company(
                uow, message.company_id, CompanyStatus.REJECTED, actor, reason.strip()
            )
            uow.commit()
            return rejected

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _slug(uow: UnitOfWork) -> str:
        workspace = uow.workspace()
        return workspace.slug if workspace else ""

    def _address(self, slug: str, page: ProofPage | None) -> str | None:
        return proof_address(self._base_url, slug, page.token) if page and slug else None

    @staticmethod
    def _publish_page(
        uow: UnitOfWork, message: Message, edited_body: str | None, actor: str
    ) -> None:
        """Approving the note publishes its page, in the same transaction, when the note still
        carries the page's address. A person who took the address out of the note is not sharing
        the page: approving then withdraws it instead."""
        page = uow.proof_pages.get(message.company_id)
        if page is None or page.state is not ProofPageState.DRAFT:
            return
        body = edited_body if edited_body is not None else message.generated_body
        if page.token in body:
            _refuse_private(uow, page.content)
            uow.proof_pages.publish(message.company_id, actor=actor)
        else:
            uow.proof_pages.withdraw(
                message.company_id, actor=actor, reason="the link was taken out of the note"
            )

    # ------------------------------------------------------------------ the proof page

    def edit_page(
        self,
        message_id: str,
        edit: Mapping[str, Any],
        *,
        restore: bool = False,
        expected_version: int | None = None,
        actor: str | None = None,
    ) -> tuple[QueueItem, list[ClaimWarning]]:
        """The person's edit of the page beside a note waiting for review (see
        ``edit_company_page``). 409 once the note is decided."""
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            message = self._pending(uow, message_id)
            if uow.proof_pages.get(message.company_id) is None:
                raise ReviewError("this note has no page waiting to be edited")
            warnings = self._edit_page(
                uow, message.company_id, edit, restore, expected_version, actor
            )
            item = self._item(uow, message)
            uow.commit()
            return item, warnings

    def edit_company_page(
        self,
        company_id: str,
        edit: Mapping[str, Any],
        *,
        restore: bool = False,
        expected_version: int | None = None,
        actor: str | None = None,
    ) -> tuple[ProofPage, str | None, list[ClaimWarning]]:
        """The person's edit of one company's page, in any state: a published page changes at
        once, a withdrawn page is edited but stays down. Only this company's page changes; nothing
        goes back to the profile. ``edit`` holds the parts to replace (``domain.proof_edit``);
        ``restore`` brings the engine's version back instead."""
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            uow.companies.get(company_id)  # NotFound for another workspace's lead
            if uow.proof_pages.get(company_id) is None:
                raise NotFound(f"no proof page for company {company_id}")
            warnings = self._edit_page(uow, company_id, edit, restore, expected_version, actor)
            page = uow.proof_pages.get(company_id)
            if page is None:
                raise ReviewError("this company has no page")
            address = self._address(self._slug(uow), page)
            uow.commit()
            return page, address, warnings

    def _edit_page(
        self,
        uow: UnitOfWork,
        company_id: str,
        edit: Mapping[str, Any],
        restore: bool,
        expected_version: int | None,
        actor: str,
    ) -> list[ClaimWarning]:
        page = uow.proof_pages.get(company_id)
        if page is None:
            raise ReviewError("this note has no page waiting to be edited")
        if restore:
            stored = stored_restored(page.content)
            if stored is None:
                raise ProofPageError("There is no earlier version to go back to.", "restore")
            warnings: list[ClaimWarning] = []
            parts: tuple[str, ...] = ("restored",)
        else:
            workspace = uow.workspace()
            profile = dict(workspace.sender_profile) if workspace else {}
            current = ProofPageContent.from_json(page.content)
            content, warnings = apply_edit(
                current, edit, without_sensitive(profile)
            )  # ProofPageError: 422
            parts = tuple(p for p in content.edited if p not in current.edited) or content.edited
            stored = stored_after_edit(page.content, content)
        if page.state is ProofPageState.PUBLISHED:  # a published page changes at once
            _refuse_private(uow, stored)
        if (
            uow.proof_pages.edit(
                company_id, stored, expected_version=expected_version, actor=actor, parts=parts
            )
            is None
        ):
            raise ReviewError("this note has no page waiting to be edited")
        return warnings

    def proof_choices(self, company_id: str) -> list[Choice]:
        """The profile's confirmed achievements a person may add to this company's page."""
        with self._uow(self._workspace_id) as uow:
            uow.companies.get(company_id)
            workspace = uow.workspace()
            return choices(for_prompt(workspace.sender_profile) if workspace else {})

    def proof_page(self, company_id: str) -> tuple[ProofPage | None, str | None]:
        """A company's page and its address (None without a page, or without https)."""
        with self._uow(self._workspace_id) as uow:
            uow.companies.get(company_id)  # NotFound for another workspace's lead
            page = uow.proof_pages.get(company_id)
            return page, self._address(self._slug(uow), page) if page else None

    def withdraw_page(
        self, company_id: str, *, actor: str | None = None
    ) -> tuple[ProofPage | None, str | None]:
        """Take a company's page down at any time. Its address answers 404 from now on."""
        actor = actor or self._actor
        with self._uow(self._workspace_id) as uow:
            uow.companies.get(company_id)
            if not uow.proof_pages.withdraw(
                company_id, actor=actor, reason="withdrawn by the person"
            ):
                page = uow.proof_pages.get(company_id)
                if page is None:
                    raise ReviewError(
                        say_in(uow, "this lead has no page", "this company has no page")
                    )
            uow.commit()
        return self.proof_page(company_id)

    @staticmethod
    def _message(uow: UnitOfWork, message_id: str) -> Message:
        try:
            return uow.messages.get(message_id)
        except NotFound:
            raise ReviewError(f"there is no message {message_id!r}") from None

    def _pending(self, uow: UnitOfWork, message_id: str) -> Message:
        message = self._message(uow, message_id)
        if message.state is not MessageState.GENERATED:
            raise ReviewError(
                say_in(
                    uow,
                    f"the message is {message.state.value}, not waiting for review",
                    f"the note is {message.state.value}, not waiting for review",
                )
            )
        return message

    @staticmethod
    def _is_seller(uow: UnitOfWork) -> bool:
        workspace = uow.workspace()
        return workspace is not None and workspace.kind is WorkspaceKind.SELLER

    @staticmethod
    def _check_footer(message: Message, edited: str) -> None:
        footer = footer_of(message.generated_body)
        if footer and footer not in edited:
            raise ReviewError(
                "the edit removes the required footer: keep the text after the '--' line"
            )

    @staticmethod
    def _move_company(
        uow: UnitOfWork, company_id: str, to: CompanyStatus, actor: str, reason: str
    ) -> None:
        company = uow.companies.get(company_id)
        if company.status is not CompanyStatus.COPY_READY:
            raise ReviewError(f"the company is {company.status.value}, not copy_ready")
        try:
            uow.companies.transition(
                company_id, to, expected_version=company.row_version, actor=actor, reason=reason
            )
        except ConcurrencyConflict:
            raise ReviewError(
                say_in(
                    uow,
                    "the lead changed while you were reviewing it; try again",
                    "the company changed while you were reviewing it; try again",
                )
            ) from None

    def _item(self, uow: UnitOfWork, message: Message) -> QueueItem:
        workspace = uow.workspace()
        company = uow.companies.get(message.company_id)
        message = _checked(message, workspace, company.research)
        contact = uow.contacts.get(message.contact_id)
        address = uow.emails.get(message.contact_email_id)
        skips = _skips(
            company,
            address,
            rules=country_rules(uow),
            confirmed=contact.id in _confirmed_by_hand(uow, [contact.id]),
        )
        page = uow.proof_pages.get(message.company_id)
        message = _link_checked(message, page)
        return QueueItem(
            message,
            company,
            contact,
            address,
            skips,
            page,
            self._address(self._slug(uow), page) if page else None,
        )


def _confirmed_by_hand(uow: UnitOfWork, contact_ids: list[str]) -> set[str]:
    """Which of these people the operator confirmed after a search could not place them here."""
    events = uow.events.for_entities([(EntityType.CONTACT, i) for i in contact_ids])
    return {
        e.entity_id
        for e in events
        if e.type == "status_changed"
        and e.data.get("from") in (ContactStatus.UNCONFIRMED.value, ContactStatus.NOT_HERE.value)
        and e.data.get("to") == ContactStatus.CANDIDATE.value
    }


def _skips(
    company: Company, address: ContactEmail, *, rules: CountryRules, confirmed: bool
) -> tuple[Skip, ...]:
    """The checks the operator skipped that an email to this address relies on."""
    skips: list[Skip] = []
    if rules is CountryRules.OFF_BY_PLATFORM:
        pass  # no rule applies and nobody here skipped one: nothing to acknowledge
    elif rules is CountryRules.OFF_BY_WORKSPACE:
        skips.append(Skip("country_policy", "country rules are switched off for this workspace"))
    elif company.policy_skip_from:
        skips.append(
            Skip(
                "country_policy",
                f"the country rule is skipped for this lead from the"
                f" {company.policy_skip_from.value} step",
            )
        )
    if address.verification_skipped:
        said = (
            "it was not checked"
            if address.status is EmailStatus.UNVERIFIED
            else f"the check said {address.status.value.replace('_', ' ')}"
        )
        skips.append(Skip("email_verification", f"the address is used without proof ({said})"))
    if confirmed:
        skips.append(
            Skip("works_here", "a search could not place this person here; you confirmed it")
        )
    return tuple(skips)
