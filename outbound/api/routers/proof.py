"""The proof-of-work page of a job seeker's lead: read it, and take it down at any time.

The page beside a note waiting for review is read and edited through the review routes; these two
are for a page that already exists, whatever the note's state. Withdrawing is allowed for anyone
who may write reviews, and permanent: the page's address answers 404 from then on.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from outbound.api.deps import Services, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import ProofContentOut, ProofPageOut
from outbound.domain.entities import ProofPage
from outbound.domain.permissions import Permission as P
from outbound.domain.proof_page import ProofPageContent
from outbound.domain.words import say

router = APIRouter(prefix="/api/companies", tags=["proof pages"])


def page_out(page: ProofPage | None, address: str | None) -> ProofPageOut | None:
    if page is None:
        return None
    return ProofPageOut(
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
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def withdraw_page(company_id: str, svc: Annotated[Services, Depends(services)]) -> ProofPageOut:
    """Take the page down. Safe to repeat. Its address stops working and cannot come back."""
    page, address = svc.review.withdraw_page(company_id)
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
