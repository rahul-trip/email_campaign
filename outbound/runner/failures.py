"""What a customer may read of an error.

Some errors are worded for a person on purpose (a vendor's limit, a blank sender profile field,
nobody to write to); every other exception is a bug, and its text (an IntegrityError carries its
SQL) is for the log, not for a customer. One rule for a failed run (``outbound/worker.py``) and a
failed lead (``Runner._record_failure``).
"""

from __future__ import annotations

import re
from typing import Any

from outbound.domain.enums import WorkspaceKind
from outbound.domain.errors import ConfigurationError, InvalidInput, UnknownCampaign
from outbound.domain.vendor_words import without_vendors
from outbound.providers.errors import ProviderError
from outbound.stages.base import StageFailure
from outbound.stages.mailboxes import MailboxUnavailable

# The errors the code words for a person. The worker adds its own (``NotConfigured``,
# ``NoCredits``) that live above this layer.
WORDED: tuple[type[Exception], ...] = (
    InvalidInput,
    ConfigurationError,
    UnknownCampaign,
    ProviderError,
    StageFailure,
)
# What a stage may raise besides: the mailbox's own words ("connect one in Settings").
LEAD_WORDED: tuple[type[Exception], ...] = (*WORDED, MailboxUnavailable)

LEAD_LINE = (
    "Something went wrong on our side. We stopped working on this {what}; you can try it again."
)
NEUTRAL_LINE = "Something went wrong on our side. We stopped working on this; you can try it again."


def lead_line(kind: WorkspaceKind | None) -> str:
    """The plain line for a lead (a company, for a job seeker) that an unexpected error stopped."""
    what = "company" if kind is WorkspaceKind.JOB_SEEKER else "lead"
    return LEAD_LINE.format(what=what)


def customer_text(
    error: Exception,
    unexpected: str,
    *,
    worded: tuple[type[Exception], ...] = WORDED,
    bare: tuple[type[Exception], ...] = (),
) -> str:
    """The error's own words when it is worded, else ``unexpected``. A worded error reads
    ``Type: message``, except the ``bare`` types, whose message stands alone."""
    if not isinstance(error, worded):
        return unexpected
    if isinstance(error, bare):
        return str(error)
    return f"{type(error).__name__}: {error}"


def _subclasses(base: type[Exception]) -> set[type[Exception]]:
    found = {base}
    for child in base.__subclasses__():
        found |= _subclasses(child)
    return found


def _worded_names() -> set[str]:
    return {c.__name__ for base in LEAD_WORDED for c in _subclasses(base)}


_RAW = re.compile(r"^([A-Z][A-Za-z0-9_]*(?:Error|Exception)): ")


def customer_error(stored: str | None) -> str | None:
    """A stored failure text, safe to show: no vendor, request or status code.
    Rows written before ``customer_text`` hold
    ``ValueError: ...`` or an IntegrityError with its SQL: a name ending in Error or Exception
    that is not one of the worded types, then ``: ``, is replaced by a plain line. Anything else
    loses only what names a vendor (``domain/vendor_words.py``)."""
    if not stored:
        return stored
    found = _RAW.match(stored)
    if found and found.group(1) not in _worded_names():
        return NEUTRAL_LINE
    return without_vendors(stored)


def readable_event_data(data: dict[str, Any]) -> dict[str, Any]:
    """An event's data with the texts a failure leaves (``error``, and a deferral's ``reason``)
    made safe to show, as ``customer_error`` does for a stored text."""
    out = dict(data)
    for key in ("error", "reason"):
        if isinstance(out.get(key), str):
            out[key] = customer_error(out[key])
    return out
