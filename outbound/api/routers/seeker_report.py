"""A job seeker's search report as a PDF, made by code from the workspace's own data."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from outbound.api.deps import Services, record_activity, require, services
from outbound.api.report_pdf import report_response
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory
from outbound.domain.permissions import Permission as P

router = APIRouter(prefix="/api/report", tags=["report"])


@router.get(
    "/job-search.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
    dependencies=[Depends(require(P.REPORTS_READ))],
)
def job_search_report(svc: Annotated[Services, Depends(services)]) -> Response:
    """The report to download. Job search workspaces only; sellers get a plain 404."""
    response = report_response(svc.container, svc.workspace_id)
    record_activity(svc, act.JOB_SEARCH_REPORT_DOWNLOADED, ActivityCategory.OUTREACH)
    return response
