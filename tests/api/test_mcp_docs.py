"""The MCP reference in the docs is generated from the server; it must match the code."""

from __future__ import annotations

from scripts.mcp_docs import OUT, render


def test_the_mcp_reference_is_up_to_date() -> None:
    assert OUT.read_text() == render(), (
        "docs/technical/api/mcp-reference.md is stale: run `uv run python -m scripts.mcp_docs`"
    )
