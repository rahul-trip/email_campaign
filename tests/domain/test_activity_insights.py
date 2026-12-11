"""The Activity page's maths: windows, trend, stickiness, heatmap, retention, time to value."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from outbound.domain import activity_insights as ai

UTC_ZONE = ZoneInfo("UTC")
TOKYO = ZoneInfo("Asia/Tokyo")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)  # a Thursday


def hit(
    user: str, at: datetime, event: str = "x", ws: str | None = "w1", channel: str = "web"
) -> ai.Hit:
    return ai.Hit(at, user, ws, event, channel)


def test_window_is_whole_local_days_and_the_previous_has_the_same_length() -> None:
    prev, start, end = ai.window_bounds(NOW, 7, UTC_ZONE)
    assert start == datetime(2026, 12, 4, tzinfo=UTC) and end == NOW
    assert prev == datetime(2026, 11, 27, tzinfo=UTC)
    assert len(ai.days_between(start, end, UTC_ZONE)) == 7


def test_trend_has_every_day_and_a_rolling_week() -> None:
    days = ai.days_between(datetime(2026, 12, 8, tzinfo=UTC), NOW, UTC_ZONE)
    hits = [
        hit("a", datetime(2026, 12, 8, 9, tzinfo=UTC)),
        hit("b", datetime(2026, 12, 10, 9, tzinfo=UTC)),
        hit("a", datetime(2026, 12, 10, 9, tzinfo=UTC)),
    ]
    rows = ai.trend(days, ai.day_sets(hits, UTC_ZONE))
    assert [(r.day, r.daily, r.weekly) for r in rows] == [
        ("2026-12-08", 1, 1),
        ("2026-12-09", 0, 1),
        ("2026-12-10", 2, 2),
    ]
    assert ai.stickiness_pct(rows) == round(100 * (1 + 0 + 1) / 3)
    assert ai.stickiness_pct([]) == 0
    assert ai.stickiness_pct([ai.TrendDay("d", 0, 0)]) == 0


def test_heatmap_buckets_in_the_zone() -> None:
    at = datetime(2026, 12, 10, 20, 30, tzinfo=UTC)  # Thursday 20:30 UTC = Friday 05:30 Tokyo
    assert ai.heatmap([hit("a", at)], UTC_ZONE)[3][20] == 1
    assert ai.heatmap([hit("a", at)], TOKYO)[4][5] == 1
    assert sum(map(sum, ai.heatmap([], UTC_ZONE))) == 0


def test_adoption_is_a_percent_of_active_people() -> None:
    hits = [hit("a", NOW, "draft_approved"), hit("b", NOW, "other"), hit("a", NOW, "other")]
    assert ai.adoption_pct(hits, frozenset({"draft_approved"})) == 50
    assert ai.adoption_pct([], frozenset({"draft_approved"})) == 0


def test_retention_marks_future_weeks_none() -> None:
    monday = datetime(2026, 12, 7, 10, tzinfo=UTC)
    last_week = monday - timedelta(days=7)
    signups = {"a": last_week, "b": last_week, "c": monday}
    hits = [hit("a", last_week), hit("a", monday), hit("c", monday)]
    cohorts = ai.retention(signups, hits, NOW, UTC_ZONE)
    assert len(cohorts) == 6 and cohorts[-1].week_start == "2026-12-07"
    previous, current = cohorts[-2], cohorts[-1]
    assert previous.users == 2 and previous.weeks == [50, 50, None, None, None, None]
    assert current.users == 1 and current.weeks == [100, None, None, None, None, None]
    assert cohorts[0].users == 0 and cohorts[0].weeks[0] == 0


def test_time_to_value_and_biggest_drop() -> None:
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    people = [
        ai.Signup("a", t0, "w1", t0 + timedelta(seconds=10)),
        ai.Signup("b", t0, "w2", t0),
        ai.Signup("c", t0, None, None),
    ]
    hits = [
        hit("a", t0 + timedelta(seconds=100), "sender_profile_saved", "w1"),
        hit("z", t0 + timedelta(seconds=300), "draft_approved", "w1"),  # a teammate counts
        hit("a", t0 - timedelta(seconds=5), "mailbox_connected", "w1"),  # before sign-up
    ]
    steps = {s.step: s for s in ai.time_to_value(people, hits)}
    assert steps["signed_up"].reached == 3 and steps["signed_up"].median_seconds == 0
    assert steps["workspace"].reached == 2 and steps["workspace"].median_seconds == 5
    assert steps["profile"].reached == 1 and steps["profile"].median_seconds == 100
    assert steps["campaign"].reached == 0 and steps["campaign"].median_seconds is None
    assert steps["mailbox"].pct == 0
    assert steps["first_approval"].median_seconds == 300
    assert ai.biggest_drop(list(steps.values())) == "profile"  # 67 -> 33
    assert ai.biggest_drop([]) is None
    assert [s.pct for s in ai.time_to_value([], [])] == [0] * 6


def test_channels_split_web_from_chat_apps() -> None:
    days = ai.days_between(NOW, NOW, UTC_ZONE)
    hits = [
        hit("a", NOW),
        hit("b", NOW, channel="mcp"),
        hit("c", NOW, channel="api"),
        hit("b", NOW),
    ]
    assert ai.channel_days(days, hits, UTC_ZONE) == [("2026-12-10", 2, 2)]


def test_engaged_helpers() -> None:
    hits = [hit("a", NOW), hit("a", NOW - timedelta(days=1), "draft_approved"), hit("b", NOW)]
    assert ai.active_days(hits, UTC_ZONE) == {"a": 2, "b": 1}
    feats = {"review": frozenset({"draft_approved"}), "chat": frozenset({"mcp_tool_called"})}
    assert ai.top_feature(hits, feats) == "review"
    assert ai.top_feature([hit("b", NOW)], feats) is None
    assert ai.median([1, 3, 2]) == 2 and ai.median([1, 2]) == 1.5 and ai.median([]) is None
