"""Migration 0038 (R-58): leads stopped by a vendor's own limit wait; tries are clamped."""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy import create_engine

from outbound.db import migrate

NOW = "2026-12-01 00:00:00+00:00"
LIMIT = "BudgetExceeded: tavily: vendor plan or pay-as-you-go limit reached"
ROWS = [
    ("a", "failed", "error", 6, LIMIT),
    ("b", "failed", "error", 9, "StageFailure: no valid email found"),
    ("c", "failed", "no_email", 7, "no address could be proven"),
    ("d", "copy_ready", None, 9, None),
]


def test_leads_stopped_by_a_vendor_limit_wait_and_tries_are_clamped(fresh_url: str) -> None:
    """A lead failed by a vendor's own limit tries again with no attempts counted; tries above
    what a failure kind allows come down; a lead that moved on has none."""
    migrate.upgrade(fresh_url, "0037")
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
            for cid, status, kind, attempts, error in ROWS:
                connection.execute(
                    sa.text(
                        "INSERT INTO companies (id, workspace_id, domain, source, priority, "
                        "status, legal_entity_type, attempts, manual_fields, row_version, "
                        "failed_stage, failure_kind, last_error, next_action_at, created_at, "
                        "updated_at) VALUES (:id, 'w1', :domain, 'manual', 5, :status, "
                        "'unknown', :attempts, '[]', 1, :stage, :kind, :error, :now, :now, :now)"
                    ),
                    {
                        "id": cid,
                        "domain": f"{cid}.com",
                        "status": status,
                        "attempts": attempts,
                        "stage": "research" if status == "failed" else None,
                        "kind": kind,
                        "error": error,
                        "now": NOW,
                    },
                )
        migrate.upgrade(fresh_url)
        with engine.connect() as connection:
            found = {
                row[0]: row[1]
                for row in connection.execute(sa.text("SELECT id, attempts FROM companies"))
            }
    finally:
        engine.dispose()
    assert found == {"a": 0, "b": 5, "c": 3, "d": 0}
