"""The API of the proof page: a 422 of the editor carries the field, and a note with no page says
why (``proof_page_reason``)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.errors import install
from outbound.api.routers.review import _page_reason
from outbound.api.schemas import ReviewItemOut
from outbound.domain.proof_page import ProofPageError


def app_raising(error: Exception) -> TestClient:
    app = FastAPI()
    install(app)

    @app.get("/boom")
    def boom() -> None:
        raise error

    return TestClient(app)


def test_a_422_of_the_page_editor_carries_the_field() -> None:
    response = app_raising(ProofPageError("Title 1 is empty.", "done[0].title")).get("/boom")
    body = response.json()
    assert response.status_code == 422
    assert body["code"] == "invalid_page" and body["field"] == "done[0].title"
    assert body["detail"] == "Title 1 is empty."


def test_an_error_with_no_field_says_so() -> None:
    body = app_raising(ProofPageError("Something.")).get("/boom").json()
    assert body["field"] is None


def item(*, page_state: str | None = None, reason: Any = None) -> Any:
    page = SimpleNamespace(state=SimpleNamespace(value=page_state)) if page_state else None
    snippets = {"proof_page_reason": reason} if reason else {}
    return SimpleNamespace(proof_page=page, message=SimpleNamespace(snippets=snippets))


@pytest.mark.parametrize("reason", ["no_https", "nothing_to_show", "not_supported", "failed_check"])
def test_a_note_with_no_page_says_why(reason: str) -> None:
    assert _page_reason(item(reason=reason)) == reason


def test_a_withdrawn_page_is_removed() -> None:
    assert _page_reason(item(page_state="withdrawn", reason="failed_check")) == "removed"


def test_a_note_with_a_page_has_no_reason() -> None:
    assert _page_reason(item(page_state="draft")) is None
    assert _page_reason(item(page_state="published")) is None


def test_a_note_that_never_had_a_page_and_no_reason_has_none() -> None:
    assert _page_reason(item()) is None
    assert _page_reason(item(reason="made_up")) is None


def test_the_review_item_schema_has_the_field() -> None:
    assert "proof_page_reason" in ReviewItemOut.model_fields


def _make(**kw: Any) -> ReviewItemOut:
    return ReviewItemOut.model_construct(**kw)


def test_review_item_schema_is_typed_and_the_reason_key_is_left_out_when_none() -> None:
    app = FastAPI()

    @app.get("/item", response_model=ReviewItemOut)
    def item() -> ReviewItemOut:
        return _make()

    assert "proof_page_reason" not in TestClient(app).get("/item").json()
    props = app.openapi()["components"]["schemas"]["ReviewItemOut"]["properties"]
    for name in (
        "message",
        "company",
        "contact",
        "flagged",
        "skips",
        "proof_page",
        "proof_page_reason",
    ):
        assert name in props
    base = ReviewItemOut.model_json_schema(mode="serialization")["properties"]
    assert "proof_page_reason" in base
    plain = _make(proof_page_reason=None).model_dump(mode="json")
    assert "proof_page_reason" not in plain
    with_reason = _make(proof_page_reason="removed").model_dump(mode="json")
    assert with_reason["proof_page_reason"] == "removed"
