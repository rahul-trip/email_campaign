"""Stage 5 under the runner, and the tick job that collects catch-all answers."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import Company, CountryPolicy
from outbound.domain.enums import (
    CompanySource,
    CompanyStatus,
    ContactSource,
    EmailStatus,
    HoldReason,
    PolicyRule,
    Provenance,
)
from outbound.domain.policy_seeds import DEFAULT_COUNTRY_POLICIES
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.providers.ports import (
    EmailFinder,
    FinderResult,
    PersonQuery,
    ResolutionResult,
    ResolutionStatus,
    ResolutionTicket,
    VerificationResult,
    VerificationStatus,
)
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner
from outbound.services.directory import DirectoryService
from outbound.services.leads import LeadService
from outbound.stages.email.fallback import ResolverChain
from outbound.stages.email.poller import CatchAllPoller
from outbound.stages.email.stage import EmailDeps, EmailStage

C = CompanyStatus
V = VerificationStatus
NOW = datetime(2026, 10, 17, 9, 0, tzinfo=UTC)


class Finder:
    def __init__(self, name: str, answers: dict[str, str | None]) -> None:
        self.name = name
        self.answers = answers  # last name -> address
        self.calls: list[str] = []

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        self.calls.append(person.last_name)
        return FinderResult(email=self.answers.get(person.last_name), provider=self.name)


class Verifier:
    name = "verifier"

    def __init__(self, answers: dict[str, VerificationStatus]) -> None:
        self.answers = answers
        self.checked: list[str] = []

    def verify(self, email: str) -> VerificationResult:
        self.checked.append(email)
        return VerificationResult(
            email=email, status=self.answers.get(email, V.INVALID), provider=self.name
        )


class Resolver:
    """Asynchronous: submit leaves a ticket; ``answer`` is what a later poll returns."""

    name = "resolver"

    def __init__(self, answer: ResolutionStatus | None = None) -> None:
        self.answer = answer
        self.submitted: list[str] = []
        self.polls = 0

    def submit(self, email: str) -> ResolutionTicket:
        self.submitted.append(email)
        return ResolutionTicket(ref="job-1", email=email, provider=self.name)

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        self.polls += 1
        if self.answer is None:
            return None
        return ResolutionResult(email=ticket.email, status=self.answer, provider=self.name)


def seed(factory: UnitOfWorkFactory, ws: str, *, guess: bool = False) -> None:
    """Country rules, and the workspace's setting for trying common formats: off here, so these
    tests are about the finders (the guessing tests turn it on)."""
    with factory(ws) as uow:
        workspace = uow.workspace()
        assert workspace is not None
        uow.own_workspace.set_settings({**workspace.settings, "guess_verified_addresses": guess})
        for policy in DEFAULT_COUNTRY_POLICIES:
            uow.policies.add_if_missing(policy)
        uow.policies.add_if_missing(CountryPolicy("ZA", PolicyRule.ALLOW_WITH_FOOTER))
        uow.commit()


def lead(
    factory: UnitOfWorkFactory,
    ws: str,
    people: list[tuple[str, str]],
    *,
    country: str = "US",
    domain: str = "acme.com",
    site_emails: list[str] | None = None,
    title: str | None = "Chief Executive Officer",
    guess: bool = False,
) -> str:
    """A company at ``contacts_found`` with ranked contacts given as (first, last), each a
    decision-maker unless ``title`` says otherwise."""
    seed(factory, ws, guess=guess)
    with factory(ws) as uow:
        company = uow.companies.create(
            domain=domain, source=CompanySource.MANUAL, country_code=country, name="Acme"
        )
        company = uow.companies.update_fields(
            company.id,
            {"research": {"site_emails": site_emails or []}},
            actor="system",
            expected_version=company.row_version,
        )
        version = company.row_version
        for step in (C.RESEARCHED, C.QUALIFIED, C.CONTACTS_FOUND):
            version = uow.companies.transition(
                company.id, step, expected_version=version
            ).row_version
        for rank, (first, last) in enumerate(people, start=1):
            uow.contacts.add(
                company.id,
                rank=rank,
                source=ContactSource.SITE,
                full_name=f"{first} {last}",
                first_name=first,
                last_name=last,
                title=title,
            )
        uow.commit()
        return company.id


def run_stage(
    factory: UnitOfWorkFactory,
    ws: str,
    finders: Sequence[EmailFinder],
    verifier: Verifier,
    resolver: Resolver | None = None,
) -> None:
    stage = EmailStage(EmailDeps(finders, verifier, resolver))
    Runner(factory, ws, [stage], Guards(), now=lambda: NOW).run_pipeline()


def company(factory: UnitOfWorkFactory, ws: str, company_id: str) -> Company:
    with factory(ws) as uow:
        return uow.companies.get(company_id)


def addresses(factory: UnitOfWorkFactory, ws: str, company_id: str) -> dict[str, EmailStatus]:
    with factory(ws) as uow:
        return {
            a.email or "": a.status
            for c in uow.contacts.for_company(company_id)
            for a in uow.emails.for_contact(c.id)
        }


# ------------------------------------------------------------------ the stage


def test_a_verified_address_is_saved_as_primary_and_the_company_moves_on(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(
        factory,
        ws,
        [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
        Verifier({"jane.doe@acme.com": V.VALID}),
    )
    after = company(factory, ws, cid)
    assert after.status is C.EMAIL_READY
    assert after.email_pattern == "{first}.{last}"
    with factory(ws) as uow:
        [contact] = uow.contacts.for_company(cid)
        [address] = uow.emails.for_contact(contact.id)
    assert (address.email, address.status, address.is_primary) == (
        "jane.doe@acme.com",
        EmailStatus.VALID,
        True,
    )
    assert (address.provenance, address.found_by, address.verified_by) == (
        Provenance.API_DATABASE,
        "hunter",
        "verifier",
    )
    assert address.verified_at is not None


def test_the_next_contact_is_tried_when_the_first_has_no_valid_address(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe"), ("Sam", "Lee")])
    finder = Finder("hunter", {"Doe": "wrong@acme.com", "Lee": "sam.lee@acme.com"})
    verifier = Verifier({"sam.lee@acme.com": V.VALID})
    run_stage(factory, ws, [finder], verifier)
    assert company(factory, ws, cid).status is C.EMAIL_READY
    assert addresses(factory, ws, cid) == {
        "wrong@acme.com": EmailStatus.INVALID,
        "sam.lee@acme.com": EmailStatus.VALID,
    }


def test_a_learned_pattern_means_one_check_and_no_finder_call(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Sam", "Lee")])
    with factory(ws) as uow:
        row = uow.companies.get(cid)
        uow.companies.update_fields(
            cid,
            {"email_pattern": "{first}.{last}"},
            actor="system",
            expected_version=row.row_version,
        )
        uow.commit()
    finder = Finder("hunter", {"Lee": "never-asked@acme.com"})
    verifier = Verifier({"sam.lee@acme.com": V.VALID})
    run_stage(factory, ws, [finder], verifier)
    assert (finder.calls, verifier.checked) == ([], ["sam.lee@acme.com"])
    assert company(factory, ws, cid).status is C.EMAIL_READY
    with factory(ws) as uow:
        [contact] = uow.contacts.for_company(cid)
        [address] = uow.emails.for_contact(contact.id)
    assert address.provenance is Provenance.PATTERN_INFERRED


def test_when_every_finder_misses_the_lead_fails_with_a_reason(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}))
    after = company(factory, ws, cid)
    assert (after.status, after.failed_stage) == (C.FAILED, "email")
    assert "no valid email found" in (after.last_error or "")


# ------------------------------------------------------------------ guessing the format


def test_a_common_format_is_used_only_when_the_verifier_proves_it_and_wrong_ones_leave_nothing(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], guess=True)
    finder = Finder("hunter", {})
    verifier = Verifier({"janedoe@acme.com": V.VALID})
    run_stage(factory, ws, [finder], verifier)
    after = company(factory, ws, cid)
    assert after.status is C.EMAIL_READY
    assert verifier.checked == [  # in order, stopping at the first the verifier proves
        "jane.doe@acme.com", "jane@acme.com", "jdoe@acme.com", "janedoe@acme.com",
    ]  # fmt: skip
    assert finder.calls == []  # no paid finder was needed
    assert addresses(factory, ws, cid) == {"janedoe@acme.com": EmailStatus.VALID}
    assert after.email_pattern == "{first}{last}"  # learned: colleagues take one check
    with factory(ws) as uow:
        (held,) = [a for c in uow.contacts.for_company(cid) for a in uow.emails.for_contact(c.id)]
        assert held.provenance is Provenance.PATTERN_INFERRED


def test_when_no_format_is_proven_the_finders_go_on_and_nothing_is_saved_for_the_guesses(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], guess=True)
    finder = Finder("hunter", {"Doe": "j.doe@acme.com"})
    run_stage(factory, ws, [finder], Verifier({"j.doe@acme.com": V.VALID}))
    assert addresses(factory, ws, cid) == {"j.doe@acme.com": EmailStatus.VALID}
    assert finder.calls == ["Doe"]


def test_a_catch_all_domain_stops_the_guessing_after_one_check_and_the_finder_still_runs(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], guess=True)
    verifier = Verifier({"jane.doe@acme.com": V.CATCH_ALL})
    resolver = Resolver()
    run_stage(factory, ws, [Finder("hunter", {"Doe": "jane.doe@acme.com"})], verifier, resolver)
    assert verifier.checked.count("jane@acme.com") == 0  # no second format was tried
    assert resolver.submitted == ["jane.doe@acme.com"]  # asked once, not once per format
    assert company(factory, ws, cid).status is C.HELD
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_PENDING}


def test_guessing_is_off_where_the_countrys_rule_forbids_a_guessed_address(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], country="CA", guess=True)
    verifier = Verifier({"jane.doe@acme.com": V.VALID})
    run_stage(factory, ws, [Finder("hunter", {"Doe": "jane.doe@acme.com"})], verifier)
    assert verifier.checked == ["jane.doe@acme.com"]  # the finder's address only: no formats
    assert company(factory, ws, cid).status in (C.EMAIL_READY, C.HELD)


def test_guessing_can_be_switched_off_for_the_workspace(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    lead(factory, ws, [("Jane", "Doe")], guess=False)
    verifier = Verifier({"janedoe@acme.com": V.VALID})
    run_stage(factory, ws, [Finder("hunter", {})], verifier)
    assert verifier.checked == []  # nothing is guessed: the finder found nothing


def test_a_guess_that_cannot_be_checked_makes_the_lead_wait_not_fail(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], guess=True)
    run_stage(factory, ws, [Finder("hunter", {})], DeadVerifier())  # type: ignore[arg-type]
    after = company(factory, ws, cid)
    assert after.attempts == 0 and "no email verifier is answering" in (after.last_error or "")


# ------------------------------------------------------------------ real-time catch-all answers


class RealTime:
    """Answers at once, like OrbiSearch or Enrichley."""

    realtime = True

    def __init__(self, status: ResolutionStatus, name: str = "orbisearch") -> None:
        self.name, self.status = name, status
        self.submitted: list[str] = []

    def submit(self, email: str) -> ResolutionTicket:
        self.submitted.append(email)
        result = ResolutionResult(email=email, status=self.status, provider=self.name)
        return ResolutionTicket(ref=email, email=email, provider=self.name, result=result)

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        return ticket.result


def held_unverified(factory: UnitOfWorkFactory, ws: str) -> str:
    """A lead whose only address is a catch-all that could not be proven (released by hand)."""
    cid = lead(factory, ws, [("Jane", "Doe")])
    with factory(ws) as uow:
        (person,) = uow.contacts.for_company(cid)
        uow.emails.add(
            person.id, "jane.doe@acme.com", Provenance.API_DATABASE, found_by="hunter",
            status=EmailStatus.CATCH_ALL_UNVERIFIED,
        )  # fmt: skip
        uow.commit()
    return cid


def test_a_held_unproven_catch_all_is_settled_by_a_real_time_resolver_when_asked_again(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = held_unverified(factory, ws)
    realtime = RealTime(ResolutionStatus.VALID)
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), realtime)  # type: ignore[arg-type]
    assert company(factory, ws, cid).status is C.EMAIL_READY
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_RESOLVED}


def test_a_real_time_invalid_answer_means_the_held_address_is_not_used(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = held_unverified(factory, ws)
    realtime = RealTime(ResolutionStatus.INVALID)
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), realtime)  # type: ignore[arg-type]
    after = company(factory, ws, cid)
    assert (after.status, after.failed_stage) == (C.FAILED, "email")
    assert "no valid email found" in (after.last_error or "")  # the finders had nothing else


def test_the_poller_releases_a_waiting_catch_all_the_moment_a_real_time_resolver_settles_it(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, scrubby = hold_on_catch_all(factory, ws)
    chain = ResolverChain([scrubby, RealTime(ResolutionStatus.VALID)])
    poller = CatchAllPoller(factory, ws, chain, now=lambda: NOW + timedelta(hours=7))
    assert poller.run()["released"] == 1
    assert scrubby.polls == 0  # no waiting for the asynchronous resolver
    assert company(factory, ws, cid).status is C.CONTACTS_FOUND


class DeadFinder:
    """A finder that is out of credit: every call raises."""

    def __init__(self, name: str = "hunter") -> None:
        self.name = name
        self.calls = 0

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        self.calls += 1
        raise BudgetExceeded(self.name, "the vendor's plan or credit limit is reached")


class DeadVerifier:
    name = "verifier"

    def verify(self, email: str) -> VerificationResult:
        raise BudgetExceeded(self.name, "out of credit")


def test_when_no_finder_can_answer_the_lead_waits_and_no_attempt_is_counted(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    # Seen on 2026-11-18: Hunter out of searches, ZeroBounce out of credits; 49 leads failed.
    cid = lead(factory, ws, [("Jane", "Doe")])
    dead = DeadFinder()
    run_stage(factory, ws, [dead, DeadFinder("zerobounce")], Verifier({}))
    after = company(factory, ws, cid)
    assert (after.status, after.failed_stage) == (C.FAILED, "email")
    assert "no email finder is answering" in (after.last_error or "")
    assert after.attempts == 0  # not the lead's fault: nothing is used up
    assert after.next_action_at == NOW + timedelta(hours=2)
    assert dead.calls == 1


def test_a_failure_that_is_a_vendors_forgives_the_attempts_already_used(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    with factory(ws) as uow:
        for _ in range(3):  # three real failures: the tick would no longer retry it
            version = uow.companies.get(cid).row_version
            uow.companies.transition(
                cid, C.FAILED, expected_version=version, failed_stage="email", last_error="x"
            )
            version = uow.companies.get(cid).row_version
            uow.companies.transition(cid, C.CONTACTS_FOUND, expected_version=version)
        assert uow.companies.get(cid).attempts == 3
        version = uow.companies.get(cid).row_version
        after = uow.companies.transition(
            cid, C.FAILED, expected_version=version, failed_stage="email", last_error="y",
            vendor_wait=True,
        )  # fmt: skip
        assert after.attempts == 0


def test_a_finder_that_answers_nothing_found_is_a_real_miss_even_if_another_is_down(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(factory, ws, [DeadFinder(), Finder("zerobounce", {})], Verifier({}))
    after = company(factory, ws, cid)
    assert (after.failed_stage, after.attempts) == ("email", 1)
    assert "no valid email found" in (after.last_error or "")  # someone looked and found nothing


def test_no_finder_at_all_waits_too(factory: UnitOfWorkFactory, ws: str) -> None:
    # Every finder paused (out of credit): the chain is empty, and the lead waits for one.
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(factory, ws, [], Verifier({}))
    after = company(factory, ws, cid)
    assert (after.failed_stage, after.attempts) == ("email", 0)
    assert "none is available" in (after.last_error or "")


def test_a_verifier_that_cannot_answer_makes_the_lead_wait_not_fail(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(
        factory,
        ws,
        [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
        DeadVerifier(),  # type: ignore[arg-type]
    )
    after = company(factory, ws, cid)
    assert after.attempts == 0 and "no email verifier is answering" in (after.last_error or "")


def test_a_waiting_lead_goes_back_in_by_itself_once_the_wait_is_over(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    stage = EmailStage(EmailDeps([DeadFinder()], Verifier({})))
    clock = {"now": NOW}
    runner = Runner(factory, ws, [stage], Guards(), now=lambda: clock["now"])
    runner.run_pipeline()
    assert runner.retry_failed() == 0  # the wait has not passed
    clock["now"] = NOW + timedelta(hours=2, minutes=1)
    assert runner.retry_failed() == 1
    assert company(factory, ws, cid).status is C.CONTACTS_FOUND


def test_at_most_three_contacts_are_tried(factory: UnitOfWorkFactory, ws: str) -> None:
    cid = lead(factory, ws, [("A", "One"), ("B", "Two"), ("C", "Three"), ("D", "Four")])
    finder = Finder("hunter", {})
    run_stage(factory, ws, [finder], Verifier({}))
    assert finder.calls == ["One", "Two", "Three"]
    assert company(factory, ws, cid).status is C.FAILED


def test_a_published_address_that_fits_the_person_is_used_before_a_paid_finder(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], site_emails=["jane.doe@acme.com"])
    finder = Finder("hunter", {"Doe": "other@acme.com"})
    run_stage(factory, ws, [finder], Verifier({"jane.doe@acme.com": V.VALID}))
    assert finder.calls == []
    with factory(ws) as uow:
        [contact] = uow.contacts.for_company(cid)
        [address] = uow.emails.for_contact(contact.id)
    assert address.provenance is Provenance.PUBLICLY_PUBLISHED


def test_an_operator_address_is_verified_and_kept_with_its_provenance(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    with factory(ws) as uow:
        [contact] = uow.contacts.for_company(cid)
        uow.emails.add(contact.id, "jane@acme.com", Provenance.OPERATOR_GIVEN, is_primary=True)
        uow.commit()
    finder = Finder("hunter", {"Doe": "x@acme.com"})
    run_stage(factory, ws, [finder], Verifier({"jane@acme.com": V.VALID}))
    assert company(factory, ws, cid).status is C.EMAIL_READY
    assert finder.calls == []
    assert addresses(factory, ws, cid) == {"jane@acme.com": EmailStatus.VALID}


def test_a_guessed_canadian_address_is_held_by_policy(factory: UnitOfWorkFactory, ws: str) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")], country="CA")
    with factory(ws) as uow:
        company_row = uow.companies.get(cid)
        uow.companies.update_fields(
            cid,
            {"email_pattern": "{first}.{last}"},
            actor="system",
            expected_version=company_row.row_version,
        )
        uow.commit()
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({"jane.doe@acme.com": V.VALID}))
    after = company(factory, ws, cid)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.CONSENT_REQUIRED)
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.VALID}


def test_a_catch_all_without_a_resolver_holds_the_lead_as_unverified(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(
        factory,
        ws,
        [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
        Verifier({"jane.doe@acme.com": V.CATCH_ALL}),
    )
    after = company(factory, ws, cid)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.CATCH_ALL_UNVERIFIED)


class BrokenResolver:
    name = "scrubby"

    def submit(self, email: str) -> ResolutionTicket:
        raise ProviderError(self.name, "503 after retries")

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        return None


def test_a_resolver_outage_fails_the_lead_to_be_tried_again_and_does_not_hold_it_for_good(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    run_stage(
        factory,
        ws,
        [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
        Verifier({"jane.doe@acme.com": V.CATCH_ALL}),
        BrokenResolver(),  # type: ignore[arg-type]
    )
    after = company(factory, ws, cid)
    assert (after.status, after.failed_stage) == (C.FAILED, "email")
    assert "resolver is not answering" in (after.last_error or "")
    assert addresses(factory, ws, cid) == {}  # no "unverified" verdict was recorded
    with factory(ws) as uow:
        assert uow.companies.get(cid).attempts < 3  # the tick can still retry it


# ------------------------------------------------------------------ asynchronous catch-all


def hold_on_catch_all(factory: UnitOfWorkFactory, ws: str) -> tuple[str, Resolver]:
    cid = lead(factory, ws, [("Jane", "Doe")])
    resolver = Resolver()
    run_stage(
        factory,
        ws,
        [Finder("hunter", {"Doe": "jane.doe@acme.com"})],
        Verifier({"jane.doe@acme.com": V.CATCH_ALL}),
        resolver,
    )
    return cid, resolver


def test_an_asynchronous_resolver_holds_the_company_until_a_wake_up_time(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    after = company(factory, ws, cid)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.CATCH_ALL_RESOLVING)
    assert after.next_action_at == NOW + timedelta(hours=6)
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_PENDING}
    assert resolver.submitted == ["jane.doe@acme.com"]


def poller(factory: UnitOfWorkFactory, ws: str, resolver: Resolver, at: datetime) -> CatchAllPoller:
    return CatchAllPoller(factory, ws, resolver, now=lambda: at)


def test_the_poller_does_nothing_before_the_wake_up_time(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    counts = poller(factory, ws, resolver, NOW + timedelta(hours=1)).run()
    assert counts["checked"] == 0 and resolver.polls == 0
    assert company(factory, ws, cid).status is C.HELD


def test_no_answer_yet_reschedules_the_next_look(factory: UnitOfWorkFactory, ws: str) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    later = NOW + timedelta(hours=7)
    counts = poller(factory, ws, resolver, later).run()
    assert (counts["checked"], counts["still_waiting"]) == (1, 1)
    after = company(factory, ws, cid)
    assert (after.status, after.next_action_at) == (C.HELD, later + timedelta(hours=6))


def test_a_valid_answer_releases_the_company_and_the_stage_then_finishes(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    resolver.answer = ResolutionStatus.VALID
    counts = poller(factory, ws, resolver, NOW + timedelta(hours=7)).run()
    assert counts["released"] == 1
    assert company(factory, ws, cid).status is C.CONTACTS_FOUND
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_RESOLVED}

    verifier = Verifier({})
    run_stage(factory, ws, [Finder("hunter", {})], verifier, resolver)
    assert company(factory, ws, cid).status is C.EMAIL_READY
    assert verifier.checked == []  # the resolved address needs no second check
    with factory(ws) as uow:
        [contact] = uow.contacts.for_company(cid)
        assert uow.emails.for_contact(contact.id)[0].is_primary


def test_an_invalid_answer_releases_the_company_to_try_the_next_contact(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    resolver.answer = ResolutionStatus.INVALID
    poller(factory, ws, resolver, NOW + timedelta(hours=7)).run()
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.INVALID}
    assert company(factory, ws, cid).status is C.CONTACTS_FOUND
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), resolver)
    assert company(factory, ws, cid).status is C.FAILED  # nobody else to try


def test_an_undecided_answer_leaves_the_address_unverified_and_holds_again(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    resolver.answer = ResolutionStatus.UNRESOLVED
    poller(factory, ws, resolver, NOW + timedelta(hours=7)).run()
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), resolver)
    after = company(factory, ws, cid)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.CATCH_ALL_UNVERIFIED)


def test_a_company_released_by_hand_is_not_touched_by_the_poller(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, resolver = hold_on_catch_all(factory, ws)
    with factory(ws) as uow:
        current = uow.companies.get(cid)
        uow.companies.transition(
            cid, C.CONTACTS_FOUND, expected_version=current.row_version, actor="operator"
        )
        uow.commit()
    counts = poller(factory, ws, resolver, NOW + timedelta(hours=7)).run()
    assert counts["checked"] == 0


def test_only_a_decision_maker_is_written_to_not_the_first_names_on_a_team_page(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Eve", "Engineer"), ("Sam", "Lee")], title="Power System Engineer")
    with factory(ws) as uow:
        eve, sam = uow.contacts.for_company(cid)
        uow.contacts.update_fields(sam.id, {"title": "Chief Technology Officer", "rank": 2},
                                   actor="system")  # fmt: skip
        uow.contacts.update_fields(eve.id, {"rank": 3}, actor="system")
        uow.commit()
    finder = Finder("hunter", {"Lee": "sam.lee@acme.com"})
    run_stage(factory, ws, [finder], Verifier({"sam.lee@acme.com": V.VALID}))
    assert finder.calls == ["Lee"]  # the engineer was never looked up
    assert company(factory, ws, cid).status is C.EMAIL_READY


def test_a_lead_with_nobody_who_can_decide_fails_with_what_to_do(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Eve", "Engineer"), ("Tom", "Tech")], title="Software Engineer")
    with factory(ws) as uow:
        eve, tom = uow.contacts.for_company(cid)
        uow.contacts.update_fields(eve.id, {"rank": 2}, actor="system")
        uow.contacts.update_fields(tom.id, {"rank": 3}, actor="system")
        uow.commit()
    finder = Finder("hunter", {})
    run_stage(factory, ws, [finder], Verifier({}))
    assert finder.calls == []
    failed = company(factory, ws, cid)
    assert failed.status is C.FAILED and "decision-maker" in (failed.last_error or "")


def test_a_person_the_operator_moved_to_the_front_is_written_to_whatever_their_title(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Eve", "Engineer")], title="Software Engineer")
    finder = Finder("hunter", {"Engineer": "eve.engineer@acme.com"})
    run_stage(factory, ws, [finder], Verifier({"eve.engineer@acme.com": V.VALID}))
    assert finder.calls == ["Engineer"]  # rank 1: chosen, as "write to someone else" leaves it
    assert company(factory, ws, cid).status is C.EMAIL_READY


def test_a_vendor_that_stays_unavailable_is_asked_less_and_less_often(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    """No finder is available (out of credit, or down): the lead waits 2 hours, then 4, 8, 16,
    and a day at most, and no attempt is counted, so it is never given up on for this."""
    cid = lead(factory, ws, [("Jane", "Doe")])
    waits = []
    for _ in range(7):
        run_stage(factory, ws, [], Verifier({}))
        after = company(factory, ws, cid)
        assert after.attempts == 0 and after.next_action_at is not None
        waits.append(after.next_action_at - NOW)
        with factory(ws) as uow:  # the operator (or the next pass) puts it back at the step
            uow.companies.transition(
                cid, C.CONTACTS_FOUND, expected_version=after.row_version, next_action_at=None
            )
            uow.commit()
    hours = [int(wait.total_seconds() // 3600) for wait in waits]
    assert hours == [2, 4, 8, 16, 24, 24, 24]


# ------------------------------------------------ a domain's catch-all answer is shared


def share_answer(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    ws: str,
    *,
    at: datetime,
    value: bool = True,
) -> None:
    with factory(ws) as uow:
        uow.directory.observe_company(
            "acme.com", name=None, country_code=None, board=None, careers_url=None,
            source="verifier", observed_at=at, catch_all=value,
        )  # fmt: skip
        uow.commit()
    DirectoryService(platform, finder_price_micro_usd=0).run()


def test_one_workspaces_catch_all_answer_spares_another_the_verifier(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    lead(factory, ws, [("Jane", "Doe")], guess=True)
    first = Verifier({"jane.doe@acme.com": V.CATCH_ALL})
    run_stage(factory, ws, [Finder("hunter", {"Doe": "jane.doe@acme.com"})], first, Resolver())
    assert first.checked  # the first workspace paid to learn it
    DirectoryService(platform, finder_price_micro_usd=0).run()

    cid = lead(factory, other_ws, [("Jane", "Doe")], guess=True)
    second, resolver = Verifier({"jane.doe@acme.com": V.CATCH_ALL}), Resolver()
    run_stage(factory, other_ws, [Finder("hunter", {"Doe": "jane.doe@acme.com"})], second, resolver)
    assert second.checked == []  # no verifier call, no guessed formats
    assert resolver.submitted == ["jane.doe@acme.com"]  # the mailbox is still proven by a resolver
    assert addresses(factory, other_ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_PENDING}


def test_an_expired_or_missing_catch_all_answer_changes_nothing(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    share_answer(factory, platform, ws, at=NOW - timedelta(days=100))
    lead(factory, ws, [("Jane", "Doe")])
    verifier = Verifier({"jane.doe@acme.com": V.VALID})
    run_stage(factory, ws, [Finder("hunter", {"Doe": "jane.doe@acme.com"})], verifier)
    assert verifier.checked == ["jane.doe@acme.com"]


# ------------------------------------------------------------------ LinkedIn first (corporate)


def corporate(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        uow.own_workspace.set_sender_profile({"track": "corporate"})
        uow.commit()


def test_a_corporate_seeker_does_not_pay_to_resolve_a_catch_all_until_they_ask(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = lead(factory, ws, [("Jane", "Doe")])
    corporate(factory, ws)
    finders = [Finder("hunter", {"Doe": "jane.doe@acme.com"})]
    verifier = Verifier({"jane.doe@acme.com": VerificationStatus.CATCH_ALL})
    resolver = Resolver()
    run_stage(factory, ws, finders, verifier, resolver)
    after = company(factory, ws, cid)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.CATCH_ALL_UNVERIFIED)
    assert resolver.submitted == []

    assert LeadService(factory, ws).retry_email_for_companies([cid]) == (1, 0)
    run_stage(factory, ws, finders, verifier, resolver)
    assert resolver.submitted == ["jane.doe@acme.com"]
    assert company(factory, ws, cid).hold_reason is HoldReason.CATCH_ALL_RESOLVING
    assert addresses(factory, ws, cid) == {"jane.doe@acme.com": EmailStatus.CATCH_ALL_PENDING}


def test_a_corporate_seeker_skips_the_real_time_re_check_of_a_held_address(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = held_unverified(factory, ws)
    corporate(factory, ws)
    realtime = RealTime(ResolutionStatus.VALID)
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), realtime)  # type: ignore[arg-type]
    assert realtime.submitted == []
    assert company(factory, ws, cid).hold_reason is HoldReason.CATCH_ALL_UNVERIFIED

    LeadService(factory, ws).retry_email_for_companies([cid])
    run_stage(factory, ws, [Finder("hunter", {})], Verifier({}), realtime)  # type: ignore[arg-type]
    assert company(factory, ws, cid).status is C.EMAIL_READY
