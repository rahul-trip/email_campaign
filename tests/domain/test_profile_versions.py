"""The merge a repeated setup uses: a blank answer never replaces a saved value."""

from __future__ import annotations

from outbound.domain.profile_versions import FRESH, KEEP, REOPENED_KEY, keep_filled, reopen_mode


def test_blank_answers_keep_what_was_saved_and_new_answers_win() -> None:
    saved = {"a": "kept", "b": ["x"], "c": "old", "d": "", "brief": {"must": ["m"], "rule": "r"}}
    changes = {
        "a": "",
        "b": [],
        "c": "new",
        "d": "filled",
        "e": "",
        "brief": {"must": [], "rule": "s"},
    }
    assert keep_filled(saved, changes) == {
        "c": "new", "d": "filled", "e": "", "brief": {"must": ["m"], "rule": "s"},
    }  # fmt: skip


def test_the_reopen_mode_reads_old_and_new_settings() -> None:
    assert reopen_mode({}) is None
    assert reopen_mode({REOPENED_KEY: True}) == KEEP
    assert reopen_mode({REOPENED_KEY: FRESH}) == FRESH
