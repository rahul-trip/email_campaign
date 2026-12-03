"""Migration 0043 (ADR 0046): scores stopped at 80 are worked out again."""

from __future__ import annotations

import json

import sqlalchemy as sa
from sqlalchemy import create_engine

from outbound.db import migrate

NOW = "2026-12-01 00:00:00+00:00"


NOTE = "not hot until every must-have is met"


def criteria(*musts: str, signals: int = 0) -> list[dict[str, object]]:
    return [
        *({"kind": "must_have", "weight": 1, "verdict": v} for v in musts),
        *({"kind": "signal", "weight": 1, "verdict": "met"} for _ in range(signals)),
    ]


FIVE_OF_SIX = criteria("met", "met", "met", "met", "met", "not_met", signals=2)
ROWS = [
    # id, fit before, reason before, criteria, fit after, reason after
    ("capped", 80, f"Meets 5 of 6; {NOTE}", FIVE_OF_SIX, 87, "Meets 5 of 6"),
    (
        "not_capped",
        70,
        "Meets 3 of 4",
        criteria("met", "met", "met", "unknown"),
        70,
        "Meets 3 of 4",
    ),
    ("no_criteria", 80, f"Old; {NOTE}", [], 80, "Old"),
]


def test_capped_scores_come_back_and_others_stay(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0042")
    engine = create_engine(fresh_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, slug, join_code, status, sender_profile, "
                    "settings, created_at, updated_at) VALUES ('w1', 'w1', 'w1', 'CODE0001', "
                    "'active', '{}', '{}', :now, :now)"
                ),
                {"now": NOW},
            )
            for cid, fit, reason, answers, _, _ in ROWS:
                connection.execute(
                    sa.text(
                        "INSERT INTO companies (id, workspace_id, domain, source, priority, "
                        "status, legal_entity_type, attempts, manual_fields, row_version, "
                        "fit_score, fit_reason, research, created_at, updated_at) VALUES "
                        "(:id, 'w1', :domain, 'manual', 5, 'qualified', 'unknown', 0, '[]', 1, "
                        ":fit, :reason, :research, :now, :now)"
                    ),
                    {
                        "id": cid, "domain": f"{cid}.com", "fit": fit, "reason": reason,
                        "research": json.dumps(
                            {"qualification": {"score": fit, "reason": reason, "criteria": answers}}
                        ),
                        "now": NOW,
                    },
                )  # fmt: skip
        migrate.upgrade(fresh_url, "0043")
        with engine.connect() as connection:
            found = {
                row[0]: row[1:]
                for row in connection.execute(
                    sa.text("SELECT id, fit_score, fit_reason, research FROM companies")
                )
            }
    finally:
        engine.dispose()
    for cid, _, _, answers, fit, reason in ROWS:
        score, said, stored = found[cid]
        data = json.loads(stored) if isinstance(stored, str) else stored
        assert (score, said) == (fit, reason)
        assert data == {"qualification": {"score": fit, "reason": reason, "criteria": answers}}
