"""The rules behind a job seeker's search report (PDF): which roles come first, whether an email is
ready, what is missing from the profile, what to do this week. Pure code, no I/O and no model:
the same data always makes the same report.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from outbound.domain.places import CITIES, country_of, mentions
from outbound.domain.profile_lists import employer_names, level_words_in

# ---------------------------------------------------------------------------- roles

HOME_COUNTRY_RANKS: Final = (
    "Where you want to be",
    "Remote",
    "Elsewhere in your country",
    "Abroad",
)


@dataclass(frozen=True)
class RoleRow:
    """One open role, already scored for this person."""

    company: str
    domain: str
    title: str
    place: str
    remote: str  # "yes", "no" or "unknown"
    published: str  # ISO date or empty
    url: str
    strength: int  # 3 the same line of work ... 1 a skill; 0 is never listed
    why: str
    team: str = ""


def _places(text: str) -> set[str]:
    return {m.name for m in mentions(text, any_case=True)}


def _countries(names: set[str]) -> set[str]:
    return {c for n in names if (c := country_of(n))}


def place_rank(
    place: str, remote: str, wanted: Sequence[str], *, home_country: str | None = None
) -> int:
    """0 where the person wants to be (their regions or where they live), 1 remote work in their
    country (or with no country named), 2 elsewhere in their country, 3 abroad."""
    here = _places(place)
    named = {n for w in wanted for n in _places(w)}
    cities = {n for n in named if n in CITIES}
    countries = _countries(named)
    home = home_country or (sorted(countries)[0] if countries else None)
    roles_in = _countries(here)
    lowered = place.casefold()
    is_remote = remote == "yes" or "remote" in lowered
    if cities and here & cities:
        return 0
    if not cities and countries and not is_remote and roles_in & countries:
        return 0
    if is_remote and (not roles_in or home is None or home in roles_in):
        return 1
    if home is None:
        return 2
    if not roles_in:
        return 2
    return 2 if home in roles_in else 3


def _day(published: str) -> int:
    digits = re.sub(r"\D", "", published[:10])
    return int(digits) if len(digits) == 8 else 0


def rank_roles(
    roles: Sequence[RoleRow], wanted: Sequence[str], *, home_country: str | None = None
) -> list[RoleRow]:
    """Strongest match first, then the place that suits (see ``place_rank``), then the newest."""

    def key(r: RoleRow) -> tuple[int, int, int, str, str]:
        rank = place_rank(r.place, r.remote, wanted, home_country=home_country)
        return (-r.strength, rank, -_day(r.published), r.company.casefold(), r.title.casefold())

    return sorted(roles, key=key)


# ---------------------------------------------------------------------------- emails

_PEOPLE_TITLE: Final = re.compile(
    r"\b(hr|hrbp|chro|human resources?|people|talent|recruit\w*|total rewards|rewards?"
    r"|compensation|benefits?|payroll|hris|workforce|employee|learning|culture|organi[sz]ation"
    r"|l&d)\b",
    re.IGNORECASE,
)


def is_people_title(title: str | None) -> bool:
    """A title in HR, people or talent work: who a corporate job seeker's note goes to."""
    return bool(title and _PEOPLE_TITLE.search(title))


@dataclass(frozen=True)
class EmailCheck:
    recipient_title: str | None
    corporate: bool  # a corporate-track seeker writes to HR, people and talent
    flagged_reasons: tuple[str, ...] = ()  # what Review already says is wrong, in its words
    proof_taken_down: bool = False
    skips: tuple[str, ...] = ()


@dataclass(frozen=True)
class EmailVerdict:
    ready: bool
    reasons: tuple[str, ...]

    @property
    def badge(self) -> str:
        return "Ready" if self.ready else "Check first"


def email_verdict(check: EmailCheck) -> EmailVerdict:
    """ "Ready" when nothing below applies; else "Check first" with each reason in plain words."""
    reasons: list[str] = []
    if check.corporate and not is_people_title(check.recipient_title):
        who = check.recipient_title or "no title"
        reasons.append(f"It goes to someone whose title is “{who}”, not to HR, people or talent.")
    reasons += [r for r in check.flagged_reasons if r]
    if check.proof_taken_down:
        reasons.append("The proof page it links to was taken down, so that link will not open.")
    reasons += [f"A check was skipped: {s}." for s in check.skips if s]
    unique = tuple(dict.fromkeys(reasons))
    return EmailVerdict(not unique, unique)


# ---------------------------------------------------------------------------- profile


@dataclass(frozen=True)
class Gap:
    what: str
    why: str
    where: str = "Settings, then your profile"


_JOB_TITLE_WORDS: Final = re.compile(
    r"\b(manager|officer|engineer|administrator|specialist|analyst|director|executive"
    r"|associate|consultant|support|assistant|coordinator)\b",
    re.IGNORECASE,
)


def _items(value: Any) -> list[str]:
    if isinstance(value, str):
        return [p.strip() for p in re.split(r"[;\n]", value) if p.strip()]
    if isinstance(value, list | tuple):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def profile_gaps(profile: Mapping[str, Any]) -> list[Gap]:
    """What in the profile will make every note weaker, found by rules."""
    gaps: list[Gap] = []
    roles = _items(profile.get("roles_sought"))
    narrative = str(profile.get("narrative") or "").strip()
    title = str(profile.get("signature_title") or "").strip()
    proof = _items(profile.get("value_propositions")) + _items(profile.get("case_studies"))
    if not roles:
        gaps.append(
            Gap(
                "Say which roles you look for",
                "Without them the search has nothing to match open roles against.",
            )
        )
    if not any(re.search(r"\d", p) for p in proof):
        gaps.append(
            Gap(
                "Add two or three results with numbers",
                "Countries or people covered, hours saved, results of an audit. "
                "Every note is stronger with one real figure.",
            )
        )
    found = level_words_in(" ".join([narrative, title, *_items(profile.get("mission"))]))
    if found:
        gaps.append(
            Gap(
                f"Take “{found[0]}” out of your summary",
                "A level word you once wrote can make a note sound like the wrong seniority.",
            )
        )
    if narrative and roles and not any(r.casefold() in narrative.casefold() for r in roles):
        gaps.append(
            Gap(
                "Name the role you want in your summary",
                f"Your summary does not mention {roles[0]} or any other role you look for.",
            )
        )
    if len(title) > 60:
        gaps.append(
            Gap(
                "Shorten your signature title",
                f"It is {len(title)} characters; a note reads better with a short one.",
            )
        )
    for name in employer_names(dict(profile)):
        if _JOB_TITLE_WORDS.search(name):
            gaps.append(
                Gap(
                    f"Check the employer “{name}”",
                    "It reads like a job title, not a company. Remove it if it is wrong.",
                    "Settings, then your profile, then employers to avoid",
                )
            )
            break
    return gaps


# ---------------------------------------------------------------------------- the week


def week_steps(
    *,
    roles_to_apply: int,
    emails_ready: int,
    emails_to_check: int,
    linkedin_notes: int,
    gaps: int,
) -> list[str]:
    """The next things to do, only those that apply, in the order that pays."""
    steps: list[str] = []
    if gaps:
        steps.append(
            f"Fix {gaps} profile {'item' if gaps == 1 else 'items'} (see Profile check): "
            "it feeds every note."
        )
    if roles_to_apply:
        steps.append(
            f"Apply to the {roles_to_apply} best open "
            f"{'role' if roles_to_apply == 1 else 'roles'} on the next pages."
        )
    if emails_to_check:
        steps.append(
            f"Read the {emails_to_check} {'email' if emails_to_check == 1 else 'emails'} "
            f"marked Check first, and fix or reject {'it' if emails_to_check == 1 else 'them'}."
        )
    if emails_ready:
        steps.append(
            f"Approve and send the {emails_ready} {'email' if emails_ready == 1 else 'emails'}"
            " marked Ready."
        )
    if linkedin_notes:
        steps.append(
            f"Send {min(linkedin_notes, 15)} LinkedIn "
            f"{'note' if min(linkedin_notes, 15) == 1 else 'notes'} today, and mark "
            f"{'it' if min(linkedin_notes, 15) == 1 else 'them'} sent."
        )
    return steps[:5]


# ---------------------------------------------------------------------------- companies

_STATUS_WORDS: Final = {
    "new": "Waiting to be researched",
    "researched": "Being checked against what you want",
    "qualified": "Looking for the right person",
    "disqualified": "Screened out",
    "contacts_found": "Finding an email address",
    "email_ready": "Writing the email",
    "held": "Waiting on a check",
    "copy_ready": "Email waiting for your approval",
    "approved": "Email approved",
    "rejected": "Email rejected",
    "in_sequence": "Email sent",
    "replied": "They replied",
    "completed": "Done",
    "suppressed": "Not contacted (opted out)",
    "failed": "No email found: use LinkedIn",
}


def status_words(status: str, *, has_linkedin: bool = False) -> str:
    text = _STATUS_WORDS.get(status, "In progress")
    if status == "failed" and not has_linkedin:
        return "No email or LinkedIn note yet"
    return text


def initials(name: str) -> str:
    """One letter for a company's mark: the PDF never fetches a logo."""
    for ch in name:
        if ch.isalnum():
            return ch.upper()
    return "?"
