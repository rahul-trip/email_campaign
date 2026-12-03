"""Read a job seeker's company's open roles again, now (phase 6j, step S5b).

Research reads a company's open roles once. The person may ask again from the company's page:
the board found then is asked once more, outside any transaction, and the list, its date and the
count of matches are written in one short write. Only a job-seeker workspace has them: for a
seller's company the answer is the same "not found" as for a company that does not exist.
"""

from __future__ import annotations

from datetime import UTC, datetime

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.entities import Company
from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_boards import BoardRef
from outbound.domain.job_roles import MIN_AGAIN_SECONDS, Posting, Wish, build_roles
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
            wish = Wish.from_profile(workspace.sender_profile)
        research = dict(company.research or {})
        read = _read_at(research.get("open_roles_read_at"))
        if read is not None and (moment - read).total_seconds() < MIN_AGAIN_SECONDS:
            raise LeadError("The open roles were read a moment ago. Try again in a few minutes.")
        board = BoardRef.from_json(research.get("open_roles_board"))
        if board is None or self._job_board is None:
            raise LeadError(
                "No job board is known for this company, so there is nothing to read again. "
                "Research the company again to look for one."
            )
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
        )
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
