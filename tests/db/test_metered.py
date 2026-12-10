"""The meter: cache, caps and cost records, with fake providers and a real database."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta

import pytest

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CallOutcome, CompanySource
from outbound.metering.budget import BudgetPolicy
from outbound.metering.metered import (
    BackedUpSearch,
    Meter,
    MeteredFinder,
    MeteredLeadSource,
    MeteredLlm,
    MeteredResolver,
    MeteredSearch,
    MeteredVerifier,
    call_scope,
    request_hash,
)
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.providers.ports import (
    CompanyMention,
    FinderResult,
    LlmResult,
    PageText,
    PersonQuery,
    ResolutionResult,
    ResolutionStatus,
    ResolutionTicket,
    SearchHit,
    SourceQuery,
    VerificationResult,
    VerificationStatus,
)
from outbound.providers.pricing import llm_cost

PRICES = {
    "fake:find": 1_000,
    "fake:verify": 100,
    "fake:resolve": 500,
    "fake:search": 50,
    "fake:extract": 70,
}
JANE = PersonQuery(first_name="Jane", last_name="Doe")


class FakeFinder:
    name = "fake"

    def __init__(self, email: str | None = "jane@acme.com", billed: bool = True) -> None:
        self.calls = 0
        self._email = email
        self._billed = billed

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        self.calls += 1
        return FinderResult(email=self._email, provider=self.name, billed=self._billed)


class FakeVerifier:
    name = "fake"

    def __init__(self, fail: bool = False) -> None:
        self.calls = 0
        self._fail = fail

    def verify(self, email: str) -> VerificationResult:
        self.calls += 1
        if self._fail:
            raise ProviderError(self.name, "boom", retryable=True)
        return VerificationResult(email=email, status=VerificationStatus.VALID, provider=self.name)


class FakeResolver:
    name = "fake"

    def __init__(self, immediate: bool = False) -> None:
        self.submits = 0
        self.polls = 0
        self._immediate = immediate

    def _result(self, email: str) -> ResolutionResult:
        return ResolutionResult(email=email, status=ResolutionStatus.VALID, provider=self.name)

    def submit(self, email: str) -> ResolutionTicket:
        self.submits += 1
        return ResolutionTicket(
            ref="job-1",
            email=email,
            provider=self.name,
            result=self._result(email) if self._immediate else None,
        )

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        self.polls += 1
        return self._result(ticket.email) if self.polls >= 2 else None


class FakeSearch:
    name = "fake"

    def __init__(self, hits: list[SearchHit] | None = None) -> None:
        self.searches = 0
        self.extracts = 0
        self._hits = [SearchHit(url="https://acme.com")] if hits is None else hits

    def search(
        self, query: str, *, max_results: int = 5, topic: str = "general", days: int | None = None
    ) -> list[SearchHit]:
        self.searches += 1
        return self._hits

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        self.extracts += 1
        return [PageText(url=u, text="about us") for u in urls]


def meter(
    factory: UnitOfWorkFactory,
    ws: str,
    budget: BudgetPolicy | None = None,
    clock: datetime | None = None,
) -> Meter:
    return Meter(
        factory,
        ws,
        prices=PRICES,
        budget=budget,
        clock=(lambda: clock) if clock else lambda: datetime.now(UTC),
    )


def rate(platform: PlatformUnitOfWorkFactory, micro_usd: int) -> None:
    """Make one AI credit stand for ``micro_usd`` of cost."""
    from dataclasses import replace

    with platform() as p:
        current, version = p.settings.get()
        p.settings.save(
            replace(current, credit_value_micro_usd=micro_usd), expected_version=version
        )
        p.commit()


def ledger(factory: UnitOfWorkFactory, ws: str) -> list[tuple[str, CallOutcome, int]]:
    from sqlalchemy import select

    from outbound.db.models import ProviderCallRow

    with factory(ws) as uow:
        rows = uow.session.scalars(select(ProviderCallRow).order_by(ProviderCallRow.created_at))
        return [(r.operation, r.outcome, r.cost_micro_usd) for r in rows]


def new_company(factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com") -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
        return company.id


# ------------------------------------------------------------------ request hashing


def test_equivalent_requests_hash_the_same() -> None:
    a = request_hash("p", "find", {"email": " Jane@Acme.com ", "n": 1})
    b = request_hash("p", "find", {"n": 1, "email": "jane@acme.com"})
    assert a == b


def test_different_requests_or_operations_hash_differently() -> None:
    base = request_hash("p", "find", {"email": "a@x.com"})
    assert base != request_hash("p", "find", {"email": "b@x.com"})
    assert base != request_hash("p", "verify", {"email": "a@x.com"})
    assert base != request_hash("q", "find", {"email": "a@x.com"})


# ------------------------------------------------------------------ cache and cost


def test_a_found_address_is_billed_once_then_served_from_the_ledger(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeFinder()
    finder = MeteredFinder(inner, meter(factory, ws))
    first = finder.find(JANE, "acme.com")
    second = finder.find(JANE, "ACME.com")
    assert first == second
    assert inner.calls == 1
    assert ledger(factory, ws) == [
        ("find", CallOutcome.HIT, 1_000),
        ("find", CallOutcome.CACHE_HIT, 0),
    ]


def test_nothing_found_is_remembered_so_it_is_not_paid_for_twice(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeFinder(email=None, billed=False)
    finder = MeteredFinder(inner, meter(factory, ws))
    assert finder.find(JANE, "acme.com").email is None
    assert finder.find(JANE, "acme.com").email is None
    assert inner.calls == 1
    assert ledger(factory, ws)[0] == ("find", CallOutcome.MISS, 0)


def test_a_vendor_that_did_not_bill_costs_nothing(factory: UnitOfWorkFactory, ws: str) -> None:
    finder = MeteredFinder(FakeFinder(billed=False), meter(factory, ws))
    finder.find(JANE, "acme.com")
    assert ledger(factory, ws) == [("find", CallOutcome.HIT, 0)]


def test_an_old_answer_is_asked_again(factory: UnitOfWorkFactory, ws: str) -> None:
    inner = FakeFinder()
    finder = MeteredFinder(inner, meter(factory, ws), ttl=timedelta(seconds=-1))
    finder.find(JANE, "acme.com")
    finder.find(JANE, "acme.com")
    assert inner.calls == 2


def test_a_different_person_is_a_different_request(factory: UnitOfWorkFactory, ws: str) -> None:
    inner = FakeFinder()
    finder = MeteredFinder(inner, meter(factory, ws))
    finder.find(JANE, "acme.com")
    finder.find(PersonQuery(first_name="Joe", last_name="Bloggs"), "acme.com")
    assert inner.calls == 2


def test_the_cache_is_per_workspace(factory: UnitOfWorkFactory, ws: str, other_ws: str) -> None:
    inner = FakeFinder()
    MeteredFinder(inner, meter(factory, ws)).find(JANE, "acme.com")
    MeteredFinder(inner, meter(factory, other_ws)).find(JANE, "acme.com")
    assert inner.calls == 2


def test_a_failed_call_is_recorded_with_no_cost_and_is_not_cached(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeVerifier(fail=True)
    verifier = MeteredVerifier(inner, meter(factory, ws))
    for _ in range(2):
        with pytest.raises(ProviderError):
            verifier.verify("jane@acme.com")
    assert inner.calls == 2
    assert [row[1:] for row in ledger(factory, ws)] == [(CallOutcome.ERROR, 0)] * 2


def test_the_ledger_attributes_calls_to_the_run_company_and_contact(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = new_company(factory, ws)
    with call_scope(company_id=company_id):
        MeteredVerifier(FakeVerifier(), meter(factory, ws)).verify("jane@acme.com")
    with factory(ws) as uow:
        [call] = uow.calls.for_company(company_id)
        assert (call.cost_micro_usd, call.credits_milli) == (100, 0)  # no credits (ADR 0045)
        assert uow.calls.spent_on_company(company_id, 10_000) == 10  # the budget's measure


# ------------------------------------------------------------------ caps


def test_a_call_that_would_pass_the_monthly_cap_is_refused_and_recorded(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    budget = BudgetPolicy(monthly_caps={"fake": 1_500})
    inner = FakeFinder()
    finder = MeteredFinder(inner, meter(factory, ws, budget))
    finder.find(JANE, "acme.com")  # 1,000 spent
    with pytest.raises(BudgetExceeded) as caught:
        finder.find(PersonQuery(first_name="Joe", last_name="Bloggs"), "acme.com")
    assert "monthly limit" in str(caught.value)
    assert inner.calls == 1
    assert ledger(factory, ws)[-1] == ("find", CallOutcome.BLOCKED_BY_CAP, 0)


def test_a_cached_answer_is_served_even_when_the_cap_is_reached(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    finder = MeteredFinder(
        FakeFinder(), meter(factory, ws, BudgetPolicy(monthly_caps={"fake": 1_000}))
    )
    finder.find(JANE, "acme.com")
    assert finder.find(JANE, "acme.com").email == "jane@acme.com"


def test_spend_from_last_month_does_not_count_against_this_months_cap(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    budget = BudgetPolicy(monthly_caps={"fake": 1_000})
    MeteredFinder(FakeFinder(), meter(factory, ws, budget)).find(JANE, "acme.com")
    next_month = datetime.now(UTC) + timedelta(days=40)
    later = MeteredFinder(FakeFinder(), meter(factory, ws, budget, clock=next_month))
    later.find(PersonQuery(first_name="Joe", last_name="Bloggs"), "acme.com")


def test_the_per_prospect_ceiling_stops_paid_calls_for_that_company_only(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    rate(platform, 1_000)  # the finder's 1,000 micro-USD is one AI credit; the verifier 0.1
    budget = BudgetPolicy(per_prospect=1)
    spender = new_company(factory, ws, "acme.com")
    fresh = new_company(factory, ws, "other.com")
    m = meter(factory, ws, budget)
    finder = MeteredFinder(FakeFinder(), m)
    verifier = MeteredVerifier(FakeVerifier(), m)

    with call_scope(company_id=spender):
        finder.find(JANE, "acme.com")  # one credit
        with pytest.raises(BudgetExceeded) as caught:
            verifier.verify("jane@acme.com")  # +0.1 would be 1.1
        assert "budget per prospect" in str(caught.value) and "AI credits" in str(caught.value)
    with call_scope(company_id=fresh):
        verifier.verify("jane@other.com")


def test_no_company_in_scope_means_the_per_prospect_ceiling_does_not_apply(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    finder = MeteredFinder(FakeFinder(), meter(factory, ws, BudgetPolicy(per_prospect=1)))
    finder.find(JANE, "acme.com")


def test_budget_policy_reads_the_workspace_ceiling() -> None:
    policy = BudgetPolicy.from_workspace_settings({"budget_per_prospect_credits": 50})
    assert policy.per_prospect == 50
    assert BudgetPolicy.from_workspace_settings({}).per_prospect is None


# ------------------------------------------------------------------ resolver


def test_an_immediate_resolution_is_billed_and_then_cached(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeResolver(immediate=True)
    resolver = MeteredResolver(inner, meter(factory, ws))
    first = resolver.submit("jane@acme.com")
    again = resolver.submit("jane@acme.com")
    assert first.result is not None
    assert again.result is not None
    assert inner.submits == 1


def test_an_asynchronous_resolution_is_billed_on_submit_and_remembered_when_it_finishes(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeResolver()
    resolver = MeteredResolver(inner, meter(factory, ws))
    ticket = resolver.submit("jane@acme.com")
    assert ticket.result is None
    assert resolver.poll(ticket) is None
    assert resolver.poll(ticket) is not None

    later = resolver.submit("jane@acme.com")
    assert later.result is not None  # no second submission, no second charge
    assert inner.submits == 1
    operations = [(op, outcome, cost) for op, outcome, cost in ledger(factory, ws)]
    assert operations[0] == ("submit", CallOutcome.HIT, 500)
    assert sum(cost for _, _, cost in operations) == 500


# ------------------------------------------------------------------ search


def test_search_and_extract_are_cached_separately(factory: UnitOfWorkFactory, ws: str) -> None:
    inner = FakeSearch()
    search = MeteredSearch(inner, meter(factory, ws))
    assert search.search("Acme energy")[0].url == "https://acme.com"
    search.search("acme energy ")
    assert inner.searches == 1
    pages = search.extract(["https://b.com", "https://a.com"])
    search.extract(["https://a.com", "https://b.com"])
    assert inner.extracts == 1
    assert {p.url for p in pages} == {"https://a.com", "https://b.com"}


def test_a_search_with_no_results_is_a_cached_miss(factory: UnitOfWorkFactory, ws: str) -> None:
    inner = FakeSearch(hits=[])
    search = MeteredSearch(inner, meter(factory, ws))
    assert search.search("nothing") == []
    assert search.search("nothing") == []
    assert inner.searches == 1
    assert ledger(factory, ws)[0][1] is CallOutcome.MISS


def test_a_news_search_is_cached_apart_from_a_general_one_and_for_only_a_week(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeSearch()
    start = datetime.now(UTC)
    search = MeteredSearch(inner, meter(factory, ws, clock=start))
    search.search("Acme energy")
    search.search("Acme energy", topic="news", days=180)
    search.search("Acme energy", topic="news", days=90)  # a different window is a different search
    assert inner.searches == 3
    search.search("acme energy", topic="news", days=180)
    assert inner.searches == 3  # the same news search a moment later is answered from the ledger
    # A week and a day later the news is looked up again; the general search is still cached.
    later = MeteredSearch(inner, meter(factory, ws, clock=start + timedelta(days=8)))
    later.search("Acme energy", topic="news", days=180)
    later.search("Acme energy")
    assert inner.searches == 4


# ------------------------------------------------------------------ language model


class FakeLlm:
    name = "fake-llm"
    model = "small"

    def __init__(self) -> None:
        self.calls = 0

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        self.calls += 1
        return LlmResult(
            text=f"draft {self.calls}",
            provider=self.name,
            model=self.model,
            input_tokens=2_000,
            output_tokens=500,
        )


def test_model_calls_are_priced_per_token_and_not_replayed_by_default(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeLlm()
    llm = MeteredLlm(inner, meter(factory, ws), prices={"small": (1_000_000, 5_000_000)})
    assert llm.complete("sys", "usr").text == "draft 1"
    assert llm.complete("sys", "usr").text == "draft 2"
    assert inner.calls == 2
    # 2,000 input tokens at $1 per million + 500 output at $5 per million = $0.0045
    assert [cost for _, _, cost in ledger(factory, ws)] == [4_500, 4_500]


def test_an_unpriced_model_is_recorded_as_free(factory: UnitOfWorkFactory, ws: str) -> None:
    MeteredLlm(FakeLlm(), meter(factory, ws), prices={}).complete("s", "u")
    assert ledger(factory, ws) == [("complete", CallOutcome.HIT, 0)]


def test_a_deterministic_task_can_opt_into_caching(factory: UnitOfWorkFactory, ws: str) -> None:
    inner = FakeLlm()
    llm = MeteredLlm(inner, meter(factory, ws), ttl=timedelta(days=30))
    assert llm.complete("classify", "hello").text == llm.complete("classify", "hello").text
    assert inner.calls == 1


def test_the_llm_cost_helper_rounds_up() -> None:
    assert llm_cost({"m": (1, 1)}, "m", 1, 0) == 1
    assert llm_cost({"m": (1_000_000, 0)}, "m", 3, 0) == 3


class FakeSource:
    name = "yc_directory"

    def __init__(self) -> None:
        self.asked = 0

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        self.asked += 1
        return [CompanyMention(name="Gridcast", domain="gridcast.io", source=self.name)][:limit]


def test_a_company_source_is_cached_by_its_query_and_logged(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeSource()
    source = MeteredLeadSource(inner, meter(factory, ws))
    query = SourceQuery(keywords=("grid",), regions=("Europe",))
    assert source.find(query, limit=5)[0].domain == "gridcast.io"
    assert source.find(SourceQuery(keywords=("grid",), regions=("Europe",)), limit=5)
    assert inner.asked == 1
    source.find(query, limit=10)  # asking for more is a different request
    assert inner.asked == 2
    assert [(op, outcome) for op, outcome, _ in ledger(factory, ws)] == [
        ("find", CallOutcome.HIT),
        ("find", CallOutcome.CACHE_HIT),
        ("find", CallOutcome.HIT),
    ]


def details(factory: UnitOfWorkFactory, ws: str) -> list[dict[str, str] | None]:
    from sqlalchemy import select

    from outbound.db.models import ProviderCallRow

    with factory(ws) as uow:
        rows = uow.session.scalars(select(ProviderCallRow).order_by(ProviderCallRow.created_at))
        return [r.detail for r in rows]


def test_a_search_records_what_it_asked_and_how_many_results_came_back(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    search = MeteredSearch(FakeSearch(), meter(factory, ws))
    search.search("Acme energy", topic="news", days=30)
    search.search("acme energy ", topic="news", days=30)  # served from the ledger
    first, cached = details(factory, ws)
    assert first == {"asked": '"Acme energy", news, last 30 days', "got": "1 result"}
    assert cached is not None and cached["asked"].lower() == first["asked"].lower()


def test_pages_a_finder_and_a_blocked_call_say_what_they_asked(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    MeteredSearch(FakeSearch(), meter(factory, ws)).extract(["https://a.com", "https://b.com"])
    budget = BudgetPolicy(monthly_caps={"fake": 1_500})
    finder = MeteredFinder(FakeFinder(), meter(factory, ws, budget))
    finder.find(JANE, "acme.com")
    with pytest.raises(BudgetExceeded):
        finder.find(PersonQuery(first_name="Joe", last_name="Bloggs"), "acme.com")
    pages, found, blocked = details(factory, ws)
    assert pages == {
        "asked": "https://a.com, https://b.com",
        "got": "2 of 2 pages read",
    }
    assert found is not None and found["asked"] == "Jane Doe at acme.com"
    assert blocked is not None
    assert blocked["asked"] == "Joe Bloggs at acme.com" and "monthly limit" in blocked["got"]


def test_a_failed_call_keeps_its_reason(factory: UnitOfWorkFactory, ws: str) -> None:
    class Failing(FakeSearch):
        def search(self, query: str, **kwargs: object) -> list[SearchHit]:
            raise ProviderError("fake", "the vendor said no")

    with pytest.raises(ProviderError):
        MeteredSearch(Failing(), meter(factory, ws)).search("Acme")
    (failed,) = details(factory, ws)
    assert failed is not None and "the vendor said no" in failed["got"]


# ------------------------------------------------------------------ AI credits


def test_a_paid_call_keeps_its_cost_but_uses_no_ai_credits(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    """ADR 0045: a customer pays per lead; a call records only what it cost the platform."""
    from sqlalchemy import select

    from outbound.db.models import ProviderCallRow

    finder = MeteredFinder(FakeFinder(), meter(factory, ws))
    finder.find(JANE, "acme.com")
    rate(platform, 500)
    finder.find(PersonQuery(first_name="Joe", last_name="Bloggs"), "acme.com")
    finder.find(JANE, "acme.com")  # answered from the cache: nothing
    with factory(ws) as uow:
        rows = uow.session.scalars(select(ProviderCallRow).order_by(ProviderCallRow.created_at))
        assert [(r.cost_micro_usd, r.credits_milli) for r in rows] == [
            (1000, 0), (1000, 0), (0, 0),
        ]  # fmt: skip


def test_a_model_call_with_a_charge_set_uses_no_ai_credits_either(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    from dataclasses import replace

    from outbound.metering.metered import MeteredLlm
    from tests.stages.fakes import FakeLlm

    llm = MeteredLlm(FakeLlm(), meter(factory, ws))
    with platform() as p:
        current, version = p.settings.get()
        charges = {"fake-model": (100.0, 500.0)}
        p.settings.save(replace(current, llm_charges=charges), expected_version=version)
        p.commit()
    llm.complete("judge how well a company matches", "acme")  # 1,000 in and 200 out
    with factory(ws) as uow:
        assert uow.calls.credits_between(*_window()) == 0


def _window() -> tuple[datetime, datetime]:
    now = datetime.now(UTC)
    return now - timedelta(days=1), now + timedelta(days=1)


def test_an_unusable_reusable_reply_is_not_replayed(factory: UnitOfWorkFactory, ws: str) -> None:
    from outbound.providers.llm_json import ask_object

    inner = FakeLlm()
    llm = MeteredLlm(inner, meter(factory, ws), ttl=timedelta(days=30))
    for _ in range(2):
        with contextlib.suppress(Exception):  # FakeLlm text is not JSON
            ask_object(llm, "s", "u")
    # each ask is two calls (a reminder retry); neither pair may be answered from the cache
    assert inner.calls == 4


def test_an_unreadable_cache_entry_is_logged_and_replaced(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    from structlog.testing import capture_logs

    inner = FakeLlm()
    llm = MeteredLlm(inner, meter(factory, ws), ttl=timedelta(days=30))
    llm.complete("s", "u")
    llm.discard_last()
    with capture_logs() as logs:
        llm.complete("s", "u")
    assert any(e["event"] == "cache_entry_unreadable" for e in logs)
    llm.complete("s", "u")
    assert inner.calls == 2


class DownSearch(FakeSearch):
    def __init__(self, error: Exception) -> None:
        super().__init__([])
        self._error = error

    def search(
        self, query: str, *, max_results: int = 5, topic: str = "general", days: int | None = None
    ) -> list[SearchHit]:
        self.searches += 1
        raise self._error


def test_the_spare_search_answers_when_the_first_fails_or_finds_nothing(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    from outbound.providers.errors import VendorLimitReached

    spare = FakeSearch([SearchHit(url="https://spare.com")])
    for first in (
        DownSearch(VendorLimitReached("fake", "limit")),
        DownSearch(ProviderError("fake", "boom")),
        FakeSearch([]),
    ):
        search = BackedUpSearch(first, spare)
        assert [h.url for h in search.search("acme")] == ["https://spare.com"]
    good = BackedUpSearch(FakeSearch(), spare)
    before = spare.searches
    assert good.search("acme")[0].url == "https://acme.com"
    assert spare.searches == before  # the spare is only asked when needed


def test_the_spare_search_never_hides_a_budget_stop_or_serves_news(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    spare = FakeSearch([SearchHit(url="https://spare.com")])
    with pytest.raises(BudgetExceeded):
        BackedUpSearch(DownSearch(BudgetExceeded("fake", "cap")), spare).search("acme")
    assert spare.searches == 0
    news = BackedUpSearch(FakeSearch([]), spare).search("acme", topic="news")
    assert news == [] and spare.searches == 0
    # the spare failing too: the first's failure stands; an empty first stays empty
    both = BackedUpSearch(
        DownSearch(ProviderError("fake", "a")), DownSearch(ProviderError("x", "b"))
    )
    with pytest.raises(ProviderError):
        both.search("acme")
    assert BackedUpSearch(FakeSearch([]), DownSearch(ProviderError("x", "b"))).search("a") == []


def test_the_vendors_whole_answer_is_kept_by_the_directory_with_no_workspace(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    """Fields no adapter maps yet are kept (ADR 0056), so they need not be bought again, and
    the archive cannot say who asked."""
    import httpx

    from outbound.db.models import DirectoryAnswerKeyRow, DirectoryAnswerRow
    from outbound.domain.hashing import hash_value
    from outbound.providers.http import HttpClient

    vendor = {"email": "jane@acme.com", "position": "CFO", "sources": [{"uri": "acme.com"}]}
    answer_with = httpx.MockTransport(lambda request: httpx.Response(200, json=vendor))
    http = HttpClient("hunter", "https://api.test", client=httpx.Client(transport=answer_with))

    class Finder:
        name = "hunter"

        def find(self, person: PersonQuery, domain: str) -> FinderResult:
            answer = http.get_object("/find")
            return FinderResult(email=answer["email"], provider="hunter", billed=True)

    company_id = new_company(factory, ws)
    with call_scope(company_id=company_id):
        MeteredFinder(Finder(), meter(factory, ws)).find(JANE, "acme.com")
    with platform() as p:
        row = p.session.query(DirectoryAnswerRow).one()
        keys = {k.value_hash for k in p.session.query(DirectoryAnswerKeyRow)}
    assert (row.provider, row.domain, row.answers) == ("hunter", "acme.com", {"answers": [vendor]})
    assert not hasattr(row, "workspace_id")
    assert keys == {hash_value("jane@acme.com")}
