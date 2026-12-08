"""The public proof-of-work page: ``GET /p/{workspace_slug}/{token}``. No sign-in; the secret
token in the address is the key, and only a published page of an active job-seeker workspace
answers 200. Every other address gets the same 404 page. The token is never logged: the request
log prints the route template, and the log filter masks any path that reaches a log line.
GET /fonts/... is the page's one font: a single fixed file, with no folder behind it."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from outbound.api.proof_html import (
    FONT,
    FONT_HEADERS,
    FONT_PATH,
    HEADERS,
    render_not_found,
    render_page,
)
from outbound.domain.proof_page import proof_address

router = APIRouter(tags=["public"])


@router.api_route("/p/{workspace_slug}/{token}", methods=["GET", "HEAD"], include_in_schema=False)
async def proof_page(workspace_slug: str, token: str, request: Request) -> Response:
    found = await run_in_threadpool(
        request.app.state.public_pages.read,
        workspace_slug,
        token,
        count=request.method == "GET",  # a HEAD request never counts a view
    )
    if found is None:
        return Response(render_not_found(), 404, HEADERS, media_type="text/html")
    settings = request.app.state.container.settings
    address = proof_address(settings.app_base_url, workspace_slug, token) or (
        f"{request.url.scheme}://{request.url.netloc}{request.url.path}"
    )
    content, track = found
    page = render_page(content, support_email=settings.support_email, address=address, track=track)
    return Response(page, 200, HEADERS, media_type="text/html")


@router.api_route("/p", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route("/p/{anything:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def not_a_page(anything: str = "") -> Response:
    """Every other address under /p/ (the bare /p/, an empty token, a slash or a dot segment in
    it, a deeper path): the same 404 page as a page that is not there."""
    return Response(render_not_found(), 404, HEADERS, media_type="text/html")


@router.get(FONT_PATH, include_in_schema=False)
def page_font() -> Response:
    return Response(FONT, 200, FONT_HEADERS, media_type="font/woff2")
