"""How many kinds of source a job seeker has (S5c): counted by kind, in one function. Two GitHub
accounts are one kind, other documents are none, and a source that failed to read counts for
nothing. Also the limits and what makes two links the same."""

from __future__ import annotations

import itertools

import pytest

from outbound.domain.candidate import (
    LIMITS,
    NEEDED,
    kinds_counted,
    limit_sentence,
    link_key,
)
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind as Kind

FOUR = [Kind.RESUME, Kind.WEBSITE, Kind.LINKEDIN, Kind.GITHUB]


def source(kind: Kind, *, error: str | None = None, n: int = 1) -> CandidateSource:
    if kind in (Kind.RESUME, Kind.DOCUMENT):
        return CandidateSource(kind, filename=f"file{n}.pdf", text="words", error=error)
    return CandidateSource(kind, url=f"https://example.com/{kind.value}{n}", error=error)


@pytest.mark.parametrize(
    "kinds", [c for r in range(5) for c in itertools.combinations(FOUR, r)], ids=str
)
def test_every_combination_of_the_four_kinds_counts_each_once(kinds: tuple[Kind, ...]) -> None:
    assert kinds_counted([source(k) for k in kinds]) == len(kinds)
    assert (kinds_counted([source(k) for k in kinds]) >= NEEDED) is (len(kinds) >= 2)


def test_two_github_accounts_count_once_and_so_do_two_websites() -> None:
    both = [source(Kind.GITHUB, n=1), source(Kind.GITHUB, n=2)]
    assert kinds_counted(both) == 1
    assert kinds_counted([source(Kind.WEBSITE, n=1), source(Kind.WEBSITE, n=2)]) == 1
    assert kinds_counted([*both, source(Kind.RESUME)]) == 2


def test_documents_never_count() -> None:
    docs = [source(Kind.DOCUMENT, n=i) for i in range(10)]
    assert kinds_counted(docs) == 0
    assert kinds_counted([*docs, source(Kind.RESUME)]) == 1
    assert all(d.counted is False for d in docs)


def test_a_source_that_failed_to_read_counts_for_nothing_even_beside_a_good_one() -> None:
    bad = source(Kind.GITHUB, error="could not read")
    assert kinds_counted([bad]) == 0
    assert kinds_counted([bad, source(Kind.GITHUB, n=2)]) == 1


def test_a_linkedin_link_alone_counts() -> None:
    assert (
        kinds_counted([CandidateSource(Kind.LINKEDIN, url="https://www.linkedin.com/in/jo")]) == 1
    )


def test_the_limits_are_the_ones_the_owner_asked_for() -> None:
    assert LIMITS == {
        Kind.RESUME: 1,
        Kind.WEBSITE: 5,
        Kind.LINKEDIN: 1,
        Kind.GITHUB: 5,
        Kind.DOCUMENT: 10,
    }
    assert set(LIMITS) == set(Kind)


@pytest.mark.parametrize(
    ("kind", "words"),
    [
        (Kind.GITHUB, "up to 5 GitHub accounts"),
        (Kind.WEBSITE, "up to 5 websites"),
        (Kind.DOCUMENT, "up to 10 other documents"),
        (Kind.RESUME, "one résumé"),
        (Kind.LINKEDIN, "one LinkedIn profile"),
    ],
)
def test_a_limit_is_refused_in_words_that_name_it(kind: Kind, words: str) -> None:
    assert words in limit_sentence(kind)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("https://Example.com/Me", "https://example.com/me"),
        ("https://www.example.com", "https://example.com"),
        ("https://example.com/me/", "https://example.com/me"),
        ("https://github.com/Octocat", "https://github.com/octocat"),
        ("https://WWW.Example.com/", "https://example.com"),
    ],
)
def test_case_www_and_a_trailing_slash_do_not_make_a_link_a_different_one(a: str, b: str) -> None:
    assert link_key(a) == link_key(b)


def test_different_pages_are_different_links() -> None:
    assert link_key("https://example.com/a") != link_key("https://example.com/b")
    assert link_key("https://example.com") != link_key("https://other.example")
    assert link_key(None) == ""
