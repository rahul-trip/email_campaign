"""Note that a person used a workspace, so automatic discovery can tell an abandoned one.

Called where the API resolves a request's workspace and where an MCP tool opens one. Best effort:
it never raises, holds no transaction over a network call, and writes at most once an hour per
workspace and process (and the write itself is conditional, so several processes agree).
"""

from __future__ import annotations

from datetime import timedelta

from outbound.bootstrap import Container
from outbound.db.types import utcnow
from outbound.logging import get_logger
from outbound.services.identity import WorkspaceCheck

log = get_logger(__name__)

STAMP_EVERY = timedelta(hours=1)
_noted: dict[str, object] = {}  # workspace id -> when this process last wrote (or tried)


def stale(check: WorkspaceCheck) -> bool:
    """The stamp read while signing in is missing or older than an hour: worth a write."""
    seen = check.last_used_at
    return seen is None or utcnow() - seen >= STAMP_EVERY


def note_use(container: Container, workspace_id: str) -> None:
    """Stamp ``workspaces.last_used_at`` unless it was stamped in the last hour."""
    now = utcnow()
    seen = _noted.get(workspace_id)
    if seen is not None and now - seen < STAMP_EVERY:  # type: ignore[operator]
        return
    _noted[workspace_id] = now
    try:
        with container.uow(workspace_id) as uow:
            if uow.own_workspace.touch_used(now, STAMP_EVERY):
                uow.commit()
    except Exception:
        log.warning("last_used_not_stamped", workspace_id=workspace_id[:64], exc_info=True)
