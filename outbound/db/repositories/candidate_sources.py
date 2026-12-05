"""What a job seeker gave to describe themselves (``candidate_sources``).

One résumé and one LinkedIn profile, up to five websites and five GitHub accounts, and other
documents. A link is one row for a (workspace, kind, link); a résumé and a LinkedIn profile are
held to one row by the database, so two requests saving the same thing at once end in one row.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from outbound.db.models import CandidateSourceRow
from outbound.db.repositories.base import ScopedRepository
from outbound.db.types import utcnow
from outbound.domain.candidate import link_key
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind, EntityType

_ORDER = list(CandidateSourceKind)


def _source(row: CandidateSourceRow) -> CandidateSource:
    return CandidateSource(
        kind=row.kind,
        url=row.url,
        filename=row.filename,
        text=row.text,
        facts=dict(row.facts or {}),
        read_at=row.read_at,
        error=row.error,
        id=row.id,
        created_at=row.created_at,
    )


class CandidateSourceRepository(ScopedRepository):
    def _rows(self, kind: CandidateSourceKind | None = None) -> list[CandidateSourceRow]:
        stmt = select(CandidateSourceRow).where(
            CandidateSourceRow.workspace_id == self._workspace_id
        )
        if kind is not None:
            stmt = stmt.where(CandidateSourceRow.kind == kind)
        return sorted(
            self._session.scalars(stmt),
            key=lambda r: (_ORDER.index(r.kind), r.created_at, r.id),
        )

    def all(self) -> list[CandidateSource]:
        """Every source, in the order of the kinds and, within a kind, oldest first."""
        return [_source(r) for r in self._rows()]

    def of_kind(self, kind: CandidateSourceKind) -> list[CandidateSource]:
        return [_source(r) for r in self._rows(kind)]

    def get(self, kind: CandidateSourceKind) -> CandidateSource | None:
        """The oldest source of ``kind`` (the one, for a résumé and LinkedIn)."""
        rows = self._rows(kind)
        return _source(rows[0]) if rows else None

    def resume_text(self) -> str | None:
        """The text read from the person's résumé, or None (no résumé, or nothing readable)."""
        source = self.get(CandidateSourceKind.RESUME)
        return source.text if source and source.text else None

    def by_id(self, source_id: str) -> CandidateSource | None:
        """A source of this workspace; another workspace's is None, as if it did not exist."""
        row = self._row_by_id(source_id)
        return _source(row) if row else None

    def find_link(self, kind: CandidateSourceKind, url: str) -> CandidateSource | None:
        """The source of ``kind`` that is the same link as ``url`` (case, ``www.`` and a
        trailing slash do not tell links apart)."""
        key = link_key(url)
        return next((_source(r) for r in self._rows(kind) if link_key(r.url) == key), None)

    def _row_by_id(self, source_id: str) -> CandidateSourceRow | None:
        stmt = select(CandidateSourceRow).where(
            CandidateSourceRow.workspace_id == self._workspace_id,
            CandidateSourceRow.id == source_id,
        )
        return self._session.scalars(stmt).one_or_none()

    def _match(self, kind: CandidateSourceKind, url: str | None) -> CandidateSourceRow | None:
        """The row a save of ``kind`` and ``url`` replaces: a link's own row, the one résumé or
        LinkedIn profile; for a document, never one (each is added)."""
        if kind is CandidateSourceKind.DOCUMENT:
            return None
        rows = self._rows(kind)
        if kind in (CandidateSourceKind.WEBSITE, CandidateSourceKind.GITHUB):
            key = link_key(url)
            return next((r for r in rows if link_key(r.url) == key), None)
        return rows[0] if rows else None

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
        """Add a source, or replace the one it is: the same link, the résumé, the LinkedIn
        profile. A document is always added (its limit is the service's)."""
        read = not error and bool(text or facts)
        read_at = utcnow() if read else None

        def fill(target: CandidateSourceRow) -> None:
            target.url, target.filename, target.text = url, filename, text
            target.facts, target.error, target.read_at = facts, error, read_at

        row = self._match(kind, url)
        if row is None:
            row = CandidateSourceRow(workspace_id=self._workspace_id, kind=kind)
            fill(row)
            try:
                with self._session.begin_nested():  # a savepoint: losing the race undoes only this
                    self._session.add(row)
            except IntegrityError:  # another request saved it a moment ago: last save wins
                row = self._match(kind, url)
                if row is None:
                    raise
                fill(row)
        else:
            fill(row)
        self._session.flush()
        self._events.append(
            EntityType.WORKSPACE, self._workspace_id, "candidate_source_saved", actor,
            {"kind": kind.value, "read": read, "characters": len(text or "")},
        )  # fmt: skip
        return _source(row)

    def remove_by_id(self, source_id: str, *, actor: str) -> bool:
        row = self._row_by_id(source_id)
        if row is None:
            return False
        kind = row.kind
        self._session.delete(row)
        self._session.flush()
        self._events.append(
            EntityType.WORKSPACE, self._workspace_id, "candidate_source_removed", actor,
            {"kind": kind.value},
        )  # fmt: skip
        return True

    def remove(self, kind: CandidateSourceKind, *, actor: str) -> bool:
        """Remove every source of ``kind``."""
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
