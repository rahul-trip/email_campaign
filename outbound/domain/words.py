"""One text, two voices. A job seeker's workspace reads a company, a note and a job search where a
seller's reads a lead, an email and a campaign (phase 6j).

``say`` is the whole mechanism: both texts sit side by side at the place that writes the
sentence, and the workspace's kind picks one. A seller's text is never touched. No code parses a
finished sentence, so no word is replaced after the fact.
"""

from __future__ import annotations

from outbound.domain.enums import WorkspaceKind


def seeker(kind: WorkspaceKind | None) -> bool:
    return kind is WorkspaceKind.JOB_SEEKER


def say(kind: WorkspaceKind | None, seller_text: str, seeker_text: str) -> str:
    """``seeker_text`` for a job seeker's workspace, else ``seller_text`` (also for no kind)."""
    return seeker_text if kind is WorkspaceKind.JOB_SEEKER else seller_text


# A hold's name as a person reads it. Only two differ for a job seeker.
_HOLD_SEEKER = {
    "catch_all_unverified": "address on a server that accepts every address, not proven",
    "catch_all_resolving": "checking an address on a server that accepts every address",
}


def hold_words(reason: str, kind: WorkspaceKind | None) -> str:
    """A hold reason's value (``catch_all_resolving``) as plain words."""
    if kind is WorkspaceKind.JOB_SEEKER and reason in _HOLD_SEEKER:
        return _HOLD_SEEKER[reason]
    return reason.replace("_", " ")
