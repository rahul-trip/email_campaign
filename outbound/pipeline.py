"""Assembles the working pipeline: real providers wrapped in the meter, stages, runner and tick.

This is the one place that knows which stage gets which provider. Tests call ``assemble`` with
fake providers; the CLI calls ``real_providers`` first. Every paid provider is wrapped in the
meter here, so a stage cannot be handed an unmetered one by mistake.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial

from outbound.bootstrap import Container
from outbound.config import Settings
from outbound.db.errors import NotFound
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.credits import RESEARCHED_CREDITS, milli
from outbound.domain.entities import Workspace
from outbound.domain.enums import (
    CampaignStatus,
    CompanyStatus,
    RunPhase,
    RunStatus,
    WorkspaceKind,
)
from outbound.domain.errors import ConfigurationError, InvalidInput, UnknownCampaign
from outbound.domain.job_roles import Wish
from outbound.domain.words import say
from outbound.logging import get_logger
from outbound.metering.budget import BudgetPolicy
from outbound.metering.metered import (
    BackedUpSearch,
    Meter,
    MeteredCodeHost,
    MeteredFinder,
    MeteredGroups,
    MeteredJobBoard,
    MeteredLeadSource,
    MeteredLlm,
    MeteredRegistry,
    MeteredResolver,
    MeteredSearch,
    MeteredVerifier,
    call_scope,
)
from outbound.metering.quota import quota_in
from outbound.providers.adapters.role_search import RoleSearch
from outbound.providers.ports import (
    CatchAllResolver,
    CodeHost,
    CompanyRegistry,
    EmailFinder,
    EmailVerifier,
    GroupRegistry,
    JobBoard,
    LeadSource,
    LlmClient,
    Mailbox,
    SearchProvider,
)
from outbound.providers.pricing import DEFAULT_LLM_PRICES, DEFAULT_PRICES
from outbound.providers.registry import (
    build_backup_search,
    build_code_host,
    build_company_registry,
    build_company_sources,
    build_finder_chain,
    build_group_registry,
    build_job_board,
    build_llm,
    build_oauth_apps,
    build_resolver,
    build_search,
    build_verifier,
    configured_resolvers,
    configured_verifiers,
)
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner, RunReport
from outbound.runner.tick import Job, Tick
from outbound.services import defaults
from outbound.services.autoapprove import AutoApprover
from outbound.services.discovery import Discoverer, Discovery, domain_resolver
from outbound.services.inbox import InboxSync
from outbound.services.intake import IntakeService
from outbound.services.privacy import PrivacyService
from outbound.services.resume import ResumeService
from outbound.services.review import ReviewService
from outbound.services.runs import RunMode, RunRequest, RunService
from outbound.stages.base import Stage
from outbound.stages.contacts import ContactsStage
from outbound.stages.copy.stage import CopyStage
from outbound.stages.deliver import DeliverStage
from outbound.stages.email.directory import DirectoryFinder
from outbound.stages.email.fallback import ResolverChain, VerifierChain
from outbound.stages.email.poller import CatchAllPoller
from outbound.stages.email.stage import EmailDeps, EmailStage
from outbound.stages.gate import GateStage
from outbound.stages.mailboxes import Mailboxes, MailboxHealth, StoredMailboxes, one
from outbound.stages.research.graph import ResearchDeps
from outbound.stages.research.stage import ResearchStage
from outbound.stages.sync import SentSync

log = get_logger(__name__)

# Deterministic model tasks (screening, brief, research reading) are reusable; drafting, critic
# and planning are never (a re-ask wants a new answer).
REUSABLE_LLM_TTL = timedelta(days=30)


@dataclass(frozen=True)
class Providers:
    """The raw (unmetered) vendors. ``resolver`` and ``registry`` are optional."""

    search: SearchProvider
    llm: LlmClient
    finders: list[EmailFinder]
    verifier: EmailVerifier
    resolver: CatchAllResolver | None = None
    registry: CompanyRegistry | None = None
    # One mailbox for every workspace (tests, scripts). Real runs leave it out: each workspace
    # uses the mailboxes it connected (``StoredMailboxes``).
    mailbox: Mailbox | None = None
    copy_llm: LlmClient | None = None  # the writer's model; None means ``llm``
    extract_llm: LlmClient | None = None  # reads sites and news in research; None: ``llm``
    # Faster models for simple discovery steps; None: ``llm``.
    screen_llm: LlmClient | None = None
    plan_llm: LlmClient | None = None
    brief_llm: LlmClient | None = None
    # Where discovery looks besides web search: directories such as Y Combinator's.
    company_sources: list[LeadSource] = field(default_factory=list)
    # Backups, tried in order when ``verifier`` or ``resolver`` fails (a refused key, an outage).
    backup_verifiers: list[EmailVerifier] = field(default_factory=list)
    backup_resolvers: list[CatchAllResolver] = field(default_factory=list)
    # A job seeker's open roles from a company's public job board (no key, no cost); None reads
    # the roles from the careers page only.
    job_board: JobBoard | None = None
    # Role-first discovery for job seekers (web search, confirmed on the board). On for real
    # runs; tests and the fake world turn it on only where they mean to.
    role_search: bool = False
    # Asked by role search alone, when ``search`` fails or finds too few; None without a key.
    backup_search: SearchProvider | None = None
    # What each model costs us (micro-USD per million tokens, (input, output)), from the settings
    # the clients above were built with: the catalog's prices over the environment's (ADR 0065).
    llm_prices: dict[str, tuple[int, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class Pipeline:
    runner: Runner
    tick: Tick
    review: ReviewService
    runs: RunService
    intake: IntakeService
    meter: Meter
    search: SearchProvider
    llm: LlmClient | None = None  # plans and screens discovery; behind the meter
    # Discovery's faster-model slots, behind the meter; None: ``llm``.
    screen_llm: LlmClient | None = None
    plan_llm: LlmClient | None = None
    brief_llm: LlmClient | None = None
    company_sources: list[LeadSource] = field(default_factory=list)  # behind the meter
    stage_names: list[str] = field(default_factory=list)
    has_mailbox: bool = False


class NotConfigured(Exception):
    """A provider the pipeline needs has no credentials; the message names what to set."""


def real_providers(settings: Settings) -> Providers:
    from outbound.providers.errors import ProviderError

    try:
        resolver: CatchAllResolver | None = None
        try:
            resolver = build_resolver(settings)
        except ProviderError:
            resolver = None  # the chosen one has no key: the first backup takes its place
        verifier = build_verifier(settings)
        backup_verifiers = [
            v for name, v in configured_verifiers(settings).items() if name != verifier.name
        ]
        backup_resolvers = [
            r
            for name, r in configured_resolvers(settings).items()
            if resolver is None or name != resolver.name
        ]
        if resolver is None and backup_resolvers:
            resolver = backup_resolvers.pop(0)
        return Providers(
            search=build_search(settings),
            llm=build_llm(settings),
            finders=build_finder_chain(settings),
            verifier=verifier,
            resolver=resolver,
            backup_verifiers=backup_verifiers,
            backup_resolvers=backup_resolvers,
            registry=build_company_registry(settings),
            copy_llm=build_llm(settings, model=settings.llm_copy_model)
            if settings.llm_copy_model
            else None,
            extract_llm=build_llm(settings, model=settings.llm_extract_model)
            if settings.llm_extract_model
            else None,
            screen_llm=slot_or_none(settings, "screening"),
            plan_llm=slot_or_none(settings, "planning"),
            brief_llm=slot_or_none(settings, "brief"),
            company_sources=build_company_sources(settings),
            job_board=build_job_board(),
            role_search=True,
            backup_search=build_backup_search(settings),
            llm_prices=dict(settings.llm_prices),
        )
    except ProviderError as error:
        raise NotConfigured(str(error)) from None


def _workspace(container: Container, workspace_id: str) -> Workspace:
    with container.uow(workspace_id) as uow:
        workspace = uow.workspace()
    if workspace is None:
        raise ConfigurationError(f"workspace {workspace_id} does not exist")
    return workspace


def build_meter(container: Container, workspace_id: str, *, check: bool = True) -> Meter:
    """The one way to get a meter: with the configured prices, monthly caps and the workspace's
    per-prospect ceiling, so no path to a paid vendor can skip a cap.

    ``check=False`` skips the read that proves the workspace exists, for a web request whose
    sign-in has just proved it (a database read is a round trip to the pooler)."""
    if check:
        _workspace(container, workspace_id)  # fail early, with a clear message, if missing
    settings = container.settings
    return Meter(
        container.uow,
        workspace_id,
        prices={**DEFAULT_PRICES, **settings.provider_prices},
        budget=BudgetPolicy.live_from(settings.monthly_caps_micro_usd),
        key_slots={c: n[0] for c, n in settings.vendor_key_slots.items() if len(n) == 1},
    )


def assemble(
    container: Container,
    workspace_id: str,
    providers: Providers,
    *,
    lead_concurrency: int = 1,
    lead_flow: bool = False,
) -> Pipeline:
    """The worker passes its capacity settings; tests and the command line keep one lead at a
    time, stage by stage, so their order is the same every time."""
    settings = container.settings
    uow = container.uow
    _workspace(container, workspace_id)  # fail early, with a clear message, if it is missing
    budget = BudgetPolicy.live_from(settings.monthly_caps_micro_usd)
    meter = build_meter(container, workspace_id)
    llm_prices = {**DEFAULT_LLM_PRICES, **settings.llm_prices, **providers.llm_prices}
    plain_search = MeteredSearch(providers.search, meter, shared=True)  # shares public_data() only
    spare_search = (
        MeteredSearch(providers.backup_search, meter) if providers.backup_search else None
    )
    # Research, intake and finding people ask the spare (Mojeek) when Tavily fails or finds
    # nothing; role search keeps its own, stricter rule (fewer than three hits).
    search: SearchProvider = (
        BackedUpSearch(plain_search, spare_search) if spare_search else plain_search
    )
    llm = MeteredLlm(providers.llm, meter, prices=llm_prices)
    writer = MeteredLlm(providers.copy_llm, meter, prices=llm_prices) if providers.copy_llm else llm
    reader = (
        MeteredLlm(providers.extract_llm, meter, prices=llm_prices, ttl=REUSABLE_LLM_TTL)
        if providers.extract_llm
        else llm
    )
    registry = (
        MeteredRegistry(providers.registry, meter, shared=True) if providers.registry else None
    )
    job_board = (
        MeteredJobBoard(providers.job_board, meter, shared=True) if providers.job_board else None
    )
    # The shared directory goes first and is never cached: every lookup is a ledger row, so the
    # hit rate and what it saved can be read back.
    finders = [MeteredFinder(DirectoryFinder(uow, workspace_id), meter, ttl=None)] + [
        MeteredFinder(f, meter) for f in providers.finders
    ]
    verifier: EmailVerifier = MeteredVerifier(providers.verifier, meter)
    if providers.backup_verifiers:
        verifier = VerifierChain(
            [verifier] + [MeteredVerifier(v, meter) for v in providers.backup_verifiers]
        )
    resolver: CatchAllResolver | None = None
    if providers.resolver is not None:
        resolver = MeteredResolver(providers.resolver, meter)
        if providers.backup_resolvers:
            resolver = ResolverChain(
                [resolver] + [MeteredResolver(r, meter) for r in providers.backup_resolvers]
            )

    stages: list[Stage] = [
        ResearchStage(ResearchDeps(search, reader, registry, job_board)),
        GateStage(),
        ContactsStage(writer),
        EmailStage(EmailDeps(finders, verifier, resolver)),
        CopyStage(writer, public_base_url=settings.app_base_url, critic_llm=llm),
    ]
    jobs: list[Job] = []
    if resolver is not None:
        jobs.append(CatchAllPoller(uow, workspace_id, resolver))
    mailboxes = mailboxes_for(container, workspace_id, providers)
    has_mailbox = providers.mailbox is not None or _any_mailbox(container, workspace_id)
    if has_mailbox:
        stages.append(DeliverStage(mailboxes))
        jobs.append(SentSync(uow, workspace_id, mailboxes))
        jobs.append(
            InboxSync(uow, workspace_id, mailboxes, PrivacyService(uow, workspace_id, mailboxes))
        )
        if isinstance(mailboxes, StoredMailboxes):
            jobs.append(MailboxHealth(mailboxes))

    review = ReviewService(uow, workspace_id, writer, public_base_url=settings.app_base_url)
    jobs.append(AutoApprover(uow, workspace_id, review))
    intake = IntakeService(uow, workspace_id, search)
    # First in the tick: credits that appeared (a new period, a grant) release waiting work
    # before this tick's pipeline looks for it.
    jobs.insert(0, ResumeService(uow, workspace_id, intake))
    runner = Runner(
        uow,
        workspace_id,
        stages,
        Guards(budget),
        lead_concurrency=lead_concurrency,
        lead_flow=lead_flow,
    )
    return Pipeline(
        runner=runner,
        tick=Tick(uow, workspace_id, runner, jobs),
        review=review,
        runs=RunService(uow, workspace_id),
        intake=intake,
        meter=meter,
        search=search,
        llm=llm,
        screen_llm=MeteredLlm(providers.screen_llm, meter, prices=llm_prices, ttl=REUSABLE_LLM_TTL)
        if providers.screen_llm
        else None,
        plan_llm=MeteredLlm(providers.plan_llm, meter, prices=llm_prices)
        if providers.plan_llm
        else None,
        brief_llm=MeteredLlm(providers.brief_llm, meter, prices=llm_prices, ttl=REUSABLE_LLM_TTL)
        if providers.brief_llm
        else None,
        company_sources=[
            MeteredLeadSource(s, meter, shared=True) for s in providers.company_sources
        ]
        + (
            _role_search(uow, workspace_id, plain_search, job_board, spare_search)
            if providers.role_search
            else []
        ),
        stage_names=[stage.name for stage in stages],
        has_mailbox=has_mailbox,
    )


def _role_search(
    uow: UnitOfWorkFactory,
    workspace_id: str,
    search: SearchProvider,
    job_board: JobBoard | None,
    backup: SearchProvider | None = None,
) -> list[LeadSource]:
    """Role-first discovery for a job seeker (discovery never asks it for a seller): searches
    and board reads arrive already metered, so it is not wrapped again. Without a job board
    (tests that leave it out) there is nothing to confirm a role with, so no such source."""
    if job_board is None:
        return []

    def wish() -> Wish:
        with uow(workspace_id) as u:
            workspace = u.workspace()
            resume = u.candidate_sources.resume_text()
        return Wish.from_profile(workspace.sender_profile if workspace else {}, resume)

    return [RoleSearch(search, job_board, wish, backup=backup)]


def mailboxes_for(
    container: Container, workspace_id: str, providers: Providers | None = None
) -> Mailboxes:
    """The workspace's connected mailboxes, or the one mailbox a test or script injected."""
    if providers is not None and providers.mailbox is not None:
        return one(providers.mailbox)
    settings = container.settings
    return StoredMailboxes(
        container.uow, workspace_id, apps=build_oauth_apps(settings),
        timeout=settings.mailbox_timeout_seconds,
    )  # fmt: skip


def _any_mailbox(container: Container, workspace_id: str) -> bool:
    with container.uow(workspace_id) as uow:
        return bool(uow.mailboxes.all())


def execute_run(
    pipeline: Pipeline,
    container: Container,
    workspace_id: str,
    request: RunRequest,
    *,
    run_id: str | None = None,
) -> RunReport:
    """Optionally look for new companies, then run the pipeline. Used by the CLI and the worker."""
    extra: dict[str, Counter[str]] = {}
    if request.mode is not RunMode.MANUAL:
        # Discovery's searches and screening belong to the run that asked for them.
        with call_scope(run_id=run_id):
            found = discover_companies(
                pipeline, container, workspace_id, request.campaign, request.discover,
                run_id=run_id, places=request.places,
            )  # fmt: skip
        # Shown on the Runs page, so a search that found only known companies says so.
        extra["discovery"] = Counter(
            {
                "new leads": found.added,
                "already leads": found.already_leads,
                "searches": found.searches,
                "kept from earlier runs": found.from_earlier,
            }
        )
        if run_id is not None and found.cancelled:
            # Cancelled while it looked: the pipeline is not started (it would mark the run
            # running again and work the leads); the run closes cancelled with what was found.
            return _close_cancelled(container, workspace_id, run_id, extra)
        if run_id is not None and _recorded(container, workspace_id, run_id):
            _set_phase(container, workspace_id, run_id, RunPhase.RESEARCHING)
    if request.skip_directory:
        _skip_directory(container, workspace_id, request.limit)
    return pipeline.runner.run_pipeline(
        limit=request.limit, only=set(request.only) or None, run_id=run_id, extra_counts=extra
    )


def _set_phase(container: Container, workspace_id: str, run_id: str, phase: RunPhase) -> None:
    """What the run is doing now, shown while it runs; also a heartbeat (own short write)."""
    with container.uow(workspace_id) as uow:
        uow.runs.set_phase(run_id, phase.value)
        uow.commit()


def _recorded(container: Container, workspace_id: str, run_id: str) -> bool:
    """Whether ``run_id`` is a stored run (a script may name one that is not)."""
    with container.uow(workspace_id) as uow:
        try:
            uow.runs.status(run_id)
        except NotFound:
            return False
        return True


def _cancelled(container: Container, workspace_id: str, run_id: str) -> bool:
    """Whether a person cancelled the run (as ``Runner._cancelled``, without the heartbeat)."""
    with container.uow(workspace_id) as uow:
        return uow.runs.status(run_id) is RunStatus.CANCELLED


def _close_cancelled(
    container: Container, workspace_id: str, run_id: str, extra: dict[str, Counter[str]]
) -> RunReport:
    report = RunReport(run_id, RunStatus.CANCELLED, counts=dict(extra))
    with container.uow(workspace_id) as uow:
        uow.runs.finish(run_id, RunStatus.CANCELLED, report.to_json())
        report.credits_milli = uow.runs.credits_of(run_id)
        uow.commit()
    log.info("run_finished", run_id=run_id, status=RunStatus.CANCELLED.value, stage="discovery")
    return report


def _skip_directory(container: Container, workspace_id: str, limit: int) -> None:
    """The leads this run will work on before it finds their emails take their emails from the
    vendors, not the shared directory. The choice stays on each lead (its page shows it)."""
    before_email = (
        CompanyStatus.NEW,
        CompanyStatus.RESEARCHED,
        CompanyStatus.QUALIFIED,
        CompanyStatus.CONTACTS_FOUND,
    )
    with container.uow(workspace_id) as uow:
        for status in before_email:
            for company in uow.companies.due(status, limit):
                uow.companies.set_skip_directory(company.id, True, actor=SYSTEM)
        uow.commit()


def discover_companies(
    pipeline: Pipeline,
    container: Container,
    workspace_id: str,
    campaign_name: str,
    count: int,
    *,
    run_id: str | None = None,
    places: Sequence[str] = (),
) -> Discovery:
    """Find companies that fit the campaign in every source that suits its brief, screen
    them, and add up to ``count`` of the best as discovered targets (``services.discovery``).
    ``places``, when given, are where this run looks instead of the brief's own."""
    with container.uow(workspace_id) as uow:
        # "Default" means the workspace's active campaign, whatever it is called.
        campaign = (
            uow.campaigns.active() if campaign_name == defaults.DEFAULT_CAMPAIGN_NAME else None
        ) or uow.campaigns.by_name(campaign_name)
        workspace = uow.workspace()
    kind = workspace.kind if workspace is not None else None
    if campaign is None:
        raise UnknownCampaign(
            say(
                kind,
                f"no campaign named {campaign_name!r}",
                f"no job search named {campaign_name!r}",
            )
        )
    if campaign.status is not CampaignStatus.ACTIVE:
        raise InvalidInput(
            say(
                kind,
                f"the {campaign.name!r} campaign is paused: switch it on under Campaigns first",
                f"the {campaign.name!r} job search is paused: switch it on under Job search first",
            )
        )
    if not (campaign.icp_description or "").strip() and not campaign.icp_brief:
        raise InvalidInput(
            say(
                kind,
                f"describe the ideal customer on the {campaign_name!r} campaign first: "
                "discovery searches for companies that fit it",
                f"describe the companies you want on the {campaign_name!r} job search first: "
                "discovery searches for companies that fit it",
            )
        )
    profile = dict(workspace.sender_profile) if workspace is not None else {}
    with container.uow(workspace_id) as uow:
        quota, _ = quota_in(uow, utcnow())
    if not quota.engine:
        return Discovery()
    # A lead it adds needs its researched part (ADR 0045); searching itself is free.
    if count <= 0 or not quota.has_credits(milli(RESEARCHED_CREDITS)):
        log.info("discovery_skipped", reason="no AI credits left")
        return Discovery()

    def has_credits() -> bool:
        with container.uow(workspace_id) as uow:
            return quota_in(uow, utcnow())[0].has_credits(milli(RESEARCHED_CREDITS))

    # Between sources and batches: the run shows it is alive and what it is doing (so the
    # worker does not fail a long discovery as stale), and stops when a person cancels it.
    beat: Callable[[RunPhase], None] | None = None
    should_stop: Callable[[], bool] | None = None
    if run_id is not None and _recorded(container, workspace_id, run_id):
        beat = partial(_set_phase, container, workspace_id, run_id)
        should_stop = partial(_cancelled, container, workspace_id, run_id)
    return Discoverer(
        uow=container.uow,
        workspace_id=workspace_id,
        intake=pipeline.intake,
        search=pipeline.search,
        llm=pipeline.llm,
        screen_llm=pipeline.screen_llm,
        plan_llm=pipeline.plan_llm,
        brief_llm=pipeline.brief_llm,
        sources=pipeline.company_sources,
        resolve=domain_resolver(pipeline.search),
        beat=beat,
        should_stop=should_stop,
        has_credits=has_credits,
    ).run(
        campaign,
        profile,
        count,
        run_id,
        workspace.kind if workspace is not None else WorkspaceKind.SELLER,
        places=places,
    )


def writer_or_none(settings: Settings) -> LlmClient | None:
    """The writer model's raw client, built once per process; None if no model is set up."""
    from outbound.providers.errors import ProviderError

    try:
        return build_llm(settings, model=settings.llm_copy_model)
    except ProviderError:
        return None


def search_or_none(settings: Settings) -> SearchProvider | None:
    """Tavily's raw client, built once per process; None when no key is set."""
    return build_search(settings) if settings.tavily_api_key.get_secret_value() else None


def drafter_or_none(settings: Settings) -> LlmClient | None:
    """The setup-draft model's raw client; None when staff chose none (the writer drafts)."""
    return slot_or_none(settings, "draft")


def slot_or_none(settings: Settings, slot: str) -> LlmClient | None:
    """The raw client of a faster-model slot (draft, screening, planning, brief), built with
    that model entry's own settings; None when staff chose none for it (the default is used)."""
    from outbound.providers.errors import ProviderError

    name = getattr(settings, f"llm_{slot}_model")
    if not name:
        return None
    try:
        return build_llm(settings, model=name, slot=slot)
    except ProviderError:
        return None


def api_vendors(
    settings: Settings,
) -> tuple[
    SearchProvider | None,
    LlmClient | None,
    LlmClient | None,
    LlmClient | None,
    dict[str, tuple[int, int]],
]:
    """The raw clients a web request may use: Tavily, the writer model, the setup-draft model
    and the brief model, each possibly None; and what each model costs us
    (``Providers.llm_prices``), so a request's model calls are recorded at the live prices."""
    return (
        search_or_none(settings),
        writer_or_none(settings),
        drafter_or_none(settings),
        slot_or_none(settings, "brief"),
        dict(settings.llm_prices),
    )


def meter_writer(
    container: Container,
    workspace_id: str,
    writer: LlmClient,
    *,
    meter: Meter | None = None,
    prices: Mapping[str, tuple[int, int]] | None = None,
) -> LlmClient:
    """The writer behind this workspace's meter (revisions asked for on Review). ``prices`` are
    the live ones (``api_vendors``); without them, the environment's."""
    prices = {**DEFAULT_LLM_PRICES, **container.settings.llm_prices, **(prices or {})}
    return MeteredLlm(writer, meter or build_meter(container, workspace_id), prices=prices)


def meter_search(
    container: Container, workspace_id: str, search: SearchProvider, *, meter: Meter | None = None
) -> SearchProvider:
    return MeteredSearch(search, meter or build_meter(container, workspace_id))


def metered_writer_or_none(container: Container, workspace_id: str) -> LlmClient | None:
    """The writer model behind the meter, for revisions asked for on Review; None if no model
    is configured (Review then says so instead of failing at start-up)."""
    writer = writer_or_none(container.settings)
    return meter_writer(container, workspace_id, writer) if writer else None


def metered_search_or_none(container: Container, workspace_id: str) -> SearchProvider | None:
    """Tavily behind the meter, or None when no key is set (name targets then wait for you)."""
    search = search_or_none(container.settings)
    return meter_search(container, workspace_id, search) if search else None


_job_boards: list[JobBoard] = []


def job_board() -> JobBoard:
    """The public job-board client, built once per process (it keeps one HTTP connection)."""
    if not _job_boards:
        _job_boards.append(build_job_board())
    return _job_boards[0]


def meter_job_board(
    container: Container, workspace_id: str, *, meter: Meter | None = None
) -> JobBoard:
    """Job boards behind this workspace's meter (a job seeker's open roles)."""
    return MeteredJobBoard(job_board(), meter or build_meter(container, workspace_id), shared=True)


def group_registry() -> GroupRegistry:
    """The public legal-group register (no key, no cost)."""
    return build_group_registry()


def meter_groups(
    container: Container,
    workspace_id: str,
    groups: GroupRegistry,
    *,
    meter: Meter | None = None,
) -> GroupRegistry:
    return MeteredGroups(groups, meter or build_meter(container, workspace_id))


_code_hosts: dict[str, CodeHost] = {}


def code_host(settings: Settings) -> CodeHost:
    """GitHub's raw client, built once per process and token (it keeps one HTTP connection)."""
    token = settings.github_token.get_secret_value()
    if token not in _code_hosts:
        _code_hosts[token] = build_code_host(settings)
    return _code_hosts[token]


def meter_code_host(
    container: Container, workspace_id: str, *, meter: Meter | None = None
) -> CodeHost:
    """GitHub behind this workspace's meter (a job seeker's profile)."""
    return MeteredCodeHost(
        code_host(container.settings), meter or build_meter(container, workspace_id)
    )
