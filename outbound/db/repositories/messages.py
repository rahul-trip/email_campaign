"""Messages: one row per touch, with the text we wrote and the text that was actually sent."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, func, select

from outbound.db.models import CompanyRow, InboundMessageRow, MessageRow
from outbound.db.repositories.base import ScopedRepository, snapshot
from outbound.db.repositories.proof_pages import ProofPageRepository
from outbound.db.types import utcnow
from outbound.domain.actors import SYSTEM
from outbound.domain.entities import Message
from outbound.domain.enums import CompanyStatus, EntityType, InboundCategory, MessageState
from outbound.domain.qualification import HOT_ABOVE
from outbound.domain.state_machines import MESSAGE

REWRITE_UNFINISHED = "rewrite_unfinished"
REWRITE_UNFINISHED_TEXT = "The rewrite did not finish; your earlier note is kept"

# Columns a transition may set alongside the new state.
TRANSITION_FIELDS = frozenset(
    {
        "remote_draft_id",
        "rfc_message_id",
        "in_reply_to",
        "sent_at",
        "scheduled_for",
        "final_body",
        "edit_distance",
        "mailbox_id",
    }
)


class MessageRepository(ScopedRepository):
    def create(
        self,
        *,
        company_id: str,
        contact_id: str,
        contact_email_id: str,
        step: int,
        subject: str,
        generated_body: str,
        state: MessageState = MessageState.GENERATED,
        snippets: dict[str, Any] | None = None,
        lint_report: dict[str, Any] | None = None,
        mailbox_id: str | None = None,
        in_reply_to: str | None = None,
        actor: str = SYSTEM,
    ) -> Message:
        row = MessageRow(
            workspace_id=self._workspace_id,
            company_id=company_id,
            contact_id=contact_id,
            contact_email_id=contact_email_id,
            step=step,
            subject=subject,
            generated_body=generated_body,
            state=state,
            snippets=snippets,
            lint_report=lint_report,
            mailbox_id=mailbox_id,
            in_reply_to=in_reply_to,
        )
        self._session.add(row)
        self._session.flush()
        self._events.append(
            EntityType.MESSAGE, row.id, "created", actor, {"step": step, "state": state.value}
        )
        return snapshot(row, Message)

    def get(self, message_id: str) -> Message:
        return snapshot(self._row(MessageRow, message_id), Message)

    def for_company(self, company_id: str) -> list[Message]:
        stmt = (
            select(MessageRow)
            .where(
                MessageRow.workspace_id == self._workspace_id, MessageRow.company_id == company_id
            )
            .order_by(MessageRow.step, MessageRow.id)
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def for_contact(self, contact_id: str) -> list[Message]:
        stmt = (
            select(MessageRow)
            .where(
                MessageRow.workspace_id == self._workspace_id, MessageRow.contact_id == contact_id
            )
            .order_by(MessageRow.step, MessageRow.id)
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def _lead_not_archived(self) -> ColumnElement[bool]:
        """For queues and counts: a message of an archived lead is not waiting for anyone."""
        return MessageRow.company_id.not_in(
            select(CompanyRow.id).where(
                CompanyRow.workspace_id == self._workspace_id,
                CompanyRow.archived_at.is_not(None),
            )
        )

    def count_in_state(self, state: MessageState) -> int:
        """Messages in a state, those of archived leads left out."""
        stmt = (
            select(func.count())
            .select_from(MessageRow)
            .where(
                MessageRow.workspace_id == self._workspace_id,
                MessageRow.state == state,
                self._lead_not_archived(),
            )
        )
        return int(self._session.scalar(stmt) or 0)

    def drafted_in_mailbox(self, limit: int) -> list[Message]:
        """Drafts the engine saved in a mailbox, newest first. Messages imported from the old
        workbook are 'drafted' too but have no mailbox draft, and can never match a sent mail."""
        stmt = (
            select(MessageRow)
            .where(
                MessageRow.workspace_id == self._workspace_id,
                MessageRow.state == MessageState.DRAFTED,
                MessageRow.remote_draft_id.is_not(None),
            )
            .order_by(MessageRow.updated_at.desc(), MessageRow.id.desc())
            .limit(limit)
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def by_rfc_id(self, rfc_message_id: str) -> Message | None:
        """The message we sent (or drafted) under this Message-ID, if any."""
        stmt = select(MessageRow).where(
            MessageRow.workspace_id == self._workspace_id,
            MessageRow.rfc_message_id == rfc_message_id,
        )
        row = self._session.scalars(stmt).first()
        return snapshot(row, Message) if row else None

    def sent_to(self, contact_email_id: str) -> list[Message]:
        """Messages that went out to this address, newest first."""
        stmt = (
            select(MessageRow)
            .where(
                MessageRow.workspace_id == self._workspace_id,
                MessageRow.contact_email_id == contact_email_id,
                MessageRow.state == MessageState.SENT,
            )
            .order_by(MessageRow.sent_at.desc())
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def rfc_id_taken(self, rfc_message_id: str) -> bool:
        stmt = select(MessageRow.id).where(
            MessageRow.workspace_id == self._workspace_id,
            MessageRow.rfc_message_id == rfc_message_id,
        )
        return self._session.scalars(stmt).first() is not None

    def recent_first_touch(self, limit: int) -> list[Message]:
        """The workspace's latest first emails, newest first (their closing asks are not reused)."""
        stmt = (
            select(MessageRow)
            .where(MessageRow.workspace_id == self._workspace_id, MessageRow.step == 0)
            .order_by(MessageRow.created_at.desc(), MessageRow.id.desc())
            .limit(limit)
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def edited_examples(self, campaign_id: str, limit: int) -> list[Message]:
        """The most recent emails in a campaign that the operator changed before sending."""
        stmt = (
            select(MessageRow)
            .join(
                CompanyRow,
                (CompanyRow.id == MessageRow.company_id)
                & (CompanyRow.workspace_id == MessageRow.workspace_id),
            )
            .where(
                MessageRow.workspace_id == self._workspace_id,
                CompanyRow.campaign_id == campaign_id,
                MessageRow.final_body.is_not(None),
                MessageRow.edit_distance > 0,
            )
            .order_by(MessageRow.updated_at.desc(), MessageRow.id.desc())
            .limit(limit)
        )
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def in_state(
        self, state: MessageState, limit: int = 100, *, best_first: bool = False
    ) -> list[Message]:
        """Messages in a state, oldest first; or, with ``best_first``, the best-fitting lead's
        first (hot leads are the top of that), the oldest first among equals. A lead with no
        score comes last. Messages of archived leads are left out."""
        stmt = select(MessageRow).where(
            MessageRow.workspace_id == self._workspace_id,
            MessageRow.state == state,
            self._lead_not_archived(),
        )
        if best_first:
            stmt = stmt.join(
                CompanyRow,
                and_(
                    CompanyRow.id == MessageRow.company_id,
                    CompanyRow.workspace_id == self._workspace_id,
                ),
            ).order_by(CompanyRow.fit_score.desc().nulls_last(), MessageRow.created_at.desc())
        else:
            stmt = stmt.order_by(MessageRow.created_at)
        stmt = stmt.order_by(MessageRow.id).limit(limit)
        return [snapshot(row, Message) for row in self._session.scalars(stmt)]

    def count_waiting_hot(self) -> int:
        """Emails waiting for review whose lead scores above 75."""
        stmt = (
            select(func.count())
            .select_from(MessageRow)
            .join(
                CompanyRow,
                and_(
                    CompanyRow.id == MessageRow.company_id,
                    CompanyRow.workspace_id == self._workspace_id,
                ),
            )
            .where(
                MessageRow.workspace_id == self._workspace_id,
                MessageRow.state == MessageState.GENERATED,
                CompanyRow.fit_score > HOT_ABOVE,
                CompanyRow.archived_at.is_(None),
            )
        )
        return int(self._session.scalar(stmt) or 0)

    def mark_rewrite_asked(self, message_id: str) -> None:
        """A person asked for this draft to be written again: it is never reused."""
        row = self._row(MessageRow, message_id)
        row.snippets = {
            **(row.snippets or {}),
            "rewrite_asked": True,
            "rewrite_asked_at": utcnow().isoformat(),
        }
        self._flush()

    def rewrite_pending(self, company_id: str) -> Message | None:
        """The draft a person asked to have written again, when no newer draft has come since:
        the earlier note, kept while the new one is written."""
        later = [m for m in self.for_company(company_id) if m.step == 0]
        if not later:
            return None
        last = later[-1]
        snippets = last.snippets or {}
        if last.state is MessageState.CANCELLED and snippets.get("rewrite_asked"):
            return last
        return None

    def rewrites_waiting(self, limit: int = 50) -> list[Message]:
        """The earlier note of every lead whose rewrite is still being written: the lead is back
        at ``email_ready`` and no newer draft has come. Review keeps them on screen as
        "Rewriting", so a reload does not lose them."""
        stmt = (
            select(CompanyRow.id)
            .where(
                CompanyRow.workspace_id == self._workspace_id,
                CompanyRow.status == CompanyStatus.EMAIL_READY,
                CompanyRow.archived_at.is_(None),
            )
            .order_by(CompanyRow.updated_at, CompanyRow.id)
            .limit(limit)
        )
        return [m for cid in self._session.scalars(stmt) if (m := self.rewrite_pending(cid))]

    def restore_rewritten(
        self, company_id: str, *, older_than: datetime | None = None, actor: str = SYSTEM
    ) -> Message | None:
        """Write the earlier note back as a new waiting draft, flagged, when its rewrite did not
        finish. ``older_than``: only when the rewrite was asked before that moment (stale).
        The earlier draft is never changed; None when there is nothing to restore."""
        earlier = self.rewrite_pending(company_id)
        if earlier is None:
            return None
        asked = (earlier.snippets or {}).get("rewrite_asked_at")
        if older_than is not None and asked and datetime.fromisoformat(str(asked)) > older_than:
            return None
        report = dict(earlier.lint_report or {})
        report["issues"] = [
            *(report.get("issues") or []),
            {"rule": REWRITE_UNFINISHED, "message": REWRITE_UNFINISHED_TEXT},
        ]
        report["flagged"] = True
        snippets = {
            k: v for k, v in (earlier.snippets or {}).items() if not k.startswith("rewrite")
        }
        return self.create(
            company_id=company_id,
            contact_id=earlier.contact_id,
            contact_email_id=earlier.contact_email_id,
            step=0,
            subject=earlier.subject,
            generated_body=earlier.generated_body,
            snippets=snippets,
            lint_report=report,
            mailbox_id=earlier.mailbox_id,
            actor=actor,
        )

    def reusable_draft(self, company_id: str, contact_id: str, fingerprint: str) -> Message | None:
        """The newest first-touch draft for this contact that was written from exactly these
        inputs, was not edited, rejected or asked to be rewritten, and was never sent."""
        for message in reversed(self.for_company(company_id)):
            snippets = message.snippets or {}
            if (
                message.step == 0
                and message.contact_id == contact_id
                and message.state
                in (MessageState.GENERATED, MessageState.APPROVED, MessageState.CANCELLED)
                and message.final_body is None
                and snippets.get("fingerprint") == fingerprint
                and not snippets.get("rewrite_asked")
            ):
                return message
        return None

    def add_flag(self, message_id: str, rule: str, text: str, *, actor: str = SYSTEM) -> bool:
        """Add one issue to a waiting email's checker report and flag it. False when the email
        already carries that rule; the text and the engine's draft are not touched."""
        row = self._row(MessageRow, message_id)
        report = dict(row.lint_report or {})
        issues = list(report.get("issues") or [])
        if any(i.get("rule") == rule for i in issues):
            return False
        report["issues"] = [*issues, {"rule": rule, "message": text}]
        report["flagged"] = True
        row.lint_report = report
        self._flush()
        self._events.append(EntityType.MESSAGE, row.id, "flagged_by_recheck", actor, {"rule": rule})
        return True

    def transition(
        self,
        message_id: str,
        to: MessageState,
        *,
        expected_version: int,
        actor: str = SYSTEM,
        set_fields: Mapping[str, Any] | None = None,
    ) -> Message:
        row = self._row(MessageRow, message_id)
        self._check_version(row, expected_version)
        MESSAGE.check(row.state, to)
        extra = dict(set_fields or {})
        unknown = set(extra) - TRANSITION_FIELDS
        if unknown:
            raise ValueError(f"cannot set {sorted(unknown)} during a transition")
        previous = row.state
        row.state = to
        for name, value in extra.items():
            setattr(row, name, value)
        self._flush()
        self._events.append(
            EntityType.MESSAGE,
            row.id,
            "status_changed",
            actor,
            {"from": previous.value, "to": to.value},
        )
        # A note that is rejected, or cancelled after it was approved, is never sent as it was
        # written: the page it linked comes down. One cancelled while still waiting for review
        # is written again, and its draft page is updated, so that one stays.
        if to is MessageState.REJECTED or (
            to is MessageState.CANCELLED and previous is not MessageState.GENERATED
        ):
            ProofPageRepository(self._session, self._workspace_id, self._events).withdraw(
                row.company_id, actor=actor, reason=f"the note was {to.value}"
            )
        return snapshot(row, Message)


class InboundRepository(ScopedRepository):
    """Replies and bounces that belong to our own emails. Mail from anyone else is not kept."""

    def known(self, rfc_message_id: str) -> bool:
        stmt = select(InboundMessageRow.id).where(
            InboundMessageRow.workspace_id == self._workspace_id,
            InboundMessageRow.rfc_message_id == rfc_message_id,
        )
        return self._session.scalars(stmt).first() is not None

    def latest(self, mailbox_id: str) -> datetime | None:
        stmt = select(func.max(InboundMessageRow.received_at)).where(
            InboundMessageRow.workspace_id == self._workspace_id,
            InboundMessageRow.mailbox_id == mailbox_id,
        )
        return self._session.scalar(stmt)

    def add(
        self,
        *,
        mailbox_id: str,
        rfc_message_id: str,
        received_at: datetime,
        category: InboundCategory,
        confidence: float,
        from_address: str | None,
        body_excerpt: str,
        message_id: str | None,
        company_id: str | None,
        contact_id: str | None,
        extracted: dict[str, Any] | None = None,
    ) -> str:
        row = InboundMessageRow(
            workspace_id=self._workspace_id,
            mailbox_id=mailbox_id,
            rfc_message_id=rfc_message_id,
            received_at=received_at,
            category=category,
            confidence=confidence,
            from_address=from_address,
            body_excerpt=body_excerpt,
            message_id=message_id,
            company_id=company_id,
            contact_id=contact_id,
            extracted=extracted,
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def mark_handled(self, inbound_id: str, at: datetime) -> None:
        row = self._session.get(InboundMessageRow, inbound_id)
        if row is not None and row.workspace_id == self._workspace_id:
            row.handled_at = at
            self._session.flush()
