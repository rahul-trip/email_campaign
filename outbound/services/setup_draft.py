"""Suggestions for a new workspace's profile and campaign (onboarding).

Nothing here saves a profile or a campaign: it returns what the model read, and the person
checks, corrects and confirms it (``SettingsService.update_sender_profile`` sets
``reviewed_at``, never this). The only write is one ``profile_drafted`` event, which is also
how the daily limit is counted. A missing model or search provider, an unreadable site or an
unusable answer is a result (``drafted=False`` and a reason), not an error: the screen then
shows the blank form it always had.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import OPERATOR
from outbound.domain.candidate import cut_clean, sources_signature, split_line
from outbound.domain.company_size import SizeClass
from outbound.domain.domains import is_free_mail, is_platform, registrable_domain
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind, EntityType, Track, WorkspaceKind
from outbound.domain.errors import InvalidInput
from outbound.domain.findings import Origin, build_findings, label_of
from outbound.domain.private_terms import parse_terms, scrubbed, scrubbed_sources, verified_terms
from outbound.domain.profile_lists import (
    AVOID_COMPANIES,
    MAX_NAME_CHARS,
    PRIVATE_TERMS,
    for_prompt,
    terms_of,
    without_title_terms,
)
from outbound.domain.resume_glance import employer_name, employers_in, glance
from outbound.domain.sender_claims import remove_claims
from outbound.domain.site_pages import OWN_SITE_WORDS, pick_pages
from outbound.domain.suggestions import build_suggestions, quick_answers_for
from outbound.domain.timezones import zone_for
from outbound.domain.track import TRACK_KEY, assign_track, track_of
from outbound.logging import get_logger
from outbound.prompts.setup import (
    CAMPAIGN_SYSTEM_PROMPT,
    PROFILE_SYSTEM_PROMPT,
    campaign_user_prompt,
    profile_user_prompt,
)
from outbound.prompts.tracks import profile_for, seeker_for
from outbound.providers.corporate_groups import group_for, normalise_name
from outbound.providers.errors import ProviderError
from outbound.providers.llm_json import ask_json
from outbound.providers.ports import GroupRegistry, LlmClient, PageText, SearchProvider

log = get_logger(__name__)

PAGE_PATHS = ("", "/about", "/contact", "/customers", "/products")  # five URLs = one extract credit
# Up to this many more pages, picked from the links those five hold (asking for the links costs
# nothing more): one more extract credit at most.
MORE_PAGES = 5
DAILY_LIMIT = 5
EVENT = "profile_drafted"
ITEM_CHARS = 200
MAX_AVOID = 40  # companies proposed to avoid
MAX_GROUP_LOOKUPS = 2  # current employers looked up in the legal-group register
STORED_HOURS = 24  # a job seeker's draft is kept this long for the screen to show again
MAX_STORED_CHARS = 30_000
# The same limits as ``SenderProfileIn``.
_TEXT = {
    "company_name": 200, "industry": 200, "mission": 1000, "geographic_focus": 500,
    "narrative": 8000, "legal_name": 300, "postal_address": 500, "registration_details": 500,
    "contact_info": 500,
}  # fmt: skip
_LISTS = {"value_propositions": 6, "case_studies": 6, "technologies": 8, "target_verticals": 8}
# A job seeker's profile: the same keys, read from their sources (``CandidateProfile``).
_SEEKER_TEXT = {
    "company_name": 200, "signature_name": 200, "signature_title": 200, "industry": 200,
    "mission": 1000, "geographic_focus": 500, "narrative": 8000, "notice_period": 200,
    "overlap_hours": 200, "location": 200,
}  # fmt: skip
_SEEKER_LISTS = {**_LISTS, "roles_sought": 10}
_SOURCE_LABELS = {
    CandidateSourceKind.RESUME: "Résumé",
    CandidateSourceKind.WEBSITE: "Website",
    CandidateSourceKind.LINKEDIN: "LinkedIn export",
    CandidateSourceKind.GITHUB: "GitHub account",
    CandidateSourceKind.DOCUMENT: "Other document",
}


def _source_label(source: CandidateSource) -> str:
    """What a source is called in the prompt: its kind and where it came from. A link or a file
    name may be anyone's text; the prompt builder puts the label inside the fence."""
    named = (source.url or source.filename or "")[:100]
    return f"{_SOURCE_LABELS[source.kind]} ({named})" if named else _SOURCE_LABELS[source.kind]


class _Reply(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ProfileReply(_Reply):
    company_name: str = ""
    industry: str = ""
    mission: str = ""
    geographic_focus: str = ""
    narrative: str = ""
    legal_name: str = ""
    postal_address: str = ""
    registration_details: str = ""
    contact_info: str = ""
    value_propositions: list[str] = Field(default_factory=list)
    case_studies: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    target_verticals: list[str] = Field(default_factory=list)


class SeekerReply(_Reply):
    company_name: str = ""
    signature_name: str = ""
    signature_title: str = ""
    industry: str = ""
    mission: str = ""
    geographic_focus: str = ""
    narrative: str = ""
    notice_period: str = ""
    overlap_hours: str = ""
    location: str = ""
    value_propositions: list[str] = Field(default_factory=list)
    case_studies: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    target_verticals: list[str] = Field(default_factory=list)
    roles_sought: list[str] = Field(default_factory=list)
    years: Any = None
    candidates: Any = None  # per fact: [{value, source, quote}], checked by ``build_findings``
    private_terms: Any = None  # the corporate track only, checked by ``verified_terms``
    employers: Any = None  # likewise: [{name, current}], checked against the résumé


class CampaignReply(_Reply):
    target_titles: list[str] = Field(default_factory=list)
    icp_description: str = ""
    research_questions: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ProfileDraft:
    drafted: bool
    reason: (
        str | None
    )  # no_model, no_search, bad_website, site_unreadable, model_failed, daily_limit;
    # a job seeker's: nothing_readable, model_unavailable
    fields: dict[str, Any]
    pages: tuple[str, ...]


@dataclass(frozen=True)
class StoredDraft:
    fields: dict[str, Any]
    drafted_at: datetime
    sources_signature: str
    findings: dict[str, Any] | None = None  # ``domain.findings.build_findings``


@dataclass(frozen=True)
class CampaignDraft:
    drafted: bool
    reason: str | None  # no_model, profile_empty, model_failed
    target_titles: tuple[str, ...] = ()
    icp_description: str = ""
    research_questions: tuple[str, ...] = ()


def _items(values: list[str], limit: int) -> list[str]:
    seen: dict[str, None] = {}
    for value in values:
        text = str(value).strip()[:ITEM_CHARS]
        if text:
            seen.setdefault(text)
    return list(seen)[:limit]


def _seeker_items(values: list[str], limit: int) -> list[str]:
    """A job seeker's drafted list: lines cut at a clause or sentence, never inside a word, a
    long line split into facts rather than lost (``domain.candidate.split_line``)."""
    seen: dict[str, None] = {}
    for value in values:
        for line in split_line(str(value), ITEM_CHARS):
            seen.setdefault(line)
    return list(seen)[:limit]


class SetupDrafts:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        workspace_id: str,
        *,
        search: SearchProvider | None,
        llm: LlmClient | None,
        groups: GroupRegistry | None = None,
        actor: str = OPERATOR,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        self._search = search
        self._llm = llm
        self._groups = groups
        self._actor = actor
        self._now = now

    def profile(self, website: str) -> ProfileDraft:
        def no(reason: str) -> ProfileDraft:
            return ProfileDraft(False, reason, {}, ())

        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            saved = str(workspace.sender_profile.get("domain") or "") if workspace else ""
            recent = uow.events.latest(EntityType.WORKSPACE, self._workspace_id, EVENT, DAILY_LIMIT)
        domain = registrable_domain(website) if website.strip() else registrable_domain(saved)
        if not domain:
            return no("bad_website")
        if self._llm is None:
            return no("no_model")
        if self._search is None:
            return no("no_search")
        if len(recent) >= DAILY_LIMIT and self._now() - recent[0].created_at < timedelta(hours=24):
            return no("daily_limit")

        try:  # no transaction is open while the network is used
            extracted = self._search.extract(
                [f"https://{domain}{p}" for p in PAGE_PATHS], links=True
            )
        except ProviderError as error:
            log.warning("profile_draft_failed", step="pages", reason=str(error)[:200])
            return no("site_unreadable")
        pages = {p.url: p.text for p in extracted if p.text.strip()}
        if pages:
            pages |= self._more_pages(self._search, domain, extracted, set(pages))
        if not pages:
            return no("site_unreadable")
        try:
            reply = ask_json(
                self._llm,
                PROFILE_SYSTEM_PROMPT,
                profile_user_prompt(domain, pages),
                ProfileReply,
                temperature=0.2,
            )
        except ProviderError as error:
            log.warning("profile_draft_failed", step="model", reason=str(error)[:200])
            return no("model_failed")

        fields: dict[str, Any] = {}
        for key, limit in _TEXT.items():
            value = str(getattr(reply, key)).strip()[:limit]
            if value:
                fields[key] = value
        for key, limit in _LISTS.items():
            items = _items(getattr(reply, key), limit)
            if items:
                fields[key] = items
        fields["domain"] = domain  # ours, never the model's

        with self._uow(self._workspace_id) as uow:
            uow.events.append(
                EntityType.WORKSPACE,
                self._workspace_id,
                EVENT,
                self._actor,
                {"domain": domain, "pages": len(pages), "fields": sorted(fields)},
            )
            uow.commit()
        log.info("profile_drafted", pages=len(pages), fields=len(fields))
        return ProfileDraft(True, None, fields, tuple(pages))

    def _more_pages(
        self, search: SearchProvider, domain: str, extracted: list[PageText], read: set[str]
    ) -> dict[str, str]:
        """The customers, case-study, pricing, solutions and similar pages the site's own links
        point to, read in one more extract call; none when the site names none or the read
        fails (the five fixed pages are enough then)."""
        links = [(link.text, link.url) for page in extracted for link in page.links]
        picked = pick_pages(links, domain, OWN_SITE_WORDS, MORE_PAGES, exclude=read)
        if not picked:
            return {}
        try:
            more = search.extract(picked)
        except ProviderError as error:  # the draft still works from what was read
            log.warning("profile_more_pages_unread", reason=str(error)[:200])
            return {}
        return {p.url: p.text for p in more if p.text.strip()}

    def seeker_profile(self) -> ProfileDraft:
        """A job seeker's profile, drafted from the sources they gave (read earlier, so no
        page is fetched here). Needs at least one source with text or GitHub facts."""

        def no(reason: str) -> ProfileDraft:
            return ProfileDraft(False, reason, {}, ())

        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            sources = uow.candidate_sources.all()
            recent = uow.events.latest(EntityType.WORKSPACE, self._workspace_id, EVENT, DAILY_LIMIT)
        if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
            raise InvalidInput("This is only for a job-seeker workspace.")
        usable = [s for s in sources if s.usable]
        # The terms already saved never reach the model again.
        private = terms_of(workspace.sender_profile)
        shown = scrubbed_sources(usable, private)
        material = [(_source_label(s), s.text or _github_text(s.facts)) for s in shown]
        origins = _origins(list(shown), [text for _, text in material])
        if not any(s.counted for s in usable):  # a document alone is not a source to start from
            raise InvalidInput(
                "Add your résumé, website or GitHub first: there is nothing to read yet."
            )
        if not any(text.strip() for _, text in material):
            return no("nothing_readable")
        if self._llm is None:
            return no("no_model")
        if len(recent) >= DAILY_LIMIT and self._now() - recent[0].created_at < timedelta(hours=24):
            return no("daily_limit")
        saved = workspace.sender_profile
        drafted_as = assign_track(saved, _resume_of(usable), utcnow().year)[0]
        drafting = profile_for(drafted_as)
        try:  # no transaction is open while the model is asked
            reply = ask_json(
                self._llm,
                drafting.SEEKER_PROFILE_SYSTEM_PROMPT,
                drafting.seeker_profile_user_prompt(material),
                SeekerReply,
                temperature=0.2,
            )
        except ProviderError as error:
            log.warning("profile_draft_failed", step="model", reason=str(error)[:200])
            return no("model_unavailable")  # the sources were read; the model was not there

        fields: dict[str, Any] = {}
        for key, limit in _SEEKER_TEXT.items():
            value = cut_clean(str(getattr(reply, key)).strip(), limit)
            if value:
                fields[key] = value
        for key, limit in _SEEKER_LISTS.items():
            items = _seeker_items(getattr(reply, key), limit)
            if items:
                fields[key] = items
        years = _years(reply.years)
        if years is not None:
            fields["years"] = years
        _without_guesses(fields, "\n".join(text for _, text in material))
        zone = zone_for(str(fields.get("location") or ""))
        if zone:  # a proposal only; the person's own timezone is never read by a model
            fields["timezone"] = zone
        if drafted_as is Track.CORPORATE:
            raw = _resume_of(usable) or ""  # a quote is checked against what the person wrote
            found = verified_terms(reply.private_terms, raw)
            terms = without_title_terms(parse_terms([asdict(t) for t in (*private, *found)]))
            fields = scrubbed(fields, terms)
            fields[PRIVATE_TERMS] = [asdict(t) for t in terms]
            fields[AVOID_COMPANIES] = _avoid_proposals(reply.employers, raw, self._groups)
        # The drafted headline leads where sources also give a job title: the person picks.
        resume = _resume_of(usable)
        track, _ = assign_track(fields, resume, utcnow().year)
        findings = build_findings(
            reply.candidates,
            origins,
            accept=_accept,
            prefer={"signature_title": fields.get("signature_title")},
            year=utcnow().year,
            track=track,
        )
        used = sorted(s.kind.value for s in usable)
        with self._uow(self._workspace_id) as uow:
            uow.events.append(
                EntityType.WORKSPACE,
                self._workspace_id,
                EVENT,
                self._actor,
                {
                    "sources": used,
                    "fields": sorted(fields),
                    "draft": fields if len(json.dumps(fields)) <= MAX_STORED_CHARS else None,
                    "sources_signature": sources_signature(usable),
                    "findings": findings if len(json.dumps(findings)) <= MAX_STORED_CHARS else None,
                },
            )  # fmt: skip
            uow.commit()
        log.info("profile_drafted", sources=len(material), fields=len(fields))
        return ProfileDraft(True, None, fields, ())

    def latest_seeker_draft(self) -> StoredDraft | None:
        """The newest drafted profile of a job seeker, if it is under 24 hours old."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            if workspace is None or workspace.kind is not WorkspaceKind.JOB_SEEKER:
                raise InvalidInput("This is only for a job-seeker workspace.")
            events = uow.events.latest(EntityType.WORKSPACE, self._workspace_id, EVENT, DAILY_LIMIT)
            resume = _resume_of([s for s in uow.candidate_sources.all() if s.usable])
            profile = dict(workspace.sender_profile)
        for event in reversed(events):
            draft = event.data.get("draft")
            if not isinstance(draft, dict):
                continue
            if self._now() - event.created_at >= timedelta(hours=STORED_HOURS):
                return None
            signature = str(event.data.get("sources_signature", ""))
            found = event.data.get("findings")
            if (
                not draft.get(AVOID_COMPANIES)
                and not profile.get(AVOID_COMPANIES)
                and resume
                and assign_track({**profile, **draft}, resume, utcnow().year)[0] is Track.CORPORATE
            ):
                # The model named no employer: propose the résumé's latest (the person confirms).
                proposed = _avoid_proposals([], resume)
                if proposed:
                    draft = {**draft, AVOID_COMPANIES: proposed}
            return StoredDraft(
                draft, event.created_at, signature, found if isinstance(found, dict) else None
            )
        return None

    def quick_answers(self) -> dict[str, Any]:
        """The one-tap answers (years, kind, avoid) for the track the profile has, with or
        without a kept draft: the Settings profile page shows them for blank fields."""
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            usable = [s for s in uow.candidate_sources.all() if s.usable]
        profile = dict(workspace.sender_profile) if workspace else {}
        track = (
            track_of(profile)
            if TRACK_KEY in profile
            else assign_track(profile, _resume_of(usable), utcnow().year)[0]
        )
        return {"track": track, "answers": quick_answers_for(track)}

    def suggestions(self) -> dict[str, Any] | None:
        """Every onboarding field with what to suggest for it (``domain.suggestions``), from the
        kept draft, the sources it read and what is saved now; None when there is no kept draft
        with findings. Saves nothing and fills nothing in. No model is asked."""
        stored = self.latest_seeker_draft()
        if stored is None or stored.findings is None:
            return None
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            usable = [s for s in uow.candidate_sources.all() if s.usable]
            campaign = uow.campaigns.active()
        profile = dict(workspace.sender_profile) if workspace else {}
        brief = (campaign.icp_brief if campaign else None) or {}
        written = campaign is not None and bool(campaign.icp_description)  # not the blank default
        saved = {
            "target_titles": list(campaign.target_titles) if campaign and written else [],
            "icp_description": campaign.icp_description if campaign else "",
            "size_classes": brief.get("size_classes") or [],
        }
        origins = _origins(usable, [s.text or _github_text(s.facts) for s in usable])
        # The track is stored on the first save; until then it is what the draft was made as.
        track = (
            track_of(profile)
            if TRACK_KEY in profile
            else assign_track(profile, _resume_of(usable), utcnow().year)[0]
        )
        return {
            "track": track,
            "sources": stored.findings["sources"],
            "sections": build_suggestions(
                stored.findings, stored.fields, origins, profile, saved, year=utcnow().year
            ),
            "drafted_at": stored.drafted_at,
            "sources_signature": stored.sources_signature,
        }

    def fill_from_findings(
        self, choices: dict[str, Any], include: dict[str, bool]
    ) -> dict[str, Any] | None:
        """The profile form's values from the kept draft and the person's picks, or None when
        there is no kept draft with findings. Saves nothing and confirms nothing. A fact with no
        verified source is left out; one the person unticked is left out; where sources
        disagree the pick (an option's number or its value) wins, else the best-supported."""
        stored = self.latest_seeker_draft()
        if stored is None or stored.findings is None:
            return None
        out = dict(stored.fields)
        for key, body in stored.findings["fields"].items():
            if ":" in key:  # github:<login> and search:<fact> are not profile fields
                continue
            if include.get(key) is False or body["status"] == "missing":
                out.pop(key, None)
                continue
            if body["status"] == "choose":
                options = body["options"]
                pick = choices.get(key)
                if isinstance(pick, int) and not isinstance(pick, bool):
                    if not 0 <= pick < len(options):
                        raise InvalidInput("That choice is not one of the options.")
                    value: Any = options[pick]["value"]
                else:
                    value = pick if pick not in (None, "") else options[0]["value"]
            else:
                value = body["value"]
            if key == "years":
                value = _years(value)
                if value is None:
                    out.pop(key, None)
                    continue
            elif key in _SEEKER_LISTS:
                value = _seeker_items(list(value) if isinstance(value, list) else [value], 99)
                value = value[: _SEEKER_LISTS[key]]
            else:
                value = cut_clean(str(value).strip(), _SEEKER_TEXT.get(key, 500))
            out[key] = value
        return out

    def campaign(self) -> CampaignDraft:
        with self._uow(self._workspace_id) as uow:
            workspace = uow.workspace()
            profile = dict(workspace.sender_profile) if workspace else {}
            seeker = workspace is not None and workspace.kind is WorkspaceKind.JOB_SEEKER
        if not any(
            profile.get(k) for k in ("narrative", "value_propositions", "industry", "mission")
        ):
            return CampaignDraft(False, "profile_empty")
        if self._llm is None:
            return CampaignDraft(False, "no_model")
        private = terms_of(profile)
        profile = for_prompt(profile)
        seeker_prompts = seeker_for(track_of(profile))
        try:
            reply = ask_json(
                self._llm,
                seeker_prompts.SEEKER_CAMPAIGN_SYSTEM_PROMPT if seeker else CAMPAIGN_SYSTEM_PROMPT,
                (seeker_prompts.seeker_campaign_user_prompt if seeker else campaign_user_prompt)(
                    profile
                ),
                CampaignReply,
                temperature=0.2,
            )
        except ProviderError as error:
            log.warning("campaign_draft_failed", reason=str(error)[:200])
            return CampaignDraft(False, "model_failed")
        return CampaignDraft(
            True,
            None,
            tuple(scrubbed(_items(reply.target_titles, 6), private)),
            scrubbed(reply.icp_description.strip(), private)[:1000],
            tuple(scrubbed(_items(reply.research_questions, 3), private)),
        )


def _avoid_proposals(
    employers: Any, resume: str, registry: GroupRegistry | None = None
) -> list[dict[str, Any]]:
    """The companies to propose never contacting: the current employer and its whole group,
    ticked; each former employer, unticked. Only names the résumé really says. A domain is ours
    (the curated groups) or empty, never the model's. Last, the legal group the ``registry`` gives
    for a current employer: unticked and with no domain."""
    said = " ".join(resume.split())
    named: dict[str, bool] = {}  # name -> current
    for row in employers if isinstance(employers, list) else []:
        if not isinstance(row, dict):
            continue
        name = " ".join(str(row.get("name") or "").split())[:MAX_NAME_CHARS]
        if name and not employer_name(name, Track.CORPORATE):
            continue  # a job title or department the model took for an employer
        if name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", said, re.IGNORECASE):
            named[name] = named.get(name, False) or row.get("current") is True
    known = {normalise_name(n) for n in named}
    for name, current in employers_in(resume, utcnow().year):  # the dated jobs the model missed
        if normalise_name(name) not in known:
            known.add(normalise_name(name))
            named[name] = current
    if not named:  # nothing dated or named: the résumé's latest is the current one
        latest = glance(resume, utcnow().year, track=Track.CORPORATE).employer
        if latest:
            named[latest] = True
    out: dict[str, dict[str, Any]] = {}
    for name, current in sorted(named.items(), key=lambda item: not item[1]):
        # A shared service (github.com) is refused when the list is saved: never proposed.
        group = [
            p for p in group_for(name) if not (is_platform(p.domain) or is_free_mail(p.domain))
        ]
        if current and group:
            rows = [(p.group, p.domain) for p in group]
        else:
            wanted = normalise_name(name).replace(" ", "")
            own = [p.domain for p in group if p.domain.split(".")[0] == wanted]
            only = group[0].domain if len(group) == 1 else ""
            rows = [(name, own[0] if own else only)]
        for shown, domain in rows:
            out.setdefault(
                domain or normalise_name(shown),
                {
                    "name": shown,
                    "domain": domain,
                    "relation": "current" if current else "former",
                    "avoid": current,
                },
            )
    if registry is not None:
        _add_registered(out, [n for n, current in named.items() if current], registry)
    merged: dict[tuple[str, str], dict[str, Any]] = {}  # exact duplicates only: name and domain
    for row in out.values():
        key = (normalise_name(row["name"]), str(row["domain"]).lower())
        kept = merged.setdefault(key, row)
        if kept is not row:
            kept["avoid"] = kept["avoid"] or row["avoid"]
    return list(merged.values())[:MAX_AVOID]


def _add_registered(
    out: dict[str, dict[str, Any]], current: list[str], registry: GroupRegistry
) -> None:
    """Add the current employers' registered group companies not proposed already. Unticked:
    the register gives no website, and a ticked row needs one. A failed lookup adds nothing."""
    known = {normalise_name(row["name"]) for row in out.values()}
    known |= {normalise_name(name) for name in current}
    for employer in current[:MAX_GROUP_LOOKUPS]:
        try:
            members = registry.members(employer)
        except ProviderError as error:
            log.warning("group_lookup_failed", reason=str(error)[:200])
            continue
        for member in members:
            name = member.name[:MAX_NAME_CHARS].strip()
            key = normalise_name(name)
            if key and key not in known:
                known.add(key)
                out.setdefault(
                    key, {"name": name, "domain": "", "relation": "current", "avoid": False}
                )


def _resume_of(sources: list[CandidateSource]) -> str | None:
    return next((s.text for s in sources if s.kind is CandidateSourceKind.RESUME), None)


def _origins(usable: list[CandidateSource], texts: list[str]) -> list[Origin]:
    """The sources as the model saw them: numbered from 1, each with its text."""
    return [
        Origin(
            n,
            s.kind.value,
            label_of(s.kind.value, s.url, s.filename, s.facts),
            text,
            s.url,
            s.facts,
        )
        for n, (s, text) in enumerate(zip(usable, texts, strict=True), 1)
    ]


def _accept(key: str, value: Any, origin: Origin) -> bool:
    """The same guards as ``_without_guesses``, for one candidate and the source it quotes."""
    if key == "location":
        parts = [p.strip().lower() for p in str(value).split(",") if p.strip()]
        return any(p in origin.text.lower() for p in parts)
    if key == "company_sizes":
        return str(value).casefold() in {c.value for c in SizeClass}
    if key == "case_studies":
        return bool(
            remove_claims(str(value), {"location": ""}, sources=origin.text, third_person=True)
        )
    return True


_PROSE = ("narrative", "mission", "industry", "geographic_focus")


def _without_guesses(fields: dict[str, Any], source_text: str) -> None:
    """A drafted profile says where the person lives only when a source does, and states nothing
    else about them (a language, permit, age, gender, nationality) that the sources do not. A
    model guesses these from a name or a college; this takes the guess out, in place."""
    where = str(fields.get("location") or "")
    parts = [p.strip().lower() for p in where.split(",") if p.strip()]
    if where and not any(p in source_text.lower() for p in parts):
        del fields["location"]
    sender = {"location": fields.get("location", "")}
    for key in _PROSE:
        text = str(fields.get(key) or "")
        if text:
            kept = remove_claims(text, sender, sources=source_text, third_person=True)
            if kept:
                fields[key] = kept
            else:
                del fields[key]
    for key in ("value_propositions", "case_studies"):
        if key in fields:
            cleaned = [
                remove_claims(str(x), sender, sources=source_text, third_person=True)
                for x in fields[key]
            ]
            kept_items = [x for x in cleaned if x]
            if kept_items:
                fields[key] = kept_items
            else:
                del fields[key]


def _years(value: Any) -> int | None:
    """A whole number of years from 0 to 60, or None (the model may say anything)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        years = int(float(str(value).strip()))
    except ValueError:
        return None
    return years if 0 <= years <= 60 else None


def _github_text(facts: dict[str, Any]) -> str:
    """GitHub's facts as lines a model can read."""
    if not facts:
        return ""
    lines = [
        f"GitHub user {facts.get('username', '')}, "
        f"{facts.get('public_repos', 0)} public repositories"
    ]
    for key, label in (("created_at", "joined"), ("bio", "bio"), ("blog", "website")):
        if facts.get(key):
            lines.append(f"{label}: {facts[key]}")
    for repo in facts.get("repos", []):
        lines.append(
            f"repository {repo.get('name', '')} ({repo.get('language') or 'no language'}, "
            f"{repo.get('stars', 0)} stars, last pushed {repo.get('pushed_at') or 'unknown'}): "
            f"{repo.get('description', '')}"
        )
    return "\n".join(lines)
