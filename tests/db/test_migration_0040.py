"""Migration 0040 (ADR 0043): a lead above 80 that misses a must-have is set to 80."""

from __future__ import annotations

import json

import sqlalchemy as sa
from sqlalchemy import create_engine

from outbound.db import migrate

NOW = "2026-12-01 00:00:00+00:00"


def research(*verdicts: str, score: int) -> str:
    return json.dumps(
        {
            "summary": "x",
            "qualification": {
                "score": score,
                "reason": "Meets some must-haves",
                "ruled_out": False,
                "criteria": [
                    {"id": f"M{n}", "kind": "must_have", "verdict": v}
                    for n, v in enumerate(verdicts, 1)
                ]
                + [{"id": "S1", "kind": "signal", "verdict": "met"}],
            },
        }
    )


ROWS = [
    # id, fit, research
    ("hot_missing", 87, research("met", "met", "not_met", score=87)),
    ("hot_unknown", 93, research("met", "unknown", score=93)),
    ("hot_all_met", 95, research("met", "met", score=95)),
    ("cold_missing", 70, research("met", "not_met", score=70)),
    ("edge", 80, research("met", "unknown", score=80)),
    ("no_research", 90, None),
]


def test_hot_leads_missing_a_must_have_come_down_to_eighty(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0039")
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
            for cid, fit, stored in ROWS:
                connection.execute(
                    sa.text(
                        "INSERT INTO companies (id, workspace_id, domain, source, priority, "
                        "status, legal_entity_type, attempts, manual_fields, row_version, "
                        "fit_score, fit_reason, research, created_at, updated_at) VALUES "
                        "(:id, 'w1', :domain, 'manual', 5, 'qualified', 'unknown', 0, '[]', 1, "
                        ":fit, 'Meets some must-haves', :research, :now, :now)"
                    ),
                    {
                        "id": cid,
                        "domain": f"{cid}.com",
                        "fit": fit,
                        "research": stored,
                        "now": NOW,
                    },
                )
        migrate.upgrade(fresh_url, "0040")
        with engine.connect() as connection:
            found = {
                row[0]: (row[1], row[2], row[3])
                for row in connection.execute(
                    sa.text("SELECT id, fit_score, fit_reason, research FROM companies")
                )
            }
    finally:
        engine.dispose()

    def stored_score(value: object) -> int | None:
        data = json.loads(value) if isinstance(value, str) else value
        return data["qualification"]["score"] if isinstance(data, dict) else None

    assert {cid: score for cid, (score, _, _) in found.items()} == {
        "hot_missing": 80,
        "hot_unknown": 80,
        "hot_all_met": 95,  # every must-have met: still hot
        "cold_missing": 70,
        "edge": 80,
        "no_research": 90,  # no stored criteria to judge by: left alone
    }
    assert "not hot until every must-have is met" in found["hot_missing"][1]
    assert stored_score(found["hot_missing"][2]) == 80  # the lead page agrees
    assert stored_score(found["hot_all_met"][2]) == 95
    assert stored_score(found["cold_missing"][2]) == 70
