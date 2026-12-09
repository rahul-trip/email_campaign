"""The platform-level cache of public vendor answers (ADR 0055).

Nothing here is scoped to a workspace, on purpose: the table has no ``workspace_id``, so a
tenant can never learn which workspace asked first. It holds the hash of a request and the
public answer, never the request itself.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from outbound.db.models import SharedCallCacheRow


class SharedCallCacheRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(
        self, provider: str, operation: str, request_hash: str, since: datetime
    ) -> dict[str, Any] | None:
        """The stored answer to this request if it is not older than ``since``."""
        stmt = select(SharedCallCacheRow.response).where(
            SharedCallCacheRow.provider == provider,
            SharedCallCacheRow.operation == operation,
            SharedCallCacheRow.request_hash == request_hash,
            SharedCallCacheRow.created_at >= since,
        )
        found = self._session.execute(stmt).first()
        return None if found is None else (found[0] or {})

    def put(
        self,
        provider: str,
        operation: str,
        request_hash: str,
        response: dict[str, Any],
        now: datetime,
    ) -> None:
        """Keep the newest answer for the request. A concurrent writer's row is as good as ours."""
        row = self._session.scalars(
            select(SharedCallCacheRow).where(
                SharedCallCacheRow.provider == provider,
                SharedCallCacheRow.operation == operation,
                SharedCallCacheRow.request_hash == request_hash,
            )
        ).first()
        if row is not None:
            row.response = response
            row.created_at = now
            return
        try:
            with self._session.begin_nested():
                self._session.add(
                    SharedCallCacheRow(
                        provider=provider,
                        operation=operation,
                        request_hash=request_hash,
                        response=response,
                        created_at=now,
                    )
                )
        except IntegrityError:
            pass
