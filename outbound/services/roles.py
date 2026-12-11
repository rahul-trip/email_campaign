"""A job seeker's open roles across every company, closest to what they look for first.

The roles are the ones research stored on each company (``research.open_roles``) and the ones
discovery confirmed on a company's board or careers page (``discovery_candidates.roles``), kept
whether or not the company became a lead: a posting is worth applying to even with nobody to
write to. One list, each role once (by company, title and place). How close a title is gets
worked out here, now, from the workspace's current profile and résumé, so editing the profile
re-sorts the list without reading anything again. ``contact`` says whether there is someone to
write to at the company: ``ready``, ``searching`` (a lead still at work) or ``none``.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_roles import REMOTE, Wish, role_match
from outbound.domain.outcomes import Bucket

Contact = Literal["ready", "searching", "none"]
_CONTACT: dict[Bucket, Contact] = {
    Bucket.READY: "ready",
    Bucket.DONE: "ready",
    Bucket.WORKING: "searching",
    Bucket.DECISION: "searching",
    Bucket.SCREENED_OUT: "none",
}


@dataclass(frozen=True)
class RoleItem:
    company_id: str | None  # None: the company is not a lead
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
    contact: Contact = "none"
    why: str = ""  # why it suits the person, in one line
    listed_on: str = ""  # the page that listed it, a link when it has none of its own


@dataclass(frozen=True)
class YcJobs:
    """A lead the Y Combinator directory found, with its jobs page there. Linked for the
    person to open, never read: YC's terms forbid automated reading (R-72)."""

    company_id: str
    company_name: str
    domain: str
    url: str


@dataclass(frozen=True)
class RolesPage:
    items: list[RoleItem]
    total: int
    close: int
    related: int
    companies: int
    read_at: str | None
    yc_jobs: list[YcJobs] = field(default_factory=list)


def _source(value: object) -> Literal["board", "page", "search_link"]:
    if value == "page":
        return "page"
    return "search_link" if value == "search_link" else "board"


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
        remote: Literal["yes", "no", "unknown"] | None = None,
        posted_days: int | None = None,
        contact: Contact | None = None,
        limit: int = 50,
        offset: int = 0,
        company_id: str | None = None,
    ) -> RolesPage:
        """Open roles across every company, or one lead's with ``company_id``."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise NotFound("Roles")
            wish = Wish.from_profile(workspace.sender_profile, uow.candidate_sources.resume_text())
            rows = uow.companies.with_open_roles(company_id)
            found_by_discovery = uow.candidates.with_roles()
            buckets = uow.companies.buckets()
            nobody = uow.companies.without_a_person()
            yc_pages = uow.candidates.yc_jobs()
            archived = uow.companies.archived()
        needle = (text or "").strip().casefold()
        since = datetime.now() - timedelta(days=posted_days) if posted_days else None
        found: list[RoleItem] = []
        read: list[str] = []
        seen: dict[tuple[str, str, str], int] = {}  # company, title, place -> where it is
        sources: list[tuple[str | None, str, str, list[Any]]] = []
        for company_id, name, domain, roles, read_at in rows:
            if not isinstance(roles, list) or not roles:
                continue
            if isinstance(read_at, str):
                read.append(read_at)
            sources.append((company_id, name or domain, domain, roles))
        hidden = set(archived.values())
        for candidate in found_by_discovery:  # a company that is a lead is listed as the lead
            if candidate.company_id in archived or (candidate.domain or "") in hidden:
                continue  # archived: its roles are not listed either
            if company_id is not None and candidate.company_id != company_id:
                continue
            lead = candidate.company_id if candidate.company_id in buckets else None
            sources.append((lead, candidate.name, candidate.domain or "", list(candidate.roles)))
        for lead_id, shown, domain, roles in sources:
            company_key = (domain or shown).casefold()
            _contact: Contact = "none"
            if lead_id in buckets:  # a lead that found nobody yet says so, even between tries
                bucket = buckets[lead_id]
                nobody_yet = lead_id in nobody and bucket is not Bucket.READY
                _contact = "none" if nobody_yet else _CONTACT[bucket]
            for role in roles:
                if not isinstance(role, dict):
                    continue
                title = _text(role.get("title"))
                url = _text(role.get("url"))
                key = (company_key, title.casefold(), _text(role.get("place")).casefold())
                if key in seen:  # once; a copy with a link gives it to one without
                    at = seen[key]
                    if url and not found[at].url:
                        found[at] = replace(found[at], url=url)
                    continue
                matched = role_match(title, wish, _text(role.get("team"))) if title else None
                strength = matched.strength if matched else 0
                if matched is None or strength == 0:
                    continue
                if needle and needle not in title.casefold() and needle not in shown.casefold():
                    continue
                role_remote = role.get("remote")
                role_remote = role_remote if role_remote in REMOTE else "unknown"
                if remote is not None and role_remote != remote:
                    continue
                if contact is not None and contact != _contact:
                    continue
                if since is not None:  # undated roles are not "posted within"
                    moment = _stamp(_text(role.get("published")))
                    if moment is None or moment.replace(tzinfo=None) < since:
                        continue
                seen[key] = len(found)
                found.append(
                    RoleItem(
                        company_id=lead_id,
                        company_name=shown,
                        domain=domain,
                        title=title,
                        place=_text(role.get("place")),
                        remote=role_remote,
                        team=_text(role.get("team")),
                        published=_text(role.get("published")),
                        url=url,
                        listed_on=_text(role.get("listed_on")),
                        source=_source(role.get("source")),
                        closeness="close" if strength == 3 else "related",
                        contact=_contact,
                        why=matched.why,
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
        names = {company_id: name or domain for company_id, name, domain, _, _ in rows}
        yc_jobs = sorted(
            (
                YcJobs(lead, names.get(lead) or name, domain, url)
                for lead, (name, domain, url) in yc_pages.items()
                if lead in buckets
            ),
            key=lambda y: y.company_name.casefold(),
        )
        return RolesPage(
            items=kept[offset : offset + limit],
            total=len(kept),
            close=close,
            related=len(found) - close,
            companies=len({r.company_id or r.company_name.casefold() for r in found}),
            read_at=max(read, key=lambda s: _stamp(s) or datetime.min) if read else None,
            yc_jobs=yc_jobs,
        )
