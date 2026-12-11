"""A person's own product events the web app reports: today, a click on a suggestion to
connect a chat app (``nudge_clicked``). Best-effort, and nothing personal is kept."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from outbound.api.deps import Services, Tenant, record_activity, require, services
from outbound.api.schemas import NudgeClickIn
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory
from outbound.domain.permissions import Permission as P

router = APIRouter(prefix="/api/activity", tags=["activity"])


@router.post("/nudge", status_code=204)
def nudge_clicked(
    body: NudgeClickIn,
    ctx: Annotated[Tenant, Depends(require(P.SETTINGS_READ))],
    svc: Annotated[Services, Depends(services)],
) -> None:
    """Note that a suggestion to connect a chat app was clicked, and where. Every member may
    report it; staff looking in are not counted. Never fails the click."""
    if ctx.principal.superadmin_view:
        return
    record_activity(svc, act.NUDGE_CLICKED, ActivityCategory.INTEGRATIONS, source=body.source)
