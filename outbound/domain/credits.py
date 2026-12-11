"""AI credits: the one unit a customer sees, plans allow and admins grant.

Since ADR 0045 a customer pays per lead, not per call: ``RESEARCHED_CREDITS`` when a lead's
research is done and ``REACHED_CREDITS`` more when it first gets an email draft or a LinkedIn
message, each part once ever (``lead_charges``). Calls still record what they cost the platform,
but no longer use credits; rows from before keep the credits stamped on them. The rest of this
note describes those per-call credits.

Vendors and the model bill the platform in dollars. The meter keeps that cost on every ledger row
for the platform's own books and turns it into AI credits at the platform's rate
(``credit_value_micro_usd``: how much vendor or model cost one credit stands for), set by a
superadmin. The credits are stamped on the row when the call is made, so a later change of rate
never rewrites what was already used.

A model call is the exception: a superadmin sets each model's charge directly in AI credits per
million input and output tokens (the Language model card in the console), and the call uses
exactly that. A model with no charge set falls back to its dollar price, if one is configured.

Credits are kept in thousandths (milli-credits) so a small model call is not rounded up to a whole
credit; plans and grants are whole credits.
"""

from __future__ import annotations

from collections.abc import Collection
from enum import StrEnum

from outbound.domain.enums import LeadChargePart

MILLI = 1000

# Decision 111: every new person's first workspace gets these, once, expiring a month later.
WELCOME_CREDITS = 500
WELCOME_DAYS = 30
WELCOME_NOTE = "Welcome credits"
WELCOME_ACTION = "welcome_credits_granted"

# The flat price of a lead, in whole AI credits (ADR 0045). A lead pays each part at most once.
RESEARCHED_CREDITS = 4  # research done, whatever it found
REACHED_CREDITS = 6  # its first email draft or LinkedIn message


def lead_price() -> tuple[int, int, int]:
    """(researched, reached part, total) in whole credits, read when called so one change of the
    two constants moves every screen and message (decision 112)."""
    return RESEARCHED_CREDITS, REACHED_CREDITS, RESEARCHED_CREDITS + REACHED_CREDITS


PART_CREDITS: dict[LeadChargePart, int] = {
    LeadChargePart.RESEARCHED: RESEARCHED_CREDITS,
    LeadChargePart.REACHED: REACHED_CREDITS,
}
# Stages after qualification: a lead goes on to them only while the reached part is affordable.
REACHING_STAGES = frozenset({"contacts", "email", "copy"})


def credits_needed(stage: str, charged: Collection[LeadChargePart]) -> int:
    """The milli-credits a lead must have available before ``stage`` may start: the part this
    stage leads to, unless the lead already paid it (then the work is included)."""
    if stage == "research" and LeadChargePart.RESEARCHED not in charged:
        return milli(RESEARCHED_CREDITS)
    if stage in REACHING_STAGES and LeadChargePart.REACHED not in charged:
        return milli(REACHED_CREDITS)
    return 0


class CreditGroup(StrEnum):
    """Where a period's AI credits went, as the Plan page groups them; they add up to Used."""

    REACHED = "reached"  # leads that got an email draft or a LinkedIn message
    RESEARCHED = "researched"  # leads researched but not reached
    PER_CALL = "per_call"  # earlier per-call charges (before ADR 0045)


# One AI credit stands for one US cent of vendor and model cost unless a superadmin changes it.
DEFAULT_CREDIT_VALUE_MICRO_USD = 10_000


def credits_for(cost_micro_usd: int, credit_value_micro_usd: int) -> int:
    """The milli-credits a call of this cost uses, rounded up: a paid call never costs nothing."""
    if cost_micro_usd <= 0:
        return 0
    value = max(1, credit_value_micro_usd)
    return -(-cost_micro_usd * MILLI // value)


def milli(credits: int) -> int:
    """Whole credits in milli-credits."""
    return credits * MILLI


def as_credits(milli_credits: int) -> float:
    """Milli-credits as credits, to one decimal place, for an API response."""
    return round(milli_credits / MILLI, 1)


def llm_credits(
    input_tokens: int, output_tokens: int, per_million_in: float, per_million_out: float
) -> int:
    """The milli-credits a model call uses at a charge per million tokens, rounded up."""
    exact = (input_tokens * per_million_in + output_tokens * per_million_out) * MILLI / 1_000_000
    whole = int(exact)
    return whole + (exact > whole)
