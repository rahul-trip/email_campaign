"""Discovery on the corporate track: avoided employers, sources, searches, board titles, and
the wording checks. Synthetic data only."""

from __future__ import annotations

from datetime import UTC, datetime

from outbound.api.mcp.present import outcome
from outbound.domain.brief import Brief
from outbound.domain.copy_lint import peer_ask_problem
from outbound.domain.discovery import (
    ARTICLES,
    HIRING_BOARDS,
    HN_HIRING,
    SOURCE_ORDER,
    TECHEU,
    YC,
    plan_sources,
    required_regional,
)
from outbound.domain.enums import Track, WorkspaceKind
from outbound.domain.sender_claims import claim_issues
from outbound.providers.adapters.hiring_boards import _wanted
from outbound.services.discovery import Avoided

SEEKER = WorkspaceKind.JOB_SEEKER
INDIA = Brief.from_json({"regions": ["India", "Germany"]})


def test_ticked_companies_are_avoided_by_website_name_or_group() -> None:
    avoided = Avoided.from_profile(
        {
            "avoid_companies": [
                {"name": "Walmart", "domain": "walmart.com", "avoid": True},
                {"name": "Initech Private Limited", "domain": "", "avoid": True},
                {"name": "Hooli", "domain": "hooli.example", "avoid": False},
            ]
        }
    )
    assert avoided.has("Anything", "careers.walmart.com")
    assert avoided.has("Initech Pvt Ltd", None)
    assert avoided.has("Walmart Global Tech India", None)
    assert not avoided.has("Hooli", "hooli.example")
    assert not Avoided.from_profile({}).has("Walmart", "walmart.com")


def test_start_up_sources_are_left_out_only_for_corporate() -> None:
    brief = Brief.from_json({"regions": ["Germany"], "company_type": "any"})
    engineer = plan_sources(brief, available=SOURCE_ORDER, kind=SEEKER)
    assert {YC, TECHEU, HN_HIRING} <= set(engineer)
    corporate = plan_sources(brief, available=SOURCE_ORDER, kind=SEEKER, track=Track.CORPORATE)
    assert not {YC, TECHEU, HN_HIRING} & set(corporate)
    assert {HIRING_BOARDS, ARTICLES} <= set(corporate)


def test_a_corporate_seeker_who_chose_start_ups_gets_the_start_up_lists() -> None:
    brief = Brief.from_json({"regions": ["Germany"], "company_type": "startup"})
    corporate = plan_sources(brief, available=SOURCE_ORDER, kind=SEEKER, track=Track.CORPORATE)
    assert {YC, TECHEU} <= set(corporate)
    assert HN_HIRING not in corporate


def test_the_required_searches_follow_the_track() -> None:
    assert any("software engineers" in q for q in required_regional(INDIA, []))
    corporate = required_regional(INDIA, [], Track.CORPORATE)
    assert corporate and not any("engineer" in q or "startup" in q.lower() for q in corporate)
    assert required_regional(INDIA, corporate, Track.CORPORATE) == []


def test_board_titles_follow_the_track() -> None:
    assert _wanted("Backend Engineer", ())
    assert not _wanted("Total Rewards Manager", ())
    assert _wanted("Total Rewards Manager", (), Track.CORPORATE)
    assert not _wanted("Backend Engineer", (), Track.CORPORATE)


def test_the_peer_wording_does_not_call_a_corporate_reader_an_engineer() -> None:
    assert "engineer" in str(peer_ask_problem("Are you hiring?"))
    assert "engineer" not in str(peer_ask_problem("Are you hiring?", Track.CORPORATE))


def test_a_nationality_before_a_corporate_noun_is_a_claim_on_that_track() -> None:
    said = "I write as an Indian manager."
    assert claim_issues(said, {"track": "corporate"})
    assert claim_issues("I write as an Indian engineer.", {})


def test_a_held_corporate_lead_with_a_message_reads_as_ready() -> None:
    row = {"status": "held", "bucket": "ready", "hold_reason": "catch_all_unverified"}
    said = outcome(row, now=datetime(2026, 1, 1, tzinfo=UTC))
    assert said["state"] == "LinkedIn message ready"
