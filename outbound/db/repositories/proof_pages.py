"""A job seeker's public proof-of-work pages (``proof_pages``), one per company.

Every change of state goes through the ``PROOF_PAGE`` machine and writes a ``proof_page_*`` event
on the company, in the same transaction. A page is public only while it is published, and only
at the address its token makes; a withdrawn page that is written again gets a new token, so its
old address stays dead.
"""

from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy import select, update

from outbound.db.models import ProofPageRow
from outbound.db.repositories.base import ScopedRepository, snapshot
from outbound.db.types import utcnow
from outbound.domain.entities import ProofPage
from outbound.domain.enums import EntityType, ProofPageState
from outbound.domain.proof_edit import stored_after_rewrite
from outbound.domain.state_machines import PROOF_PAGE

TOKEN_BYTES = 24  # 32 URL-safe characters


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def _page(row: ProofPageRow) -> ProofPage:
    return snapshot(row, ProofPage)


class ProofPageRepository(ScopedRepository):
    def _find(self, company_id: str) -> ProofPageRow | None:
        stmt = select(ProofPageRow).where(
            ProofPageRow.workspace_id == self._workspace_id,
            ProofPageRow.company_id == company_id,
        )
        return self._session.scalars(stmt).one_or_none()

    def get(self, company_id: str) -> ProofPage | None:
        row = self._find(company_id)
        return _page(row) if row else None

    def for_companies(self, company_ids: set[str]) -> dict[str, ProofPage]:
        if not company_ids:
            return {}
        stmt = select(ProofPageRow).where(
            ProofPageRow.workspace_id == self._workspace_id,
            ProofPageRow.company_id.in_(sorted(company_ids)),
        )
        return {row.company_id: _page(row) for row in self._session.scalars(stmt)}

    def by_token(self, token: str) -> ProofPage | None:
        """The page with this token in this workspace, whatever its state (never counts a view)."""
        stmt = select(ProofPageRow).where(
            ProofPageRow.workspace_id == self._workspace_id, ProofPageRow.token == token
        )
        row = self._session.scalars(stmt).one_or_none()
        return _page(row) if row else None

    def token_for(self, company_id: str) -> tuple[str, bool]:
        """The token a note's address carries now, and whether the page already stands: a draft
        keeps its own token (written again), a published page keeps its own (the note links it
        as it is), a company with no page or a withdrawn one gets a new token."""
        row = self._find(company_id)
        if row is None or row.state is ProofPageState.WITHDRAWN:
            return new_token(), False
        return row.token, row.state is ProofPageState.PUBLISHED

    def save_draft(
        self, company_id: str, token: str, content: dict[str, Any], *, actor: str
    ) -> ProofPage | None:
        """Write the draft page of a new or rewritten note: make it, update it, or (withdrawn)
        start it again under ``token``. A published page is left alone (None)."""
        row = self._find(company_id)
        if row is None:
            row = ProofPageRow(
                workspace_id=self._workspace_id,
                company_id=company_id,
                token=token,
                content=content,
                state=ProofPageState.DRAFT,
            )
            self._session.add(row)
            self._flush()
            self._events.append(
                EntityType.COMPANY, company_id, "proof_page_written", actor, {"to": "draft"}
            )
            return _page(row)
        if row.state is ProofPageState.PUBLISHED:
            return None
        if row.state is ProofPageState.WITHDRAWN:
            self._move(row, ProofPageState.DRAFT, actor)
            row.token, row.withdrawn_at = token, None
        row.content = stored_after_rewrite(row.content, content)  # the person's edits stay
        self._flush()
        return _page(row)

    def edit(
        self,
        company_id: str,
        content: dict[str, Any],
        *,
        expected_version: int | None,
        actor: str,
        parts: tuple[str, ...] = (),
    ) -> ProofPage | None:
        """The person's edit of a page, in any state: a published page changes on the spot, a
        withdrawn page stays down. None when there is no page. ``expected_version`` guards two
        tabs (409)."""
        row = self._find(company_id)
        if row is None:
            return None
        if expected_version is not None:
            self._check_version(row, expected_version)
        row.content = content
        self._flush()
        self._events.append(
            EntityType.COMPANY,
            company_id,
            "proof_page_edited",
            actor,
            {
                "live": row.state is ProofPageState.PUBLISHED,
                "state": row.state.value,
                "parts": list(parts),
            },
        )
        return _page(row)

    def publish(self, company_id: str, *, actor: str) -> bool:
        row = self._find(company_id)
        if row is None or row.state is not ProofPageState.DRAFT:
            return False
        self._move(row, ProofPageState.PUBLISHED, actor)
        row.published_at = utcnow()
        self._flush()
        return True

    def withdraw(self, company_id: str, *, actor: str, reason: str = "") -> bool:
        """Take the page down (a draft is withdrawn too). False when there is none to take."""
        row = self._find(company_id)
        if row is None or not PROOF_PAGE.allows(row.state, ProofPageState.WITHDRAWN):
            return False
        self._move(row, ProofPageState.WITHDRAWN, actor, reason)
        row.withdrawn_at = utcnow()
        self._flush()
        return True

    def withdraw_published(self, company_id: str, *, actor: str, reason: str) -> bool:
        """As ``withdraw``, but a draft is left as it is (nobody has seen it)."""
        row = self._find(company_id)
        if row is None or row.state is not ProofPageState.PUBLISHED:
            return False
        return self.withdraw(company_id, actor=actor, reason=reason)

    def show(self, token: str) -> dict[str, Any] | None:
        """The content of a published page, counting one view in the same statement: one atomic
        UPDATE, so two readers at once are two views. None when there is no such published page.
        A core statement, so it never bumps the page's ``row_version`` under an editing person."""
        stmt = (
            update(ProofPageRow)
            .where(
                ProofPageRow.workspace_id == self._workspace_id,
                ProofPageRow.token == token,
                ProofPageRow.state == ProofPageState.PUBLISHED,
            )
            .values(views=ProofPageRow.views + 1)
            .returning(ProofPageRow.content)
            .execution_options(synchronize_session=False)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def peek(self, token: str) -> dict[str, Any] | None:
        """The content of a published page, counting nothing (a HEAD request)."""
        page = self.by_token(token)
        return page.content if page and page.state is ProofPageState.PUBLISHED else None

    def _move(self, row: ProofPageRow, to: ProofPageState, actor: str, reason: str = "") -> None:
        PROOF_PAGE.check(row.state, to)
        previous = row.state
        row.state = to
        self._flush()
        data: dict[str, Any] = {"from": previous.value, "to": to.value}
        if reason:
            data["reason"] = reason
        self._events.append(
            EntityType.COMPANY, row.company_id, f"proof_page_{to.value}", actor, data
        )
