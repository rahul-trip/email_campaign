"""A job seeker's search report: everything the workspace knows, read once into plain data.

``SeekerReport.build`` reads in a few short transactions and returns a ``ReportData``; nothing is
open while the PDF is drawn (``seeker_report_pdf``). The content is made by code from the
workspace's own rows: no model call, no AI credit. Archived leads are left out. Vendors, sources,
costs and the shared directory never appear in it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CompanyStatus,
    ContactStatus,
    LinkedInState,
    ProofPageState,
    Track,
    WorkspaceKind,
)
from outbound.domain.job_roles import Wish, role_match
from outbound.domain.places import country_of, mentions
from outbound.domain.seeker_report import (
    EmailCheck,
    Gap,
    RoleRow,
    email_verdict,
    initials,
    profile_gaps,
    rank_roles,
    status_words,
    week_steps,
)
from outbound.domain.track import track_of
from outbound.services.review import ReviewService

CARDS = 8  # best roles shown as cards
MAX_ROLE_ROWS = 400
_SKIP_PEOPLE = {
    ContactStatus.UNCONFIRMED,
    ContactStatus.NOT_HERE,
    ContactStatus.OPTED_OUT,
    ContactStatus.FORGOTTEN,
    ContactStatus.BOUNCED,
}


@dataclass(frozen=True)
class Person:
    name: str
    title: str
    linkedin: str


@dataclass(frozen=True)
class RoleCard:
    role: RoleRow
    contact: Person | None
    closeness: str  # "Best match" or "Related"


@dataclass(frozen=True)
class EmailRow:
    company: str
    domain: str
    to_name: str
    to_title: str
    to_address: str
    subject: str
    body: str
    badge: str  # "Ready" or "Check first"
    reasons: tuple[str, ...]
    proof_words: str  # "" when the note links no page
    proof_url: str
    fit: int | None


@dataclass(frozen=True)
class NoteRow:
    person: Person
    note: str
    message: str


@dataclass(frozen=True)
class NoteGroup:
    company: str
    domain: str
    fit: int | None
    notes: tuple[NoteRow, ...]


@dataclass(frozen=True)
class Criterion:
    text: str
    verdict: str  # met, not_met, unknown


@dataclass(frozen=True)
class News:
    text: str
    url: str
    date: str


@dataclass(frozen=True)
class CompanyFile:
    name: str
    domain: str
    fit: int | None
    status: str
    summary: str
    criteria: tuple[Criterion, ...]
    hooks: tuple[str, ...]
    news: tuple[News, ...]
    people: tuple[Person, ...]
    roles: tuple[RoleRow, ...]


@dataclass(frozen=True)
class ScreenedOut:
    name: str
    domain: str
    fit: int | None
    reason: str


@dataclass(frozen=True)
class PassedOn:
    name: str
    domain: str
    score: int | None
    reason: str


@dataclass(frozen=True)
class ReportData:
    generated: date
    name: str
    roles_sought: tuple[str, ...]
    location: str
    notice: str
    tools: tuple[str, ...]
    app_url: str
    tiles: tuple[tuple[int, str], ...]
    steps: tuple[str, ...]
    cards: tuple[RoleCard, ...]
    roles: tuple[RoleRow, ...]
    emails: tuple[EmailRow, ...]
    notes: tuple[NoteGroup, ...]
    gaps: tuple[Gap, ...]
    files: tuple[CompanyFile, ...]
    screened_out: tuple[ScreenedOut, ...]
    passed_on: tuple[PassedOn, ...]
    corporate: bool = False
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def filename(self) -> str:
        return f"job-search-report-{self.generated.isoformat()}.pdf"


def _text(value: Any) -> str:
    return str(value).strip() if isinstance(value, str | int | float) else ""


def _list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [p.strip() for p in value.replace("\n", ";").split(";") if p.strip()]
    if isinstance(value, list | tuple):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _person(contact: Any) -> Person:
    return Person(
        name=contact.full_name or "A person",
        title=contact.title or "",
        linkedin=contact.linkedin_url or "",
    )


class SeekerReport:
    def __init__(
        self, uow_factory: UnitOfWorkFactory, workspace_id: str, public_base_url: str = ""
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        self._base_url = public_base_url

    def build(self, today: date | None = None) -> ReportData:
        """Read the workspace and return its report. Raises ``NotFound`` for any workspace that
        is not a job seeker's."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise NotFound("Report")
            profile = dict(workspace.sender_profile)
            slug = workspace.slug
            resume = uow.candidate_sources.resume_text()
            campaign = uow.campaigns.active()
            brief = dict(campaign.icp_brief or {}) if campaign else {}
            companies, _ = uow.companies.search(limit=5000, archived=False, sort="fit")
            ids = {c.id for c in companies}
            role_sources = uow.companies.with_open_roles()
            discovered = uow.candidates.with_roles()
            contacts = uow.contacts.for_companies(ids)
            notes = uow.linkedin.in_state(LinkedInState.DRAFTED)
            passed = uow.candidates.passed_on()
        queue = ReviewService(self._uow, self._workspace_id, public_base_url=self._base_url).queue(
            limit=500
        )

        wish = Wish.from_profile(profile, resume)
        corporate = track_of(profile) is Track.CORPORATE
        by_id = {c.id: c for c in companies}
        people: dict[str, list[Any]] = {}
        for contact in contacts:
            if contact.status not in _SKIP_PEOPLE:
                people.setdefault(contact.company_id, []).append(contact)

        wanted = _list(brief.get("regions")) or _list(profile.get("geographic_focus"))
        wanted += _list(profile.get("location"))
        home = self._home_country(wanted)
        rows = self._role_rows(role_sources, discovered, by_id, wish)
        ranked = rank_roles(rows, wanted, home_country=home)[:MAX_ROLE_ROWS]
        company_by_domain = {c.domain.casefold(): c.id for c in companies}
        cards = tuple(
            RoleCard(
                role=r,
                contact=self._best_person(
                    people.get(company_by_domain.get(r.domain.casefold(), ""))
                ),
                closeness="Best match" if r.strength == 3 else "Related",
            )
            for r in ranked[:CARDS]
        )

        emails = tuple(self._email(item, corporate) for item in queue if item.company.id in ids)
        groups = self._note_groups(notes, by_id, people)
        gaps = tuple(profile_gaps(profile))
        best = sum(1 for r in ranked if r.strength == 3)
        ready = sum(1 for e in emails if e.badge == "Ready")
        researched = sum(1 for c in companies if c.research)
        n_notes = sum(len(g.notes) for g in groups)
        steps = week_steps(
            roles_to_apply=min(best, CARDS),
            emails_ready=ready,
            emails_to_check=len(emails) - ready,
            linkedin_notes=n_notes,
            gaps=len(gaps),
        )
        files, screened = self._files(companies, people, ranked, company_by_domain)
        app = f"{self._base_url.rstrip('/')}/w/{slug}" if self._base_url.startswith("https") else ""
        return ReportData(
            generated=today or datetime.now(UTC).date(),
            name=_text(profile.get("signature_name")) or workspace.name,
            roles_sought=tuple(_list(profile.get("roles_sought"))),
            location=_text(profile.get("location")),
            notice=_text(profile.get("notice_period")),
            tools=tuple(_list(profile.get("technologies"))[:12]),
            app_url=app,
            tiles=(
                (best, "best roles open now"),
                (ready, "emails ready"),
                (n_notes, "LinkedIn notes drafted"),
                (researched, "companies researched"),
            ),
            steps=tuple(steps),
            cards=cards,
            roles=tuple(ranked),
            emails=emails,
            notes=groups,
            gaps=gaps,
            files=files,
            screened_out=screened,
            passed_on=tuple(
                PassedOn(p.name, p.domain or "", p.screen_score, p.reason or "") for p in passed
            ),
            corporate=corporate,
        )

    # ------------------------------------------------------------------ parts

    @staticmethod
    def _home_country(wanted: list[str]) -> str | None:
        for text in wanted:
            for m in mentions(text, any_case=True):
                if country := country_of(m.name):
                    return country
        return None

    @staticmethod
    def _best_person(found: list[Any] | None) -> Person | None:
        return _person(found[0]) if found else None

    @staticmethod
    def _role_rows(
        sources: list[tuple[str, str | None, str, Any, Any]],
        discovered: list[Any],
        by_id: dict[str, Any],
        wish: Wish,
    ) -> list[RoleRow]:
        """Every stored role, scored again now: a stored ``match`` flag can be out of date."""
        raw: list[tuple[str, str, list[Any]]] = []
        for company_id, name, domain, roles, _ in sources:
            if company_id in by_id and isinstance(roles, list):
                raw.append((name or domain, domain, roles))
        known = {d.casefold() for _, d, _ in raw}
        for cand in discovered:
            if cand.company_id and cand.company_id not in by_id:
                continue
            if (cand.domain or "").casefold() in known:
                continue
            raw.append((cand.name, cand.domain or "", list(cand.roles)))
        out: list[RoleRow] = []
        seen: set[tuple[str, str, str]] = set()
        for name, domain, roles in raw:
            for role in roles:
                if not isinstance(role, dict):
                    continue
                title = _text(role.get("title"))
                if not title:
                    continue
                matched = role_match(title, wish, _text(role.get("team")))
                if matched.strength == 0:
                    continue
                place = _text(role.get("place"))
                key = ((domain or name).casefold(), title.casefold(), place.casefold())
                if key in seen:
                    continue
                seen.add(key)
                remote = role.get("remote")
                out.append(
                    RoleRow(
                        company=name,
                        domain=domain,
                        title=title,
                        place=place,
                        remote=remote if remote in ("yes", "no") else "unknown",
                        published=_text(role.get("published"))[:10],
                        url=_text(role.get("url")) or _text(role.get("listed_on")),
                        strength=matched.strength,
                        why=matched.why,
                        team=_text(role.get("team")),
                    )
                )
        return out

    @staticmethod
    def _email(item: Any, corporate: bool) -> EmailRow:
        message = item.message
        report = message.lint_report or {}
        flagged = bool(report.get("flagged"))
        reasons = tuple(
            str(i.get("message") or "")
            for i in (report.get("issues") or [] if flagged else [])
            if isinstance(i, dict)
        )
        page = item.proof_page
        verdict = email_verdict(
            EmailCheck(
                recipient_title=item.contact.title,
                corporate=corporate,
                flagged_reasons=reasons,
                proof_taken_down=bool(page and page.state is ProofPageState.WITHDRAWN),
                skips=tuple(s.text for s in item.skips),
            )
        )
        proof = ""
        if page is not None:
            proof = {
                ProofPageState.DRAFT: "Proof page: made public when you approve",
                ProofPageState.PUBLISHED: "Proof page: public",
                ProofPageState.WITHDRAWN: "Proof page: taken down",
            }[page.state]
        return EmailRow(
            company=item.company.name or item.company.domain,
            domain=item.company.domain,
            to_name=item.contact.full_name or "",
            to_title=item.contact.title or "",
            to_address=item.address.email or "",
            subject=message.subject,
            body=message.final_body or message.generated_body,
            badge=verdict.badge,
            reasons=verdict.reasons,
            proof_words=proof,
            proof_url=item.proof_address or "",
            fit=item.company.fit_score,
        )

    @staticmethod
    def _note_groups(
        notes: list[Any], by_id: dict[str, Any], people: dict[str, list[Any]]
    ) -> tuple[NoteGroup, ...]:
        contacts = {c.id: c for group in people.values() for c in group}
        grouped: dict[str, list[NoteRow]] = {}
        for n in notes:  # already best ranked person first within a company
            company = by_id.get(n.company_id)
            contact = contacts.get(n.contact_id)
            if company is None or contact is None or company.status is CompanyStatus.DISQUALIFIED:
                continue
            grouped.setdefault(n.company_id, []).append(
                NoteRow(_person(contact), n.note, n.message)
            )
        groups = [
            NoteGroup(
                by_id[cid].name or by_id[cid].domain,
                by_id[cid].domain,
                by_id[cid].fit_score,
                tuple(rows),
            )
            for cid, rows in grouped.items()
        ]
        groups.sort(key=lambda g: (-(g.fit or 0), g.company.casefold()))
        return tuple(groups)

    @staticmethod
    def _files(
        companies: list[Any],
        people: dict[str, list[Any]],
        ranked: list[RoleRow],
        company_by_domain: dict[str, str],
    ) -> tuple[tuple[CompanyFile, ...], tuple[ScreenedOut, ...]]:
        roles_of: dict[str, list[RoleRow]] = {}
        for r in ranked:
            if cid := company_by_domain.get(r.domain.casefold()):
                roles_of.setdefault(cid, []).append(r)
        files: list[CompanyFile] = []
        screened: list[ScreenedOut] = []
        for c in companies:  # best fit first
            name = c.name or c.domain
            if c.status is CompanyStatus.DISQUALIFIED:
                screened.append(ScreenedOut(name, c.domain, c.fit_score, c.fit_reason or ""))
                continue
            if c.status in (CompanyStatus.NEW, CompanyStatus.SUPPRESSED) or not c.research:
                continue
            research = c.research
            qualification = research.get("qualification")
            criteria = qualification.get("criteria") if isinstance(qualification, dict) else []
            news: list[News] = []
            for key in ("news_items", "triggers"):
                for item in research.get(key) or []:
                    if isinstance(item, dict) and item.get("headline"):
                        news.append(
                            News(
                                _text(item.get("headline")),
                                _text(item.get("url")),
                                _text(item.get("date"))[:10],
                            )
                        )
            files.append(
                CompanyFile(
                    name=name,
                    domain=c.domain,
                    fit=c.fit_score,
                    status=status_words(c.status.value, has_linkedin=bool(people.get(c.id))),
                    summary=_text(research.get("summary")),
                    criteria=tuple(
                        Criterion(_text(x.get("criterion")), _text(x.get("verdict")))
                        for x in criteria or []
                        if isinstance(x, dict) and x.get("kind") != "disqualifier"
                    ),
                    hooks=tuple(_list(research.get("hooks"))[:6]),
                    news=tuple(news[:6]),
                    people=tuple(_person(p) for p in people.get(c.id, [])[:8]),
                    roles=tuple(roles_of.get(c.id, [])[:10]),
                )
            )
        return tuple(files), tuple(screened)


def mark(name: str) -> str:
    """The letter that stands in for a company's logo."""
    return initials(name)
