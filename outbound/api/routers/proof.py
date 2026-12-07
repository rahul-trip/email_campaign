"""The proof-of-work page of a job seeker's lead: read it, and take it down at any time.

The page beside a note waiting for review is read and edited through the review routes; these two
are for a page that already exists, whatever the note's state. Withdrawing is allowed for anyone
who may write reviews, and permanent: the page's address answers 404 from then on.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends

from outbound.api.deps import Services, record_activity, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    ProofAchievementOut,
    ProofChoicesOut,
    ProofContentOut,
    ProofPageEditIn,
    ProofPageOut,
    ProofWarningOut,
)
from outbound.domain import activity as act
from outbound.domain.entities import ProofPage
from outbound.domain.enums import ActivityCategory, WorkspaceKind
from outbound.domain.permissions import Permission as P
from outbound.domain.proof_edit import ClaimWarning
from outbound.domain.proof_page import LIMITS, ProofPageContent
from outbound.domain.words import say

router = APIRouter(prefix="/api/companies", tags=["proof pages"])


def edit_of(body: ProofPageEditIn) -> dict[str, Any]:
    """The parts the request names (and only those), as plain data for ``apply_edit``."""
    return body.model_dump(exclude_unset=True, exclude={"restore", "row_version"})


def page_out(
    page: ProofPage | None, address: str | None, warnings: Sequence[ClaimWarning] = ()
) -> ProofPageOut | None:
    if page is None:
        return None
    return ProofPageOut(
        live=page.state.value == "published",
        can_restore=isinstance(page.content.get("generated"), dict),
        warnings=[ProofWarningOut(field=w.field, text=w.text) for w in warnings],
        limits=LIMITS,
        state=page.state.value,
        content=ProofContentOut.model_validate(ProofPageContent.from_json(page.content).to_json()),
        address=address,
        views=page.views,
        published_at=page.published_at,
        withdrawn_at=page.withdrawn_at,
        row_version=page.row_version,
    )


@router.get(
    "/{company_id}/proof-page",
    response_model=ProofPageOut,
    dependencies=[Depends(require(P.REVIEW_READ))],
)
def read_page(company_id: str, svc: Annotated[Services, Depends(services)]) -> ProofPageOut:
    page, address = svc.review.proof_page(company_id)
    found = page_out(page, address)
    if found is None:
        raise ApiError(
            404,
            "not_found",
            say(
                svc.leads.workspace_kind(),
                "This lead has no proof page.",
                "This company has no proof page.",
            ),
        )
    return found


@router.post(
    "/{company_id}/proof-page/withdraw",
    response_model=ProofPageOut,
    # Open after the access date too: a person can always take their own page down.
    dependencies=[Depends(require(P.REVIEW_WRITE, even_when_access_ended=True))],
)
def withdraw_page(company_id: str, svc: Annotated[Services, Depends(services)]) -> ProofPageOut:
    """Take the page down. Safe to repeat. Its address stops working and cannot come back."""
    page, address = svc.review.withdraw_page(company_id)
    record_activity(svc, act.PROOF_PAGE_WITHDRAWN, ActivityCategory.REVIEW)
    found = page_out(page, address)
    if found is None:  # withdraw_page refuses a lead with no page first
        raise ApiError(
            404,
            "not_found",
            say(
                svc.leads.workspace_kind(),
                "This lead has no proof page.",
                "This company has no proof page.",
            ),
        )
    return found


@router.put(
    "/{company_id}/proof-page",
    response_model=ProofPageOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def edit_company_page(
    company_id: str, body: ProofPageEditIn, svc: Annotated[Services, Depends(services)]
) -> ProofPageOut:
    """Edit this company's page in any state. The parts named in the body are replaced; the
    person's words win over a rewrite. A published page changes at once (``live``); a withdrawn
    page is edited but stays down. 409 when ``row_version`` is stale, 422 names the field."""
    page, address, warnings = svc.review.edit_company_page(
        company_id, edit_of(body), restore=body.restore, expected_version=body.row_version
    )
    record_activity(svc, act.PROOF_PAGE_EDITED, ActivityCategory.REVIEW, restore=body.restore)
    found = page_out(page, address, warnings)
    if found is None:  # edit_company_page refuses a company with no page first
        raise ApiError(404, "not_found", "This company has no proof page.")
    return found


@router.get(
    "/{company_id}/proof-page/choices",
    response_model=ProofChoicesOut,
    dependencies=[Depends(require(P.REVIEW_READ))],
)
def proof_choices(company_id: str, svc: Annotated[Services, Depends(services)]) -> ProofChoicesOut:
    """The profile's confirmed achievements a person may add as a piece of work, with the limits.
    Only a job seeker's workspace has pages: a seller's company answers "no proof page"."""
    if svc.leads.workspace_kind() is not WorkspaceKind.JOB_SEEKER:
        raise ApiError(404, "not_found", "This company has no proof page.")
    return ProofChoicesOut(
        achievements=[
            ProofAchievementOut(n=c.n, title=c.title, text=c.text)
            for c in svc.review.proof_choices(company_id)
        ],
        limits=LIMITS,
    )
