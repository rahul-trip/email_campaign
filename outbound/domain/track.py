"""A job seeker's track (engineering or corporate) and role family, as kept in the sender
profile JSON (no I/O).

The server works both out on every save, from the roles the person looks for, else their headline
and their latest jobs on the résumé. Job titles decide, never skills: an engineer who lists
Workday or SAP stays an engineer. Anything unclear is engineering. Staff correct a wrong one by
editing the JSON: set ``track`` and ``family`` and ``track_locked: true``, and the server leaves
them alone.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from outbound.domain.enums import Track
from outbound.domain.resume_glance import held_roles
from outbound.domain.role_families import families_of

TRACK_KEY = "track"
FAMILY_KEY = "family"
LOCKED_KEY = "track_locked"
TRACK_KEYS = frozenset({TRACK_KEY, FAMILY_KEY, LOCKED_KEY})  # ours: never shown or accepted

_ENGINEERING_NOUNS = re.compile(
    r"\b(?:engineer\w*|developer|programmer|architect|scientist|devops|sre|sdet|cto)\b", re.I
)


def track_of(profile: Mapping[str, Any]) -> Track:
    """The stored track; engineering when none is stored (a seller, an older profile)."""
    return Track.CORPORATE if profile.get(TRACK_KEY) == Track.CORPORATE else Track.ENGINEERING


def public_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    """The profile without the keys the server keeps for itself."""
    return {k: v for k, v in profile.items() if k not in TRACK_KEYS}


def _judge(titles: Sequence[str]) -> tuple[Track, str] | None:
    """(track, family) the titles show, or None when they show neither. A tie is engineering."""
    corporate: Counter[str] = Counter()
    engineering: list[str] = []
    corporate_titles = engineering_titles = 0
    for title in titles:
        if found := families_of(title, Track.CORPORATE):
            corporate_titles += 1
            corporate.update(found)
        elif families := families_of(title):
            engineering_titles += 1
            engineering += families
        elif _ENGINEERING_NOUNS.search(title):
            engineering_titles += 1
    if corporate_titles > engineering_titles:
        return Track.CORPORATE, corporate.most_common(1)[0][0]  # ties: first seen
    if engineering_titles:
        return Track.ENGINEERING, engineering[0] if engineering else ""
    return None


def assign_track(
    profile: Mapping[str, Any], resume: str | None = None, year: int | None = None
) -> tuple[Track, str]:
    """(track, family) for a profile: the staff's if locked; else judged from the roles sought,
    then the headline and the latest jobs, then every job; else engineering."""
    if profile.get(LOCKED_KEY):
        return track_of(profile), str(profile.get(FAMILY_KEY) or "")
    roles = profile.get("roles_sought")
    sought = [str(r) for r in roles] if isinstance(roles, list) else []
    held = held_roles(resume, year or date.today().year, Track.CORPORATE)
    latest = [j.title for j in held if j.end >= held[0].end - 1]
    headline = str(profile.get("signature_title") or "")
    for titles in (sought, [t for t in (headline, *latest) if t], [j.title for j in held]):
        if judged := _judge(titles):
            return judged
    return Track.ENGINEERING, ""


def with_track(
    profile: Mapping[str, Any], resume: str | None = None, year: int | None = None
) -> dict[str, Any]:
    """The profile with ``track`` and ``family`` set; unchanged when staff locked them."""
    if profile.get(LOCKED_KEY):
        return dict(profile)
    track, family = assign_track(profile, resume, year)
    return {**profile, TRACK_KEY: track.value, FAMILY_KEY: family}
