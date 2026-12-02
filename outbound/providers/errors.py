"""Errors raised by provider adapters and the budget guard.

Stages catch ``ProviderError`` and decide whether to retry, skip or fail the lead.
Messages never contain request URLs, because several vendors take the API key as a
query parameter.
"""

from __future__ import annotations

from datetime import datetime


class ProviderError(Exception):
    """A provider call failed. ``retryable`` is true for 429, 5xx and network errors."""

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        body: str = "",
    ) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable
        # The start of the vendor's error answer, for an adapter that reads a code out of it
        # (Prospeo reports "no match" as HTTP 400). Never in the message and never logged.
        self.body = body


class ProviderAuthError(ProviderError):
    """The vendor rejected our credentials (401 or 403). Never retried: fix the key."""


class ReconnectNeeded(ProviderAuthError):
    """A mailbox's access was revoked or expired for good: the person must connect it again."""


class RateLimited(ProviderError):
    """The vendor answered 429. Retryable; ``retry_after`` is seconds when the vendor says."""

    def __init__(
        self, provider: str, message: str = "rate limited", *, retry_after: float | None = None
    ) -> None:
        super().__init__(provider, message, status_code=429, retryable=True)
        self.retry_after = retry_after


class BudgetExceeded(ProviderError):
    """A call was refused before it was made because it would break a spend cap."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(provider, message, retryable=False)


class VendorLimitReached(BudgetExceeded):
    """The vendor's own account is used up (its plan, credit or pay-as-you-go limit), or the
    platform's monthly cap for that vendor is reached. Not the lead's fault and not a person's to
    decide: the runner waits and tries again until the vendor answers (R-58). ``resets_at``
    is when the limit is known to lift (the platform cap: the next month; a vendor that sent
    ``Retry-After``), so the runner does not wait longer than that."""

    def __init__(self, provider: str, message: str, *, resets_at: datetime | None = None) -> None:
        super().__init__(provider, message)
        self.resets_at = resets_at
