"""Directory first for people, and the directory learning from every run (Phase 6g follow-up):
what is served, what is contributed, what a run does with it, and what is learned after."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.directory import RETENTION
from outbound.domain.enums import (
    CompanySource,
    CompanyStatus,
    ContactSource,
    ContactStatus,
    DirectoryTarget,
    EmailStatus,
    EmploymentStatus,
    EntityType,
    Provenance,
    WorkspaceKind,
)
from outbound.providers.ports import PersonQuery, SearchHit
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner
from outbound.services.directory import DirectoryService
from outbound.services.privacy import PrivacyService
from outbound.services.workspaces import create_workspace
from outbound.stages.email.directory import DirectoryFinder
from outbound.stages.email.stage import EmailDeps, EmailStage
from outbound.stages.mailboxes import one
from outbound.stages.research.graph import ResearchDeps
from outbound.stages.research.stage import ResearchStage
from tests.db.test_directory import service
from tests.db.test_email_stage import NOW, Finder, V, Verifier, lead
from tests.db.test_inbox_sync import Inbox, mail, run, setup
from tests.db.test_research_stage import add, named_by
from tests.stages.fakes import FakeLlm, FakeSearch

PAGES = {"https://acme.com": "Acme builds payment software for shops."}
CTO_SEARCH = 'site:linkedin.com/in "Acme" ('


def share(
    factory: UnitOfWorkFactory,
    ws: str,
    *,
    first: str = "Jane",
    last: str = "Doe",
    title: str | None = "CTO",
    domain: str = "acme.com",
    linkedin: str | None = "https://www.linkedin.com/in/jane-doe-1",
    employment: EmploymentStatus | None = EmploymentStatus.CURRENT,
    at: datetime | None = None,
) -> str:
    email = f"{first}.{last}@{domain}".lower()
    with factory(ws) as uow:
        uow.directory.observe_email(
            email=email,
            domain=domain,
            first_name=first,
            last_name=last,
            full_name=f"{first} {last}",
            title=title,
            provenance=Provenance.API_DATABASE.value,
            source="hunter",
            verified_by="zerobounce",
            observed_at=at or datetime.now(UTC),
            linkedin_url=linkedin,
            employment=employment,
        )
        uow.commit()
    return email


def served(factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com") -> list[str]:
    with factory(ws) as uow:
        return [p.full_name for p in uow.directory.people_at(domain, datetime.now(UTC))]


# ------------------------------------------------------------------ what people_at serves


def test_people_at_serves_a_verified_current_person_with_their_details_and_nothing_else(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, ws)
    service(platform).run()
    with factory(other_ws) as uow:
        [person] = uow.directory.people_at("ACME.com", datetime.now(UTC))
    assert (person.full_name, person.title) == ("Jane Doe", "CTO")
    assert person.linkedin_url == "https://www.linkedin.com/in/jane-doe-1"
    assert set(vars(person)) == {"full_name", "first_name", "last_name", "title", "linkedin_url"}
    assert ws not in repr(person)


def test_people_at_leaves_out_the_disputed_left_expired_flagged_removed_and_other_domains(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, ws, first="Ann", last="Able")  # served
    share(factory, ws, first="Lee", last="Left", employment=EmploymentStatus.LEFT)
    share(factory, ws, first="Old", last="Timer", at=datetime.now(UTC) - RETENTION * 2)
    flagged = share(factory, ws, first="Fay", last="Flagged")
    removed = share(factory, ws, first="Rex", last="Removed")
    disputed = share(factory, ws, first="Dee", last="Disputed")
    share(factory, ws, first="Oto", last="Other", domain="other.com")
    svc = service(platform)
    svc.run()
    with factory(other_ws) as uow:
        uow.directory.report(DirectoryTarget.EMAIL, flagged, "email", "bounces")
        uow.directory.report(DirectoryTarget.EMAIL, disputed, "email", "wrong")
        uow.directory.remove_person(removed)
        uow.commit()
    [flag] = [f for f in svc.overview().flags if f.target_key == disputed]
    svc.resolve(flag.id, accept=True, note="confirmed", by="staff")
    assert served(factory, ws) == ["Ann Able"]
    assert served(factory, ws, "other.com") == ["Oto Other"]


# ------------------------------------------------------------------ what is contributed


def test_a_later_observation_updates_title_profile_and_employment_and_left_is_honoured(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    now = datetime.now(UTC)
    share(factory, ws, title="CTO", linkedin=None, at=now - timedelta(days=3))
    svc = service(platform)
    svc.run()
    share(factory, other_ws, title="CEO", linkedin="https://www.linkedin.com/in/jd", at=now)
    svc.run()
    with factory(ws) as uow:
        [person] = uow.directory.people_at("acme.com", now)
    assert (person.title, person.linkedin_url) == ("CEO", "https://www.linkedin.com/in/jd")
    share(factory, ws, employment=EmploymentStatus.LEFT, at=now + timedelta(minutes=1))
    svc.run()
    assert served(factory, ws) == []  # she left: no longer served
    share(factory, ws, employment=None, at=now + timedelta(minutes=2))  # says nothing
    svc.run()
    assert served(factory, ws) == []
    share(factory, ws, employment=EmploymentStatus.CURRENT, at=now + timedelta(minutes=3))
    svc.run()
    assert served(factory, ws) == ["Jane Doe"]  # newest wins


def test_an_older_observation_does_not_override_a_newer_one(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    now = datetime.now(UTC)
    share(factory, ws, linkedin="https://www.linkedin.com/in/new", at=now)
    share(factory, ws, linkedin="https://www.linkedin.com/in/old", at=now - timedelta(days=9))
    service(platform).run()
    with factory(ws) as uow:
        [person] = uow.directory.people_at("acme.com", now)
    assert person.linkedin_url == "https://www.linkedin.com/in/new"


def test_company_facts_are_shared_folded_and_read_back_newest_winning(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    now = datetime.now(UTC)
    with factory(ws) as uow:
        uow.directory.observe_company(
            "acme.com",
            name="Acme Ltd",
            country_code="GB",
            board={"vendor": "ashby", "name": "acme", "eu": False},
            careers_url="https://jobs.ashbyhq.com/acme",
            source="research",
            observed_at=now - timedelta(days=1),
        )
        uow.directory.observe_company(  # nothing found: nothing recorded
            "empty.com",
            name=None,
            country_code=None,
            board=None,
            careers_url=None,
            source="research",
            observed_at=now,
        )
        uow.commit()
    with factory(other_ws) as uow:
        assert uow.directory.company_facts("acme.com") is None  # not folded yet
        uow.directory.observe_company(
            "acme.com",
            name="Acme",
            country_code=None,
            board=None,
            careers_url=None,
            source="research",
            observed_at=now,
        )
        uow.commit()
    assert service(platform).run()["companies"] == 2
    with factory(other_ws) as uow:
        facts = uow.directory.company_facts("ACME.com")
        assert uow.directory.company_facts("empty.com") is None
    assert facts is not None
    assert (facts.name, facts.country_code) == ("Acme", "GB")  # newest name, kept country
    assert (facts.board_vendor, facts.board_name) == ("ashby", "acme")  # kept board
    assert facts.careers_url == "https://jobs.ashbyhq.com/acme"


# ------------------------------------------------------------------ research: directory first


def research(factory: UnitOfWorkFactory, ws: str) -> tuple[str, FakeSearch]:
    cid = add(factory, ws, "acme.com", name="Acme")
    hits = [
        SearchHit(
            url="https://www.linkedin.com/in/sam-lee",
            title="Sam Lee - CTO at Acme",
            snippet="Sam Lee is CTO at Acme, which builds payment software.",
        )
    ]
    search = FakeSearch(PAGES, hits)
    stage = ResearchStage(ResearchDeps(search, FakeLlm(), None))
    Runner(factory, ws, [stage], Guards()).run_pipeline()
    return cid, search


def people_searches(search: FakeSearch) -> list[str]:
    return [q for q in search.searches if CTO_SEARCH in q]


def test_nothing_in_the_directory_means_the_same_search_as_before(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, search = research(factory, ws)
    assert people_searches(search)
    with factory(ws) as uow:
        assert {c.source for c in uow.contacts.for_company(cid)} <= {ContactSource.SEARCH}


def test_a_decision_maker_from_the_directory_skips_the_paid_people_search(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, other_ws)
    service(platform).run()
    cid, search = research(factory, ws)
    assert people_searches(search) == []
    assert search.news_searches is not None
    with factory(ws) as uow:
        [person] = uow.contacts.for_company(cid)
        company = uow.companies.get(cid)
        reasons = [
            e
            for e in uow.events.for_entity(EntityType.COMPANY, cid)
            if "people already known" in str(e.data)
        ]
    assert (person.full_name, person.title) == ("Jane Doe", "CTO")
    assert person.source is ContactSource.DATABASE
    assert person.status is ContactStatus.CANDIDATE
    assert person.linkedin_url == "https://www.linkedin.com/in/jane-doe-1"
    assert company.status is CompanyStatus.RESEARCHED
    assert reasons  # why the search was not made is on the lead's history


def test_a_weak_match_still_searches_and_merges_without_duplicates(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, other_ws, first="Sam", last="Lee", title="Software Engineer")
    service(platform).run()
    cid, search = research(factory, ws)
    assert people_searches(search)  # an engineer is not who the campaign wants
    with factory(ws) as uow:
        people = uow.contacts.for_company(cid)
    assert [p.full_name for p in people].count("Sam Lee") == 1  # one person, not two
    assert any(p.source is ContactSource.DATABASE for p in people)


def test_a_lead_that_skips_the_directory_gets_nothing_from_it(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, other_ws)
    service(platform).run()
    cid = add(factory, ws, "acme.com", name="Acme")
    with factory(ws) as uow:
        uow.companies.set_skip_directory(cid, True, actor="operator")
        uow.commit()
    search = FakeSearch(PAGES, [])
    stage = ResearchStage(ResearchDeps(search, FakeLlm(), None))
    Runner(factory, ws, [stage], Guards()).run_pipeline()
    assert people_searches(search)
    with factory(ws) as uow:
        assert uow.contacts.for_company(cid) == []


def test_a_person_only_another_workspace_holds_is_never_served(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    # Found by the other workspace's search but never given a verified address: not shared.
    with factory(other_ws) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL)
        uow.contacts.add(
            company.id,
            rank=1,
            source=ContactSource.SEARCH,
            full_name="Pat Private",
            first_name="Pat",
            last_name="Private",
            title="CTO",
        )
        uow.commit()
    cid, search = research(factory, ws)
    assert people_searches(search)
    with factory(ws) as uow:
        assert "Pat Private" not in {c.full_name for c in uow.contacts.for_company(cid)}


def seeker_research(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, name: str
) -> tuple[str, str, FakeSearch]:
    """Research of one company in a new job seeker's workspace, on its own active campaign."""
    seeker = create_workspace(factory, platform, name, kind=WorkspaceKind.JOB_SEEKER).id
    with factory(seeker) as uow:
        [campaign] = uow.campaigns.all()
        uow.campaigns.update(campaign.id, {"target_titles": ["Head of Engineering"]})
        company = uow.companies.create(
            domain="acme.com",
            source=CompanySource.MANUAL,
            name="Acme",
            campaign_id=campaign.id,
        )
        uow.commit()
    search = FakeSearch(PAGES, [])
    stage = ResearchStage(ResearchDeps(search, FakeLlm(), None))
    Runner(factory, seeker, [stage], Guards()).run_pipeline()
    return seeker, company.id, search


def test_a_job_seeker_is_given_a_hirer_and_not_an_individual_contributor(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, other_ws: str
) -> None:
    share(factory, other_ws, first="Ivy", last="Coder", title="Software Engineer")
    service(platform).run()
    _, _, weak = seeker_research(factory, platform, "Jo Jobs")
    assert people_searches(weak)  # an engineer cannot answer about a role
    share(factory, other_ws, first="Hal", last="Hirer", title="Head of Engineering")
    service(platform).run()
    seeker, cid, strong = seeker_research(factory, platform, "Jo Two")
    assert people_searches(strong) == []
    with factory(seeker) as uow:
        assert "Hal Hirer" in {c.full_name for c in uow.contacts.for_company(cid)}


def test_research_shares_what_it_found_about_the_company_and_reads_it_back(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    with factory(other_ws) as uow:
        uow.directory.observe_company(
            "acme.com",
            name="Acme Payments",
            country_code="GB",
            board=None,
            careers_url=None,
            source="research",
            observed_at=datetime.now(UTC),
        )
        uow.commit()
    service(platform).run()
    cid = add(factory, ws, "acme.com")  # no name, no country: the directory fills them
    stage = ResearchStage(ResearchDeps(FakeSearch(PAGES, []), named_by("Acme Co"), None))
    Runner(factory, ws, [stage], Guards()).run_pipeline()
    with factory(ws) as uow:
        company = uow.companies.get(cid)
    assert company.country_code == "GB"  # research could not tell; the directory could
    assert service(platform).run()["companies"] == 1  # this run shared the name it read
    with factory(other_ws) as uow:
        facts = uow.directory.company_facts("acme.com")
    assert facts is not None and (facts.name, facts.country_code) == ("Acme Co", "GB")


# ------------------------------------------------------------------ the email step: free


def test_a_directory_person_is_found_with_no_paid_finder_call(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, other_ws, first="Jane", last="Doe")
    service(platform).run()
    cid = lead(factory, ws, [("Jane", "Doe")])
    paid = Finder("hunter", {"Doe": "jane.doe@acme.com"})
    verifier = Verifier({"jane.doe@acme.com": V.VALID})
    stage = EmailStage(EmailDeps([DirectoryFinder(factory, ws), paid], verifier))
    Runner(factory, ws, [stage], Guards(), now=lambda: NOW).run_pipeline()
    assert paid.calls == []  # no paid finder was asked
    assert verifier.checked == ["jane.doe@acme.com"]
    with factory(ws) as uow:
        assert uow.companies.get(cid).status is CompanyStatus.EMAIL_READY


def test_a_verified_address_shares_the_persons_profile_and_employment(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    with factory(ws) as uow:
        [c] = uow.contacts.for_company(cid)
        uow.contacts.update_fields(
            c.id, {"linkedin_url": "https://www.linkedin.com/in/jane-doe-9"}, actor="system"
        )
        uow.commit()
    stage = EmailStage(
        EmailDeps(
            [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
            Verifier({"jane.doe@acme.com": V.VALID}),
        )
    )
    Runner(factory, ws, [stage], Guards(), now=lambda: NOW).run_pipeline()
    service(platform).run()
    with factory(other_ws) as uow:
        [person] = uow.directory.people_at("acme.com", NOW)
    assert (person.title, person.linkedin_url) == (
        "Chief Executive Officer",
        "https://www.linkedin.com/in/jane-doe-9",
    )


# ------------------------------------------------------------------ after the lead is found


def _named(factory: UnitOfWorkFactory, ws: str, address_id: str) -> None:
    with factory(ws) as uow:
        contact = uow.contacts.get(uow.emails.get(address_id).contact_id)
        uow.contacts.update_fields(
            contact.id,
            {"full_name": "Jane Doe", "first_name": "Jane", "last_name": "Doe", "title": "CTO"},
            actor="system",
        )
        uow.commit()


def test_a_reply_from_the_person_confirms_their_address_and_employment(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    _first, rfc, box, _company, address_id = setup(factory, ws)
    _named(factory, ws, address_id)
    inbox = Inbox()
    inbox.mail = [
        mail("<r2@x>", "jane@acme.com", "Re: leeds", "Sounds good, call Tuesday.", in_reply_to=rfc)
    ]
    run(factory, ws, box, inbox)
    service(platform).run()
    assert served(factory, other_ws) == ["Jane Doe"]
    with factory(other_ws) as uow:
        assert uow.directory.find_email("acme.com", "Jane", "Doe", datetime.now(UTC)) is not None


def test_a_reply_from_somebody_else_confirms_nothing(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    _first, rfc, box, _company, address_id = setup(factory, ws)
    _named(factory, ws, address_id)
    inbox = Inbox()
    inbox.mail = [mail("<r3@x>", "pa@acme.com", "Re: leeds", "Jane is away.", in_reply_to=rfc)]
    run(factory, ws, box, inbox)
    service(platform).run()
    assert served(factory, other_ws) == []


def test_a_hard_bounce_disputes_the_address_in_the_directory(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    share(factory, other_ws, first="Jane", last="Doe")  # the directory holds jane.doe@acme.com
    service(platform).run()
    _first, _rfc, box, _company, address_id = setup(factory, ws)
    with factory(ws) as uow:
        uow.emails.transition(address_id, EmailStatus.INVALID, actor="system")
        uow.commit()
    with factory(ws) as uow:
        held = uow.emails.get(address_id)
        assert held.email == "jane@acme.com"
    share(factory, other_ws, first="Jane", last="Doe", domain="acme.com")  # same fact again
    PrivacyService(factory, ws, one(Inbox(), box)).bounced(address_id)
    # Not held under that address: nothing to dispute, and nothing breaks.
    assert service(platform).overview().flags == []
    # An address the directory does hold is disputed when it bounces.
    with factory(ws) as uow:
        contact = uow.contacts.get(held.contact_id)
        added = uow.emails.add(
            contact.id, "jane.doe@acme.com", Provenance.API_DATABASE, status=EmailStatus.VALID
        )
        uow.commit()
    PrivacyService(factory, ws, one(Inbox(), box)).bounced(added.id)
    assert [f.target_key for f in service(platform).overview().flags] == ["jane.doe@acme.com"]
    assert served(factory, other_ws) == []


def test_an_opt_out_removes_the_person_from_the_directory_for_everyone(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    _first, _rfc, box, _company, address_id = setup(factory, ws)
    with factory(ws) as uow:
        contact_id = uow.emails.get(address_id).contact_id
    share(factory, other_ws, first="Jane", last="Doe")
    with factory(ws) as uow:
        uow.emails.add(contact_id, "jane.doe@acme.com", Provenance.API_DATABASE)
        uow.commit()
    svc: DirectoryService = service(platform)
    svc.run()
    assert served(factory, other_ws) == ["Jane Doe"]
    PrivacyService(factory, ws, one(Inbox(), box)).suppress_contact(contact_id)
    svc.run()
    assert served(factory, other_ws) == []
    share(factory, other_ws, first="Jane", last="Doe")  # observed again: never learned again
    svc.run()
    assert served(factory, other_ws) == []


# ------------------------------------------------------------------ an operator's correction


def test_a_corrected_title_or_profile_reaches_the_directory_for_a_proven_address(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    from outbound.services.leads import LeadService

    cid = lead(factory, ws, [("Jane", "Doe")])
    with factory(ws) as uow:
        [c] = uow.contacts.for_company(cid)
        uow.emails.add(
            c.id, "jane.doe@acme.com", Provenance.API_DATABASE, status=EmailStatus.VALID,
            is_primary=True,
        )  # fmt: skip
        uow.commit()
    LeadService(factory, ws).update_person(
        c.id, title="Chief Technology Officer", linkedin_url="https://www.linkedin.com/in/jd"
    )
    service(platform).run()
    with factory(other_ws) as uow:
        [person] = uow.directory.people_at("acme.com", datetime.now(UTC))
    assert person.title == "Chief Technology Officer"
    assert person.linkedin_url == "https://www.linkedin.com/in/jd"


def test_directory_finder_still_misses_a_person_it_does_not_hold(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    result = DirectoryFinder(factory, ws).find(
        PersonQuery(first_name="No", last_name="One"), "x.com"
    )
    assert result.email is None and result.billed is False
