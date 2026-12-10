"""Two more outcomes, for sellers: a meeting booked, and not now.

``lead_outcomes.outcome`` held a job seeker's four values; a seller records replied, meeting,
not_now or no, so the CHECK lists six.

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_lead_outcomes_lead_outcome"


def _set(values: str) -> None:
    with op.batch_alter_table("lead_outcomes") as batch:
        batch.drop_constraint(op.f(NAME), type_="check")
        batch.create_check_constraint(op.f(NAME), sa.text(f"outcome IN ({values})"))


def upgrade() -> None:
    _set("'replied', 'interview', 'not_here', 'no', 'meeting', 'not_now'")


def downgrade() -> None:
    # The nearest old value: a booked meeting is an interview, a "not now" a no.
    op.execute("UPDATE lead_outcomes SET outcome = 'interview' WHERE outcome = 'meeting'")
    op.execute("UPDATE lead_outcomes SET outcome = 'no' WHERE outcome = 'not_now'")
    _set("'replied', 'interview', 'not_here', 'no'")
