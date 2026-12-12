# ruff: noqa: F811
"""A note that links a proof page taken down is flagged and cannot be approved with that link
(a sent note would carry a dead address). Removing the link, or a page still in draft (approval
publishes it), is fine. Every person and company is invented."""

from __future__ import annotations

from typing import Any

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.proof_page import DEAD_LINK_MESSAGE, dead_proof_link
from tests.api.conftest import Api
from tests.api.test_proof_page_edit import (  # noqa: F401  (fixtures)
    app,
    jo,
    page_for,
    seeker,
    url,
)

TOKEN = "tok-" + "a" * 28


def _linked(factory: UnitOfWorkFactory, ws: str, message_id: str) -> str:
    """The waiting note's text with the page's address on its own line."""
    with factory(ws) as uow:
        body = uow.messages.get(message_id).generated_body
    head, _, tail = body.partition("\n\n")
    return f"{head}\n\nhttps://x.example/p/jo/{TOKEN}\n\n{tail}"


def _take_down(jo: Api, factory: UnitOfWorkFactory, ws: str, company_id: str) -> None:
    with factory(ws) as uow:
        uow.proof_pages.publish(company_id, actor="test")
        uow.commit()
    assert jo.post(f"{url(company_id)}/withdraw").status_code == 200


def test_only_a_taken_down_page_is_a_dead_link() -> None:
    assert dead_proof_link("withdrawn", TOKEN, f"see /p/jo/{TOKEN}")
    assert not dead_proof_link("withdrawn", TOKEN, "no link here")
    assert not dead_proof_link("draft", TOKEN, f"/p/jo/{TOKEN}")
    assert not dead_proof_link("published", TOKEN, f"/p/jo/{TOKEN}")


def test_a_note_linking_a_taken_down_page_is_refused_with_a_plain_message(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, message_id = page_for(factory, seeker.id)
    _take_down(jo, factory, seeker.id, company_id)
    text = _linked(factory, seeker.id, message_id)
    refused = jo.post(
        f"/api/review/{message_id}/approve", json={"edited_body": text, "acknowledge_flag": True}
    )
    assert refused.status_code >= 400 and DEAD_LINK_MESSAGE in refused.text


def test_taking_the_link_out_lets_the_note_be_approved(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    company_id, message_id = page_for(factory, seeker.id)
    _take_down(jo, factory, seeker.id, company_id)
    with factory(seeker.id) as uow:
        body = uow.messages.get(message_id).generated_body
    answer = jo.post(
        f"/api/review/{message_id}/approve",
        json={"edited_body": body + " more", "acknowledge_flag": True},
    )
    assert DEAD_LINK_MESSAGE not in answer.text


def test_a_draft_page_is_published_by_approval_not_refused(
    jo: Api, factory: UnitOfWorkFactory, seeker: Any
) -> None:
    _, message_id = page_for(factory, seeker.id)
    text = _linked(factory, seeker.id, message_id)
    answer = jo.post(
        f"/api/review/{message_id}/approve", json={"edited_body": text, "acknowledge_flag": True}
    )
    assert DEAD_LINK_MESSAGE not in answer.text
