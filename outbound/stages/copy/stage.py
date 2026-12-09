"""Stage 6: write touch 1 for the best contact and move the company to ``copy_ready``."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import Any

from outbound.db.repositories.workspaces import MailboxView
from outbound.db.uow import UnitOfWork
from outbound.domain.actors import SYSTEM
from outbound.domain.copy_lint import LintRules, core_of, sentences_of
from outbound.domain.entities import Contact, ContactEmail, LinkedInMessage, Message
from outbound.domain.enums import (
    WORKABLE_CONTACT_STATUSES,
    CompanyStatus,
    HoldReason,
    LeadChargePart,
    LinkedInState,
    MessageState,
    Track,
    WorkspaceKind,
)
from outbound.domain.footer import (
    MissingProfileField,
    default_footer,
    render_footer,
    with_privacy,
)
from outbound.domain.policies import PolicyOutcome, is_sendable
from outbound.domain.profile_lists import PROFILE_STAMP, profile_stamp
from outbound.domain.proof_page import proof_address
from outbound.domain.sender import sender_for
from outbound.domain.track import track_of
from outbound.domain.words import say
from outbound.providers.ports import LlmClient
from outbound.stages.base import StageContext, StageFailure, StageResult
from outbound.stages.copy.graph import CopyInput, CopyOutput, ProofSeed, run_copy
from outbound.stages.policy import policy_decision_for

DEFAULT_MIN_WORDS = 50  # standard §2.2: 50 to 90 words; saved workspace limits are kept
DEFAULT_MAX_WORDS = 90
SEEKER_MIN_WORDS = 50
SEEKER_MAX_WORDS = 125
RECENT_ASKS = 5  # how many of the latest first emails' closing questions the writer must avoid


class CopyStage:
    name = "copy"
    input_status = CompanyStatus.EMAIL_READY
    guard_policy = True
    spends = True
    needs_profile = True  # waits (in the guards) until the sender profile is confirmed

    def __init__(
        self,
        llm: LlmClient,
        *,
        examples: int | None = None,
        public_base_url: str = "",
        critic_llm: LlmClient | None = None,
    ) -> None:
        self._llm = llm
        self._critic = critic_llm  # a corporate note's checks, on the default model
        self._examples = examples
        self._public_base_url = public_base_url  # a job seeker's proof page lives under it

    def handle(self, ctx: StageContext) -> StageResult:
        company = ctx.company
        profile = dict(ctx.workspace.sender_profile)
        safe_only = bool(ctx.workspace.settings.get("safe_to_send_only", True))
        wanted = (
            self._examples
            if self._examples is not None
            else int(ctx.workspace.settings.get("few_shot_examples", 5))
        )
        if not profile.get("reviewed_at"):
            raise StageFailure(
                say(
                    ctx.workspace.kind,
                    "review and save your sender profile first (Settings → Sender profile, or "
                    "`outbound sender-profile review`): its statements are quoted in every email",
                    "review and save your sender profile first (Settings → Profile): its "
                    "statements are quoted in every note",
                )
            )

        def load(uow: UnitOfWork):  # type: ignore[no-untyped-def]
            chosen = _chosen_address(uow, company.id, safe_only)
            decision = (
                policy_decision_for(
                    uow,
                    company,
                    stage=self.name,
                    email_provenance=chosen[1].provenance,
                    recipient_id=chosen[0].id,
                )
                if chosen
                else None
            )
            notes = "\n".join(n.body for n in uow.notes.for_company(company.id))
            if chosen:
                notes = _with_linkedin(notes, uow.linkedin.for_contact(chosen[0].id))
            shots = (
                uow.messages.edited_examples(company.campaign_id, wanted)
                if company.campaign_id and wanted
                else []
            )
            seeker = ctx.workspace.kind is WorkspaceKind.JOB_SEEKER
            token, standing = uow.proof_pages.token_for(company.id) if seeker else (None, False)
            sources = tuple(uow.candidate_sources.all()) if seeker else ()
            asks = _closing_asks(uow.messages.recent_first_touch(RECENT_ASKS))
            return (
                chosen,
                decision,
                notes,
                shots,
                _sending_mailbox(uow, company.campaign_id),
                token,
                standing,
                sources,
                asks,
            )

        chosen, decision, notes, shots, mailbox, token, standing, sources, asks = ctx.read(load)
        # The person signing is the sending mailbox's, where it says; the company is the profile's.
        sender = sender_for(profile, mailbox.sender if mailbox else None)
        kind = ctx.workspace.kind
        # A person's current title may be empty (their profile says so): only a name is needed.
        needed = (
            ("signature_name",)
            if kind is WorkspaceKind.JOB_SEEKER
            else ("signature_name", "signature_title")
        )
        for field_name in needed:
            value = str(sender.get(field_name) or "").strip()
            if not value or value.startswith("["):
                raise StageFailure(f"the sender profile needs {field_name}")
        mailbox_id = mailbox.id if mailbox else None
        if chosen is None or decision is None:
            raise StageFailure("no contact has an address that is safe to send to")
        contact, address = chosen
        if decision.outcome is not PolicyOutcome.ALLOW:  # e.g. the consent is someone else's
            return StageResult(
                CompanyStatus.HELD,
                reason="; ".join(decision.reasons),
                hold_reason=decision.hold_reason or HoldReason.NEEDS_OPERATOR,
                company_updates={"policy_decision": decision.to_json()},
            )

        # The footer is its own setting: on by default. The country's own footer is used when
        # the profile fills it. A gap in it stops the lead only while the country rule is in
        # force; with the rules off or skipped, the default footer (what the profile has, the
        # address optional) is used instead, so a missing address never stops a lead (decision 49).
        footer: str | None = None
        if ctx.workspace.settings.get("footer_enabled", True):
            footer = default_footer(sender, kind)
            # A job seeker's footer is only the opt-out line unless the country rules are in
            # force: a skipped decision still carries the country's template, never print it.
            if decision.footer_template and not (
                kind is WorkspaceKind.JOB_SEEKER and decision.skipped
            ):
                # A person has no company: their own name is the one that writes.
                named = (
                    {**sender, "legal_name": sender.get("legal_name") or sender["signature_name"]}
                    if kind is WorkspaceKind.JOB_SEEKER
                    else sender
                )
                try:
                    footer = render_footer(decision.footer_template, named, address.provenance)
                    if kind is WorkspaceKind.SELLER:
                        footer = with_privacy(footer, sender)
                except MissingProfileField as error:
                    if not decision.skipped:
                        if kind is WorkspaceKind.JOB_SEEKER:
                            raise StageFailure(
                                "this country's required footer needs "
                                + ", ".join(f.replace("_", " ") for f in error.fields)
                                + " in your profile: add it under Settings → Profile"
                            ) from None
                        raise StageFailure(str(error)) from None

        # A job seeker's note links one public page, only under an https address (a secret
        # address must not travel in the clear) and only when no page is already published.
        page_url = (
            proof_address(self._public_base_url, ctx.workspace.slug, token) if token else None
        )
        proof = ProofSeed(token, page_url, sources, reuse=standing) if token and page_url else None
        rules = _rules(ctx.workspace.settings, kind)
        if proof:
            rules = dataclasses.replace(rules, allowed_url=proof.url)
        copy_input = CopyInput(
            sender=sender,
            first_name=contact.first_name or next(iter((contact.full_name or "").split()), "there"),
            title=contact.title or "",
            company_name=company.name or company.domain,
            research=company.research or {},
            answers={k: str(v) for k, v in (company.research_answers or {}).items()},
            notes=notes,
            examples=tuple(
                (m.generated_body, m.final_body) for m in shots if m.final_body is not None
            ),
            footer=footer,
            rules=rules,
            kind=kind,
            proof=proof,
            recent_asks=asks,
        )
        # A lead run again with nothing that shapes the note changed keeps its draft: the writer
        # is not paid twice. A note with a proof page is always written fresh (its page goes
        # with it), and an asked-for rewrite never reuses (``Messages.mark_rewrite_asked``).
        fingerprint = writer_fingerprint(copy_input)
        if proof is None:
            kept = ctx.read(
                lambda uow: uow.messages.reusable_draft(company.id, contact.id, fingerprint)
            )
            if kept is not None:
                return StageResult(
                    CompanyStatus.COPY_READY,
                    reason="draft kept: nothing that shapes it has changed",
                    write=lambda uow: _keep(uow, company.id, contact, address, kept, mailbox_id),
                    charges=(LeadChargePart.REACHED,),
                )
        output = run_copy(self._llm, copy_input, self._critic)
        stamped = {**output.snippets, "fingerprint": fingerprint}
        if kind is WorkspaceKind.JOB_SEEKER and track_of(profile) is Track.CORPORATE:
            # Review flags this note once the profile it was written from changes.
            stamped[PROFILE_STAMP] = profile_stamp(profile)
            stamped["writer_version"] = WRITER_FINGERPRINT_VERSION
        output = dataclasses.replace(output, snippets=stamped)
        if token and not page_url and not standing:  # a note with no https address has no page
            output = dataclasses.replace(
                output, snippets={**output.snippets, "proof_page_reason": "no_https"}
            )
        return StageResult(
            CompanyStatus.COPY_READY,
            reason=_summary(output),
            write=lambda uow: _save(uow, company.id, contact, address, output, mailbox_id),
            charges=(LeadChargePart.REACHED,),  # its first email draft
        )


WRITER_FINGERPRINT_VERSION = "3"  # bump when the writer's prompts change in a way to rewrite for


def _plain(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return sorted(map(str, value))
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    return str(value)


def writer_fingerprint(inp: CopyInput) -> str:
    """A hash of everything that shapes the note (profile, person, research, answers, notes,
    examples, footer, rules). Not the latest closing questions: they change with every send."""
    shaped = dataclasses.replace(inp, recent_asks=())
    text = json.dumps(
        [WRITER_FINGERPRINT_VERSION, dataclasses.asdict(shaped)], default=_plain, sort_keys=True
    )
    return hashlib.sha256(text.encode()).hexdigest()


def _closing_asks(messages: list[Any]) -> tuple[str, ...]:
    """The closing question of each message (as the person sent it, else as written), newest
    first; a message that does not end in a question has none."""
    asks: list[str] = []
    for message in messages:
        sentences = sentences_of(core_of(message.final_body or message.generated_body))
        if sentences and sentences[-1].endswith("?"):
            asks.append(sentences[-1])
    return tuple(asks)


def _with_linkedin(notes: str, message: LinkedInMessage | None) -> str:
    """When the person was already messaged on LinkedIn, the email may say so, not repeat it."""
    if message is None or message.state is not LinkedInState.SENT or message.sent_at is None:
        return notes
    said = (
        f"The sender already messaged this person on LinkedIn on {message.sent_at:%d %B %Y}"
        f" (connection note: {message.note}). Do not repeat that; you may refer to it in one"
        " short clause."
    )
    return f"{notes}\n{said}".strip()


def _rules(settings: dict[str, Any], kind: WorkspaceKind = WorkspaceKind.SELLER) -> LintRules:
    """The default rules with the workspace's first-email length (Settings → Limits)."""
    seeker = kind is WorkspaceKind.JOB_SEEKER  # a note is shorter than a sales email
    low = int(
        settings.get("email_min_words") or (SEEKER_MIN_WORDS if seeker else DEFAULT_MIN_WORDS)
    )
    high = int(
        settings.get("email_max_words") or (SEEKER_MAX_WORDS if seeker else DEFAULT_MAX_WORDS)
    )
    return LintRules.with_length(low, max(low, high), kind)


def _chosen_address(
    uow: UnitOfWork, company_id: str, safe_only: bool
) -> tuple[Contact, ContactEmail] | None:
    for contact in uow.contacts.for_company(company_id):
        if contact.status not in WORKABLE_CONTACT_STATUSES:
            continue
        for address in uow.emails.for_contact(contact.id):
            if address.is_primary and is_sendable(
                address.status,
                verification_skipped=address.verification_skipped,
                safe_to_send_only=safe_only,
            ):
                return contact, address
    return None


def _summary(output: CopyOutput) -> str:
    flag = (
        f", flagged: {', '.join(i.rule for i in output.report.issues)}"
        if output.report.flagged
        else ""
    )
    return f"written in {output.attempts} attempt(s){flag}"


def _sending_mailbox(uow: UnitOfWork, campaign_id: str | None) -> MailboxView | None:
    """The campaign's mailbox if it has one, else the workspace's default (Phase 6c)."""
    if campaign_id:
        campaign = uow.campaigns.get(campaign_id)
        if campaign.mailbox_id:
            return uow.mailboxes.get(campaign.mailbox_id)
    return uow.mailboxes.default()


def _keep(
    uow: UnitOfWork,
    company_id: str,
    contact: Contact,
    address: ContactEmail,
    kept: Message,
    mailbox_id: str | None,
) -> None:
    uow.messages.create(
        company_id=company_id,
        contact_id=contact.id,
        contact_email_id=address.id,
        step=0,
        subject=kept.subject,
        generated_body=kept.generated_body,
        snippets=kept.snippets,
        lint_report=kept.lint_report,
        mailbox_id=mailbox_id,
    )


def _save(
    uow: UnitOfWork,
    company_id: str,
    contact: Contact,
    address: ContactEmail,
    output: CopyOutput,
    mailbox_id: str | None,
) -> None:
    uow.messages.create(
        company_id=company_id,
        contact_id=contact.id,
        contact_email_id=address.id,
        step=0,
        subject=output.subject,
        generated_body=output.body,
        state=MessageState.GENERATED,
        snippets=output.snippets,
        lint_report={**output.report.to_json(), "attempts": output.attempts},
        mailbox_id=mailbox_id,
    )
    if output.proof is not None and output.proof_token:  # the note's page, in the same write
        uow.proof_pages.save_draft(company_id, output.proof_token, output.proof, actor=SYSTEM)
