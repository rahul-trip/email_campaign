"""Several keys for one vendor, used one at a time from one store per vendor.

The console lets a vendor have any number of live keys. The registry builds one adapter per key
and puts them behind a ``KeyPool``, which looks like a single adapter of that vendor, so the
meter, the ledger and the stages see no difference.

Every pool of a vendor in this process (each lead, each thread, each agent) reads the same
store, ``_stores[vendor]``:

- **One key in use.** Calls keep using the current key while it works; the first call takes the
  first key in slot order.
- **A key that fails is spent.** Refused (401/403), rate limited (429) or out of credit or at
  its limit at the vendor (Tavily's 432/433, raised as ``BudgetExceeded``): the key leaves the
  choice and the same call moves on to the next unspent key, in slot order, so every key is tried
  once. Any other failure (the vendor is down, a bad request) would be the same with every key,
  so it is raised at once and spends nothing.
- **All spent, then all again.** When every key is spent, calls fail at once without asking the
  vendor for ``EXHAUSTED_PAUSE``, so a burst of leads does not hammer it; then the store resets
  and every key is tried again, one by one. A key added, removed or tested in the console resets
  the store at once (``clear_aside``, also run by the worker when the console's stamp moves).

A catch-all resolver that answers later keeps its answer in the account that was asked, so its
ticket remembers the key: ``ResolverKeyPool`` prefixes the reference with a short hash of the key,
which stays right however many keys are added or removed meanwhile.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from outbound.logging import get_logger
from outbound.providers.errors import (
    BudgetExceeded,
    ProviderAuthError,
    ProviderError,
    RateLimited,
)
from outbound.providers.ports import CatchAllResolver, ResolutionResult, ResolutionTicket

log = get_logger(__name__)

# Failures that belong to one key (or its account), so another key may well work.
_KEY_FAILURES = (ProviderAuthError, RateLimited, BudgetExceeded)

# Once every key failed, how long calls fail at once before every key is tried again.
EXHAUSTED_PAUSE = timedelta(minutes=5)


@dataclass
class _VendorKeys:
    """What this process knows of one vendor's keys, by key label (never the key)."""

    current: str | None = None  # the key in use
    spent: dict[str, ProviderError] = field(default_factory=dict)  # failed: out of the choice
    paused_until: datetime | None = None  # every key failed: nothing is asked until then


_stores: dict[str, _VendorKeys] = {}
_lock = threading.Lock()


def clear_aside(vendor: str | None = None) -> None:
    """Start again with every key (for one vendor, or all): a key changed or was tested."""
    with _lock:
        for name in [n for n in _stores if vendor is None or n == vendor]:
            del _stores[name]


def _now() -> datetime:
    return datetime.now(UTC)


def key_label(key: str) -> str:
    """A short, stable name for a key that does not reveal it (for a queued ticket's reference)."""
    return "h" + hashlib.sha256(key.encode()).hexdigest()[:12]


@dataclass
class KeyUse:
    """The console slots a call touched: every key tried (the last answered or failed it) and
    the ones the vendor refused, rate limited or found out of credit."""

    tried: list[int] = field(default_factory=list)
    skipped: list[int] = field(default_factory=list)

    @property
    def used(self) -> int | None:
        return self.tried[-1] if self.tried else None

    @property
    def skipped_text(self) -> str | None:
        return ",".join(str(n) for n in sorted(set(self.skipped))) or None


_used: ContextVar[KeyUse | None] = ContextVar("vendor_key_use", default=None)


@contextmanager
def capture_key() -> Iterator[KeyUse]:
    """Collect which keys a pool tries inside the block, so the meter can say which key a call
    used and which it skipped. A vendor with one key has no pool: the meter knows it."""
    slots = KeyUse()
    token = _used.set(slots)
    try:
        yield slots
    finally:
        _used.reset(token)


class KeyPool:
    """One adapter per key of the same vendor, used as one."""

    def __init__(
        self,
        members: Sequence[Any],
        *,
        labels: Sequence[str] = (),
        slots: Sequence[int] = (),
        now: Callable[[], datetime] = _now,
    ) -> None:
        if not members:
            raise ValueError("a key pool needs at least one key")
        self._members = list(members)
        self._labels = list(labels) or [f"k{n}" for n in range(1, len(self._members) + 1)]
        self._slots = list(slots)
        self._now = now
        self.name: str = self._members[0].name

    def __len__(self) -> int:
        return len(self._members)

    def _order(self) -> list[int]:
        """The keys to try, the one in use first, then the unspent ones in slot order. When every
        key is spent: the last refusal while the pause lasts, then every key again."""
        moment = self._now()
        with _lock:
            store = _stores.setdefault(self.name, _VendorKeys())
            if all(label in store.spent for label in self._labels):
                if store.paused_until is not None and moment < store.paused_until:
                    raise store.spent[self._labels[-1]]
                store.spent.clear()
                store.current, store.paused_until = None, None
                log.info("vendor_keys_reset", vendor=self.name, keys=len(self._labels))
            live = [i for i, label in enumerate(self._labels) if label not in store.spent]
            current = store.current
        return sorted(live, key=lambda i: (self._labels[i] != current, i))

    def _spend(self, index: int, error: ProviderError) -> None:
        with _lock:
            store = _stores.setdefault(self.name, _VendorKeys())
            store.spent[self._labels[index]] = error
            if store.current == self._labels[index]:
                store.current = None
            if all(label in store.spent for label in self._labels):
                store.paused_until = self._now() + EXHAUSTED_PAUSE
        log.warning(
            "vendor_key_skipped",
            vendor=self.name,
            key=index + 1,
            error=type(error).__name__,
            status_code=error.status_code,
        )

    def _try(self, call: Callable[[Any], Any], order: list[int] | None = None) -> tuple[int, Any]:
        failures: list[ProviderError] = []
        for index in order if order is not None else self._order():
            use = _used.get()
            if use is not None and index < len(self._slots):
                use.tried.append(self._slots[index])
            try:
                found = call(self._members[index])
            except _KEY_FAILURES as error:
                failures.append(error)
                if use is not None and index < len(self._slots):
                    use.skipped.append(self._slots[index])
                self._spend(index, error)
                continue
            with _lock:
                _stores.setdefault(self.name, _VendorKeys()).current = self._labels[index]
            return index, found
        if not failures:  # another call spent the rest meanwhile
            return self._try(call)
        raise failures[-1]  # every key tried failed; the others are in the log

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
