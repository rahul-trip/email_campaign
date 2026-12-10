"""The verified lead directory (Phase 6g): shared between customers, correctable, removable, and
never showing who contributed or looked something up."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.directory import CATCH_ALL_TTL, RETENTION
from outbound.domain.enums import (
    CallOutcome,
    CompanySource,
    DirectoryTarget,
    Provenance,
)
from outbound.domain.hashing import hash_value
from outbound.providers.ports import PersonQuery
from outbound.services.directory import DirectoryService
from outbound.stages.email.directory import DirectoryFinder
from tests.db.conftest import IS_POSTGRES

JANE = PersonQuery(first_name="Jane", last_name="Doe")


def contribute(
    factory: UnitOfWorkFactory, ws: str, email: str = "jane.doe@acme.com", source: str = "hunter"
) -> None:
    with factory(ws) as uow:
        uow.directory.observe_email(
            email=email,
            domain="acme.com",
            first_name="Jane",
            last_name="Doe",
            full_name="Jane Doe",
            title="CFO",
            provenance=Provenance.API_DATABASE.value,
            source=source,
            verified_by="zerobounce",
            observed_at=datetime.now(UTC),
        )
        uow.commit()


def service(platform: PlatformUnitOfWorkFactory) -> DirectoryService:
    return DirectoryService(platform, finder_price_micro_usd=24_500)


def find(factory: UnitOfWorkFactory, ws: str) -> str | None:
    return DirectoryFinder(factory, ws).find(JANE, "acme.com").email


def test_an_address_one_customer_verified_is_served_to_another_only_after_folding(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    assert find(factory, other_ws) is None  # observed, not yet applied
    assert service(platform).run()["emails"] == 1
    assert find(factory, other_ws) == "jane.doe@acme.com"
    assert find(factory, ws) == "jane.doe@acme.com"  # and to the contributor
    result = DirectoryFinder(factory, other_ws).find(JANE, "acme.com")
    assert result.billed is False and result.provider == "directory"


def test_a_hit_carries_no_contributor_and_only_a_month(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    service(platform).run()
    with factory(other_ws) as uow:
        hit = uow.directory.find_email("acme.com", "Jane", "Doe", datetime.now(UTC))
    assert hit is not None
    assert set(vars(hit)) == {"email", "source", "verified_month"}
    assert len(hit.verified_month) == 7  # YYYY-MM
    assert ws not in repr(hit)


def test_names_meet_whatever_the_case_or_spacing(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    service(platform).run()
    with factory(other_ws) as uow:
        assert uow.directory.find_email("ACME.com", " jane ", "DOE", datetime.now(UTC))


def test_a_reported_address_is_not_served_until_staff_decide(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    svc = service(platform)
    svc.run()
    with factory(other_ws) as uow:
        uow.directory.report(DirectoryTarget.EMAIL, "jane.doe@acme.com", "still_works", "left")
        uow.commit()
    assert find(factory, ws) is None  # at once, for everyone
    [flag] = svc.overview().flags
    svc.resolve(flag.id, accept=False, note="she is still there", by="staff")
    assert find(factory, ws) == "jane.doe@acme.com"  # the report was wrong: served again


def test_an_accepted_report_removes_the_address_for_good(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    svc = service(platform)
    svc.run()
    with factory(other_ws) as uow:
        uow.directory.report(DirectoryTarget.EMAIL, "jane.doe@acme.com", "email", "bounces")
        uow.commit()
    [flag] = svc.overview().flags
    svc.resolve(flag.id, accept=True, note="confirmed", by="staff")
    assert find(factory, ws) is None
    contribute(factory, ws)  # someone verifies it again: it is not learned again
    svc.run()
    assert find(factory, ws) is None
    assert svc.overview().flags == []


def test_forgetting_a_person_removes_them_and_blocks_adding_them_again(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    from outbound.services.forget import forget_email

    contribute(factory, ws)
    svc = service(platform)
    svc.run()
    with factory(other_ws) as uow:
        forget_email(uow, "Jane.Doe@acme.com")
        uow.commit()
    assert find(factory, ws) is None  # not served from the moment of the request
    with platform() as p:  # nothing observed about the address is left either
        assert p.directory.history("jane.doe@acme.com") == []
    assert svc.run()["removed"] == 1
    contribute(factory, ws)
    assert svc.run()["emails"] == 0  # never added again
    with platform() as p:
        assert (
            p.directory.figures(
                datetime(2000, 1, 1, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC), 0
            ).emails
            == 0
        )


def test_facts_not_confirmed_within_the_retention_window_are_deleted(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    contribute(factory, ws)
    svc = service(platform)
    svc.run()
    late = DirectoryService(
        platform,
        finder_price_micro_usd=0,
        now=lambda: datetime.now(UTC) + RETENTION + timedelta(days=1),
    )
    assert late.run()["expired"] == 1
    assert find(factory, ws) is None


def test_a_pattern_is_served_once_observed_and_weakens_when_contradicted(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    for _ in range(2):
        with factory(ws) as uow:
            uow.directory.observe_pattern("acme.com", "first.last", "hunter", datetime.now(UTC))
            uow.commit()
    svc = service(platform)
    svc.run()
    with factory(other_ws) as uow:
        assert uow.directory.pattern("acme.com") == "first.last"
    with factory(ws) as uow:
        uow.directory.observe_pattern("acme.com", "flast", "hunter", datetime.now(UTC))
        uow.commit()
    svc.run()
    with factory(other_ws) as uow:
        assert uow.directory.pattern("acme.com") == "first.last"  # one dissent does not flip it


def observe_catch_all(
    factory: UnitOfWorkFactory, ws: str, value: bool, at: datetime, domain: str = "mailhub.test"
) -> None:
    with factory(ws) as uow:
        uow.directory.observe_company(
            domain, name=None, country_code=None, board=None, careers_url=None,
            source="verifier", observed_at=at, catch_all=value,
        )  # fmt: skip
        uow.commit()


def test_a_domain_catch_all_answer_is_shared_after_folding_and_the_newest_wins(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    now = datetime.now(UTC)
    observe_catch_all(factory, ws, True, now - timedelta(days=2))
    with factory(other_ws) as uow:
        assert uow.directory.is_catch_all("mailhub.test", now) is False  # observed, not folded
    service(platform).run()
    with factory(other_ws) as uow:
        assert uow.directory.is_catch_all("MailHub.test", now) is True
    observe_catch_all(factory, other_ws, False, now - timedelta(days=1))
    observe_catch_all(factory, ws, True, now - timedelta(days=5))  # older: loses
    service(platform).run()
    with factory(ws) as uow:
        assert uow.directory.is_catch_all("mailhub.test", now) is False


def test_an_old_catch_all_answer_is_not_used(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    now = datetime.now(UTC)
    observe_catch_all(factory, ws, True, now)
    service(platform).run()
    with factory(ws) as uow:
        assert uow.directory.is_catch_all("mailhub.test", now + CATCH_ALL_TTL) is True
        assert uow.directory.is_catch_all("mailhub.test", now + CATCH_ALL_TTL * 2) is False


def test_hits_and_what_they_saved_show_in_the_figures(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    service(platform).run()
    with factory(other_ws) as uow:
        uow.calls.record(
            provider="directory",
            operation="find",
            request_hash="h" * 64,
            outcome=CallOutcome.HIT,
        )
        uow.commit()
    figures = service(platform).overview().figures
    # a Hunter find (24,500 micro-USD) is 2.45 AI credits at the default rate
    assert figures.hits == 1 and figures.saved_credits_milli == 2_450 and figures.emails == 1


def test_a_lead_can_be_set_to_skip_the_directory(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL)
        uow.companies.set_skip_directory(company.id, True, actor="operator")
        uow.commit()
    with factory(ws) as uow:
        assert uow.companies.get(company.id).skip_directory is True


@pytest.mark.skipif(not IS_POSTGRES, reason="column privileges are Postgres only")
def test_the_app_role_cannot_read_who_contributed_or_reported(engine: Engine) -> None:
    with engine.connect() as connection:
        for sql in (
            "SELECT contributor_workspace_id FROM directory_observations",
            "SELECT * FROM directory_observations",
            "SELECT reporter_workspace_id FROM directory_flags",
            "SELECT * FROM directory_flags",
            "SELECT contributor_workspace_id FROM directory_observations",
            "SELECT id FROM directory_suppressions",
            "SELECT * FROM directory_answers",  # vendors' whole answers (ADR 0056)
            "SELECT value_hash FROM directory_answer_keys",
        ):
            with pytest.raises(DBAPIError):
                connection.execute(text(sql))
            connection.rollback()
        assert (
            connection.execute(text("SELECT target_key, status FROM directory_flags")).all() == []
        )
        assert connection.execute(text("SELECT value_hash FROM directory_suppressions")).all() == []
    assert hash_value("x")  # hashes only are ever stored


def test_backfill_counts_first_then_shares_only_proven_addresses_not_typed_ones(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    from outbound.domain.enums import ContactSource, EmailStatus

    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    with factory(ws) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL)
        jane = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SITE, full_name="Jane Doe",
            first_name="Jane", last_name="Doe",
        )  # fmt: skip
        uow.emails.add(
            jane.id, "jane.doe@acme.com", Provenance.API_DATABASE,
            status=EmailStatus.VALID, verified_by="zerobounce",
        )  # fmt: skip
        sam = uow.contacts.add(
            company.id, rank=2, source=ContactSource.SITE, full_name="Sam Lee",
            first_name="Sam", last_name="Lee",
        )  # fmt: skip
        uow.emails.add(  # typed in by the operator: not shared
            sam.id, "sam@acme.com", Provenance.OPERATOR_GIVEN,
            status=EmailStatus.VALID, verified_by="zerobounce",
        )  # fmt: skip
        uow.commit()
    with factory(ws) as uow:
        assert uow.directory.backfill(long_ago, dry_run=True) == 1
        uow.commit()
    assert service(platform).run()["emails"] == 0  # a dry run wrote nothing
    with factory(ws) as uow:
        assert uow.directory.backfill(long_ago, dry_run=False) == 1
        uow.commit()
    assert service(platform).run()["emails"] == 1
    assert find(factory, other_ws) == "jane.doe@acme.com"


def test_backfill_for_one_lead_shares_every_proven_address_whatever_its_date(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    """What deleting a lead calls first: no date limit, only that lead, and typed-in addresses
    only when the workspace opted in."""
    from outbound.domain.enums import ContactSource, EmailStatus

    with factory(ws) as uow:
        ids = []
        for domain, first in (("acme.com", "Jane"), ("beta.io", "Kim")):
            company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
            person = uow.contacts.add(
                company.id, rank=1, source=ContactSource.SITE, full_name=f"{first} Doe",
                first_name=first, last_name="Doe",
            )  # fmt: skip
            uow.emails.add(
                person.id, f"{first.lower()}@{domain}", Provenance.OPERATOR_GIVEN,
                status=EmailStatus.VALID, verified_by="zerobounce",
            )  # fmt: skip
            ids.append(company.id)
        uow.commit()
    with factory(ws) as uow:
        assert uow.directory.backfill(None, dry_run=True, company_id=ids[0]) == 0  # typed in
        assert (
            uow.directory.backfill(
                None, dry_run=False, company_id=ids[0], include_operator_given=True
            )
            == 1
        )
        uow.commit()
    assert service(platform).run()["emails"] == 1
    assert find(factory, other_ws) == "jane@acme.com"


def test_an_older_observation_does_not_overwrite_a_newer_title(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    now = datetime.now(UTC)
    for title, when in (("CFO", now), ("Finance lead", now - timedelta(days=400))):
        with factory(ws) as uow:
            uow.directory.observe_email(
                email="jane.doe@acme.com", domain="acme.com", first_name="Jane",
                last_name="Doe", full_name="Jane Doe", title=title,
                provenance=Provenance.API_DATABASE.value, source="hunter",
                verified_by="zerobounce", observed_at=when,
            )  # fmt: skip
            uow.commit()
        service(platform).run()
    with factory(ws) as uow:
        people = uow.directory.people_at("acme.com", now)
    assert [p.title for p in people] == ["CFO"]


def observe_profile(factory: UnitOfWorkFactory, ws: str, when: datetime | None = None) -> None:
    with factory(ws) as uow:
        uow.directory.observe_person(
            linkedin_url="https://www.linkedin.com/in/sam-lee", domain="acme.com",
            first_name="Sam", last_name="Lee", full_name="Sam Lee", title="Head of Ops",
            source="search", observed_at=when or datetime.now(UTC),
        )  # fmt: skip
        uow.commit()


def test_a_person_known_only_by_linkedin_is_kept_and_served_to_another_customer(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    observe_profile(factory, ws)
    assert service(platform).run()["people"] == 1
    with factory(other_ws) as uow:
        people = uow.directory.people_at("acme.com", datetime.now(UTC))
    assert [(p.full_name, p.title, p.linkedin_url) for p in people] == [
        ("Sam Lee", "Head of Ops", "https://www.linkedin.com/in/sam-lee")
    ]
    assert find(factory, other_ws) is None  # no address to serve


def test_a_verified_person_keeps_both_address_and_linkedin(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    contribute(factory, ws)
    with factory(ws) as uow:
        uow.directory.observe_person(
            linkedin_url="https://www.linkedin.com/in/jane-doe", domain="acme.com",
            first_name="Jane", last_name="Doe", full_name="Jane Doe", title="CFO",
            source="search", observed_at=datetime.now(UTC),
        )  # fmt: skip
        uow.commit()
    service(platform).run()
    with factory(other_ws) as uow:
        people = uow.directory.people_at("acme.com", datetime.now(UTC))
    assert [p.linkedin_url for p in people] == ["https://www.linkedin.com/in/jane-doe"]
    assert find(factory, other_ws) == "jane.doe@acme.com"


def test_a_forgotten_profile_and_every_vendor_answer_naming_it_go(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    from outbound.db.models import DirectoryAnswerRow

    observe_profile(factory, ws)
    with factory(ws) as uow:
        uow.directory.archive(
            "search", "people", "acme.com",
            [{"results": [{"url": "https://uk.linkedin.com/in/sam-lee/", "name": "Sam Lee"}]}],
            datetime.now(UTC),
        )  # fmt: skip
        uow.directory.archive("search", "news", "acme.com", [{"x": "y"}], datetime.now(UTC))
        uow.commit()
    service(platform).run()
    with factory(other_ws) as uow:
        uow.directory.remove_person(None, "https://www.linkedin.com/in/sam-lee")
        uow.commit()
    service(platform).run()
    with factory(other_ws) as uow:
        assert uow.directory.people_at("acme.com", datetime.now(UTC)) == []
    with platform() as p:
        assert [r.operation for r in p.session.query(DirectoryAnswerRow)] == ["news"]
    observe_profile(factory, ws)  # never learned again
    service(platform).run()
    with factory(other_ws) as uow:
        assert uow.directory.people_at("acme.com", datetime.now(UTC)) == []


def test_company_facts_from_research_and_sources_are_kept_newest_first(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    from outbound.db.models import DirectoryCompanyRow

    now = datetime.now(UTC)
    for facts, when in (
        ({"description": "Billing software", "size": "11-50"}, now),
        ({"description": "Old words", "founded": 2019, "hooks": "never kept"}, now - timedelta(1)),
    ):
        with factory(ws) as uow:
            uow.directory.observe_company(
                "acme.com", name=None, country_code=None, board=None, careers_url=None,
                source="discovery", observed_at=when, facts=facts,
            )  # fmt: skip
            uow.commit()
        service(platform).run()
    with platform() as p:
        details = p.session.query(DirectoryCompanyRow).one().details
    assert details == {"description": "Billing software", "size": "11-50", "founded": 2019}
