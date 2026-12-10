"""Keeping what a person saved: which campaign fields count as their profile, and how a repeated
setup's answers are merged so a blank answer never wipes what was saved. No I/O."""

from __future__ import annotations

from typing import Any

# A campaign's "who we look for" part: what a version of a campaign keeps and restores.
CAMPAIGN_PROFILE_FIELDS = ("name", "target_titles", "icp_description", "icp_brief")
# Workspace setting: setup was opened again. True (or "keep") builds on what is saved; "fresh"
# opens the steps blank.
REOPENED_KEY = "setup_reopened"
KEEP, FRESH = "keep", "fresh"
KEPT_VERSIONS = 50  # earlier versions kept per workspace and kind (per campaign for campaigns)


def reopen_mode(settings: dict[str, Any]) -> str | None:
    """How a reopened setup runs: ``keep`` (build on what is saved; the default, and what an
    older True means), ``fresh`` (steps open blank), or None when setup is not reopened."""
    value = settings.get(REOPENED_KEY)
    if value == FRESH:
        return FRESH
    return KEEP if value else None


def is_blank(value: Any) -> bool:
    """Nothing in it: None, an empty or all-space string, or an empty list or mapping."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list | tuple | dict | set):
        return len(value) == 0
    return False


def keep_filled(saved: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """The changes, less any blank answer that would replace a saved value. A repeated setup
    keeping what the person has: a field a step left empty (often one it did not show) is not
    a wish to delete it. A mapping (the brief) is merged the same way, one level down. A new,
    non-blank value always wins: the person typed it."""
    kept: dict[str, Any] = {}
    for key, value in changes.items():
        old = saved.get(key)
        if is_blank(value) and not is_blank(old):
            continue
        if isinstance(value, dict) and isinstance(old, dict):
            value = {**old, **keep_filled(old, value)}
        kept[key] = value
    return kept
