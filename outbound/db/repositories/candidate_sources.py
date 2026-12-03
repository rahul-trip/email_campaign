"""What a job seeker gave to describe themselves (``candidate_sources``), one row per kind."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select

from outbound.db.models import CandidateSourceRow
from outbound.db.repositories.base import ScopedRepository
from outbound.db.types import utcnow
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind, EntityType


def _source(row: CandidateSourceRow) -> CandidateSource:
    return CandidateSource(
        kind=row.kind,
        url=row.url,
        filename=row.filename,
        text=row.text,
        facts=dict(row.facts or {}),
        read_at=row.read_at,
        error=row.error,
    )


class CandidateSourceRepository(ScopedRepository):
    def _find(self, kind: CandidateSourceKind) -> CandidateSourceRow | None:
        stmt = select(CandidateSourceRow).where(
            CandidateSourceRow.workspace_id == self._workspace_id,
            CandidateSourceRow.kind == kind,
        )
        return self._session.scalars(stmt).one_or_none()

    def all(self) -> list[CandidateSource]:
        stmt = select(CandidateSourceRow).where(
            CandidateSourceRow.workspace_id == self._workspace_id
        )
        return sorted(
            (_source(r) for r in self._session.scalars(stmt)),
            key=lambda s: list(CandidateSourceKind).index(s.kind),
        )

    def get(self, kind: CandidateSourceKind) -> CandidateSource | None:
        row = self._find(kind)
        return _source(row) if row else None

    def save(
        self,
        kind: CandidateSourceKind,
        *,
        url: str | None,
        filename: str | None,
        text: str | None,
        facts: dict[str, Any],
        error: str | None,
        actor: str,
    ) -> CandidateSource:
        """Replace what is held for ``kind`` (one row per kind)."""
        row = self._find(kind)
        if row is None:
            row = CandidateSourceRow(workspace_id=self._workspace_id, kind=kind)
            self._session.add(row)
        row.url, row.filename, row.text, row.facts, row.error = url, filename, text, facts, error
        read = not error and bool(text or facts)
        row.read_at = utcnow() if read else None
        self._session.flush()
        self._events.append(
            EntityType.WORKSPACE, self._workspace_id, "candidate_source_saved", actor,
            {"kind": kind.value, "read": read, "characters": len(text or "")},
        )  # fmt: skip
        return _source(row)

    def remove(self, kind: CandidateSourceKind, *, actor: str) -> bool:
        result = self._session.execute(
            delete(CandidateSourceRow).where(
                CandidateSourceRow.workspace_id == self._workspace_id,
                CandidateSourceRow.kind == kind,
            )
        )
        self._session.flush()
        removed = bool(getattr(result, "rowcount", 0))
        if removed:
            self._events.append(
                EntityType.WORKSPACE, self._workspace_id, "candidate_source_removed", actor,
                {"kind": kind.value},
            )  # fmt: skip
        return removed
