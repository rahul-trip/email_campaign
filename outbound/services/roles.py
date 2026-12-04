"""A job seeker's open roles across every company, closest to what they look for first.

The roles are the ones research stored on each company (``research.open_roles``). How close a
title is gets worked out here, now, from the workspace's current profile, so editing the
profile re-sorts the list without reading anything again.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_roles import REMOTE, Wish, match_strength


@dataclass(frozen=True)
class RoleItem:
    company_id: str
    company_name: str
    domain: str
    title: str
    place: str
    remote: str
    team: str
    published: str
    url: str
    source: str
    closeness: Literal["close", "related"]


@dataclass(frozen=True)
class RolesPage:
    items: list[RoleItem]
    total: int
    close: int
    related: int
    companies: int
    read_at: str | None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _stamp(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return moment.replace(tzinfo=None) if moment.tzinfo else moment


class RolesList:
    def __init__(self, uow_factory: UnitOfWorkFactory, workspace_id: str) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id

    def list(
        self,
        *,
        closeness: Literal["close", "related", "all"] = "all",
        text: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> RolesPage:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise NotFound("Roles")
            wish = Wish.from_profile(workspace.sender_profile)
            rows = uow.companies.with_research()
        needle = (text or "").strip().casefold()
        found: list[RoleItem] = []
        read: list[str] = []
        for company_id, name, domain, research in rows:
            roles = research.get("open_roles")
            if not isinstance(roles, list) or not roles:
                continue
            if isinstance(research.get("open_roles_read_at"), str):
                read.append(research["open_roles_read_at"])
            shown = name or domain
            for role in roles:
                if not isinstance(role, dict):
                    continue
                title = _text(role.get("title"))
                strength = match_strength(title, wish) if title else 0
                if strength == 0:
                    continue
                if needle and needle not in title.casefold() and needle not in shown.casefold():
                    continue
                remote = role.get("remote")
                found.append(
                    RoleItem(
                        company_id=company_id,
                        company_name=shown,
                        domain=domain,
                        title=title,
                        place=_text(role.get("place")),
                        remote=remote if remote in REMOTE else "unknown",
                        team=_text(role.get("team")),
                        published=_text(role.get("published")),
                        url=_text(role.get("url")),
                        source="page" if role.get("source") == "page" else "board",
                        closeness="close" if strength == 3 else "related",
                    )
                )
        close = sum(1 for r in found if r.closeness == "close")
        # Close first; newest first (undated last); then company, then title.
        found.sort(key=lambda r: (r.company_name.casefold(), r.title.casefold()))
        found.sort(key=lambda r: _stamp(r.published) or datetime.min, reverse=True)
        found.sort(key=lambda r: r.published == "")
        found.sort(key=lambda r: r.closeness != "close")
        # (stable sorts: the last key is the strongest)
        kept = found if closeness == "all" else [r for r in found if r.closeness == closeness]
        return RolesPage(
            items=kept[offset : offset + limit],
            total=len(kept),
            close=close,
            related=len(found) - close,
            companies=len({r.company_id for r in found}),
            read_at=max(read, key=lambda s: _stamp(s) or datetime.min) if read else None,
        )
