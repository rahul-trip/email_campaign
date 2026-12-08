"""Records what people do, for the staff's activity log (``user_activity``).

Recording is best-effort: it runs in a transaction of its own, after the action it describes,
and a failure is logged and swallowed, so it never breaks what the person did.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.domain.activity import ONBOARDING_COMPLETED
from outbound.domain.enums import ActivityCategory, ActivityChannel, WorkspaceKind
from outbound.logging import get_logger

log = get_logger(__name__)


class ActivityRecorder:
    # Workspaces known to have finished onboarding, so the setup page asks the database once.
    _onboarded: ClassVar[set[str]] = set()

    def __init__(self, identity: IdentityUnitOfWorkFactory) -> None:
        self._identity = identity

    def record(
        self,
        event: str,
        category: ActivityCategory,
        *,
        channel: ActivityChannel = ActivityChannel.WEB,
        user_id: str | None = None,
        workspace_id: str | None = None,
        workspace_kind: WorkspaceKind | None = None,
        actor_role: str | None = None,
        properties: Mapping[str, Any] | None = None,
        attribution: Mapping[str, Any] | None = None,
    ) -> None:
        """Append one event. ``attribution`` (first touch) is kept on the person only if they
        have none yet. ``properties`` are sanitized by the repository; pass no personal data."""
        try:
            with self._identity() as ids:
                if user_id and attribution:
                    ids.users.set_attribution_if_empty(user_id, attribution)
                if workspace_id and workspace_kind is None:
                    workspace_kind = ids.workspace_kind(workspace_id)
                ids.activity.record(
                    category, event, user_id=user_id, workspace_id=workspace_id,
                    workspace_kind=workspace_kind, actor_role=actor_role, channel=channel,
                    properties=properties,
                )  # fmt: skip
                ids.commit()
        except Exception:  # telemetry must never break the action it describes
            log.warning("user_activity_record_failed", activity_event=event, exc_info=True)

    def record_onboarding_if_complete(
        self,
        *,
        done: bool,
        workspace_id: str,
        user_id: str | None = None,
        workspace_kind: WorkspaceKind | None = None,
        actor_role: str | None = None,
        channel: ActivityChannel = ActivityChannel.WEB,
    ) -> None:
        """Record ``onboarding_completed`` the first time a workspace's setup is done."""
        if not done or workspace_id in self._onboarded:
            return
        try:
            with self._identity() as ids:  # one transaction: the setup screen pays for it
                if not ids.activity.has_event(workspace_id, ONBOARDING_COMPLETED):
                    ids.activity.record(
                        ActivityCategory.ONBOARDING, ONBOARDING_COMPLETED, user_id=user_id,
                        workspace_id=workspace_id,
                        workspace_kind=workspace_kind or ids.workspace_kind(workspace_id),
                        actor_role=actor_role, channel=channel, properties=None,
                    )  # fmt: skip
                    ids.commit()
            self._onboarded.add(workspace_id)
        except Exception:  # telemetry must never break the action it describes
            log.warning(
                "user_activity_record_failed", activity_event=ONBOARDING_COMPLETED, exc_info=True
            )
