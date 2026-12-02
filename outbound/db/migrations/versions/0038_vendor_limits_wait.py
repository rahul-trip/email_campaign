"""Leads stopped by a vendor's own limit wait instead; tries never pass the limit (R-58).

Data only, no schema change. Until now a vendor's plan, credit or pay-as-you-go limit (and the
platform's monthly cap for a vendor) failed a lead like a broken step: each try counted, and
after five the lead sat in "needs a decision" though nothing was wrong with it. The engine now
waits and tries again without counting (``VendorLimitReached``). This brings the leads already
stopped that way into the same state: tries back to 0 and due now, so the worker picks them up
by itself; while the vendor is still out, the next failure sets a wait that grows to a day.

It also clamps ``attempts`` to what each failure kind allows (5 for a broken step, 3 for
"nobody to write to") and sets it to 0 on leads that are not failed: the count used to keep
growing across stages and a person's retries (9 and 10 of 5 were seen).

A one-off data step, rather than code that recognises old messages forever: the runner now tells
these failures apart by their error type, and only rows written before that carry the text.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The messages a vendor-limit stop left in ``last_error`` before this change.
    op.execute(
        "UPDATE companies SET attempts = 0, next_action_at = CURRENT_TIMESTAMP "
        "WHERE status = 'failed' AND ("
        "last_error LIKE '%vendor plan or pay-as-you-go limit reached%' "
        "OR last_error LIKE '%plan or credit limit is reached%' "
        "OR last_error LIKE '%account is out of credits%' "
        "OR last_error LIKE '%quota is out of credits%' "
        "OR last_error LIKE '%the platform''s monthly limit for%')"
    )
    op.execute(
        "UPDATE companies SET attempts = 5 WHERE status = 'failed' AND attempts > 5 "
        "AND (failure_kind = 'error' OR failure_kind IS NULL)"
    )
    op.execute(
        "UPDATE companies SET attempts = 3 WHERE status = 'failed' AND attempts > 3 "
        "AND failure_kind IN ('no_person', 'no_email')"
    )
    op.execute("UPDATE companies SET attempts = 0 WHERE status <> 'failed' AND attempts <> 0")


def downgrade() -> None:
    """Nothing to undo: the old counts were wrong, and a lead set waiting simply tries again."""
