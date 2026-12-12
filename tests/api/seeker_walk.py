"""A workspace holding data in every state, and a walk over the API's answers (phase 6j, S4).

``seed`` makes a workspace of one kind and, with the whole fake outside world, runs the real
engine over a few companies so every state a person can meet is there: discovered, in review
(one clean, one flagged), approved and drafted, held (an address on a server that accepts every
address), failed (nobody to write to, no address proven), did not fit, a LinkedIn message and a
run's history. ``walk`` then reads every route a signed-in person reads and returns the JSON.

Used by ``test_seeker_words.py`` (no seller word in a job seeker's answers) and by the same
test to compare a seller's answers with those recorded before the job seeker's words were made.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine

from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CompanySource,
    CompanyStatus,
    ContactSource,
    ContactStatus,
    CountryRulesOverride,
    MembershipRole,
    WorkspaceKind,
)
from outbound.pipeline import assemble, execute_run
from outbound.providers.ports import (
    FinderResult,
    PageText,
    PersonQuery,
    VerificationResult,
    VerificationStatus,
)
from outbound.services.linkedin import LinkedInService
from outbound.services.runs import RunMode, RunRequest, RunService
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.db.test_seeker_engine import discovery_world, make, mention
from tests.seeker_support import SEEKER_DRAFT, SeekerWorld, filler
from tests.stages.fakes import GOOD_DRAFT
from tests.stages.world import SiteSearch

ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# Values that differ from one run to the next, by key.
VARIES = frozenset({"latency_ms", "duration_ms", "join_code"})
TOKEN = re.compile(r"/p/[^/\s\"']+/[^/\s\"']+")


class NoFinder:
    name = "finder"

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        return FinderResult(email=None, provider=self.name)


class CatchAll:
    name = "verifier"

    def verify(self, email: str) -> VerificationResult:
        return VerificationResult(
            email=email, status=VerificationStatus.CATCH_ALL, provider=self.name
        )


class NobodyHome(SiteSearch):
    """A site with no team page: nobody to write to is found."""

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        self.extracted.append(urls)
        domain = urls[0].split("//")[1]
        return [PageText(url=f"https://{domain}", text=f"{domain} builds software for shops.")]


@dataclass
class Seeded:
    kind: WorkspaceKind
    ws: str
    client: Api
    company_ids: list[str] = field(default_factory=list)
    message_ids: list[str] = field(default_factory=list)
    run_ids: list[str] = field(default_factory=list)
    campaign_ids: list[str] = field(default_factory=list)


def _draft(kind: WorkspaceKind, words: int | None = None) -> dict[str, Any]:
    base = SEEKER_DRAFT if kind is WorkspaceKind.JOB_SEEKER else GOOD_DRAFT
    if words is None:
        return base
    return {**base, "body": filler(words)}


def _world(kind: WorkspaceKind, **parts: Any) -> SeekerWorld:
    world = discovery_world(kind)
    world.llm.replies["actor"] = _draft(kind)
    for name, part in parts.items():
        setattr(world, name, part)
    return world


def _run(engine: Engine, ws: str, world: SeekerWorld, **request: Any) -> str:
    container = container_for(Settings(_env_file=None), engine)
    pipeline = assemble(container, ws, world.providers())
    report = execute_run(
        pipeline, container, ws, RunRequest(mode=request.pop("mode", RunMode.MANUAL), **request)
    )
    return report.run_id


def _add(factory: UnitOfWorkFactory, ws: str, domain: str, name: str) -> str:
    with factory(ws) as uow:
        company = uow.companies.create(
            domain=domain,
            source=CompanySource.MANUAL,
            name=name,
            country_code="US",
            campaign_id=uow.campaigns.all()[0].id,
        )
        uow.commit()
        return company.id


def seed(
    kind: WorkspaceKind,
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    email: str = ADMIN,
) -> Seeded:
    ws = make(factory, platform, kind, rules=CountryRulesOverride.OFF)
    app = _app(engine)
    add_user(app, email, ws, MembershipRole.ADMIN)
    out = Seeded(kind, ws, sign_in(app, email, ws))

    # 1. Discovery finds two companies and the engine takes them to Review; a second search
    #    finds the same two again ("already yours").
    out.run_ids.append(_discover(engine, factory, ws, _world(kind)))
    out.run_ids.append(_discover(engine, factory, ws, _world(kind)))
    # 2. One company whose note is the wrong length (flagged in Review).
    _add(factory, ws, "flagged.io", "Flagged")
    out.run_ids.append(_run(engine, ws, _long_world(kind)))
    # 3. No address can be proven for one; nobody is found at another; one is on a server that
    #    accepts every address; one does not fit the brief.
    _add(factory, ws, "nomail.io", "NoMail")
    out.run_ids.append(_run(engine, ws, _world(kind, finder=NoFinder())))
    _add(factory, ws, "nobody.io", "Nobody")
    out.run_ids.append(_run(engine, ws, _world(kind, search=NobodyHome())))
    _add(factory, ws, "catchall.io", "CatchAll")
    out.run_ids.append(_run(engine, ws, _world(kind, verifier=CatchAll())))
    unfit = _world(kind)
    unfit.directory.mentions = [mention("Lowfit", "lowfit.io")]
    unfit.llm.replies["qualify"] = {
        "criteria": [
            {"id": "M1", "verdict": "not_met", "evidence": "it says so", "source": ""},
            {"id": "S1", "verdict": "not_met", "evidence": "", "source": ""},
        ],
        "why_now": "",
        "risks": [],
    }
    out.run_ids.append(_discover(engine, factory, ws, unfit))

    # 4. One note is approved and goes to the mailbox as a draft; two companies are hot.
    _approve_first(engine, ws, kind)
    _make_hot(factory, ws, ("gridpay.io", "flagged.io", "nomail.io"))
    # 5. Two people with a LinkedIn profile at one company; one message is sent, which holds it.
    _linkedin(factory, ws, kind)
    # 6. A second job search (a paused campaign) with the warnings a thin brief earns, among them
    #    the title "VP Engineering" beside the rule-out "no engineering team" (no conflict).
    made = out.client.post(
        "/api/settings/campaigns",
        json={"name": "Engineering", "target_titles": ["VP Engineering", "Recruiter", "Payments"]},
    )
    assert made.status_code == 201, made.text
    saved = out.client.patch(
        f"/api/settings/campaigns/{made.json()['id']}",
        json={"icp_brief": {"disqualifiers": ["no engineering team"]}},
    )
    assert saved.status_code == 200, saved.text
    with factory(ws) as uow:
        out.company_ids = [c.id for c in uow.companies.search(limit=100, sort="newest")[0]]
        out.message_ids = [m.id for c in out.company_ids for m in uow.messages.for_company(c)]
        out.campaign_ids = [c.id for c in uow.campaigns.all()]
    return out


def _long_world(kind: WorkspaceKind) -> SeekerWorld:
    world = discovery_world(kind)
    world.llm.replies["actor"] = _draft(kind, words=151)
    return world


def _app(engine: Engine) -> FastAPI:
    from outbound.api.app import create_app
    from outbound.providers.adapters.transactional_email import LogEmail
    from tests.stages.fakes import FakeLlm

    container = container_for(Settings(_env_file=None), engine, None)
    return create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=LogEmail())


def _discover(engine: Engine, factory: UnitOfWorkFactory, ws: str, world: SeekerWorld) -> str:
    """One discovery run, queued as the web app queues it so its candidates are listed."""
    container = container_for(Settings(_env_file=None), engine)
    pipeline = assemble(container, ws, world.providers())
    request = RunRequest(mode=RunMode.DISCOVERY, discover=2, limit=10)
    queued = RunService(factory, ws).queue(request)
    execute_run(pipeline, container, ws, request, run_id=queued.id)
    return queued.id


def _make_hot(factory: UnitOfWorkFactory, ws: str, domains: tuple[str, ...]) -> None:
    with factory(ws) as uow:
        for domain in domains:
            company = uow.companies.by_domain(domain)
            assert company is not None, domain
            uow.companies.update_fields(
                company.id, {"fit_score": 90}, actor="test", expected_version=company.row_version
            )
        uow.commit()


def _linkedin(factory: UnitOfWorkFactory, ws: str, kind: WorkspaceKind) -> None:
    with factory(ws) as uow:
        company = uow.companies.create(
            domain="linked.io",
            source=CompanySource.MANUAL,
            name="Linked",
            country_code="US",
            campaign_id=uow.campaigns.all()[0].id,
        )
        version = company.row_version
        for step in (CompanyStatus.RESEARCHED, CompanyStatus.QUALIFIED):
            version = uow.companies.transition(
                company.id, step, expected_version=version
            ).row_version
        people = [
            uow.contacts.add(
                company.id,
                rank=rank,
                source=ContactSource.SEARCH,
                full_name=f"{first} Doe",
                first_name=first,
                last_name="Doe",
                title="CTO",
                linkedin_url=f"https://www.linkedin.com/in/{first.lower()}doe",
                status=ContactStatus.CANDIDATE,
            )
            for rank, first in ((1, "Jane"), (2, "John"))
        ]
        uow.commit()
    service = LinkedInService(factory, ws, llm=_world(kind).llm)
    written = [service.write(person.id) for person in people]
    service.mark_sent(written[0].id)


def _approve_first(engine: Engine, ws: str, kind: WorkspaceKind) -> None:
    container = container_for(Settings(_env_file=None), engine)
    pipeline = assemble(container, ws, _world(kind).providers())
    waiting = pipeline.review.queue()
    clean = next((w for w in waiting if not w.flagged), None)
    if clean is not None:
        pipeline.review.approve(clean.message.id)
        pipeline.runner.run_pipeline()


# ------------------------------------------------------------------ the walk


def walk(seeded: Seeded) -> dict[str, Any]:
    """Every readable route's answer, keyed by its path, for every company, message and run."""
    client, found = seeded.client, {}

    def read(path: str) -> None:
        response = client.get(path)
        found[path] = {"status": response.status_code, "json": _json(response)}

    for path in (
        "/api/setup",
        "/api/status",
        "/api/engine",
        "/api/triage/hot-leads",
        "/api/companies",
        "/api/companies?include=summary",
        "/api/review",
        "/api/linkedin",
        "/api/runs",
        "/api/runs/auto-discovery",
        "/api/runs/plan",
        "/api/reports/cost",
        "/api/reports/daily",
        "/api/reports/fit",
        "/api/reports/funnel",
        "/api/reports/quality",
        "/api/reports/sources",
        "/api/settings/campaigns",
        "/api/settings/policies",
        "/api/settings/sender-profile",
        "/api/settings/suppressions",
        "/api/settings/workspace",
        "/api/targets/waiting",
        "/api/usage",
        "/api/mailboxes",
        "/api/integrations/webhook",
        "/api/me/notifications",
    ):
        read(path)
    for company in seeded.company_ids:
        for tail in (
            "",
            "/journey",
            "/timeline",
            "/waterfall",
            "/linkedin",
            "/directory",
            "/proof-page",
        ):
            read(f"/api/companies/{company}{tail}")
    for message in seeded.message_ids:
        read(f"/api/review/{message}")
    for run in seeded.run_ids:
        for tail in ("", "/calls", "/candidates", "/leads", "/searches"):
            read(f"/api/runs/{run}{tail}")
    return found


def _json(response: Any) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text


def normal(value: Any) -> Any:
    """``value`` with ids, times and a page's secret address replaced, so two runs compare."""
    if isinstance(value, dict):
        # A draft's writer fingerprint is a hash that moves with every prompt change: not text.
        return {
            normal(k): "<varies>" if k in VARIES else normal(v)
            for k, v in value.items()
            if k != "fingerprint"
        }
    if isinstance(value, list):
        return [normal(v) for v in value]
    if isinstance(value, str):
        text = TOKEN.sub("/p/<slug>/<token>", ID.sub("<id>", value))
        return DATE.sub("<date>", TIME.sub("<time>", text))
    return value


def canonical(value: Any) -> Any:
    """``normal(value)`` with every list in a fixed order (vendor calls of one step run in
    parallel, so their order differs from run to run), for comparing two runs."""

    def sort(item: Any) -> Any:
        if isinstance(item, dict):
            if item.get("label") == "As supplied":  # a stored row's keys come back in any order
                return {**item, "value": "<as supplied>"}
            return {k: sort(v) for k, v in item.items()}
        if isinstance(item, list):
            return sorted((sort(v) for v in item), key=lambda v: json.dumps(v, sort_keys=True))
        return item

    return sort(normal(value))


def strings(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    """Every string value in ``value`` with the path it sits at (keys are not strings here)."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from strings(item, f"{path}[{i}]")
    elif isinstance(value, str):
        yield path, value
