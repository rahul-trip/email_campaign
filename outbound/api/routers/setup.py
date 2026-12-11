"""What the workspace still has to set up (Phase 6c)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response

from outbound.api.deps import Services, record_activity, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    CampaignDraftOut,
    FindingOut,
    FindingsCountsOut,
    FindingsFillIn,
    FindingsFillOut,
    FindingsOut,
    ProfileDraftIn,
    ProfileDraftOut,
    QuickAnswersOut,
    RegionsForOut,
    ReopenModeIn,
    SetupItemOut,
    SetupOut,
    StoredProfileDraftOut,
    SuggestionOut,
    SuggestionsOut,
)
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory
from outbound.domain.findings import FIELDS
from outbound.domain.permissions import Permission as P
from outbound.domain.suggestions import regions_for_location

router = APIRouter(prefix="/api/setup", tags=["setup"])


@router.get("", response_model=SetupOut, dependencies=[Depends(require(P.SETTINGS_READ))])
def setup(svc: Annotated[Services, Depends(services)]) -> SetupOut:
    report = svc.setup.report()
    svc.activity.record_onboarding_if_complete(
        done=report.ready, workspace_id=svc.workspace_id, user_id=svc.user_id,
        workspace_kind=svc.workspace_kind, actor_role=svc.actor_role, channel=svc.channel,
    )  # fmt: skip
    return SetupOut(
        items=[SetupItemOut.model_validate(i, from_attributes=True) for i in report.items],
        done=report.done,
        next=SetupItemOut.model_validate(report.next, from_attributes=True)
        if report.next
        else None,
        track=report.track,
        reopened=report.reopened,
        reopen_mode=report.reopen_mode,
    )


@router.post(
    "/reopen",
    response_model=SetupOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def reopen(svc: Annotated[Services, Depends(services)]) -> SetupOut:
    """Open the guided setup again from step 1. Deletes nothing. Any kind of workspace."""
    svc.setup.set_reopened(True)
    record_activity(svc, act.SETUP_REOPENED, ActivityCategory.ONBOARDING)
    return setup(svc)


@router.put(
    "/reopen",
    response_model=SetupOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def reopen_mode(body: ReopenModeIn, svc: Annotated[Services, Depends(services)]) -> SetupOut:
    """While setup is reopened, choose how it runs: keep (every step filled from what is saved,
    and a blank answer never replaces a saved one) or fresh (steps open blank). Deletes nothing
    either way: each save keeps what it replaced as an earlier version."""
    if not svc.setup.reopened():
        raise ApiError(
            409, "not_reopened", "Setup is not open again, so there is nothing to choose."
        )
    svc.setup.set_reopened(True, body.mode)
    return setup(svc)


@router.post(
    "/reopen/finish",
    response_model=SetupOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def finish_reopen(svc: Annotated[Services, Depends(services)]) -> SetupOut:
    """The person finished the repeated setup: the reopened state is cleared."""
    svc.setup.set_reopened(False)
    return setup(svc)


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
    seeker = svc.seeker.job_seeker()
    if seeker:
        found = svc.drafts.seeker_profile()
    else:
        if body is None:  # a seller's request is unchanged: the body is required
            raise ApiError(422, "invalid_request", "A request body is required.")
        found = svc.drafts.profile(body.website)
    record_activity(
        svc, act.PROFILE_DRAFTED, ActivityCategory.ONBOARDING,
        mode="seeker" if seeker else "seller", drafted=found.drafted,
    )  # fmt: skip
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


def _seeker_only(svc: Services) -> None:
    if not svc.seeker.job_seeker():
        raise ApiError(404, "not_found", "Not found.")


@router.get(
    "/findings",
    response_model=FindingsOut,
    responses={204: {"description": "No recent draft to show findings from."}},
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def findings(svc: Annotated[Services, Depends(services)]) -> FindingsOut | Response:
    """What the job seeker's sources say, each fact with where it came from, from the kept
    draft (24 hours). 204 when there is none; 404 for a seller."""
    _seeker_only(svc)
    found = svc.drafts.latest_seeker_draft()
    if found is None or found.findings is None:
        return Response(status_code=204)
    body = found.findings["fields"]
    rows: list[FindingOut] = []
    for key, label, section in FIELDS:
        rows.append(
            FindingOut(
                key=key, label=label, section=section, **body.get(key, {"status": "missing"})
            )
        )
    for key, item in body.items():
        if key.startswith("github:"):
            rows.append(FindingOut(key=key, label=f"GitHub {key[7:]}", section="work", **item))
    return FindingsOut(
        sources=found.findings["sources"],
        fields=rows,
        counts=FindingsCountsOut(
            ready=sum(r.status in ("agrees", "single") for r in rows),
            choose=sum(r.status == "choose" for r in rows),
            missing=sum(r.status == "missing" for r in rows),
        ),
        drafted_at=found.drafted_at,
        sources_signature=found.sources_signature,
    )


@router.get(
    "/suggestions",
    response_model=SuggestionsOut,
    responses={204: {"description": "No recent draft to suggest from."}},
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def suggestions(svc: Annotated[Services, Depends(services)]) -> SuggestionsOut | Response:
    """Every onboarding field with what to suggest for it (sections you, work, search): values
    read from the sources with a verified quote, values worked out with a reason, and for what
    nothing can say, ``missing`` with one-tap ``quick_answers``. Nothing is filled in or saved.
    204 when there is no recent draft; 404 for a seller."""
    _seeker_only(svc)
    found = svc.drafts.suggestions()
    if found is None:
        return Response(status_code=204)
    return SuggestionsOut(**found)


@router.get(
    "/quick-answers",
    response_model=QuickAnswersOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def quick_answers(svc: Annotated[Services, Depends(services)]) -> QuickAnswersOut:
    """The one-tap answers for years, kind of company and avoid, for the profile's track. Needs
    no kept draft (the suggestions are 204 without one). Reads and saves nothing; 404 for a
    seller."""
    _seeker_only(svc)
    return QuickAnswersOut(**svc.drafts.quick_answers())


@router.get(
    "/regions-for",
    response_model=RegionsForOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def regions_for(
    svc: Annotated[Services, Depends(services)],
    location: Annotated[str, Query(max_length=200)] = "",
) -> RegionsForOut:
    """The places to look that suit where the person says they live, for the suggestions
    screen after they type it: an Indian city or "India" gives India and Remote; a British one
    the United Kingdom and Remote; one elsewhere in Europe the country, Europe and Remote.
    Empty when the place is not recognised. Reads and saves nothing; 404 for a seller."""
    _seeker_only(svc)
    place = " ".join(location.split())
    found = regions_for_location(place)
    return RegionsForOut(
        location=place,
        suggestions=[
            SuggestionOut(
                value=p,
                sources=[],
                reason=(
                    "Many roles are remote; you can look at those too"
                    if p == "Remote"
                    else f"You live in {place}"
                ),
            )
            for p in found
        ],
    )


@router.post(
    "/findings/fill",
    response_model=FindingsFillOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def fill_from_findings(
    svc: Annotated[Services, Depends(services)], body: FindingsFillIn
) -> FindingsFillOut:
    """The Your profile form's values from the picks. Saves and confirms nothing."""
    _seeker_only(svc)
    values = svc.drafts.fill_from_findings(body.choices, body.include)
    if values is None:
        raise ApiError(409, "no_findings", "There is nothing found to fill from. Draft again.")
    record_activity(svc, act.SETUP_FILLED_FROM_FINDINGS, ActivityCategory.ONBOARDING)
    return FindingsFillOut(fields=values)


@router.post(
    "/campaign-draft",
    response_model=CampaignDraftOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def campaign_draft(svc: Annotated[Services, Depends(services)]) -> CampaignDraftOut:
    """Suggest job titles, an ideal customer and questions from the saved profile. Saves nothing."""
    found = svc.drafts.campaign()
    record_activity(svc, act.CAMPAIGN_DRAFTED, ActivityCategory.ONBOARDING)
    return CampaignDraftOut(
        drafted=found.drafted,
        reason=found.reason,
        target_titles=list(found.target_titles),
        icp_description=found.icp_description,
        research_questions=list(found.research_questions),
    )
