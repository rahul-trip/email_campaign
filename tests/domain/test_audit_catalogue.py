import re
from pathlib import Path

from outbound.domain import audit
from outbound.domain.audit import AuditCategory

ROOT = Path(__file__).resolve().parents[2]


def test_summary_fills_values() -> None:
    assert audit.summary("plan_changed", {"from": "starter", "to": "pro"}) == (
        "Changed the plan from Starter to Pro"
    )
    assert audit.summary("credits_granted", {"amount": 500}) == "Granted 500 AI credits"
    assert audit.summary("review_limit_changed", {"from": 50, "to": 80}) == (
        "Changed the review limit from 50 to 80"
    )
    assert audit.summary("member_removed", {}) == "Removed a member"
    assert audit.summary("workspace_settings_changed", {"changes": [
        audit.change("auto_approve_cold", False, True)]}) == (
        "Changed workspace settings: approve cold drafts automatically from off to on"
    )  # fmt: skip


def test_unknown_action_and_malformed_changes() -> None:
    kind = audit.entry("something_new")
    assert kind.category is AuditCategory.OTHER and kind.words == "Something new"
    assert audit.changes("x", {"changes": [{"field": 1}, {"field": "a", "before": {}}]}) == []
    assert audit.summary("plan_changed", None) == "Changed the plan"


def test_categories_cover_the_chips() -> None:
    keys = [k for k, _ in audit.CATEGORIES]
    assert keys[0] == audit.DESTRUCTIVE_KEY and keys[-1] == AuditCategory.OTHER.value
    assert set(keys[1:]) == {c.value for c in AuditCategory}
    assert "member_removed" in audit.categories_of("destructive")
    assert "plan_changed" in audit.categories_of("plans_credits")


def test_every_written_action_is_catalogued() -> None:
    """Each audit action written in ``outbound/`` has a group and words."""
    pattern = re.compile(r"(?:audit\.record|record_audit)\(\s*(?:\w+,\s*)?\"([a-z_]+)\"")
    written: set[str] = set()
    for path in (ROOT / "outbound").rglob("*.py"):
        written |= set(pattern.findall(path.read_text()))
    missing = sorted(written - set(audit.CATALOGUE))
    assert written and not missing, missing
