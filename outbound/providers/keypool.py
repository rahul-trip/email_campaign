"""Several keys for one vendor: each call uses one at random, and a bad key is skipped.

The console lets a vendor have any number of live keys. The registry builds one adapter per key
and puts them behind a ``KeyPool``, which looks like a single adapter of that vendor, so the
meter, the ledger and the stages see no difference.

For each call up to ``TRIES_PER_CALL`` keys are tried, picked at random. A key that is refused
(401/403), rate limited (429) or out of credit at the vendor (Tavily's 432/433, raised as
``BudgetExceeded``) is passed over for the next; any other failure (the vendor is down, a bad
request) would be the same with every key, so it is raised at once. When every key tried failed
the caller sees the error and the backup vendor takes over; the next call tries other keys. The
cap keeps a pool of many dead keys from holding one lead for minutes (a rate-limited try can
wait out the vendor's ``Retry-After``).

A catch-all resolver that answers later keeps its answer in the account that was asked, so its
ticket remembers the key: ``ResolverKeyPool`` prefixes the reference with a short hash of the key,
which stays right however many keys are added or removed meanwhile.
"""

from __future__ import annotations

import hashlib
import random
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from outbound.logging import get_logger
from outbound.providers.errors import (
    BudgetExceeded,
    ProviderAuthError,
    ProviderError,
    RateLimited,
    VendorLimitReached,
)
from outbound.providers.ports import CatchAllResolver, ResolutionResult, ResolutionTicket

log = get_logger(__name__)

# Failures that belong to one key (or its account), so another key may well work.
_KEY_FAILURES = (ProviderAuthError, RateLimited, BudgetExceeded)

# How many of a vendor's keys one call may try before it gives up and the backup vendor is asked.
TRIES_PER_CALL = 5


# A key that failed is set aside for a while, so later calls pick among the others and do not
# try it again and again: a cap until its window resets (an hour when it does not say), a refused
# key or one out of credit for an hour, a rate-limited one for its Retry-After (a minute at most).
# Kept in memory per process, by vendor and a hash of the key (pools are rebuilt with the
# services); a key added, replaced or tested in the console clears it (``clear_aside``).
SET_ASIDE = timedelta(hours=1)
RATE_LIMIT_ASIDE = timedelta(minutes=1)


@dataclass
class _Aside:
    until: datetime
    state: str  # what was wrong, so the warning is logged once per key per state
    error: ProviderError


_aside: dict[tuple[str, str], _Aside] = {}
_aside_lock = threading.Lock()


def clear_aside(vendor: str | None = None) -> None:
    """Forget which keys are set aside (for one vendor, or all): a key changed or was tested."""
    with _aside_lock:
        for slot in [s for s in _aside if vendor is None or s[0] == vendor]:
            del _aside[slot]


def _now() -> datetime:
    return datetime.now(UTC)


def key_label(key: str) -> str:
    """A short, stable name for a key that does not reveal it (for a queued ticket's reference)."""
    return "h" + hashlib.sha256(key.encode()).hexdigest()[:12]


class KeyPool:
    """One adapter per key of the same vendor, used as one."""

    def __init__(
        self,
        members: Sequence[Any],
        *,
        labels: Sequence[str] = (),
        shuffle: Callable[[list[int]], None] = random.shuffle,
        now: Callable[[], datetime] = _now,
    ) -> None:
        if not members:
            raise ValueError("a key pool needs at least one key")
        self._members = list(members)
        self._labels = list(labels) or [f"k{n}" for n in range(1, len(self._members) + 1)]
        self._shuffle = shuffle
        self._now = now
        self.name: str = self._members[0].name

    def __len__(self) -> int:
        return len(self._members)

    def _order(self) -> list[int]:
        order = list(range(len(self._members)))
        self._shuffle(order)
        return order

    def _slot(self, index: int) -> tuple[str, str]:
        return (self.name, self._labels[index])

    def _usable(self, order: list[int]) -> list[int]:
        """The keys not set aside; when every one is, the latest error is raised as before."""
        moment = self._now()
        with _aside_lock:
            entries = [_aside.get(self._slot(i)) for i in range(len(self._members))]
        live = [i for i in range(len(self._members)) if not (e := entries[i]) or e.until <= moment]
        if not live:
            latest = max((e for e in entries if e), key=lambda e: e.until)
            raise latest.error
        return [i for i in order if i in live][:TRIES_PER_CALL]

    def _set_aside(self, index: int, error: ProviderError) -> bool:
        """Set the key aside; whether to warn (not aside already for the same reason)."""
        moment = self._now()
        if isinstance(error, VendorLimitReached):
            state, until = "limit", error.resets_at or moment + SET_ASIDE
        elif isinstance(error, RateLimited):
            wait = timedelta(seconds=error.retry_after or 60)
            state, until = "rate_limited", moment + min(wait, RATE_LIMIT_ASIDE)
        elif isinstance(error, ProviderAuthError):
            state, until = "refused", moment + SET_ASIDE
        else:
            state, until = "no_credit", moment + SET_ASIDE
        with _aside_lock:
            before = _aside.get(self._slot(index))
            _aside[self._slot(index)] = _Aside(until, state, error)
        return before is None or before.state != state

    def _try(self, call: Callable[[Any], Any], order: list[int] | None = None) -> tuple[int, Any]:
        failures: list[ProviderError] = []
        for index in order if order is not None else self._usable(self._order()):
            try:
                return index, call(self._members[index])
            except _KEY_FAILURES as error:
                failures.append(error)
                (log.warning if self._set_aside(index, error) else log.debug)(
                    "vendor_key_skipped",
                    vendor=self.name,
                    key=index + 1,
                    error=type(error).__name__,
                    status_code=error.status_code,
                )
        raise failures[-1]  # every key failed; the others are in the log

    def __getattr__(self, attribute: str) -> Any:
        first = getattr(self._members[0], attribute)
        if not callable(first):
            return first

        def call(*args: Any, **kwargs: Any) -> Any:
            return self._try(lambda m: getattr(m, attribute)(*args, **kwargs))[1]

        return call


class ResolverKeyPool(KeyPool):
    """A catch-all resolver with several keys: a queued ticket is polled with the key that
    queued it."""

    def submit(self, email: str) -> ResolutionTicket:
        index, found = self._try(lambda m: m.submit(email))
        ticket = cast(ResolutionTicket, found)
        if ticket.result is not None:
            return ticket
        return ticket.model_copy(update={"ref": f"{self._labels[index]}:{ticket.ref}"})

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        index, ref = 0, ticket.ref
        head, sep, rest = ticket.ref.partition(":")
        if sep and head in self._labels:
            index, ref = self._labels.index(head), rest
        elif sep and head[:1] == "k" and head[1:].isdigit():  # queued under a key's position
            index, ref = int(head[1:]) - 1, rest
        # A ticket whose key was removed (or queued before pools existed) uses the first key.
        member: CatchAllResolver = self._members[index if index < len(self._members) else 0]
        return member.poll(ticket.model_copy(update={"ref": ref}))
