"""Migration 0050: sellers' saved old word limits move to the new defaults, both ways."""

from __future__ import annotations

import json

import sqlalchemy as sa
from sqlalchemy import create_engine

from outbound.db import migrate

NOW = "2026-12-01 00:00:00+00:00"
OLD = {"email_min_words": 120, "email_max_words": 200, "other": 1}
NEW = {"email_min_words": 50, "email_max_words": 90, "other": 1}
CHOSEN = {"email_min_words": 120, "email_max_words": 150}
HALF = {"email_min_words": 120}
# id, kind, settings before, settings after upgrade
ROWS = [
    ("old_seller", "seller", OLD, NEW),
    ("chosen", "seller", CHOSEN, CHOSEN),
    ("half", "seller", HALF, HALF),
    ("empty", "seller", {}, {}),
    ("seeker", "job_seeker", OLD, OLD),
]


def read(engine: sa.Engine) -> dict[str, dict[str, object]]:
    with engine.connect() as connection:
        rows = connection.execute(sa.text("SELECT id, settings FROM workspaces")).all()
    return {i: json.loads(s) if isinstance(s, str) else s for i, s in rows}


def test_old_defaults_move_and_choices_stay(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0049")
    engine = create_engine(fresh_url)
    try:
        with engine.begin() as connection:
            for wid, kind, settings, _ in ROWS:
                connection.execute(
                    sa.text(
                        "INSERT INTO workspaces (id, name, slug, join_code, status, kind, "
                        "sender_profile, settings, created_at, updated_at) VALUES "
                        "(:id, :id, :id, :code, 'active', :kind, '{}', :s, :now, :now)"
                    ),
                    {"id": wid, "code": wid.upper()[:8].ljust(8, "0"), "kind": kind,
                     "s": json.dumps(settings), "now": NOW},
                )  # fmt: skip
        migrate.upgrade(fresh_url, "0050")
        assert read(engine) == {wid: after for wid, _, _, after in ROWS}
        # a seller who holds exactly 50/90 comes back to 120/200; the untouched stay the same
        migrate.downgrade(fresh_url, "0049")
        back = read(engine)
        assert back["old_seller"] == OLD
        assert back["chosen"] == CHOSEN and back["half"] == HALF and back["seeker"] == OLD
    finally:
        engine.dispose()
