"""Discovery that queues itself for a campaign that says who it is after."""

from __future__ import annotations

from datetime import datetime, timedelta

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import Campaign
from outbound.domain.enums import CompanySource, CompanyStatus, MessageState, RunKind, RunStatus
from outbound.services import autodiscovery
from outbound.services.autodiscovery import BACKLOG, AutoDiscovery, interval_for
from outbound.services.runs import RunMode, RunRequest, RunService
from outbound.services.settings import SettingsService


class Clock:
    def __init__(self) -> None:
        self.at = utcnow()

    def __call__(self) -> datetime:
        return self.at


def auto(factory: UnitOfWorkFactory, ws: str, clock: Clock | None = None) -> AutoDiscovery:
    return AutoDiscovery(factory, ws, RunService(factory, ws), clock or Clock())


def campaign(
    factory: UnitOfWorkFactory, ws: str, name: str = "grids", icp: str = "grid operators"
) -> Campaign:
    with factory(ws) as uow:
        made = uow.campaigns.create(name, ["CTO"], icp_description=icp)
        uow.commit()
    return made


def queued(factory: UnitOfWorkFactory, ws: str) -> list[dict[str, object]]:
    with factory(ws) as uow:
        return [r.params or {} for r in uow.runs.recent(50) if r.status is RunStatus.QUEUED]


def test_a_campaign_that_names_its_customer_gets_a_discovery_run_queued(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    run_id = auto(factory, ws).queue_due()
    assert run_id is not None
    (params,) = queued(factory, ws)
    assert params["mode"] == RunMode.DISCOVERY.value
    assert params["campaign"] == "grids" and params["automatic"] is True
    assert params["discover"] == 10


def test_a_campaign_with_no_ideal_customer_is_left_alone(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws, icp="  ")
    assert auto(factory, ws).queue_due() is None
    assert queued(factory, ws) == []


def test_a_campaign_is_searched_about_every_six_hours_however_the_last_search_ended(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    clock = Clock()
    service = auto(factory, ws, clock)
    first = service.queue_due()
    assert first is not None
    with factory(ws) as uow:  # it ran and failed
        uow.runs.cancel(first)
        uow.commit()
    clock.at += interval_for(autodiscovery.PER_DAY) - timedelta(minutes=1)
    assert service.queue_due() is None
    clock.at += timedelta(minutes=2)
    assert service.queue_due() is not None


def test_a_search_a_person_started_counts_as_todays_search(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    runs = RunService(factory, ws)
    done = runs.queue(RunRequest(mode=RunMode.DISCOVERY, campaign="grids"))
    with factory(ws) as uow:
        uow.runs.cancel(done.id)
        uow.commit()
    assert auto(factory, ws).queue_due() is None


def test_nothing_is_queued_while_another_run_is_waiting_or_running(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    RunService(factory, ws).queue(RunRequest())  # a person's run, still queued
    assert auto(factory, ws).queue_due() is None


def test_nothing_is_queued_while_the_campaign_has_a_backlog(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    made = campaign(factory, ws)
    with factory(ws) as uow:
        for n in range(BACKLOG):
            uow.companies.create(
                domain=f"acme{n}.example", source=CompanySource.DISCOVERY, campaign_id=made.id
            )
        uow.commit()
    assert auto(factory, ws).queue_due() is None
    with factory(ws) as uow:  # the work is done (or given up)
        for company in uow.companies.due(CompanyStatus.NEW, BACKLOG):
            uow.companies.transition(
                company.id,
                CompanyStatus.FAILED,
                expected_version=company.row_version,
                failed_stage="research",
                actor="system",
            )
        uow.commit()
    assert auto(factory, ws).queue_due() is not None


def test_it_can_be_switched_off_for_a_workspace(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    SettingsService(factory, ws).update_workspace_settings({"auto_discovery": False})
    assert auto(factory, ws).queue_due() is None


def test_one_campaign_is_searched_at_a_time(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws, "grids")
    campaign(factory, ws, "solar", icp="solar developers")
    service = auto(factory, ws)
    assert service.queue_due() is not None
    assert service.queue_due() is None  # the first search is still waiting
    assert [p["campaign"] for p in queued(factory, ws)] == ["grids"]


def test_background_runs_do_not_hold_up_a_search(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    with factory(ws) as uow:
        uow.runs.queue(RunKind.SYNC, {"jobs": []})
        uow.commit()
    assert auto(factory, ws).queue_due() is not None


def test_the_wait_between_searches_follows_the_searches_a_day_setting(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    SettingsService(factory, ws).update_workspace_settings({"auto_discovery_per_day": 2})
    clock = Clock()
    service = auto(factory, ws, clock)
    first = service.queue_due()
    assert first is not None
    with factory(ws) as uow:
        uow.runs.cancel(first)
        uow.commit()
    clock.at += timedelta(hours=11, minutes=59)
    assert service.queue_due() is None  # twice a day is every twelve hours
    clock.at += timedelta(minutes=2)
    assert service.queue_due() is not None


def waiting_drafts(factory: UnitOfWorkFactory, ws: str, count: int) -> None:
    from outbound.domain.enums import ContactSource, EmailStatus, Provenance

    with factory(ws) as uow:
        for n in range(count):
            company = uow.companies.create(domain=f"d{n}.example", source=CompanySource.MANUAL)
            contact = uow.contacts.add(company.id, rank=1, source=ContactSource.SITE)
            address = uow.emails.add(
                contact.id, f"a@d{n}.example", Provenance.API_DATABASE,
                status=EmailStatus.VALID, is_primary=True,
            )  # fmt: skip
            uow.messages.create(
                company_id=company.id, contact_id=contact.id, contact_email_id=address.id,
                step=0, subject="s", generated_body="b",
            )  # fmt: skip
        uow.commit()


def test_no_search_while_review_holds_the_limit_and_it_resumes_below_it(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    SettingsService(factory, ws).update_workspace_settings({"auto_discovery_review_limit": 3})
    waiting_drafts(factory, ws, 3)
    service = auto(factory, ws)
    state = service.state()
    assert (state.reason, state.waiting_for_review, state.review_limit) == (
        autodiscovery.REVIEW_FULL,
        3,
        3,
    )
    assert service.queue_due() is None
    with factory(ws) as uow:  # someone works one off
        draft = uow.messages.in_state(MessageState.GENERATED)[0]
        uow.messages.transition(draft.id, MessageState.REJECTED, expected_version=draft.row_version)
        uow.commit()
    assert service.state().reason is None
    assert service.queue_due() is not None


def test_the_state_says_why_nothing_is_queued(factory: UnitOfWorkFactory, ws: str) -> None:
    service = auto(factory, ws)
    assert service.state().reason == autodiscovery.NO_CAMPAIGN
    campaign(factory, ws)
    assert service.state().reason is None
    SettingsService(factory, ws).update_workspace_settings({"auto_discovery": False})
    assert service.state().reason == autodiscovery.OFF
    SettingsService(factory, ws).update_workspace_settings({"auto_discovery": True})
    first = service.queue_due()
    assert service.state().reason == autodiscovery.RUN_IN_PROGRESS
    with factory(ws) as uow:
        uow.runs.cancel(first)  # type: ignore[arg-type]
        uow.commit()
    after = service.state()
    assert after.reason == autodiscovery.NOT_YET and after.next_search is not None


def test_no_automatic_search_soon_after_a_discovery_run_a_person_started(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    """Production: an automatic run was queued seconds after a customer's first discovery run
    (which named no campaign), nearly doubling the first day's spend."""
    campaign(factory, ws)
    mine = RunService(factory, ws).queue(RunRequest(mode=RunMode.DISCOVERY))  # no campaign named
    with factory(ws) as uow:
        uow.runs.cancel(mine.id)  # it ended now
        uow.commit()
    clock = Clock()
    clock.at += timedelta(seconds=7)
    service = auto(factory, ws, clock)
    state = service.state()
    assert state.reason == autodiscovery.RECENT_RUN
    assert state.next_search is not None and state.next_search > clock.at
    assert service.queue_due() is None
    clock.at += timedelta(hours=autodiscovery.AFTER_PERSON_HOURS)
    assert service.queue_due() is not None


def test_an_automatic_run_does_not_count_as_a_persons_run(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    clock = Clock()
    service = auto(factory, ws, clock)
    first = service.queue_due()
    assert first is not None
    with factory(ws) as uow:
        uow.runs.cancel(first)
        uow.commit()
    assert service.state().reason == autodiscovery.NOT_YET


def test_nothing_is_searched_until_setup_is_done(
    factory: UnitOfWorkFactory, ws: str, real_setup: None
) -> None:
    campaign(factory, ws)
    service = auto(factory, ws)
    assert service.state().reason == autodiscovery.SETUP_NOT_DONE
    assert service.queue_due() is None
    assert queued(factory, ws) == []
