"""Stored internal text shaped for a customer, and headlines that are not roles."""

from outbound.domain.job_roles import Wish, is_listing_title, role_match
from outbound.domain.vendor_words import plain_call, plain_note


def test_a_call_shows_no_model_query_syntax_or_code() -> None:
    asked, got = plain_call("anthropic", "complete", 'some-model: "You are"', "9 tokens in, 2 out")
    assert (asked, got) == ("Reading and writing with AI", "")
    asked, _ = plain_call("tavily", "search", '"site:linkedin.com/in Sam Example"', "2 results")
    assert asked == "A search of LinkedIn: Sam Example"
    assert plain_call("orbisearch", "verify", "", "catch_all (mx_x)")[1] == "catch all"


def test_a_checkers_reason_is_short_and_addressed_to_the_person() -> None:
    said = plain_note("The sender has no work like P2's list (P11). It also goes on.")
    assert said == "You have no work like the list. It also goes on."
    long = plain_note("The opening is generic. " + "Name one thing they shipped. " * 12)
    assert long.startswith("The opening is generic. Name one thing they shipped.")
    assert len(long) <= 180 and long.endswith(".")


def test_headlines_and_other_jobs_are_not_matches() -> None:
    assert is_listing_title("Machine learning engineer jobs in Canada")
    assert is_listing_title("Build a AI/ML Engineer resume")
    assert not is_listing_title("Build Engineer")
    wish = Wish(roles=("AI Architect", "AI Engineer"))
    assert role_match("AI Success Manager", wish).strength == 0
