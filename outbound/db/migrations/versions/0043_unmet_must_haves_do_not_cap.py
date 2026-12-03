"""An unmet must-have no longer stops the fit score at 80 (ADR 0046).

Data only, no schema change. A lead whose score was stopped at 80 says so in its reason ("not hot
until every must-have is met"). Its score is worked out again from its stored criteria, with the
formula ``domain.qualification.qualify`` uses (must-haves up to 80 by weight, an unknown one
counting half; 10 for each signal met, up to 20), and the phrase is removed, both in ``companies``
and in the stored qualification. Scores only go up, and leads without that phrase are untouched.
``row_version`` is left alone.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-03
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTE = "not hot until every must-have is met"
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

companies = sa.table(
    "companies",
    sa.column("id", sa.String),
    sa.column("fit_score", sa.Integer),
    sa.column("fit_reason", sa.Text),
    sa.column("research", JSON),
)


def _score(criteria: list[Any]) -> int | None:
    """The score the stored answers give; None when there is nothing to work it out from."""
    found = [c for c in criteria if isinstance(c, dict)]
    musts = [c for c in found if c.get("kind") == "must_have"]
    total = sum(int(c.get("weight") or 1) for c in musts)
    if not total:
        return None

    def points(verdict: str) -> int:
        return sum(int(c.get("weight") or 1) for c in musts if c.get("verdict") == verdict)

    signals = sum(1 for c in found if c.get("kind") == "signal" and c.get("verdict") == "met")
    base = int(80 * (points("met") + points("unknown") / 2) / total + 0.5)
    return min(100, base + min(20, 10 * signals))


def _without_note(reason: Any) -> str:
    return str(reason or "").replace(f"; {NOTE}", "").replace(NOTE, "")


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(
            companies.c.id, companies.c.fit_score, companies.c.fit_reason, companies.c.research
        ).where(companies.c.fit_reason.contains(NOTE))
    ).all()
    for company_id, score, reason, stored in rows:
        values: dict[str, Any] = {"fit_reason": _without_note(reason)}
        research = json.loads(stored) if isinstance(stored, str) else stored
        qualification = research.get("qualification") if isinstance(research, dict) else None
        if isinstance(qualification, dict):
            again = _score(qualification.get("criteria") or [])
            if again is not None and score is not None and again > score:
                values["fit_score"] = qualification["score"] = again
            qualification["reason"] = _without_note(qualification.get("reason"))
            values["research"] = research
        bind.execute(sa.update(companies).where(companies.c.id == company_id).values(**values))


def downgrade() -> None:
    """Nothing to undo: the scores are what the stored answers give."""
