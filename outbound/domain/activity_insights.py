"""The staff Activity page's figures, as pure maths over a window's activity rows.

No I/O. The service reads the rows (people only, staff already left out) and hands them here.
Days, weekdays and hours are in the staff member's time zone.
"""

from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Final

COHORTS: Final[int] = 6
COHORT_WEEKS: Final[int] = 6
WEEK_DAYS: Final[int] = 7

# The events that reach each step of "time to first value".
STEP_EVENTS: Final[dict[str, frozenset[str]]] = {
    "profile": frozenset({"sender_profile_saved", "seeker_preferences_saved", "profile_drafted"}),
    "campaign": frozenset({"campaign_created", "candidate_source_added"}),
    "mailbox": frozenset({"mailbox_connected"}),
    "first_approval": frozenset({"draft_approved"}),
}
STEPS: Final[tuple[tuple[str, str], ...]] = (
    ("signed_up", "Sign-up"),
    ("workspace", "Workspace"),
    ("profile", "Profile"),
    ("campaign", "Campaign"),
    ("mailbox", "Mailbox"),
    ("first_approval", "First draft approved"),
)


@dataclass(frozen=True)
class Hit:
    """One activity row, reduced to what the maths needs."""

    at: datetime
    user_id: str
    workspace_id: str | None
    event: str
    channel: str


@dataclass(frozen=True)
class TrendDay:
    day: str
    daily: int
    weekly: int


@dataclass(frozen=True)
class Cohort:
    week_start: str
    users: int
    weeks: list[int | None]


@dataclass(frozen=True)
class Signup:
    """A person who signed up, with their first workspace (None when they have none)."""

    user_id: str
    created_at: datetime
    workspace_id: str | None
    joined_at: datetime | None


@dataclass(frozen=True)
class StepResult:
    step: str
    label: str
    reached: int
    pct: int
    median_seconds: int | None


def aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def local(moment: datetime, zone: tzinfo) -> datetime:
    return aware(moment).astimezone(zone)


def pct(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole > 0 else 0


def median(values: Sequence[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    return float(ordered[mid]) if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def window_bounds(now: datetime, days: int, zone: tzinfo) -> tuple[datetime, datetime, datetime]:
    """(previous start, start, end) in UTC. The window is ``days`` whole local days ending with
    today (and ending now); the previous window is the ``days`` days before it."""
    today = local(now, zone).date()
    first = today - timedelta(days=days - 1)
    start = datetime(first.year, first.month, first.day, tzinfo=zone).astimezone(UTC)
    before = first - timedelta(days=days)
    prev = datetime(before.year, before.month, before.day, tzinfo=zone).astimezone(UTC)
    return prev, start, aware(now)


def days_between(start: datetime, end: datetime, zone: tzinfo) -> list[date]:
    """Every local day from ``start``'s day to the day of ``end`` (inclusive)."""
    first, last = local(start, zone).date(), local(end, zone).date()
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def in_window(hits: Iterable[Hit], start: datetime, end: datetime) -> list[Hit]:
    a, b = aware(start), aware(end)
    return [h for h in hits if a <= aware(h.at) < b]


def day_sets(hits: Iterable[Hit], zone: tzinfo) -> dict[date, set[str]]:
    out: dict[date, set[str]] = defaultdict(set)
    for h in hits:
        out[local(h.at, zone).date()].add(h.user_id)
    return out


def trend(days: Sequence[date], sets: Mapping[date, set[str]]) -> list[TrendDay]:
    """For each day: people that day (daily) and people in the 7 days ending that day (weekly)."""
    out: list[TrendDay] = []
    for day in days:
        week: set[str] = set()
        for back in range(WEEK_DAYS):
            week |= sets.get(day - timedelta(days=back), set())
        out.append(TrendDay(day.isoformat(), len(sets.get(day, set())), len(week)))
    return out


def stickiness_pct(rows: Sequence[TrendDay]) -> int:
    """The mean of daily / weekly over the days that have anyone active in the week."""
    ratios = [r.daily / r.weekly for r in rows if r.weekly > 0]
    return round(100 * sum(ratios) / len(ratios)) if ratios else 0


def heatmap(hits: Iterable[Hit], zone: tzinfo) -> list[list[int]]:
    """Event counts: 7 rows (Monday first) of 24 hours."""
    grid = [[0] * 24 for _ in range(7)]
    for h in hits:
        moment = local(h.at, zone)
        grid[moment.weekday()][moment.hour] += 1
    return grid


def people_of(hits: Iterable[Hit]) -> set[str]:
    return {h.user_id for h in hits}


def adoption_pct(hits: Sequence[Hit], events: frozenset[str]) -> int:
    """Of the people active, the percent who did any of ``events``."""
    return pct(len({h.user_id for h in hits if h.event in events}), len(people_of(hits)))


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def retention(
    signups: Mapping[str, datetime], hits: Iterable[Hit], now: datetime, zone: tzinfo
) -> list[Cohort]:
    """The last six weekly sign-up cohorts, oldest first. ``weeks[i]`` is the percent of the
    cohort active in its i-th week (0 is the sign-up week); None for a week not yet started."""
    today = local(now, zone).date()
    this_week = week_start(today)
    active: dict[str, set[date]] = defaultdict(set)
    for h in hits:
        active[h.user_id].add(local(h.at, zone).date())
    cohorts: list[Cohort] = []
    for back in range(COHORTS - 1, -1, -1):
        begins = this_week - timedelta(weeks=back)
        members = [
            u
            for u, created in signups.items()
            if begins <= local(created, zone).date() < begins + timedelta(days=WEEK_DAYS)
        ]
        weeks: list[int | None] = []
        for i in range(COHORT_WEEKS):
            first = begins + timedelta(weeks=i)
            if first > today:
                weeks.append(None)
                continue
            span = {first + timedelta(days=d) for d in range(WEEK_DAYS)}
            here = sum(1 for u in members if active.get(u, set()) & span)
            weeks.append(pct(here, len(members)))
        cohorts.append(Cohort(begins.isoformat(), len(members), weeks))
    return cohorts


def time_to_value(signups: Sequence[Signup], hits: Iterable[Hit]) -> list[StepResult]:
    """How far the people who signed up got, and how long it took them (from their sign-up).
    Events count from anyone in the person's first workspace, once the person had signed up."""
    by_workspace: dict[str, list[Hit]] = defaultdict(list)
    for h in hits:
        if h.workspace_id is not None:
            by_workspace[h.workspace_id].append(h)
    base = len(signups)
    times: dict[str, list[float]] = {key: [] for key, _ in STEPS}
    times["signed_up"] = [0.0] * base
    for s in signups:
        if s.workspace_id is None or s.joined_at is None:
            continue
        born = aware(s.created_at)
        times["workspace"].append(max(0.0, (aware(s.joined_at) - born).total_seconds()))
        here = by_workspace.get(s.workspace_id, [])
        for key, events in STEP_EVENTS.items():
            firsts = [aware(h.at) for h in here if h.event in events and aware(h.at) >= born]
            if firsts:
                times[key].append((min(firsts) - born).total_seconds())
    out: list[StepResult] = []
    for key, label in STEPS:
        mid = median(times[key])
        out.append(
            StepResult(key, label, len(times[key]), pct(len(times[key]), base),
                       round(mid) if mid is not None else None)
        )  # fmt: skip
    return out


def biggest_drop(steps: Sequence[StepResult]) -> str | None:
    """The step with the largest fall in percent from the step before it (None when none fall)."""
    best: tuple[int, str] | None = None
    for before, step in itertools.pairwise(steps):
        fall = before.pct - step.pct
        if fall > 0 and (best is None or fall > best[0]):
            best = (fall, step.step)
    return best[1] if best else None


def channel_days(
    days: Sequence[date], hits: Iterable[Hit], zone: tzinfo
) -> list[tuple[str, int, int]]:
    """(day, web people, chat-app people) for each day. Anything not ``web`` is a chat app."""
    web: dict[date, set[str]] = defaultdict(set)
    other: dict[date, set[str]] = defaultdict(set)
    for h in hits:
        day = local(h.at, zone).date()
        (web if h.channel == "web" else other)[day].add(h.user_id)
    return [(d.isoformat(), len(web.get(d, set())), len(other.get(d, set()))) for d in days]


def active_days(hits: Iterable[Hit], zone: tzinfo) -> dict[str, int]:
    seen: dict[str, set[date]] = defaultdict(set)
    for h in hits:
        seen[h.user_id].add(local(h.at, zone).date())
    return {u: len(d) for u, d in seen.items()}


def top_feature(hits: Iterable[Hit], features: Mapping[str, frozenset[str]]) -> str | None:
    """The feature key a person used most (ties go to the first listed); None when none."""
    counts: Counter[str] = Counter()
    for h in hits:
        for key, events in features.items():
            if h.event in events:
                counts[key] += 1
    if not counts:
        return None
    best = max(counts.values())
    return next(key for key in features if counts.get(key, 0) == best)
