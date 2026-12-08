"""Reading a job seeker's published proof page for the public, with no sign-in.

The address names a workspace by its slug and the page by its secret token. The slug is found
through the platform's repository; the page is then read in that workspace's own unit of work, by
workspace AND token, so row-level security applies as everywhere else. Every case that is not a
published page of an active job-seeker workspace gives the same answer (None): a wrong slug, a
wrong token, a draft, a withdrawn page, a seller's workspace, a closed workspace. A request for a
slug that does not exist still runs the same query, against no workspace, so the paths differ as
little as practical.
"""

from __future__ import annotations

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import Track, WorkspaceKind, WorkspaceStatus
from outbound.domain.proof_page import ProofPageContent
from outbound.domain.track import track_of

_NO_WORKSPACE = "-"  # a key no workspace has: the read finds nothing
_MAX_PART = 100


def _storable(text: str) -> bool:
    """False for text a database cannot hold or compare: a NUL byte, or a lone surrogate (which
    has no UTF-8 form). Decided before any query, so such an address is a plain not-found."""
    if "\x00" in text:
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


class PublicProofPages:
    def __init__(self, platform: PlatformUnitOfWorkFactory, uow_factory: UnitOfWorkFactory) -> None:
        self._platform = platform
        self._uow = uow_factory

    def read(self, slug: str, token: str, *, count: bool) -> tuple[ProofPageContent, Track] | None:
        """The published page and the person's track (which picks the headings; nothing else of
        the profile leaves here), or None. ``count`` adds one view (a GET); a HEAD request passes
        False and counts nothing."""
        slug, token = slug[:_MAX_PART], token[:_MAX_PART]
        if not (_storable(slug) and _storable(token)):
            return None  # text the database refuses (a NUL byte, a lone surrogate) is no address
        with self._platform() as platform:
            workspace = platform.workspaces.by_slug(slug)
        open_to_the_public = (
            workspace is not None
            and workspace.status is WorkspaceStatus.ACTIVE
            and workspace.kind is WorkspaceKind.JOB_SEEKER
        )
        workspace_id = (
            workspace.id if workspace is not None and open_to_the_public else _NO_WORKSPACE
        )
        with self._uow(workspace_id) as uow:
            found = uow.proof_pages.show(token) if count else uow.proof_pages.peek(token)
            uow.commit()  # the view count
        if not (found and workspace is not None and open_to_the_public):
            return None
        return ProofPageContent.from_json(found), track_of(workspace.sender_profile)
