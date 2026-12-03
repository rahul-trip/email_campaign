"""The rules for a job seeker's links: GitHub usernames, LinkedIn profile addresses and
websites (phase 6j). Pure functions, no I/O."""

from __future__ import annotations

import pytest

from outbound.domain.candidate import NEEDED, github_username, linkedin_profile_url
from outbound.services.candidate import website_url


def test_two_sources_are_needed_before_a_profile_is_ready() -> None:
    assert NEEDED == 2


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("octocat", "octocat"),
        ("@octocat", "octocat"),
        ("https://github.com/octocat", "octocat"),
        ("github.com/octocat/", "octocat"),
        ("  octocat  ", "octocat"),
        ("a" * 39, "a" * 39),
        ("a-b", "a-b"),
    ],
)
def test_a_github_username_is_accepted_in_each_form(text: str, name: str) -> None:
    assert github_username(text) == name


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a" * 40,
        "-a",
        "a-",
        "a--b",
        "a b",
        "a_b",
        "https://gitlab.com/x",
        "https://github.com/a/b",
        "https://github.com.evil.example/x",
    ],
)
def test_a_github_username_that_github_would_not_have_is_refused(text: str) -> None:
    assert github_username(text) is None


@pytest.mark.parametrize(
    ("text", "url"),
    [
        ("linkedin.com/in/jo-bloggs", "https://www.linkedin.com/in/jo-bloggs"),
        ("https://uk.linkedin.com/in/jo/?x=1", "https://www.linkedin.com/in/jo"),
    ],
)
def test_a_linkedin_profile_address_becomes_the_canonical_one(text: str, url: str) -> None:
    assert linkedin_profile_url(text) == url


@pytest.mark.parametrize(
    "text",
    [
        "/company/x",
        "https://notlinkedin.com/in/jo",
        "https://linkedin.com.evil.example/in/jo",
        "javascript:alert(1)",
        "",
    ],
)
def test_a_linkedin_address_that_is_not_a_profile_is_refused(text: str) -> None:
    assert linkedin_profile_url(text) is None


def test_a_website_gets_https_added() -> None:
    assert website_url("example.com") == "https://example.com"


@pytest.mark.parametrize(
    "text",
    [
        "localhost",
        "http://127.0.0.1",
        "ftp://a.com",
        "https://user:pw@a.com",
        "a b.com",
        "",
    ],
)
def test_a_website_that_is_not_a_public_web_address_is_refused(text: str) -> None:
    assert website_url(text) is None


def test_a_website_that_passes_500_characters_only_after_https_is_added_is_refused() -> None:
    value = "a.com/" + "x" * 487  # 493 characters as typed; 501 with https:// added
    assert len(value) == 493
    assert website_url(value) is None


def test_a_website_of_exactly_500_characters_with_https_is_accepted() -> None:
    value = "a.com/" + "x" * 486  # 492 characters as typed; 500 with https:// added
    url = website_url(value)
    assert url is not None and len(url) == 500
