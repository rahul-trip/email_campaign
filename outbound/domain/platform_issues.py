"""Internal platform issues staff should know about, shown on the admin home page.

An issue is a typed, privacy-safe event: what went wrong, which model, which step, never a
prompt, a reply, an email address or a name. Events of one kind for the same model and step are
grouped into one row with a count, so a busy day is one line, not a thousand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class IssueKind(StrEnum):
    REPLY_CUT_OFF = "reply_cut_off"
    REPLY_MISSHAPED = "reply_misshaped"


@dataclass(frozen=True)
class ReplyIssue:
    """One model reply that could not be used and was asked for again."""

    kind: IssueKind
    model: str
    step: str  # the pipeline step or service that asked ("" when unknown)
    max_tokens: int | None
    workspace_id: str | None


@dataclass(frozen=True)
class PlatformIssue:
    id: str
    kind: IssueKind
    model: str
    step: str
    max_tokens: int | None
    workspace_id: str | None  # the latest workspace it happened in
    count: int
    first_at: datetime
    last_at: datetime
    dismissed_at: datetime | None = None


def issue_key(issue: ReplyIssue) -> str:
    return f"{issue.kind}|{issue.model}|{issue.step}"


def issue_words(kind: IssueKind, model: str, step: str, max_tokens: int | None) -> tuple[str, str]:
    """The headline and what to do about it, in plain words."""
    where = f"{model or 'a model'}" + (f" ({step.replace('_', ' ')})" if step else "")
    if kind is IssueKind.REPLY_CUT_OFF:
        limit = f" ({max_tokens:,} tokens)" if max_tokens else ""
        return (
            f"{where} ran out of room{limit} and its reply was cut off. It was asked again, "
            "which doubles the wait.",
            "Raise Max tokens for this model, or choose another model, in Vendors > AI models.",
        )
    return (
        f"{where} gave a reply in the wrong shape. It was asked again, which doubles the wait.",
        "If it keeps happening, choose another model for this step in Vendors > AI models.",
    )
