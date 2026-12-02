"""A wrong argument is answered in plain sentences, one per field: never the validator's own
text, its model names or its links."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from tests.api.conftest import ADMIN
from tests.api.test_mcp import refusal, token_for

RAW = ("pydantic", "Arguments", "type=", "input_value", "For further information")


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    ("tool", "arguments", "said"),
    [
        ("update_campaign", {"min_fit_score": 500, "check_only": True},
         "min fit score: must be 100 or less (you gave 500)."),
        ("add_targets", {"targets": [{"website": f"a{n}.com"} for n in range(21)],
                         "check_only": True},
         "targets: at most 20 at a time (you gave 21); a longer list goes through Targets"),
        ("set_lead_plan", {"choice": "wait", "company": "x", "until": "2026-13-45"},
         "until: not a date; use YYYY-MM-DD."),
        ("get_report", {"kind": "everything"}, "kind: use one of funnel, cost, daily"),
        ("search_leads", {"limit": 500}, "limit: must be 100 or less (you gave 500)."),
        ("search_leads", {"country": "USA"}, "country: at most 2 characters."),
        ("update_sender_profile", {"changes": {"greeting": "Yo"}},
         "changes → greeting: use one of"),
    ],
)  # fmt: skip
def test_a_wrong_argument_is_said_plainly(
    client: TestClient, app: FastAPI, ws: str, tool: str, arguments: dict[str, object], said: str
) -> None:
    refused = refusal(client, token_for(app, ADMIN, ws), tool, **arguments)
    assert said in refused, refused
    assert not any(raw in refused for raw in RAW), refused
    assert "http" not in refused


def test_a_tool_that_is_gone_is_still_explained(client: TestClient, app: FastAPI, ws: str) -> None:
    refused = refusal(client, token_for(app, ADMIN, ws), "outbound_tool_from_last_month")
    assert "renamed or removed in an update" in refused
