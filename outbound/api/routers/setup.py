"""What the workspace still has to set up (Phase 6c)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Response

from outbound.api.deps import Services, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    CampaignDraftOut,
    ProfileDraftIn,
    ProfileDraftOut,
    SetupItemOut,
    SetupOut,
    StoredProfileDraftOut,
)
from outbound.domain.permissions import Permission as P

router = APIRouter(prefix="/api/setup", tags=["setup"])


@router.get("", response_model=SetupOut, dependencies=[Depends(require(P.SETTINGS_READ))])
def setup(svc: Annotated[Services, Depends(services)]) -> SetupOut:
    report = svc.setup.report()
    return SetupOut(
        items=[SetupItemOut.model_validate(i, from_attributes=True) for i in report.items],
        done=report.done,
        next=SetupItemOut.model_validate(report.next, from_attributes=True)
        if report.next
        else None,
    )


@router.post(
    "/profile-draft",
    response_model=ProfileDraftOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def profile_draft(
    svc: Annotated[Services, Depends(services)],
    body: Annotated[ProfileDraftIn | None, Body()] = None,
) -> ProfileDraftOut:
    """Read the company's own website and suggest profile fields. Saves nothing. In a
    job-seeker workspace it reads the sources the person gave, and the body may be empty."""
    if svc.seeker.job_seeker():
        found = svc.drafts.seeker_profile()
    else:
        if body is None:  # a seller's request is unchanged: the body is required
            raise ApiError(422, "invalid_request", "A request body is required.")
        found = svc.drafts.profile(body.website)
    return ProfileDraftOut(
        drafted=found.drafted,
        reason=found.reason,
        fields=found.fields,
        pages=list(found.pages),
    )


@router.get(
    "/profile-draft",
    response_model=StoredProfileDraftOut,
    responses={204: {"description": "No recent draft: the usual answer on a first visit."}},
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def stored_profile_draft(
    svc: Annotated[Services, Depends(services)],
) -> StoredProfileDraftOut | Response:
    """A job seeker's newest drafted profile, kept 24 hours, so a reload does not lose it. 204
    (no body) when there is none, which a new person always meets, so it is not an error; 409
    for a seller (who has no such draft)."""
    if not svc.seeker.job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")
    found = svc.drafts.latest_seeker_draft()
    if found is None:
        return Response(status_code=204)
    return StoredProfileDraftOut(
        fields=found.fields, drafted_at=found.drafted_at, sources_signature=found.sources_signature
    )


@router.post(
    "/campaign-draft",
    response_model=CampaignDraftOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def campaign_draft(svc: Annotated[Services, Depends(services)]) -> CampaignDraftOut:
    """Suggest job titles, an ideal customer and questions from the saved profile. Saves nothing."""
    found = svc.drafts.campaign()
    return CampaignDraftOut(
        drafted=found.drafted,
        reason=found.reason,
        target_titles=list(found.target_titles),
        icp_description=found.icp_description,
        research_questions=list(found.research_questions),
    )
