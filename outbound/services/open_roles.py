"""Read a job seeker's company's open roles again, now (phase 6j, step S5b).

Research reads a company's open roles once. The person may ask again from the company's page:
the board found then is asked once more, outside any transaction, and the list, its date and the
count of matches are written in one short write. With no board, roles read off the careers page
are given their own posting links from that page, read directly. Only a job-seeker workspace has
them: for a seller's company the answer is the same "not found" as for a company that does not
exist.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.entities import Company
from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_boards import BoardRef, workday_terms
from outbound.domain.job_roles import (
    MAX_CAREERS_PAGES,
    MIN_AGAIN_SECONDS,
    Posting,
    Wish,
    build_roles,
    posting_link,
    safe_url,
)
from outbound.logging import get_logger
from outbound.metering.metered import call_scope
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobBoard
from outbound.services.leads import LeadError

log = get_logger(__name__)


class OpenRoles:
    def __init__(
        self, uow_factory: UnitOfWorkFactory, workspace_id: str, job_board: JobBoard | None
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        self._job_board = job_board

    def refresh(self, company_id: str, *, now: datetime | None = None) -> Company:
        moment = now or datetime.now(UTC)
        with self._uow(self._workspace_id) as uow:
            company = uow.companies.get(company_id)  # NotFound for another workspace's too
            workspace = uow.workspace()
            if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise NotFound(f"Company {company_id}")
            wish = Wish.from_profile(workspace.sender_profile, uow.candidate_sources.resume_text())
        research = dict(company.research or {})
        read = _read_at(research.get("open_roles_read_at"))
        if read is not None and (moment - read).total_seconds() < MIN_AGAIN_SECONDS:
            raise LeadError("The open roles were read a moment ago. Try again in a few minutes.")
        board = BoardRef.from_json(research.get("open_roles_board"))
        if board is None and self._job_board is not None:
            relinked = self._relink(company_id, research.get("open_roles"), company.domain)
            if relinked is not None:
                return self._save(company_id, relinked, moment)
        if board is None or self._job_board is None:
            raise LeadError(
                "No job board is known for this company, so there is nothing to read again. "
                "Research the company again to look for one."
            )
        if board.vendor == "workday":  # too big to read whole: search it
            board = replace(board, terms=workday_terms(wish.roles))
        try:
            with call_scope(company_id=company_id, fresh=True):
                postings = self._job_board.postings(board)  # no transaction is open here
        except ProviderError as error:
            log.warning("open_roles_feed_failed", vendor=board.vendor, reason=str(error)[:200])
            raise LeadError("The company's job board could not be read just now.") from None
        roles = build_roles(
            [Posting(**p.model_dump()) for p in postings],
            wish,
            source="board",
            hosts=[board.page_host],
            company_domain=company.domain,
            listed_on=board.page_url,
        )
        return self._save(company_id, roles, moment)

    def _relink(self, company_id: str, stored: object, domain: str) -> list[dict[str, Any]] | None:
        """Roles read off the careers page, each given its own posting link from the page's
        links read directly; None when there are none of those or the page cannot be read."""
        if not isinstance(stored, list) or self._job_board is None:
            return None
        roles = [dict(r) for r in stored if isinstance(r, dict)]
        pages = list(dict.fromkeys(r["url"] for r in roles if r.get("source") == "page"))
        if not pages:
            return None
        links: list[tuple[str, str]] = []
        for url in pages[:MAX_CAREERS_PAGES]:
            try:
                with call_scope(company_id=company_id, fresh=True):
                    links += [(x.text, x.url) for x in self._job_board.careers_links(url)]
            except ProviderError as error:
                log.info("careers_links_unread", reason=str(error)[:200])
        if not links:
            raise LeadError("The company's careers page could not be read just now.")
        for role in roles:
            if role.get("source") == "page":
                own = posting_link(
                    str(role.get("title") or ""), str(role.get("place") or ""), links, domain
                )
                role["url"] = safe_url(own, [], domain) or role.get("url", "")
        return roles

    def _save(self, company_id: str, roles: list[dict[str, Any]], moment: datetime) -> Company:
        with self._uow(self._workspace_id) as uow:
            current = uow.companies.get(company_id)
            updated = uow.companies.update_fields(
                company_id,
                {
                    "research": {
                        **(current.research or {}),
                        "open_roles": roles,
                        "open_roles_read_at": moment.isoformat(),
                    },
                    "matching_roles": sum(1 for r in roles if r["match"]),
                },
                actor=SYSTEM,  # not a person's edit: it must not protect the field from research
                expected_version=current.row_version,
            )
            uow.commit()
            return updated


def _read_at(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
