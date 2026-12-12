"""The job search report as a PDF response, for the person's own route and the staff's."""

from __future__ import annotations

from fastapi import Response

from outbound.api.errors import ApiError
from outbound.bootstrap import Container
from outbound.db.errors import NotFound
from outbound.logging import get_logger
from outbound.services.seeker_report import SeekerReport
from outbound.services.seeker_report_pdf import render_pdf

log = get_logger(__name__)

NOT_AVAILABLE = "The job search report is only available for job search workspaces."


def report_response(
    container: Container, workspace_id: str, *, read_only: bool = False
) -> Response:
    """Read the workspace (short transactions, closed), then draw: no transaction is open while
    the PDF is made."""
    uow = container.uow.reading_only() if read_only else container.uow
    try:
        data = SeekerReport(uow, workspace_id, container.settings.app_base_url).build()
    except NotFound:
        raise ApiError(404, "report_not_available", NOT_AVAILABLE) from None
    try:
        pdf = render_pdf(data)
    except Exception:
        log.exception("report_pdf_failed", workspace_id=workspace_id)
        raise ApiError(
            500, "report_failed", "The report could not be made just now. Try again in a minute."
        ) from None
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{data.filename}"',
            "Cache-Control": "no-store",
        },
    )
