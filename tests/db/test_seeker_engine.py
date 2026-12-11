"""The engine for a job-seeker workspace, with the database (phase 6j, S3).

Every caller that asks a model passes the workspace's kind: discovery (called, queued by the
worker, or run by hand), the brief, LinkedIn, people search, the review revision and the
campaign suggestion. Screening, the YC filter and its cache, the copy stage's rules, location,
and a whole fake outside world from discovery to a draft in the mailbox complete the picture.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, select

from outbound.api.schemas import SenderProfileIn
from outbound.bootstrap import Container, container_for
from outbound.config import Settings
from outbound.db.models import ProviderCallRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CandidateSourceKind,
    CompanySource,
    CompanyStatus,
    ContactSource,
    ContactStatus,
    CountryRulesOverride,
    EmailStatus,
    Provenance,
    SuppressionKind,
    SuppressionReason,
    WorkspaceKind,
)
from outbound.domain.footer import JOB_SEEKER_OPT_OUT, OPT_OUT
from outbound.metering.metered import SEARCH_TTL, Meter, MeteredLeadSource, request_hash
from outbound.pipeline import Pipeline, assemble, discover_companies, execute_run
from outbound.providers.ports import CompanyMention, SearchHit, SourceQuery
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner
from outbound.services.autodiscovery import AutoDiscovery
from outbound.services.leads import LeadService
from outbound.services.linkedin import LinkedInService
from outbound.services.people import PeopleSearch, Reach
from outbound.services.review import ReviewService
from outbound.services.runs import RunMode, RunRequest, RunService
from outbound.services.settings import SettingsError, SettingsService
from outbound.services.setup import SetupService
from outbound.services.setup_draft import SetupDrafts
from outbound.services.workspaces import create_workspace
from outbound.stages.contacts import ContactsStage
from outbound.stages.copy.stage import CopyStage
from tests.db.test_person_actions import hit
from tests.db.test_person_actions import lead as person_lead
from tests.seeker_support import (
    SEEKER_DRAFT,
    SEEKER_PROFILE,
    SELLER_WORDS,
    KindLlm,
    SeekerWorld,
)
from tests.stages.fakes import GOOD_DRAFT, FakeSearch, screen_all
from tests.stages.test_seeker_prompts import assert_picked
from tests.stages.world import PROFILE

SEEKER = WorkspaceKind.JOB_SEEKER
SELLER = WorkspaceKind.SELLER
KINDS = [(SEEKER, "seeker"), (SELLER, "seller")]
FINE = {"grounded": True, "human": True, "problem": ""}
ARTICLE = "https://news.example/top-start-ups"


# ----------------------------------------------------------------------------- set-up


def make(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    *,
    rules: CountryRulesOverride | None = CountryRulesOverride.ON,
    profile: dict[str, Any] | None = None,
    name: str = "Jo Jobs",
) -> str:
    """A workspace of ``kind`` with a confirmed profile, a campaign that says who it is after,
    and country rules switched ``rules`` by the platform's staff."""
    ws = create_workspace(factory, platform, name, kind=kind).id
    with platform() as p:
        p.workspaces.set_country_rules(ws, rules)
        p.commit()
    with factory(ws) as uow:
        workspace = uow.workspace()
        assert workspace is not None
        uow.own_workspace.set_settings({**workspace.settings, "guess_verified_addresses": False})
        uow.own_workspace.set_sender_profile(
            profile if profile is not None else (SEEKER_PROFILE if kind is SEEKER else PROFILE)
        )
        [campaign] = uow.campaigns.all()
        uow.campaigns.update(
            campaign.id, {"target_titles": ["CTO"], "icp_description": "Payment start-ups"}
        )
        uow.commit()
    return ws


def copy_lead(
    factory: UnitOfWorkFactory,
    ws: str,
    *,
    country: str = "US",
    status: EmailStatus = EmailStatus.VALID,
    domain: str = "acme.com",
) -> str:
    """A lead of the workspace's own (active) campaign, ready for its email to be written."""
    c = CompanyStatus
    with factory(ws) as uow:
        company = uow.companies.create(
            domain=domain,
            source=CompanySource.MANUAL,
            country_code=country,
            name="Acme",
            campaign_id=uow.campaigns.all()[0].id,
        )
        company = uow.companies.update_fields(
            company.id,
            {"research": {"summary": "Payments API for shops", "news": ["Opened a Pune office"]}},
            actor="system",
            expected_version=company.row_version,
        )
        version = company.row_version
        for step in (c.RESEARCHED, c.QUALIFIED, c.CONTACTS_FOUND, c.EMAIL_READY):
            version = uow.companies.transition(
                company.id, step, expected_version=version
            ).row_version
        contact = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SITE, full_name="Jane Doe",
            first_name="Jane", last_name="Doe", title="CTO",
        )  # fmt: skip
        uow.emails.add(
            contact.id, f"jane.doe@{domain}", Provenance.API_DATABASE, status=status,
            is_primary=True,
        )  # fmt: skip
        uow.commit()
        return company.id


def linkedin_lead(factory: UnitOfWorkFactory, ws: str) -> str:
    """A qualified lead of the workspace's campaign with a CTO who has a LinkedIn profile."""
    c = CompanyStatus
    with factory(ws) as uow:
        company = uow.companies.create(
            domain="acme.com", source=CompanySource.MANUAL, name="Acme", country_code="US",
            campaign_id=uow.campaigns.all()[0].id,
        )  # fmt: skip
        version = company.row_version
        for step in (c.RESEARCHED, c.QUALIFIED):
            version = uow.companies.transition(
                company.id, step, expected_version=version
            ).row_version
        uow.contacts.add(
            company.id, rank=1, source=ContactSource.SEARCH, full_name="Jane Doe", title="CTO",
            linkedin_url="https://www.linkedin.com/in/janedoe", status=ContactStatus.CANDIDATE,
        )  # fmt: skip
        uow.commit()
        return company.id


def campaign_id(factory: UnitOfWorkFactory, ws: str) -> str:
    with factory(ws) as uow:
        return uow.campaigns.all()[0].id


def pipeline_of(engine: Engine, ws: str, world: SeekerWorld) -> tuple[Pipeline, Container]:
    container = container_for(Settings(_env_file=None), engine)
    return assemble(container, ws, world.providers()), container


def mention(name: str, domain: str) -> CompanyMention:
    return CompanyMention(
        name=name,
        domain=domain,
        description=f"{name} builds payment software.",
        source="yc_directory",
        source_url=f"https://www.ycombinator.com/companies/{name.lower()}",
        evidence="Y Combinator Winter 2022",
    )


def discovery_world(kind: WorkspaceKind, regions: list[str] | None = None) -> SeekerWorld:
    world = SeekerWorld(seeker=kind is SEEKER)
    world.directory.mentions = [mention("Payco", "payco.io")]
    world.search.hits = [SearchHit(url=ARTICLE, title="Ten payment start-ups")]
    world.llm.replies["extract"] = {
        "companies": [{"name": "Gridpay", "website": "gridpay.io", "what_it_says": "Payments."}]
    }
    world.llm.replies["screen"] = screen_all(80)
    world.llm.replies["qualify"] = {  # the default brief's first must-have and signal are met
        "criteria": [
            {"id": "M1", "verdict": "met", "evidence": "it says so", "source": ""},
            {"id": "S1", "verdict": "met", "evidence": "an open role", "source": ""},
        ],
        "why_now": "",
        "risks": [],
    }
    if regions is not None:
        world.llm.replies["brief"] = {
            "summary": "Payment start-ups",
            "company_type": "startup",
            "keywords": ["payments"],
            "regions": regions,
            "must_haves": [{"text": "builds payment software", "weight": 3}],
        }
    return world


# ----------------------------------------------------------------------------- case 4: discovery


def start(
    route: str, pipeline: Pipeline, container: Container, factory: UnitOfWorkFactory, ws: str
) -> None:
    if route == "called":
        discover_companies(pipeline, container, ws, "default", 5)
    elif route == "autodiscovery":
        run_id = AutoDiscovery(factory, ws, RunService(factory, ws)).queue_due()
        assert run_id is not None
        with factory(ws) as uow:
            [queued] = [r for r in uow.runs.recent(10) if r.id == run_id]
        execute_run(pipeline, container, ws, RunRequest.from_params(queued.params), run_id=run_id)
    else:
        execute_run(
            pipeline, container, ws, RunRequest(mode=RunMode.DISCOVERY, discover=5, limit=5)
        )


@pytest.mark.parametrize("route", ["called", "autodiscovery", "manual_run"])
@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_every_way_of_starting_discovery_uses_the_workspaces_kind(
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    route: str,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    world = discovery_world(kind)
    pipeline, container = pipeline_of(engine, ws, world)
    start(route, pipeline, container, factory, ws)
    for role in ("brief", "discovery", "extract", "screen"):
        assert_picked(world.llm, role, label)
    with factory(ws) as uow:
        domains = uow.companies.known_domains()
    assert {"payco.io", "gridpay.io"} <= domains


@pytest.mark.parametrize("route", ["called", "autodiscovery", "manual_run"])
def test_a_seekers_directory_is_asked_for_companies_that_are_hiring_and_a_sellers_is_not(
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    route: str,
) -> None:
    asked: dict[str, bool] = {}
    for kind in (SEEKER, SELLER):
        ws = make(factory, platform, kind, name=f"{kind.value} ws")
        world = discovery_world(kind)
        pipeline, container = pipeline_of(engine, ws, world)
        start(route, pipeline, container, factory, ws)
        assert world.directory.queries, kind
        asked[kind.value] = world.directory.queries[0].hiring_only
    assert asked == {"job_seeker": True, "seller": False}


def test_a_seekers_city_is_searched_as_india_too_and_a_sellers_is_not(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    regions: dict[str, tuple[str, ...]] = {}
    articles: dict[str, list[str]] = {}
    for kind in (SEEKER, SELLER):
        ws = make(factory, platform, kind, name=f"{kind.value} ws")
        world = discovery_world(kind, regions=["Bengaluru"])
        pipeline, container = pipeline_of(engine, ws, world)
        discover_companies(pipeline, container, ws, "default", 5)
        regions[kind.value] = world.directory.queries[0].regions
        articles[kind.value] = world.search.searches
    assert regions == {"job_seeker": ("Bengaluru", "India"), "seller": ("Bengaluru",)}
    assert any("India" in q for q in articles["job_seeker"])
    assert not any("India" in q for q in articles["seller"])


def test_a_seekers_discovery_never_asks_companies_house(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    class Register:
        name = "companies_house"

        def __init__(self) -> None:
            self.asked = 0

        def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
            self.asked += 1
            return []

    asked: dict[str, int] = {}
    for kind in (SEEKER, SELLER):
        ws = make(factory, platform, kind, name=f"{kind.value} ws")
        world = discovery_world(kind, regions=["UK"])
        world.llm.replies["brief"] = {
            "summary": "UK fintech",
            "company_type": "startup",
            "keywords": ["fintech"],
            "regions": ["UK"],
            "industry_codes": ["62012"],
            "must_haves": [{"text": "builds software", "weight": 3}],
        }
        register = Register()
        providers = world.providers()
        providers = providers.__class__(
            **{
                **providers.__dict__,
                "company_sources": [*providers.company_sources, register],
            }
        )
        container = container_for(Settings(_env_file=None), engine)
        pipeline = assemble(container, ws, providers)
        discover_companies(pipeline, container, ws, "default", 5)
        asked[kind.value] = register.asked
    assert asked == {"job_seeker": 0, "seller": 1}


# ----------------------------------------------------------------------------- case 4: the rest


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_regenerating_a_brief_uses_the_workspaces_kind(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    llm = KindLlm()
    SettingsService(factory, ws, llm=llm).regenerate_brief(campaign_id(factory, ws))
    assert_picked(llm, "brief", label)


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_the_campaign_suggestion_uses_the_workspaces_kind(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    llm = KindLlm()
    result = SetupDrafts(factory, ws, search=None, llm=llm).campaign()
    assert result.drafted
    assert_picked(llm, "campaign_draft", label)


def add_linkedin_person(factory: UnitOfWorkFactory, ws: str, cid: str) -> str:
    with factory(ws) as uow:
        person = uow.contacts.add(
            cid,
            rank=9,
            source=ContactSource.SEARCH,
            full_name="Rita Hunt",
            title="Head of Engineering",
            linkedin_url="https://www.linkedin.com/in/rita-hunt",
            status=ContactStatus.CANDIDATE,
        )
        uow.commit()
    return person.id


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_a_linkedin_message_written_on_request_uses_the_workspaces_kind(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    cid = _company_of(factory, ws, person_lead(factory, ws))
    llm = KindLlm()
    LinkedInService(factory, ws, llm=llm).write(add_linkedin_person(factory, ws, cid))
    assert_picked(llm, "linkedin", label)


def _company_of(factory: UnitOfWorkFactory, ws: str, person: str) -> str:
    with factory(ws) as uow:
        return uow.contacts.get(person).company_id


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_people_search_reaching_linkedin_uses_the_workspaces_kind(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    cid = _company_of(factory, ws, person_lead(factory, ws, status=CompanyStatus.FAILED))
    rita = hit(
        "https://www.linkedin.com/in/rita-hunt",
        "Rita Hunt - Head of Engineering - Acme | LinkedIn",
    )
    llm = KindLlm()
    leads = LeadService(factory, ws, search=FakeSearch(hits=[rita]), llm=llm)
    people = PeopleSearch(leads, LinkedInService(factory, ws, llm=llm))
    (found,) = people.find(cid, ["Head of Engineering"], Reach.LINKEDIN).people
    assert found.linkedin == "written"
    assert_picked(llm, "linkedin", label)


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_the_contacts_stage_writes_its_linkedin_drafts_in_the_workspaces_kind(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    linkedin_lead(factory, ws)
    llm = KindLlm()
    Runner(factory, ws, [ContactsStage(llm)], Guards()).run_pipeline()
    assert_picked(llm, "linkedin", label)


def test_the_mcp_tools_never_redraft_a_brief_so_no_kind_is_needed_there() -> None:
    from outbound.api.mcp import tools_read

    where, _, _ = tools_read.WEB_ONLY["redraft_brief"]
    assert where == "Campaigns"  # drafting with a model is done in the web app, where the kind is


# ----------------------------------------------------------------------------- case 6: the cache


class Directory:
    name = "yc_directory"

    def __init__(self) -> None:
        self.asked = 0

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        self.asked += 1
        return [mention("Payco", "payco.io")]


def metered(factory: UnitOfWorkFactory, ws: str, inner: Directory) -> MeteredLeadSource:
    meter = Meter(factory, ws, prices={}, clock=lambda: datetime.now(UTC))
    return MeteredLeadSource(inner, meter)


QUERY = SourceQuery(
    keywords=("grid",),
    regions=("Europe",),
    text="Grid operators",
    seed_domains=("a.io",),
    exclude_domains=("b.io",),
)
# The seller's request as the code made it before 6j, written by hand (no hiring_only key) and
# its hash as the code at commit 5500797 computed it.
OLD_REQUEST: dict[str, Any] = {
    "exclude_domains": ["b.io"],
    "founded_after": None,
    "industry_codes": [],
    "keywords": ["grid"],
    "limit": 5,
    "regions": ["Europe"],
    "seed_domains": ["a.io"],
    "segments": [],
    "text": "Grid operators",
}
OLD_HASH = "029d98b8298fa2e3f99897882dfba828406edf66637359b745645ed4f45bf726"


def stored(factory: UnitOfWorkFactory, ws: str) -> list[tuple[str, str]]:
    with factory(ws) as uow:
        rows = uow.session.scalars(select(ProviderCallRow).order_by(ProviderCallRow.created_at))
        return [(r.request_hash, r.outcome.value) for r in rows]


def test_the_old_request_hashes_to_what_it_always_did() -> None:
    assert request_hash("yc_directory", "find", OLD_REQUEST) == OLD_HASH


def test_a_sellers_metered_request_has_no_hiring_key_and_is_the_one_stored_before_6j(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER)
    inner = Directory()
    metered(factory, ws, inner).find(QUERY, limit=5)
    assert stored(factory, ws) == [(OLD_HASH, "hit")]
    assert "hiring_only" not in OLD_REQUEST


def test_a_row_stored_before_the_change_is_still_hit_by_a_sellers_query(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER)
    meter = Meter(factory, ws, prices={}, clock=lambda: datetime.now(UTC))
    meter.call(  # what the code stored before this change, in its shape
        provider="yc_directory",
        operation="find",
        request=OLD_REQUEST,
        run=lambda: [mention("Cached", "cached.io")],
        encode=lambda found: {"items": [m.model_dump(mode="json") for m in found]},
        decode=lambda s: [CompanyMention.model_validate(i) for i in s["items"]],
        found=bool,
        ttl=SEARCH_TTL,
    )
    inner = Directory()
    found = metered(factory, ws, inner).find(QUERY, limit=5)
    assert [m.name for m in found] == ["Cached"]  # served from the old row
    assert inner.asked == 0
    assert stored(factory, ws) == [(OLD_HASH, "hit"), (OLD_HASH, "cache_hit")]


def test_a_seekers_request_has_the_key_and_never_hits_the_sellers_row(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    inner = Directory()
    source = metered(factory, ws, inner)
    source.find(QUERY, limit=5)  # a seller's row (what an earlier seller query stored)
    seeker_query = QUERY.model_copy(update={"hiring_only": True})
    source.find(seeker_query, limit=5)
    assert inner.asked == 2  # the seeker's query was a miss, not served by the seller's row
    again = source.find(seeker_query, limit=5)
    assert inner.asked == 2 and again  # its own row is hit the second time
    rows = stored(factory, ws)
    assert [o for _, o in rows] == ["hit", "hit", "cache_hit"]
    seller_hash, seeker_hash, third = (h for h, _ in rows)
    assert seller_hash == OLD_HASH != seeker_hash == third
    assert request_hash("yc_directory", "find", {**OLD_REQUEST, "hiring_only": True}) == seeker_hash


# ----------------------------------------------------------------------------- the copy stage


def set_seeker_profile(factory: UnitOfWorkFactory, ws: str, **changes: Any) -> None:
    with factory(ws) as uow:
        profile = {**SEEKER_PROFILE, **changes}
        for key, value in list(profile.items()):
            if value is None:
                del profile[key]
        uow.own_workspace.set_sender_profile(profile)
        uow.commit()


def copy_run(factory: UnitOfWorkFactory, ws: str, llm: KindLlm) -> None:
    Runner(factory, ws, [CopyStage(llm)], Guards()).run_pipeline()


def status_of(factory: UnitOfWorkFactory, ws: str, cid: str) -> tuple[CompanyStatus, str]:
    with factory(ws) as uow:
        company = uow.companies.get(cid)
    return company.status, company.last_error or ""


def saved(factory: UnitOfWorkFactory, ws: str, cid: str) -> Any:
    with factory(ws) as uow:
        [message] = uow.messages.for_company(cid)
    return message


def seeker_ws(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    rules: CountryRulesOverride | None = CountryRulesOverride.ON,
    **profile: Any,
) -> str:
    ws = make(factory, platform, SEEKER, rules=rules)
    set_seeker_profile(factory, ws, **profile)
    return ws


def test_a_seeker_with_a_name_and_no_title_gets_a_draft(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF, signature_title="")
    cid = copy_lead(factory, ws)
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    assert status_of(factory, ws, cid)[0] is CompanyStatus.COPY_READY
    body = saved(factory, ws, cid).generated_body
    assert "Jo Rao" in body
    assert_picked(llm, "actor", "seeker")


def test_a_seller_without_a_title_gets_no_draft_and_no_model_money_is_spent(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER, profile={**PROFILE, "signature_title": ""})
    cid = copy_lead(factory, ws)
    llm = KindLlm()
    copy_run(factory, ws, llm)
    status, error = status_of(factory, ws, cid)
    assert status is CompanyStatus.FAILED and "signature_title" in error
    assert llm.calls == []


@pytest.mark.parametrize("name", ["", "[Your name]"])
def test_a_seeker_without_a_real_name_gets_no_draft(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, name: str
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF, signature_name=name)
    cid = copy_lead(factory, ws)
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    status, error = status_of(factory, ws, cid)
    assert status is CompanyStatus.FAILED and "signature_name" in error
    assert llm.calls == []


def test_a_seeker_whose_profile_is_not_confirmed_gets_no_draft(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF, reviewed_at=None)
    cid = copy_lead(factory, ws)
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    # The profile is the workspace's to confirm, not the company's fault: it waits in place,
    # with no attempt used, and goes on by itself once the profile is confirmed.
    status, _ = status_of(factory, ws, cid)
    assert status is CompanyStatus.EMAIL_READY
    assert llm.calls == []
    with factory(ws) as uow:
        assert uow.companies.get(cid).attempts == 0
        workspace = uow.workspace()
        assert workspace is not None
        uow.own_workspace.set_sender_profile(
            {**workspace.sender_profile, "reviewed_at": "2026-12-01T00:00:00+00:00"}
        )
        uow.commit()
    copy_run(factory, ws, llm)
    assert status_of(factory, ws, cid)[0] is not CompanyStatus.EMAIL_READY
    assert llm.calls


def test_the_seekers_note_is_held_to_50_to_125_words_by_default(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF)
    cid = copy_lead(factory, ws)
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    assert "50 to 125 words" in llm.of("actor")[0].system
    report = saved(factory, ws, cid).lint_report
    assert report["flagged"] is False, report


# ----------------------------------------------------------------------------- case 10 and 15


RICH = {
    "company_name": "Rao Robotics",
    "legal_name": "Rao Robotics Pvt Ltd",
    "postal_address": "12 MG Road, Bengaluru",
    "registration_details": "CIN U12345",
    "contact_info": "jo@rao.example",
}
# The opt-out line, then who they are: their name and city, no company or address.
SEEKER_FOOTER = f"{JOB_SEEKER_OPT_OUT}\nJo Rao \u00b7 Pune, India"
PRIVATE = ("Rao Robotics", "Pvt Ltd", "MG Road", "Bengaluru", "CIN U12345", "jo@rao.example")


def test_with_the_rules_off_in_a_country_with_no_footer_of_its_own_the_seekers_note_ends_with_the_opt_out_line_only(  # noqa: E501
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF, **RICH)
    cid = copy_lead(factory, ws, country="JP")  # no country policy, so no template
    copy_run(factory, ws, KindLlm({"actor": SEEKER_DRAFT}))
    body = saved(factory, ws, cid).generated_body
    assert body.endswith(f"\n\n-- \n{SEEKER_FOOTER}")
    assert body.split("\n-- \n")[-1] == SEEKER_FOOTER
    for private in PRIVATE:
        assert private not in body, private
    assert SELLER_WORDS.search(body) is None


def test_with_the_rules_off_in_a_country_that_has_a_template_the_seekers_note_carries_no_company(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    # Case 10 says no company name, legal name or postal address appears anywhere in the saved
    # body, and case 15 that with the rules off the footer is the opt-out line only. Skipped
    # rules still carry the country's own template (policies.skipped_decision), so a US lead
    # of a seeker who has a postal address in their profile gets that address printed.
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF, **RICH)
    cid = copy_lead(factory, ws, country="US")
    copy_run(factory, ws, KindLlm({"actor": SEEKER_DRAFT}))
    body = saved(factory, ws, cid).generated_body
    assert body.split("\n-- \n")[-1] == SEEKER_FOOTER
    for private in PRIVATE:
        assert private not in body, private


def test_a_sellers_footer_with_the_rules_off_still_names_who_writes(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER, rules=CountryRulesOverride.OFF)
    cid = copy_lead(factory, ws, country="JP")
    copy_run(factory, ws, KindLlm())
    footer = saved(factory, ws, cid).generated_body.split("\n-- \n")[-1]
    assert footer == f"{OPT_OUT}\nQuantra Energy Ltd, 1 Main St, Leeds"


def test_with_the_rules_on_and_the_postal_address_missing_the_lead_stops_naming_the_field(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, legal_name="", postal_address="")
    cid = copy_lead(factory, ws, country="US")
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    status, error = status_of(factory, ws, cid)
    assert status is CompanyStatus.FAILED
    assert error == (
        "this country's required footer needs postal address in your profile: add it under "
        "Settings → Profile"
    )
    assert llm.calls == []  # no model money for a note that cannot carry its footer


def test_with_the_rules_on_and_the_address_given_the_countrys_template_is_used(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, legal_name="", postal_address="12 MG Road, Bengaluru")
    cid = copy_lead(factory, ws, country="US")
    copy_run(factory, ws, KindLlm({"actor": SEEKER_DRAFT}))
    assert status_of(factory, ws, cid)[0] is CompanyStatus.COPY_READY
    footer = saved(factory, ws, cid).generated_body.split("\n-- \n")[-1]
    # A person has no company: their own name stands in for the legal name.
    assert footer == 'Jo Rao, 12 MG Road, Bengaluru. Reply "unsubscribe" and we will stop.'


def test_a_legal_name_the_seeker_gave_is_used_by_the_template_over_their_own_name(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(
        factory, platform, legal_name="Rao Software Pvt Ltd", postal_address="12 MG Road"
    )
    cid = copy_lead(factory, ws, country="US")
    copy_run(factory, ws, KindLlm({"actor": SEEKER_DRAFT}))
    footer = saved(factory, ws, cid).generated_body.split("\n-- \n")[-1]
    assert footer.startswith("Rao Software Pvt Ltd, 12 MG Road.")


def test_a_seller_with_the_same_missing_field_gets_the_sellers_own_message(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(
        factory, platform, SELLER, profile={**PROFILE, "legal_name": "", "postal_address": ""}
    )
    cid = copy_lead(factory, ws, country="US")
    copy_run(factory, ws, KindLlm())
    error = status_of(factory, ws, cid)[1]
    assert "legal_name" in error and "postal_address" in error
    assert "Settings → Profile" not in error  # the seller's message is unchanged


def test_a_suppressed_domain_stops_a_seekers_lead_before_the_draft(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.OFF)
    cid = copy_lead(factory, ws)
    with factory(ws) as uow:
        uow.suppressions.add(SuppressionKind.DOMAIN, "acme.com", SuppressionReason.OPT_OUT)
        uow.commit()
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    assert llm.calls == []
    assert status_of(factory, ws, cid)[0] is not CompanyStatus.COPY_READY
    with factory(ws) as uow:
        assert uow.messages.for_company(cid) == []


def test_a_blocked_country_stops_a_seekers_lead_before_the_draft(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_ws(factory, platform, CountryRulesOverride.ON)
    cid = copy_lead(factory, ws, country="DE")  # a blocking country
    llm = KindLlm({"actor": SEEKER_DRAFT})
    copy_run(factory, ws, llm)
    assert llm.calls == []
    with factory(ws) as uow:
        assert uow.messages.for_company(cid) == []
        assert uow.companies.get(cid).status is not CompanyStatus.COPY_READY


# ----------------------------------------------------------------------------- case 17: location


def seeker_with_sources(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    text: str = "Jo builds things.",
) -> str:
    ws = create_workspace(factory, platform, "Jo Jobs", kind=SEEKER).id
    with factory(ws) as uow:
        for kind, url in (
            (CandidateSourceKind.WEBSITE, "https://jo.example"),
            (CandidateSourceKind.RESUME, None),
        ):
            uow.candidate_sources.save(
                kind, url=url, filename=None if url else "cv.pdf", text=text,
                facts={}, error=None, actor="test",
            )  # fmt: skip
        uow.commit()
    return ws


def test_a_seeker_can_save_where_they_live_and_it_comes_back(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_with_sources(factory, platform)
    service = SettingsService(factory, ws)
    saved_profile = service.update_sender_profile({"location": "Pune, India"})
    assert saved_profile["location"] == "Pune, India"
    with factory(ws) as uow:
        workspace = uow.workspace()
    assert workspace is not None and workspace.sender_profile["location"] == "Pune, India"
    assert service.sender_profile()["location"] == "Pune, India"


def test_a_seller_who_sends_a_location_is_refused_as_an_unknown_field(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER)
    with pytest.raises(SettingsError, match="unknown sender profile field"):
        SettingsService(factory, ws).update_sender_profile({"location": "Leeds"})


def test_a_sellers_profile_file_has_no_location_and_a_seekers_has_it() -> None:
    from outbound.services.settings import profile_template

    assert "location" not in profile_template()
    assert profile_template(job_seeker=True)["location"] == ""
    assert list(profile_template(job_seeker=True))[-5:] == [
        "notice_period", "overlap_hours", "roles_sought", "location", "timezone",
    ]  # fmt: skip


@pytest.mark.parametrize(("length", "refused"), [(200, False), (201, True)])
def test_a_location_of_more_than_200_characters_is_refused(length: int, refused: bool) -> None:
    if refused:
        with pytest.raises(ValidationError):
            SenderProfileIn(location="x" * length)
    else:
        assert SenderProfileIn(location="x" * length).location == "x" * length


def draft_profile(factory: UnitOfWorkFactory, ws: str, reply: dict[str, Any]) -> dict[str, Any]:
    llm = KindLlm({"seeker_profile": reply})
    result = SetupDrafts(factory, ws, search=None, llm=llm).seeker_profile()
    assert result.drafted, result.reason
    return result.fields


BASE_REPLY: dict[str, Any] = {
    "company_name": "Jo Rao",
    "signature_name": "Jo Rao",
    "signature_title": "Engineer",
    "narrative": "Jo builds payment systems.",
    "roles_sought": ["Backend engineer"],
    "years": "7",
}


def test_the_location_is_drafted_only_when_the_model_gives_it(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    # A location is kept only when a source states it (a name or a college is no source).
    ws = seeker_with_sources(factory, platform, "Jo builds things. Based in Pune, India.")
    assert draft_profile(factory, ws, {**BASE_REPLY, "location": "Pune, India"})["location"] == (
        "Pune, India"
    )
    assert "location" not in draft_profile(factory, ws, {**BASE_REPLY, "location": ""})
    assert "location" not in draft_profile(factory, ws, BASE_REPLY)
    assert "location" not in draft_profile(factory, ws, {**BASE_REPLY, "location": "   "})


def test_a_drafted_location_is_cut_to_200_characters(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_with_sources(factory, platform, "Based in " + "x" * 500)
    fields = draft_profile(factory, ws, {**BASE_REPLY, "location": "x" * 500})
    assert len(fields["location"]) == 200


@pytest.mark.parametrize(("said", "kept"), [("0", 0), (0, 0), ("0.0", 0), ("7", 7)])
def test_zero_years_is_drafted_and_kept(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, said: Any, kept: int
) -> None:
    ws = seeker_with_sources(factory, platform)
    fields = draft_profile(factory, ws, {**BASE_REPLY, "years": said})
    assert fields["years"] == kept and isinstance(fields["years"], int)
    for nothing in (None, "", "unknown"):
        assert "years" not in draft_profile(factory, ws, {**BASE_REPLY, "years": nothing})


def test_zero_years_saved_from_the_form_comes_back(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = seeker_with_sources(factory, platform)
    body = SenderProfileIn(years=0)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    assert changes == {"years": 0}  # the route's own filter
    service = SettingsService(factory, ws)
    assert service.update_sender_profile(changes)["years"] == 0
    assert service.sender_profile()["years"] == 0


def setup_status(factory: UnitOfWorkFactory, ws: str) -> str:
    return next(i.status for i in SetupService(factory, ws).report().items if i.key == "signature")


@pytest.mark.parametrize(
    ("signature_name", "signature_title", "seeker", "seller"),
    [
        ("Jo Rao", "", "ok", "missing"),
        ("Jo Rao", "Engineer", "ok", "ok"),
        ("", "Engineer", "missing", "missing"),
        ("", "", "missing", "missing"),
    ],
)
def test_the_signature_item_needs_a_name_for_a_seeker_and_a_name_and_title_for_a_seller(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    signature_name: str,
    signature_title: str,
    seeker: str,
    seller: str,
) -> None:
    person = {"signature_name": signature_name, "signature_title": signature_title}
    ws_seeker = make(factory, platform, SEEKER, profile={**SEEKER_PROFILE, **person})
    ws_seller = make(factory, platform, SELLER, profile={**PROFILE, **person}, name="Seller")
    assert setup_status(factory, ws_seeker) == seeker
    assert setup_status(factory, ws_seller) == seller


# ----------------------------------------------------------------------------- case 19


@dataclass
class Journey:
    world: SeekerWorld
    pipeline: Pipeline
    container: Container
    ws: str


def journey(
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
) -> Journey:
    ws = make(factory, platform, kind, rules=CountryRulesOverride.OFF)
    world = discovery_world(kind)
    world.llm.replies["actor"] = SEEKER_DRAFT if kind is SEEKER else GOOD_DRAFT
    pipeline, container = pipeline_of(engine, ws, world)
    return Journey(world, pipeline, container, ws)


def test_a_job_seeker_goes_from_discovery_to_a_draft_in_the_mailbox(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    j = journey(engine, factory, platform, SEEKER)
    execute_run(
        j.pipeline, j.container, j.ws, RunRequest(mode=RunMode.DISCOVERY, discover=2, limit=10)
    )
    queue = j.pipeline.review.queue()
    assert queue, "discovery should end with a message waiting in Review"
    assert j.world.mailbox.appends == 0  # nothing reaches the mailbox before approval
    waiting = queue[0]
    body = waiting.message.generated_body
    assert body.startswith("Hi Jane,")
    assert body.endswith(f"\n-- \n{SEEKER_FOOTER}")
    assert SELLER_WORDS.search(body) is None, SELLER_WORDS.search(body)
    assert SELLER_WORDS.search(waiting.message.subject) is None
    assert waiting.message.lint_report is not None
    assert waiting.message.lint_report["flagged"] is False, waiting.message.lint_report

    j.pipeline.review.approve(waiting.message.id)
    j.pipeline.runner.run_pipeline()
    assert j.world.mailbox.appends == 1
    [draft] = j.world.mailbox.drafts.values()
    assert draft.body == body
    assert SELLER_WORDS.search(draft.body) is None

    # Every stage spoke as a job seeker, and nothing as a seller.
    seekers = {c.kind for c in j.world.llm.log}
    assert seekers == {"seeker"}, {c.role for c in j.world.llm.log if c.kind != "seeker"}
    roles = {c.role for c in j.world.llm.log}
    assert {
        "brief",
        "discovery",
        "extract",
        "screen",
        "site",
        "news_signals",
        "actor",
        "critic",
    } <= (roles)
    assert roles & {"fit", "qualify"}


def test_the_seekers_journey_leaves_a_ledger_row_for_every_vendor_it_used(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    j = journey(engine, factory, platform, SEEKER)
    execute_run(
        j.pipeline, j.container, j.ws, RunRequest(mode=RunMode.DISCOVERY, discover=2, limit=10)
    )
    [waiting] = j.pipeline.review.queue()[:1]
    j.pipeline.review.approve(waiting.message.id)
    j.pipeline.runner.run_pipeline()
    with factory(j.ws) as uow:
        providers = {r.provider for r in uow.session.scalars(select(ProviderCallRow))}
    assert {"yc_directory", "fake-search", "fake-llm", "finder", "verifier"} <= providers
    assert j.world.finder.calls and j.world.verifier.calls


def test_the_same_journey_for_a_seller_gives_its_normal_email(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    j = journey(engine, factory, platform, SELLER)
    execute_run(
        j.pipeline, j.container, j.ws, RunRequest(mode=RunMode.DISCOVERY, discover=2, limit=10)
    )
    [waiting, *_] = j.pipeline.review.queue()
    body = waiting.message.generated_body
    assert body.startswith("Hi Jane,\n\nAcme's Leeds office opened")
    assert len(body.split()) >= 50 and waiting.message.lint_report is not None
    assert "Quantra Energy Ltd" in body.split("\n-- \n")[-1]  # the sender is named in the footer
    assert {c.kind for c in j.world.llm.log} == {"seller"}
    j.pipeline.review.approve(waiting.message.id)
    j.pipeline.runner.run_pipeline()
    assert j.world.mailbox.appends == 1


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_asking_for_changes_in_review_uses_the_workspaces_kind(
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    j = journey(engine, factory, platform, kind)
    execute_run(
        j.pipeline, j.container, j.ws, RunRequest(mode=RunMode.DISCOVERY, discover=2, limit=10)
    )
    [waiting, *_] = j.pipeline.review.queue()
    llm = j.world.llm
    review = ReviewService(factory, j.ws, llm)
    revision = review.revise(waiting.message.id, "make it shorter")
    assert revision.body
    assert_picked(llm, "revise", label)
    told = "must be 50 to 125 words" if kind is SEEKER else "must be 50 to 90 words"
    assert told in revision.report.feedback()  # the fake's short reply is held to its kind's bounds


def test_an_empty_sizes_leaves_the_request_unchanged_and_sizes_add_a_key(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    source = metered(factory, ws, Directory())
    seeker = QUERY.model_copy(update={"hiring_only": True})
    source.find(seeker, limit=5)
    source.find(seeker.model_copy(update={"sizes": ("startup",)}), limit=5)
    plain, sized = (h for h, _ in stored(factory, ws))
    base = {**OLD_REQUEST, "hiring_only": True}
    assert plain == request_hash("yc_directory", "find", base)
    assert sized == request_hash("yc_directory", "find", {**base, "sizes": ["startup"]})


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_regenerating_a_brief_keeps_the_size_classes_a_person_chose(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    cid = campaign_id(factory, ws)
    with factory(ws) as uow:
        uow.campaigns.update(cid, {"icp_brief": {"keywords": ["old"], "size_classes": ["startup"]}})
        uow.commit()
    SettingsService(factory, ws, llm=KindLlm()).regenerate_brief(cid)
    with factory(ws) as uow:
        brief = uow.campaigns.get(cid).icp_brief
    assert brief is not None and brief["size_classes"] == ["startup"]
    assert brief["keywords"] != ["old"]  # it was redrafted


def test_a_regenerated_brief_without_a_choice_has_no_size_classes_key(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, WorkspaceKind.SELLER)
    cid = campaign_id(factory, ws)
    SettingsService(factory, ws, llm=KindLlm()).regenerate_brief(cid)
    with factory(ws) as uow:
        brief = uow.campaigns.get(cid).icp_brief
    assert brief is not None and "size_classes" not in brief


def test_an_off_remote_leaves_the_request_unchanged_and_on_adds_a_key(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    source = metered(factory, ws, Directory())
    seeker = QUERY.model_copy(update={"hiring_only": True})
    source.find(seeker, limit=5)
    source.find(seeker.model_copy(update={"remote": True}), limit=5)
    plain, remote = (h for h, _ in stored(factory, ws))
    base = {**OLD_REQUEST, "hiring_only": True}
    assert plain == request_hash("yc_directory", "find", base)
    assert remote == request_hash("yc_directory", "find", {**base, "remote": True})


@pytest.mark.parametrize("kind", [SEEKER, WorkspaceKind.SELLER])
def test_regenerating_a_brief_keeps_remote(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, kind: WorkspaceKind
) -> None:
    ws = make(factory, platform, kind)
    cid = campaign_id(factory, ws)
    with factory(ws) as uow:
        uow.campaigns.update(cid, {"icp_brief": {"keywords": ["old"], "remote": True}})
        uow.commit()
    SettingsService(factory, ws, llm=KindLlm()).regenerate_brief(cid)
    with factory(ws) as uow:
        brief = uow.campaigns.get(cid).icp_brief
    assert brief is not None and brief["remote"] is True and brief["keywords"] != ["old"]


@pytest.mark.parametrize(("kind", "label"), KINDS)
def test_a_profile_change_flags_a_drafted_brief_for_both_kinds(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    label: str,
) -> None:
    ws = make(factory, platform, kind)
    cid = campaign_id(factory, ws)
    service = SettingsService(factory, ws, llm=KindLlm())
    service.regenerate_brief(cid)
    with factory(ws) as uow:
        stamp = uow.campaigns.get(cid).brief_profile_stamp
        assert stamp == service.profile_stamp()
        workspace = uow.workspace()
        assert workspace is not None
        uow.own_workspace.set_sender_profile({**workspace.sender_profile, "name": "Someone Else"})
        uow.commit()
    assert service.profile_stamp() != stamp


@pytest.mark.parametrize(
    ("kind", "profile", "named"),
    [
        (SEEKER, {**SEEKER_PROFILE, "roles_sought": ["Product Manager", "Product Owner"]},
         "Product Manager or Product Owner"),
        (WorkspaceKind.SELLER, {**PROFILE, "company_name": "Brightlane"}, "Brightlane outreach"),
    ],
)  # fmt: skip
def test_drafting_the_brief_names_a_campaign_still_called_default(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    kind: WorkspaceKind,
    profile: dict[str, Any],
    named: str,
) -> None:
    ws = make(factory, platform, kind, profile=profile)
    cid = campaign_id(factory, ws)
    SettingsService(factory, ws, llm=KindLlm()).regenerate_brief(cid)
    with factory(ws) as uow:
        assert uow.campaigns.get(cid).name == named


def test_drafting_the_brief_keeps_a_name_a_person_gave(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    cid = campaign_id(factory, ws)
    with factory(ws) as uow:
        uow.campaigns.update(cid, {"name": "Fintech search"})
        uow.commit()
    SettingsService(factory, ws, llm=KindLlm()).regenerate_brief(cid)
    with factory(ws) as uow:
        assert uow.campaigns.get(cid).name == "Fintech search"
