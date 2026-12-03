"""Page facts and links when a person has several GitHub accounts or sites (S5c): the oldest year
and one link each; public repositories are added up only as "N public repositories across 2
accounts", and with one account the words are as before. No other document reaches the page."""

from __future__ import annotations

from typing import Any

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.proof_page import build_facts, options_from


def hub(name: str, count: int | None, since: str | None, **extra: Any) -> CandidateSource:
    facts: dict[str, Any] = {"username": name, "bio": f"{name} builds", **extra}
    if count is not None:
        facts["public_repos"] = count
    if since:
        facts["created_at"] = since
    return CandidateSource(Kind.GITHUB, f"https://github.com/{name}", facts=facts)


def said(sources: list[CandidateSource], **profile: Any) -> dict[str, str]:
    return {f.key: f.text for f in build_facts(profile, sources)}


def test_one_account_reads_as_it_always_did() -> None:
    facts = said([hub("one", 1, "2011-01-25T18:44:36Z")])
    assert facts["github_since"] == "GitHub account since 2011"
    assert facts["github_repos"] == "1 public repository"
    assert (
        said([hub("one", 12, "2015-05-05T00:00:00Z")])["github_repos"] == "12 public repositories"
    )


def test_two_accounts_give_the_oldest_year_and_a_sum_that_says_across_two_accounts() -> None:
    facts = said([hub("one", 4, "2018-01-01T00:00:00Z"), hub("two", 9, "2013-06-01T00:00:00Z")])
    assert facts["github_since"] == "GitHub account since 2013"
    assert facts["github_repos"] == "13 public repositories across 2 accounts"


def test_an_account_with_no_repositories_is_not_counted_in_the_across() -> None:
    facts = said([hub("one", 5, "2018-01-01T00:00:00Z"), hub("two", 0, "2014-01-01T00:00:00Z")])
    assert facts["github_since"] == "GitHub account since 2014"
    assert facts["github_repos"] == "5 public repositories"


def test_an_account_that_failed_to_read_is_left_out_altogether() -> None:
    broken = CandidateSource(
        Kind.GITHUB, "https://github.com/bad", facts={"public_repos": 99}, error="not found"
    )
    facts = said([hub("one", 3, "2018-01-01T00:00:00Z"), broken])
    assert facts["github_repos"] == "3 public repositories"


def test_accounts_with_no_numbers_give_no_fact() -> None:
    facts = said([hub("one", None, None), hub("two", None, None)])
    assert "github_since" not in facts and "github_repos" not in facts


def test_a_person_without_any_account_has_neither_fact() -> None:
    assert said([CandidateSource(Kind.RESUME, filename="cv.pdf", text="x")]) == {}


def test_each_account_and_site_has_its_own_link_named_by_where_it_is() -> None:
    sources = [
        hub("one", 1, None),
        hub("two", 1, None),
        CandidateSource(Kind.WEBSITE, "https://www.jo.example", text="Jo's page"),
        CandidateSource(Kind.WEBSITE, "https://blog.example/jo", text="Jo's blog"),
        CandidateSource(Kind.LINKEDIN, "https://www.linkedin.com/in/jo-test"),
    ]
    options = options_from(sources)
    assert [(o.label, o.url) for o in options] == [
        ("GitHub (github.com/one)", "https://github.com/one"),
        ("GitHub (github.com/two)", "https://github.com/two"),
        ("Website (jo.example)", "https://www.jo.example"),
        ("Website (blog.example/jo)", "https://blog.example/jo"),
        ("LinkedIn", "https://www.linkedin.com/in/jo-test"),
    ]
    assert [o.n for o in options] == [1, 2, 3, 4, 5]


def test_a_single_account_and_site_keep_their_plain_labels() -> None:
    options = options_from(
        [hub("one", 1, None), CandidateSource(Kind.WEBSITE, "https://jo.example", text="x")]
    )
    assert [o.label for o in options] == ["GitHub", "Website"]


def test_repositories_of_every_account_are_offered_but_no_more_than_ten_in_all() -> None:
    def repos(prefix: str, n: int) -> list[dict[str, Any]]:
        return [
            {"name": f"{prefix}{i}", "url": f"https://github.com/{prefix}/{prefix}{i}", "stars": 0}
            for i in range(n)
        ]

    options = options_from(
        [
            hub("aa", 8, None, repos=repos("aa", 8)),
            hub("bb", 8, None, repos=repos("bb", 8)),
        ]
    )
    names = [o.label for o in options if o.repo]
    assert len(names) == 10 and names[0] == "aa0" and "bb0" not in names[:8]


def test_a_document_is_never_a_link_a_fact_or_an_option() -> None:
    doc = CandidateSource(
        Kind.DOCUMENT, filename="letter.txt", text="Ten years at Initech", facts={"x": 1}
    )
    assert options_from([doc]) == ()
    assert said([doc], years=None) == {}
