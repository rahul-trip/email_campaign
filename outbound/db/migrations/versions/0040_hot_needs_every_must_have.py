"""A lead is hot only when every must-have is met (ADR 0043).

Data only, no schema change. ``domain.qualification.qualify`` now stops a score at 80 while any
must-have is not met or not known, so a company missing a must-have is never hot (a Series C
company scored 86 against "seed to Series B"; 5 of 6 must-haves met plus two buying signals was
87). This brings the leads already scored the old way into line: any lead above 80 whose stored
criteria show a must-have that is not met or not known is set to 80, in ``companies.fit_score``
and in the stored qualification (``research.qualification``: score and reason), so the lead page
and every list agree. Leads with every must-have met, and every score of 80 or below, are
untouched, and ``row_version`` is left alone (nothing here races the engine's own writes).

A one-off data step: the formula itself now lives in code and applies to every new score.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-02
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HOT_ABOVE = 80
NOTE = "not hot until every must-have is met"
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

companies = sa.table(
    "companies",
    sa.column("id", sa.String),
    sa.column("fit_score", sa.Integer),
    sa.column("fit_reason", sa.Text),
    sa.column("research", JSON),
)


def _as_dict(value: Any) -> dict[str, Any] | None:
    """The stored research as a dict: SQLite returns the JSON text, Postgres the object."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, dict) else None


def _unmet(research: dict[str, Any]) -> bool:
    """Whether a stored must-have is not met or not known."""
    qualification = research.get("qualification")
    criteria = qualification.get("criteria") if isinstance(qualification, dict) else None
    return any(
        isinstance(c, dict) and c.get("kind") == "must_have" and c.get("verdict") != "met"
        for c in criteria or []
    )


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(companies.c.id, companies.c.fit_reason, companies.c.research).where(
            companies.c.fit_score > HOT_ABOVE, companies.c.research.is_not(None)
        )
    ).all()
    for company_id, reason, stored in rows:
        research = _as_dict(stored)
        if research is None or not _unmet(research):
            continue
        qualification = research["qualification"]
        qualification["score"] = HOT_ABOVE
        said = str(qualification.get("reason") or "")
        if NOTE not in said:
            qualification["reason"] = f"{said}; {NOTE}" if said else NOTE
        fit_reason = str(reason or "")
        if NOTE not in fit_reason:
            fit_reason = f"{fit_reason}; {NOTE}" if fit_reason else NOTE
        bind.execute(
            sa.update(companies)
            .where(companies.c.id == company_id)
            .values(fit_score=HOT_ABOVE, fit_reason=fit_reason, research=research)
        )


def downgrade() -> None:
    """Nothing to undo: the old scores let leads that miss a must-have pass as hot."""
