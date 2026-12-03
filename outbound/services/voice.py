"""The workspace's voice for a text a service writes: a seller's, or a job seeker's (6j).

``say_in(uow, seller_text, seeker_text)`` is ``outbound.domain.words.say`` with the kind read from
the workspace the unit of work is open on. Use it where a service words a message for a person;
where the kind is already in hand, call ``say`` directly.
"""

from __future__ import annotations

from outbound.db.uow import UnitOfWork
from outbound.domain.enums import WorkspaceKind
from outbound.domain.words import say


def kind_in(uow: UnitOfWork) -> WorkspaceKind | None:
    workspace = uow.workspace()
    return workspace.kind if workspace else None


def say_in(uow: UnitOfWork, seller_text: str, seeker_text: str) -> str:
    return say(kind_in(uow), seller_text, seeker_text)
