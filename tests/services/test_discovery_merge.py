"""Merging what the sources found: one entry per company, never two companies as one."""

from __future__ import annotations

import threading
import time

from outbound.domain.brief import Brief
from outbound.domain.discovery import name_key
from outbound.providers.ports import CompanyMention, LlmResult
from outbound.services.discovery import (
    SCREEN_BATCH,
    SCREEN_TOGETHER,
    Found,
    merge,
    screen_batches,
)


def mention(name: str, domain: str | None = None, source: str = "exa") -> CompanyMention:
    return CompanyMention(name=name, domain=domain, source=source)


def test_two_companies_with_the_same_name_but_different_websites_stay_two() -> None:
    found = merge([mention("Home", "alpha.com"), mention("Home", "beta.io")])
    assert sorted(f.domain or "" for f in found) == ["alpha.com", "beta.io"]
    assert len({f.key for f in found}) == 2


def test_a_name_without_a_website_joins_the_one_company_of_that_name() -> None:
    found = merge(
        [
            mention("Gridcast", source="articles"),
            mention("Gridcast", "gridcast.io", source="yc_directory"),
            mention("Gridcast Ltd", source="companies_house"),
        ]
    )
    [one] = found
    assert one.domain == "gridcast.io"
    assert one.sources == ["articles", "yc_directory", "companies_house"]


def test_the_same_website_is_the_same_company_whatever_its_name() -> None:
    [one] = merge([mention("Gridcast", "gridcast.io"), mention("Gridcast | Home", "gridcast.io")])
    assert one.sources == ["exa"]


def test_accented_and_non_latin_names_are_kept() -> None:
    assert name_key("Société Générale") == "societe generale"
    [kept] = merge([mention("株式会社", "kabushiki.jp")])
    assert kept.key and kept.domain == "kabushiki.jp"
    assert merge([mention("株式会社")]) == []  # no name to compare and no website


class _SlowLlm:
    """Answers every screening batch after a pause, counting how many are in flight at once."""

    name = "fake"
    model = "fake"

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.now = 0
        self.most = 0

    def complete(self, system: str, user: str, **_: object) -> LlmResult:
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(0.05)
        with self.lock:
            self.now -= 1
        return LlmResult(text='{"companies": []}', provider="fake", model="fake")


def test_screening_batches_are_asked_side_by_side_and_come_back_in_order() -> None:
    found = [Found(key=f"c{n}.com", name=f"Company {n}") for n in range(SCREEN_BATCH * 4)]
    llm = _SlowLlm()
    batches = list(screen_batches(llm, Brief.from_json({}), found))
    assert [list(b) for b in batches] == [
        [f.key for f in found[i : i + SCREEN_BATCH]] for i in range(0, len(found), SCREEN_BATCH)
    ]
    assert 1 < llm.most <= SCREEN_TOGETHER
