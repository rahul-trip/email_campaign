"""What came of each company (``lead_outcomes``): replied, a no, and a job seeker's interview or
not here or a seller's meeting or not now. The engine never reads it. Also the one definition
of "contacted"."""

from __future__ import annotations

from collections.abc import Collection

from sqlalchemy import ColumnElement, exists, func, or_, select

from outbound.db.models import CompanyRow, LeadOutcomeRow, LinkedInMessageRow, MessageRow
from outbound.db.repositories.base import ScopedRepository
from outbound.domain.entities import LeadOutcomeRecord
from outbound.domain.enums import EntityType, LeadOutcome, LinkedInState, MessageState


def _record(row: LeadOutcomeRow) -> LeadOutcomeRecord:
    return LeadOutcomeRecord(
        company_id=row.company_id,
        outcome=row.outcome,
        set_by=row.set_by or "",
        updated_at=row.updated_at,
    )


def contacted(workspace_id: str) -> ColumnElement[bool]:
    """True for a company the person has reached: an email sent (a draft in the mailbox is not
    sent), a LinkedIn message sent, or an outcome recorded. Used on ``CompanyRow``."""
    email = exists().where(
        MessageRow.workspace_id == workspace_id,
        MessageRow.company_id == CompanyRow.id,
        MessageRow.state == MessageState.SENT,
    )
    linkedin = exists().where(
        LinkedInMessageRow.workspace_id == workspace_id,
        LinkedInMessageRow.company_id == CompanyRow.id,
        LinkedInMessageRow.state == LinkedInState.SENT,
    )
    recorded = exists().where(
        LeadOutcomeRow.workspace_id == workspace_id, LeadOutcomeRow.company_id == CompanyRow.id
    )
    return or_(email, linkedin, recorded)


class LeadOutcomeRepository(ScopedRepository):
    def _find(self, company_id: str) -> LeadOutcomeRow | None:
        stmt = select(LeadOutcomeRow).where(
            LeadOutcomeRow.workspace_id == self._workspace_id,
            LeadOutcomeRow.company_id == company_id,
        )
        return self._session.scalars(stmt).one_or_none()

    def get(self, company_id: str) -> LeadOutcomeRecord | None:
        row = self._find(company_id)
        return _record(row) if row else None

    def for_companies(
        self, company_ids: Collection[str] | None = None
    ) -> dict[str, LeadOutcomeRecord]:
        """The outcomes of these companies (all of the workspace's for ``None``), by id."""
        stmt = select(LeadOutcomeRow).where(LeadOutcomeRow.workspace_id == self._workspace_id)
        if company_ids is not None:
            if not company_ids:
                return {}
            stmt = stmt.where(LeadOutcomeRow.company_id.in_(list(company_ids)))
        return {row.company_id: _record(row) for row in self._session.scalars(stmt)}

    def set(self, company_id: str, outcome: LeadOutcome, *, actor: str) -> LeadOutcomeRecord:
        """Record the outcome. The same value again writes nothing and no event."""
        row = self._find(company_id)
        before = row.outcome if row else None
        if row is not None and before == outcome:
            return _record(row)
        if row is None:
            row = LeadOutcomeRow(workspace_id=self._workspace_id, company_id=company_id)
            self._session.add(row)
        row.outcome, row.set_by = outcome, actor
        self._session.flush()
        self._events.append(
            EntityType.COMPANY, company_id, "lead_outcome_set", actor,
            {"outcome": outcome.value, "from": before.value if before else None},
        )  # fmt: skip
        return _record(row)

    def clear(self, company_id: str, *, actor: str) -> bool:
        row = self._find(company_id)
        if row is None:
            return False
        before = row.outcome
        self._session.delete(row)
        self._session.flush()
        self._events.append(
            EntityType.COMPANY, company_id, "lead_outcome_cleared", actor, {"from": before.value}
        )
        return True

    def counts(self, kinds: Collection[LeadOutcome] = tuple(LeadOutcome)) -> dict[str, int]:
        """``contacted``, ``waiting`` (contacted, no outcome) and the count of each of ``kinds``
        (the outcomes the workspace's kind records)."""
        reached = self._session.scalar(
            select(func.count())
            .select_from(CompanyRow)
            .where(CompanyRow.workspace_id == self._workspace_id, contacted(self._workspace_id))
        )
        rows = self._session.execute(
            select(LeadOutcomeRow.outcome, func.count())
            .where(LeadOutcomeRow.workspace_id == self._workspace_id)
            .group_by(LeadOutcomeRow.outcome)
        ).all()
        by_outcome = {row[0]: row[1] for row in rows}
        counts = {o.value: int(by_outcome.get(o, 0)) for o in kinds}
        total = int(reached or 0)
        return {"contacted": total, "waiting": total - sum(counts.values()), **counts}
