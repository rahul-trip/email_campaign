"""The platform's country rules: a baseline for every workspace and a rule for one workspace
(``domain.policies.effective_policy`` merges them with the workspace's own, stricter only).

Two readers go on the tenant unit of work (the workspace reads the baseline and its own
rules; ``outbound_app`` may only SELECT them). Two writers go on the platform unit of work
(staff). Rules are versioned like ``country_policies``: a real change bumps ``version``.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.orm import Session

from outbound.db.models import PlatformCountryRuleRow, WorkspaceCountryRuleRow
from outbound.db.repositories.base import snapshot
from outbound.db.types import utcnow
from outbound.domain.entities import CountryPolicy


def _provenance(policy: CountryPolicy) -> list[str] | None:
    return (
        [p.value for p in policy.allowed_provenance]
        if policy.allowed_provenance is not None
        else None
    )


def _apply(row: Any, policy: CountryPolicy, reviewer: str | None) -> bool:
    """Put ``policy`` on ``row``; True (and the version bumped) only on a real change."""
    provenance = _provenance(policy)
    changed = (
        row.rule != policy.rule
        or row.requires_corporate_subscriber != policy.requires_corporate_subscriber
        or row.allowed_provenance != provenance
        or row.footer_template != policy.footer_template
    )
    if changed:
        row.rule = policy.rule
        row.requires_corporate_subscriber = policy.requires_corporate_subscriber
        row.allowed_provenance = provenance
        row.footer_template = policy.footer_template
        row.version = (row.version or 0) + 1
    if reviewer:
        row.reviewed_by = reviewer
    return bool(changed)


class PlatformCountryRuleReader:
    """The baseline, read inside a workspace's transaction (SELECT only)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, country_code: str) -> CountryPolicy | None:
        row = self._session.scalars(
            select(PlatformCountryRuleRow).where(
                PlatformCountryRuleRow.country_code == country_code.upper()
            )
        ).one_or_none()
        return snapshot(row, CountryPolicy) if row else None

    def all(self) -> list[CountryPolicy]:
        stmt = select(PlatformCountryRuleRow).order_by(PlatformCountryRuleRow.country_code)
        return [snapshot(row, CountryPolicy) for row in self._session.scalars(stmt)]


class WorkspaceCountryRuleReader:
    """The platform's rules for this workspace, read inside its own transaction (SELECT only)."""

    def __init__(self, session: Session, workspace_id: str) -> None:
        self._session = session
        self._workspace_id = workspace_id

    def get(self, country_code: str) -> CountryPolicy | None:
        row = self._session.scalars(
            select(WorkspaceCountryRuleRow).where(
                WorkspaceCountryRuleRow.workspace_id == self._workspace_id,
                WorkspaceCountryRuleRow.country_code == country_code.upper(),
            )
        ).one_or_none()
        return snapshot(row, CountryPolicy) if row else None

    def all(self) -> list[CountryPolicy]:
        stmt = (
            select(WorkspaceCountryRuleRow)
            .where(WorkspaceCountryRuleRow.workspace_id == self._workspace_id)
            .order_by(WorkspaceCountryRuleRow.country_code)
        )
        return [snapshot(row, CountryPolicy) for row in self._session.scalars(stmt)]


class PlatformCountryRuleAdmin(PlatformCountryRuleReader):
    """The baseline, written by staff."""

    def upsert(self, policy: CountryPolicy, *, reviewer: str | None = None) -> CountryPolicy:
        code = policy.country_code.upper()
        row = self._session.scalars(
            select(PlatformCountryRuleRow).where(PlatformCountryRuleRow.country_code == code)
        ).one_or_none()
        if row is None:
            row = PlatformCountryRuleRow(
                country_code=code,
                rule=policy.rule,
                requires_corporate_subscriber=policy.requires_corporate_subscriber,
                allowed_provenance=_provenance(policy),
                footer_template=policy.footer_template,
                version=1,
                reviewed_by=reviewer,
            )
            self._session.add(row)
        else:
            _apply(row, policy, reviewer)
            row.updated_at = utcnow()
        self._session.flush()
        return snapshot(row, CountryPolicy)

    def delete(self, country_code: str) -> bool:
        removed = cast(
            CursorResult[Any],
            self._session.execute(
                delete(PlatformCountryRuleRow).where(
                    PlatformCountryRuleRow.country_code == country_code.upper()
                )
            ),
        ).rowcount
        self._session.flush()
        return bool(removed)


class WorkspaceCountryRuleAdmin:
    """The platform's rules for one workspace, written by staff (any workspace by id)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _for(self, workspace_id: str) -> Any:
        return select(WorkspaceCountryRuleRow).where(
            WorkspaceCountryRuleRow.workspace_id == workspace_id
        )

    def all(self, workspace_id: str) -> list[CountryPolicy]:
        stmt = self._for(workspace_id).order_by(WorkspaceCountryRuleRow.country_code)
        return [snapshot(row, CountryPolicy) for row in self._session.scalars(stmt)]

    def upsert(
        self, workspace_id: str, policy: CountryPolicy, *, reviewer: str | None = None
    ) -> CountryPolicy:
        code = policy.country_code.upper()
        row = self._session.scalars(
            self._for(workspace_id).where(WorkspaceCountryRuleRow.country_code == code)
        ).one_or_none()
        if row is None:
            row = WorkspaceCountryRuleRow(
                workspace_id=workspace_id,
                country_code=code,
                rule=policy.rule,
                requires_corporate_subscriber=policy.requires_corporate_subscriber,
                allowed_provenance=_provenance(policy),
                footer_template=policy.footer_template,
                version=1,
                reviewed_by=reviewer,
            )
            self._session.add(row)
        else:
            _apply(row, policy, reviewer)
        self._session.flush()
        return snapshot(row, CountryPolicy)

    def delete(self, workspace_id: str, country_code: str) -> bool:
        removed = cast(
            CursorResult[Any],
            self._session.execute(
                delete(WorkspaceCountryRuleRow).where(
                    WorkspaceCountryRuleRow.workspace_id == workspace_id,
                    WorkspaceCountryRuleRow.country_code == country_code.upper(),
                )
            ),
        ).rowcount
        self._session.flush()
        return bool(removed)

    def counts(self) -> dict[str, int]:
        """How many rules each workspace has (workspaces with none are absent)."""
        stmt = select(
            WorkspaceCountryRuleRow.workspace_id, func.count(WorkspaceCountryRuleRow.id)
        ).group_by(WorkspaceCountryRuleRow.workspace_id)
        return {ws: int(n) for ws, n in self._session.execute(stmt)}
