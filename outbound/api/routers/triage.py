"""The hot-lead triage page: every hot lead with the one thing to do next (``api.triage``)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from outbound.api.deps import Services, require, services
from outbound.api.schemas import TriageOut, TriageRowOut
from outbound.api.triage import hot_lead_triage
from outbound.domain.permissions import Permission as P

router = APIRouter(prefix="/api", tags=["leads"])


@router.get(
    "/triage/hot-leads", response_model=TriageOut, dependencies=[Depends(require(P.LEADS_READ))]
)
def hot_leads(
    svc: Annotated[Services, Depends(services)], with_domain: bool = False
) -> TriageOut | JSONResponse:
    """Every hot lead, best fit first, with one next action (approve the email, fix a flagged
    one, send the LinkedIn message, add a person, retry, wait, skip by the person's plan, done),
    why, who to contact, what is ready, and the page where the action is done; and how many
    have each action. ``with_domain`` adds each company's website. The same rows the chat tool
    ``outbound_triage_hot_leads`` gives."""
    rows, counts = hot_lead_triage(svc, lambda path: path, with_domain=with_domain)
    found = TriageOut(items=[TriageRowOut.model_validate(r) for r in rows], counts=counts)
    if with_domain:
        return found
    # Asked for nothing extra, the answer is the one it always was: no ``domain`` key at all.
    return JSONResponse(found.model_dump(mode="json", exclude={"items": {"__all__": {"domain"}}}))
