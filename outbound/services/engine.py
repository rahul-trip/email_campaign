"""Starting and stopping a workspace's engine: its automatic work.

Stopped, the worker does no automatic lead work, retries or discovery for the workspace. A run a
person starts still runs (``RunService.queue`` is not affected), and the mailbox upkeep keeps
going so opt-outs and bounces are still honoured. A workspace admin may stop and start it; the
platform's staff may too (``AdminService.set_engine``), and a stop by the staff can only be
lifted by the staff.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import Workspace
from outbound.domain.enums import EngineStop, EntityType
from outbound.logging import get_logger

log = get_logger(__name__)


class EngineError(Exception):
    """Refused, with a reason a person can act on."""

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass(frozen=True)
class EngineState:
    running: bool
    stopped_by: EngineStop | None  # workspace (an admin) or platform (the staff)
    stopped_at: datetime | None
    stopped_by_user: str | None


def engine_state(workspace: Workspace | None) -> EngineState:
    if workspace is None:
        return EngineState(True, None, None, None)
    return EngineState(
        workspace.engine_stop is None,
        workspace.engine_stop,
        workspace.engine_stopped_at,
        workspace.engine_stopped_by,
    )


class EngineService:
    def __init__(self, uow_factory: UnitOfWorkFactory, workspace_id: str) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id

    def state(self) -> EngineState:
        with self._uow(self._workspace_id) as uow:
            return engine_state(uow.own_workspace.get())

    def stop(self, user_id: str) -> EngineState:
        with self._uow(self._workspace_id) as uow:
            current = engine_state(uow.own_workspace.get())
            if not current.running:
                return current  # already stopped, by whoever: nothing to do
            done = uow.own_workspace.set_engine(EngineStop.WORKSPACE, by=user_id)
            uow.events.append(
                EntityType.WORKSPACE, self._workspace_id, "engine_stopped", f"user:{user_id}", {}
            )
            uow.commit()
        log.info("engine_stopped", by="workspace")
        return engine_state(done)

    def start(self, user_id: str) -> EngineState:
        with self._uow(self._workspace_id) as uow:
            current = engine_state(uow.own_workspace.get())
            if current.running:
                return current
            if current.stopped_by is EngineStop.PLATFORM:
                raise EngineError(
                    409,
                    "engine_stopped_by_platform",
                    "Outbound's staff stopped the engine for this workspace, so only they can "
                    "start it again. Contact support. You can still start a run yourself.",
                )
            done = uow.own_workspace.set_engine(None, by=None)
            uow.events.append(
                EntityType.WORKSPACE, self._workspace_id, "engine_started", f"user:{user_id}", {}
            )
            uow.commit()
        log.info("engine_started", by="workspace")
        return engine_state(done)
