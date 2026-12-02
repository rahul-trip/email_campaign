"""A person's own next step for each lead (``lead_plans``): approve, LinkedIn, add a person,
retry, wait or skip, with a note and an optional date. The engine never reads it."""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime

from sqlalchemy import select

from outbound.db.models import LeadPlanRow
from outbound.db.repositories.base import ScopedRepository
from outbound.domain.entities import LeadPlan
from outbound.domain.enums import EntityType, PlanChoice


def _plan(row: LeadPlanRow) -> LeadPlan:
    return LeadPlan(
        company_id=row.company_id,
        choice=row.choice,
        note=row.note or "",
        until=row.until,
        set_by=row.set_by or "",
        updated_at=row.updated_at,
    )


class LeadPlanRepository(ScopedRepository):
    def _find(self, company_id: str) -> LeadPlanRow | None:
        stmt = select(LeadPlanRow).where(
            LeadPlanRow.workspace_id == self._workspace_id,
            LeadPlanRow.company_id == company_id,
        )
        return self._session.scalars(stmt).one_or_none()

    def get(self, company_id: str) -> LeadPlan | None:
        row = self._find(company_id)
        return _plan(row) if row else None

    def for_companies(self, company_ids: Collection[str] | None = None) -> dict[str, LeadPlan]:
        """The plans of these leads (all of the workspace's for ``None``), by company id."""
        stmt = select(LeadPlanRow).where(LeadPlanRow.workspace_id == self._workspace_id)
        if company_ids is not None:
            if not company_ids:
                return {}
            stmt = stmt.where(LeadPlanRow.company_id.in_(list(company_ids)))
        return {row.company_id: _plan(row) for row in self._session.scalars(stmt)}

    def set(
        self,
        company_id: str,
        choice: PlanChoice,
        *,
        note: str,
        until: datetime | None,
        actor: str,
    ) -> LeadPlan:
        row = self._find(company_id)
        if row is None:
            row = LeadPlanRow(workspace_id=self._workspace_id, company_id=company_id)
            self._session.add(row)
        row.choice, row.note, row.until, row.set_by = choice, note, until, actor
        self._session.flush()
        self._events.append(
            EntityType.COMPANY, company_id, "lead_plan_set", actor,
            {"choice": choice.value, "until": until.isoformat() if until else None,
             "note": bool(note)},
        )  # fmt: skip
        return _plan(row)

    def clear(self, company_id: str, *, actor: str) -> bool:
        row = self._find(company_id)
        if row is None:
            return False
        self._session.delete(row)
        self._session.flush()
        self._events.append(EntityType.COMPANY, company_id, "lead_plan_cleared", actor, {})
        return True
