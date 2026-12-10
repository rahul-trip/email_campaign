"""Several keys for one vendor: one in use until it fails, every key tried, then all again."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from outbound.config import Settings
from outbound.providers.errors import BudgetExceeded, ProviderAuthError, ProviderError, RateLimited
from outbound.providers.keypool import KeyPool, ResolverKeyPool, clear_aside
from outbound.providers.ports import ResolutionResult, ResolutionStatus, ResolutionTicket
from outbound.providers.registry import build_resolver, build_search, configured_verifiers


@pytest.fixture(autouse=True)
def _no_keys_aside() -> None:
    clear_aside()  # what one test set aside must not reach the next


class Member:
    name = "tavily"

    def __init__(self, key: str, error: ProviderError | None = None) -> None:
        self.key, self.error, self.calls = key, error, 0

    def search(self, query: str) -> str:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return f"{self.key}:{query}"


def test_calls_keep_using_the_first_key_while_it_works() -> None:
    members = [Member(k) for k in "abc"]
    pool = KeyPool(members)
    for _ in range(20):
        assert pool.search("q") == "a:q"
    assert [m.calls for m in members] == [20, 0, 0]


def test_every_pool_of_a_vendor_shares_one_store() -> None:
    bad, good = Member("bad", ProviderAuthError("tavily", "401")), Member("good")
    assert KeyPool([bad, good], labels=["s1", "s2"]).search("q") == "good:q"
    assert KeyPool([bad, good], labels=["s1", "s2"]).search("q") == "good:q"  # another lead
    assert bad.calls == 1  # spent for every pool, not tried again


@pytest.mark.parametrize(
    "error",
    [ProviderAuthError("tavily", "401"), RateLimited("tavily"), BudgetExceeded("tavily", "432")],
)
def test_a_refused_limited_or_empty_key_is_skipped(error: ProviderError) -> None:
    bad, good = Member("bad", error), Member("good")
    pool = KeyPool([bad, good])
    assert pool.search("q") == "good:q"
    assert pool.search("q") == "good:q"
    assert bad.calls == 1 and good.calls == 2


def test_an_outage_is_not_retried_with_other_keys() -> None:
    down, good = Member("down", ProviderError("tavily", "503")), Member("good")
    with pytest.raises(ProviderError, match="503"):
        KeyPool([down, good]).search("q")
    assert good.calls == 0


def test_when_every_key_is_refused_the_refusal_is_raised() -> None:
    pool = KeyPool([Member(k, ProviderAuthError("tavily", "401")) for k in "ab"])
    with pytest.raises(ProviderAuthError):
        pool.search("q")


def test_the_pool_has_the_vendor_name() -> None:
    assert KeyPool([Member("a"), Member("b")]).name == "tavily"


class Queue:
    name = "scrubby"

    def __init__(self, key: str) -> None:
        self.key = key
        self.polled: list[str] = []

    def submit(self, email: str) -> ResolutionTicket:
        return ResolutionTicket(ref=f"{self.key}-id", email=email, provider=self.name)

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        self.polled.append(ticket.ref)
        return ResolutionResult(
            email=ticket.email, status=ResolutionStatus.VALID, provider=self.name
        )


def test_a_queued_check_is_polled_with_the_key_that_queued_it() -> None:
    first, second = Queue("a"), Queue("b")
    pool = ResolverKeyPool([first, second], labels=["ha", "hb"])
    ticket = pool.submit("ada@example.com")
    assert ticket.ref == "ha:a-id"
    ResolverKeyPool([second, first], labels=["hb", "ha"]).poll(ticket)  # slots changed since
    assert first.polled == ["a-id"] and second.polled == []


def test_a_ticket_from_before_the_pool_goes_to_the_first_key() -> None:
    first, second = Queue("a"), Queue("b")
    ResolverKeyPool([first, second]).poll(
        ResolutionTicket(ref="plain-id", email="ada@example.com", provider="scrubby")
    )
    assert first.polled == ["plain-id"]


def _settings(**pools: list[str]) -> Settings:
    update: dict[str, object] = {
        "vendor_key_pools": {code: [SecretStr(k) for k in keys] for code, keys in pools.items()}
    }
    for code, keys in pools.items():
        update[f"{code}_api_key"] = SecretStr(keys[0])
    return Settings().model_copy(update=update)


def test_the_registry_pools_a_vendor_with_several_keys_and_not_one_with_one() -> None:
    settings = _settings(tavily=["t" * 12, "u" * 12], orbisearch=["o" * 12])
    assert isinstance(build_search(settings), KeyPool)
    assert not isinstance(configured_verifiers(settings)["orbisearch"], KeyPool)


def test_a_resolver_with_several_keys_gets_the_resolver_pool() -> None:
    settings = _settings(scrubby=["s" * 12, "r" * 12]).model_copy(
        update={"catch_all_resolver": "scrubby"}
    )
    assert isinstance(build_resolver(settings), ResolverKeyPool)


def test_a_queued_check_finds_its_key_after_other_keys_were_removed() -> None:
    a, b, c = Queue("a"), Queue("b"), Queue("c")
    ticket = ResolverKeyPool([c, a, b], labels=["hc", "ha", "hb"]).submit("ada@example.com")
    assert ticket.ref == "hc:c-id"
    later = ResolverKeyPool([b, c], labels=["hb", "hc"])  # key a was removed meanwhile
    later.poll(ticket)
    assert c.polled == ["c-id"] and b.polled == []


def test_a_key_label_is_stable_and_does_not_show_the_key() -> None:
    from outbound.providers.keypool import key_label

    assert key_label("secret-key-123") == key_label("secret-key-123")
    assert "secret" not in key_label("secret-key-123")


def test_one_call_tries_every_key_once_before_it_gives_up() -> None:
    dead = [Member(str(n), ProviderAuthError("tavily", "401")) for n in range(20)]
    with pytest.raises(ProviderAuthError):
        KeyPool(dead).search("q")
    assert [m.calls for m in dead] == [1] * 20


def test_when_every_key_failed_calls_wait_then_every_key_is_tried_again() -> None:
    from datetime import UTC, datetime

    from outbound.providers.keypool import EXHAUSTED_PAUSE

    clock = [datetime(2026, 12, 1, tzinfo=UTC)]
    a = Member("a", ProviderAuthError("tavily", "401"))
    b = Member("b", BudgetExceeded("tavily", "432"))
    pool = KeyPool([a, b], labels=["all-1", "all-2"], now=lambda: clock[0])
    with pytest.raises(ProviderError):
        pool.search("q")
    with pytest.raises(ProviderError):
        pool.search("q")  # paused: the vendor is not asked
    assert (a.calls, b.calls) == (1, 1)
    clock[0] += EXHAUSTED_PAUSE
    b.error = None  # topped up meanwhile
    assert pool.search("q") == "b:q"
    assert (a.calls, b.calls) == (2, 2)
    assert pool.search("q") == "b:q"
    assert a.calls == 2  # spent again, so the key in use is b


def test_a_console_change_brings_every_key_back_at_once() -> None:
    refused, good = Member("refused", ProviderAuthError("tavily", "401")), Member("good")
    pool = KeyPool([refused, good], labels=["auth-1", "auth-2"])
    pool.search("q")
    pool.search("q")
    assert refused.calls == 1
    clear_aside("tavily")  # a key was added, removed or tested in the console
    pool.search("q")
    assert refused.calls == 2


def test_a_key_added_later_joins_the_keys_to_try() -> None:
    a = Member("a", BudgetExceeded("tavily", "432"))
    with pytest.raises(ProviderError):
        KeyPool([a], labels=["add-1"]).search("q")
    assert KeyPool([a, Member("b")], labels=["add-1", "add-2"]).search("q") == "b:q"
