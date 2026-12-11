# [hydrogen] Unit tests for outbound.domain.activity and activity enums.
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from outbound.domain.activity import (
    AT_RISK_DAYS,
    MAX_PROP_ITEMS,
    MAX_PROP_STR_LEN,
    USER_SIGN_IN_FAILED,
    USER_SIGNED_IN,
    ActivityEvent,
    lifecycle_stage,
    sanitize_attribution,
    sanitize_properties,
)
from outbound.domain.enums import ActivityCategory, ActivityChannel


def test_activity_enums_and_event_constants() -> None:
    assert ActivityCategory.AUTH.value == "auth"
    assert ActivityCategory.ADMIN.value == "admin"
    assert len(ActivityCategory) == 10

    assert ActivityChannel.WEB.value == "web"
    assert ActivityChannel.SYSTEM.value == "system"
    assert len(ActivityChannel) == 6

    assert len(ActivityEvent) == 118
    assert USER_SIGNED_IN == ActivityEvent.USER_SIGNED_IN.value == "user_signed_in"
    assert USER_SIGN_IN_FAILED == ActivityEvent.USER_SIGN_IN_FAILED.value == "user_sign_in_failed"
    assert all(e.value == e.value.lower() and " " not in e.value for e in ActivityEvent)


def test_sanitize_properties_strips_pii_and_preserves_safe_keys() -> None:
    assert sanitize_properties(None) == {}
    assert sanitize_properties({}) == {}

    long_reason = "x" * (MAX_PROP_STR_LEN + 50)
    cleaned = sanitize_properties(
        {
            "Email": "jane@acme.com",
            "user_email": "jane@acme.com",
            "name": "Jane Doe",
            "full_name": "Jane Doe",
            "person_name": "Jane Doe",
            "body": "Secret email body",
            "edited_body": "Edited body",
            "generated_body": "Generated body",
            "subject": "Quick question",
            "password": "hunter2",
            "token": "tok-123",
            "access_token": "tok-abc",
            "secret": "sec-xyz",
            "api_key": "key-xyz",
            "domain": "acme.com",
            "website": "https://acme.com",
            "linkedin_url": "https://linkedin.com/in/jane",
            "address": "123 Main St",
            "postal_address": "123 Main St",
            "phone": "+1-555-0100",
            # Safe allowlisted keys
            "utm_source": "newsletter",
            "utm_medium": "email",
            "utm_campaign": "launch",
            "utm_term": "b2b",
            "utm_content": "cta1",
            "client_name": "Claude",
            "gateway": ActivityChannel.WEB,
            "method": "password",
            "reason": long_reason,
            "mode": "seller",
            "outcome": "replied",
            "kind": "seller",
            "step": 2,
            "tool": "outbound_get_briefing",
            "choice": "approve",
            "has_workspace": True,
            "edited": False,
            "read_only": True,
            "opt_in": True,
            # Non-JSON / bad numeric values
            "bad_obj": object(),
            "bad_float": float("nan"),
            "inf_float": float("inf"),
            "nested": {
                "email": "hidden@acme.com",
                "step": "research",
                "tags": ["a", "b", object()],
            },
        }
    )

    assert cleaned == {
        "utm_source": "newsletter",
        "utm_medium": "email",
        "utm_campaign": "launch",
        "utm_term": "b2b",
        "utm_content": "cta1",
        "client_name": "Claude",
        "gateway": "web",
        "method": "password",
        "reason": "x" * MAX_PROP_STR_LEN,
        "mode": "seller",
        "outcome": "replied",
        "kind": "seller",
        "step": 2,
        "tool": "outbound_get_briefing",
        "choice": "approve",
        "has_workspace": True,
        "edited": False,
        "read_only": True,
        "opt_in": True,
        "nested": {"step": "research", "tags": ["a", "b"]},
    }
    assert type(cleaned["gateway"]) is str


def test_sanitize_properties_caps_collection_sizes_and_depth() -> None:
    many = {f"k{i}": i for i in range(MAX_PROP_ITEMS + 10)}
    cleaned = sanitize_properties(many)
    assert len(cleaned) == MAX_PROP_ITEMS

    deep = {"a": {"b": {"c": {"d": {"e": "too_deep"}}}}}
    assert sanitize_properties(deep) == {"a": {"b": {"c": {}}}}

    long_list = list(range(MAX_PROP_ITEMS + 5))
    assert sanitize_properties({"counts": long_list}) == {"counts": list(range(MAX_PROP_ITEMS))}


def test_sanitize_attribution_extracts_strips_and_truncates() -> None:
    assert sanitize_attribution(None) is None
    assert sanitize_attribution({}) is None
    assert sanitize_attribution({"utm_source": "   ", "evil": "ignored", "count": 5}) is None

    cleaned = sanitize_attribution(
        {
            "utm_source": "  google ",
            "utm_medium": "cpc",
            "utm_campaign": "q4-" + ("a" * 250),
            "utm_term": "",
            "utm_content": "hero",
            "referrer": "https://news.ycombinator.com/",
            "landing_path": "/sign-in",
            "intent": "job",
            "extra_secret": "drop-me",
        }
    )
    assert cleaned == {
        "utm_source": "google",
        "utm_medium": "cpc",
        "utm_campaign": ("q4-" + ("a" * 250))[:MAX_PROP_STR_LEN],
        "utm_content": "hero",
        "referrer": "https://news.ycombinator.com/",
        "landing_path": "/sign-in",
        "intent": "job",
    }


def test_lifecycle_stage_derivation_and_precedence() -> None:
    now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    recent = now - timedelta(days=2)
    boundary = now - timedelta(days=AT_RISK_DAYS)
    stale = now - timedelta(days=AT_RISK_DAYS, seconds=1)

    # Signed up (default)
    assert (
        lifecycle_stage(
            onboarding_completed_at=None,
            runs_started=0,
            drafts_approved=0,
            proof_pages_published=0,
            last_active_at=recent,
            remaining_credits_milli=100_000,
            now=now,
        )
        == "signed_up"
    )

    # Unengaged account with 0 credits is not treated as credit_limited
    assert (
        lifecycle_stage(
            onboarding_completed_at=None,
            runs_started=0,
            drafts_approved=0,
            proof_pages_published=0,
            last_active_at=recent,
            remaining_credits_milli=0,
            now=now,
        )
        == "signed_up"
    )

    # Onboarded
    assert (
        lifecycle_stage(
            onboarding_completed_at=recent,
            runs_started=0,
            drafts_approved=0,
            proof_pages_published=0,
            last_active_at=boundary,
            remaining_credits_milli=100_000,
            now=now,
        )
        == "onboarded"
    )

    # Activated by run, draft, or proof page
    for kw in (
        {"runs_started": 1, "drafts_approved": 0, "proof_pages_published": 0},
        {"runs_started": 0, "drafts_approved": 1, "proof_pages_published": 0},
        {"runs_started": 0, "drafts_approved": 0, "proof_pages_published": 1},
    ):
        assert (
            lifecycle_stage(
                onboarding_completed_at=recent,
                last_active_at=recent,
                remaining_credits_milli=50_000,
                now=now,
                **kw,
            )
            == "activated"
        )

    # Power user
    assert (
        lifecycle_stage(
            onboarding_completed_at=recent,
            runs_started=2,
            drafts_approved=5,
            proof_pages_published=0,
            last_active_at=recent,
            remaining_credits_milli=None,
            now=now,
        )
        == "power_user"
    )
    assert (
        lifecycle_stage(
            onboarding_completed_at=recent,
            runs_started=0,
            drafts_approved=0,
            proof_pages_published=3,
            last_active_at=recent,
            remaining_credits_milli=10_000,
            now=now,
        )
        == "power_user"
    )

    # At risk when inactive > 14 days
    assert (
        lifecycle_stage(
            onboarding_completed_at=stale,
            runs_started=0,
            drafts_approved=0,
            proof_pages_published=0,
            last_active_at=stale,
            remaining_credits_milli=100_000,
            now=now,
        )
        == "at_risk"
    )

    # Credit limited when onboarded/active and remaining credits <= 0
    assert (
        lifecycle_stage(
            onboarding_completed_at=recent,
            runs_started=3,
            drafts_approved=5,
            proof_pages_published=0,
            last_active_at=recent,
            remaining_credits_milli=0,
            now=now,
        )
        == "credit_limited"
    )
    assert (
        lifecycle_stage(
            onboarding_completed_at=None,
            runs_started=1,
            drafts_approved=0,
            proof_pages_published=0,
            last_active_at=recent,
            remaining_credits_milli=-500,
            now=now,
        )
        == "credit_limited"
    )
