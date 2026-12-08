"""What a job seeker gives to describe themselves (phase 6j): résumé, website, LinkedIn, GitHub.

Only a job-seeker workspace has these; in a seller workspace every route answers 409. The text
read from a source is never returned, only how much of it was read."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from starlette.concurrency import run_in_threadpool

from outbound.api.deps import Services, record_activity, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    CandidateSourceIn,
    CandidateSourceOut,
    CandidateSourcesOut,
    ResumeGlanceOut,
    SuggestedLinkOut,
)
from outbound.domain import activity as act
from outbound.domain.candidate import LIMITS
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import ActivityCategory, CandidateSourceKind
from outbound.domain.errors import InvalidInput
from outbound.domain.permissions import Permission as P
from outbound.domain.resume_glance import glance, site_glance
from outbound.domain.track import assign_track
from outbound.services.candidate import SourcesView, suggest_links
from outbound.services.documents import MAX_UPLOAD_BYTES

_ORDER = list(CandidateSourceKind)
router = APIRouter(prefix="/api/candidate", tags=["candidate"])


def _job_seeker(svc: Services) -> None:
    if not svc.seeker.job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")


def _glance(source: CandidateSource) -> ResumeGlanceOut | None:
    """A read résumé's name, role, years and skills, read by code from its text (no model)."""
    if source.kind is not CandidateSourceKind.RESUME or source.error or not source.text:
        return None
    year = datetime.now(UTC).year
    track, _ = assign_track({}, source.text, year)
    seen = glance(source.text, year, track=track)
    return None if seen.empty else ResumeGlanceOut(**seen.as_dict())


def _out(view: SourcesView) -> CandidateSourcesOut:
    return CandidateSourcesOut(
        sources=[
            CandidateSourceOut(
                id=s.id,
                kind=s.kind,
                url=s.url,
                filename=s.filename,
                characters=len(s.text or ""),
                facts={k: v for k, v in s.facts.items() if k != "links"},  # links: suggested_links
                read_at=s.read_at,
                error=s.error,
                counted=s.counted,
                glance=_glance(s),
                about=(site_glance(s.text) or None)
                if s.kind is CandidateSourceKind.WEBSITE and not s.error
                else None,
            )
            for s in view.sources
        ],
        counted=view.counted,
        needed=view.needed,
        ready=view.ready,
        counted_kinds=sorted({s.kind for s in view.sources if s.counted}, key=_ORDER.index),
        limits={kind.value: limit for kind, limit in LIMITS.items()},
        suggested_links=[
            SuggestedLinkOut(kind=x.kind.value, url=x.url, label=x.label)
            for x in suggest_links(view.sources)
        ],
    )


@router.get(
    "/sources", response_model=CandidateSourcesOut, dependencies=[Depends(require(P.SETTINGS_READ))]
)
def sources(svc: Annotated[Services, Depends(services)]) -> CandidateSourcesOut:
    _job_seeker(svc)
    return _out(svc.seeker.view())


@router.put(
    "/sources/{kind}",
    response_model=CandidateSourcesOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def set_source(
    kind: CandidateSourceKind,
    body: CandidateSourceIn,
    svc: Annotated[Services, Depends(services)],
) -> CandidateSourcesOut:
    """Add a website or GitHub account (the same link again is read again, not added twice), or
    set the LinkedIn address. A website and GitHub are read now; LinkedIn's address is only
    checked."""
    _job_seeker(svc)
    # A plain ``def``: FastAPI runs it in a worker thread, where the database check and the
    # network reads of a site or GitHub may block.
    view = svc.seeker.set_link(kind, body.url)
    record_activity(svc, act.CANDIDATE_SOURCE_ADDED, ActivityCategory.ONBOARDING, kind=kind)
    return _out(view)


@router.post(
    "/sources/{kind}/upload",
    response_model=CandidateSourcesOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
async def upload_source(
    kind: CandidateSourceKind,
    svc: Annotated[Services, Depends(services)],
    file: Annotated[UploadFile, File()],
) -> CandidateSourcesOut:
    """Read a résumé, LinkedIn's "Save to PDF" export (PDF or Word), or another document
    (``kind`` ``document``: PDF, Word, TXT or MD; each one is added). Only the text is kept."""
    if kind not in (
        CandidateSourceKind.RESUME,
        CandidateSourceKind.LINKEDIN,
        CandidateSourceKind.DOCUMENT,
    ):
        raise InvalidInput("Only a résumé, a LinkedIn export or another document can be uploaded.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("The file is larger than 5 MB.")
    # The workspace check queries the database and parsing is blocking, so both run in a worker
    # thread, the check first: a seller's file is never parsed.
    return _out(await run_in_threadpool(_upload, svc, kind, data, file.filename))


def _upload(
    svc: Services, kind: CandidateSourceKind, data: bytes, filename: str | None
) -> SourcesView:
    _job_seeker(svc)
    view = svc.seeker.upload(kind, data, filename)
    record_activity(svc, act.CANDIDATE_SOURCE_ADDED, ActivityCategory.ONBOARDING, kind=kind)
    return view


@router.delete(
    "/sources/{kind}",
    response_model=CandidateSourcesOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def remove_source(
    kind: CandidateSourceKind, svc: Annotated[Services, Depends(services)]
) -> CandidateSourcesOut:
    _job_seeker(svc)
    view = svc.seeker.remove(kind)
    record_activity(svc, act.CANDIDATE_SOURCE_REMOVED, ActivityCategory.ONBOARDING, kind=kind)
    return _out(view)


@router.delete(
    "/sources/id/{source_id}",
    response_model=CandidateSourcesOut,
    dependencies=[Depends(require(P.PROFILE_WRITE))],
)
def remove_source_by_id(
    source_id: str, svc: Annotated[Services, Depends(services)]
) -> CandidateSourcesOut:
    """Remove one source by its id. Another workspace's source answers 404."""
    _job_seeker(svc)
    view = svc.seeker.remove_source(source_id)
    record_activity(svc, act.CANDIDATE_SOURCE_REMOVED, ActivityCategory.ONBOARDING)
    return _out(view)
