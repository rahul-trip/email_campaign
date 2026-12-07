"""The flat price of each lead (``lead_charges``, ADR 0045): a part is charged once, ever."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from outbound.db.models import LeadChargeRow
from outbound.db.repositories.base import ScopedRepository
from outbound.domain.credits import PART_CREDITS, milli
from outbound.domain.enums import LeadChargePart


@dataclass(frozen=True)
class RunCharges:
    """What one run's leads were charged: leads reached, leads researched, and the credits."""

    reached: int
    researched: int
    credits_milli: int


class LeadChargeRepository(ScopedRepository):
    def charge(self, company_id: str, part: LeadChargePart, run_id: str | None = None) -> bool:
        """Charge ``part`` of a lead's price; False (and nothing written) if it was paid before."""
        if part in self.parts(company_id):
            return False
        try:
            with self._session.begin_nested():
                self._session.add(
                    LeadChargeRow(
                        workspace_id=self._workspace_id,
                        company_id=company_id,
                        part=part,
                        credits_milli=milli(PART_CREDITS[part]),
                        run_id=run_id,
                    )
                )
        except IntegrityError:  # another worker charged it at the same moment
            return False
        return True

    def parts(self, company_id: str) -> set[LeadChargePart]:
        """The parts of this lead's price already paid."""
        stmt = select(LeadChargeRow.part).where(
            LeadChargeRow.workspace_id == self._workspace_id,
            LeadChargeRow.company_id == company_id,
        )
        return set(self._session.scalars(stmt))

    def charged(self, company_id: str) -> int:
        """The AI credits (thousandths) this lead has been charged, all parts together."""
        stmt = select(func.coalesce(func.sum(LeadChargeRow.credits_milli), 0)).where(
            LeadChargeRow.workspace_id == self._workspace_id,
            LeadChargeRow.company_id == company_id,
        )
        return int(self._session.scalar(stmt) or 0)

    def for_run(self, run_id: str) -> RunCharges:
        """The charges made while this run worked its leads."""
        stmt = (
            select(
                LeadChargeRow.part,
                func.count(),
                func.coalesce(func.sum(LeadChargeRow.credits_milli), 0),
            )
            .where(LeadChargeRow.workspace_id == self._workspace_id, LeadChargeRow.run_id == run_id)
            .group_by(LeadChargeRow.part)
        )
        counts = {part: (int(n), int(total)) for part, n, total in self._session.execute(stmt)}
        reached = counts.get(LeadChargePart.REACHED, (0, 0))
        researched = counts.get(LeadChargePart.RESEARCHED, (0, 0))
        return RunCharges(reached[0], researched[0], reached[1] + researched[1])
