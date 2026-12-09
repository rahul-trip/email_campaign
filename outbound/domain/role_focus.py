"""A corporate seeker's confirmed roles outrank any older description of the work they want.

An About text written before the roles were confirmed can name a different function ("operations
management") from the one the person now wants (Total Rewards). The writer is shown only the
sentences that do not name a function the roles list does not give. No I/O."""

from __future__ import annotations

import re
from collections.abc import Iterable

# Generic functions an old About text tends to say. A sentence naming one is cut when the
# confirmed roles do not name it themselves.
GENERIC_FUNCTIONS = (
    "operations management",
    "process management",
    "operations and process management",
    "business operations",
    "process improvement",
    "project management",
    "general management",
    "business management",
)


def _sentences(text: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p]


def without_conflicting_functions(text: str, roles: Iterable[object]) -> str:
    """``text`` without the sentences that name a generic function the roles do not.

    With no roles the text is returned as it is."""
    wanted = " ".join(str(r) for r in roles if str(r).strip()).casefold()
    if not wanted or not text:
        return text
    kept = [
        s
        for s in _sentences(text)
        if not any(f in s.casefold() and f not in wanted for f in GENERIC_FUNCTIONS)
    ]
    return " ".join(kept)
