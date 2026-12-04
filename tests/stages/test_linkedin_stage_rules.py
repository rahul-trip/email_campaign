"""The LinkedIn writer holds each text to the message standard: the recipient's first name, the
note's limit (cut to whole sentences on the last try), and a seller's and a seeker's own word
lists."""

from __future__ import annotations

import json
from typing import Any

from outbound.domain.enums import WorkspaceKind
from outbound.providers.ports import LlmResult
from outbound.stages.linkedin import LinkedInLead, write_linkedin_many

GOOD_NOTE = "Priya, the new plant in Gdansk puts two currencies on one finance team."
MIDDLE = " ".join(["word"] * 40)
GOOD_MESSAGE = f"Priya, {MIDDLE}.\n\nHow do you split the matching work today?"


class Replies:
    name = "replies"
    model = "replies-model"

    def __init__(self, *drafts: tuple[str, str]) -> None:
        self.drafts = list(drafts)
        self.users: list[str] = []

    def complete(self, system: str, user: str, **_: Any) -> LlmResult:
        self.users.append(user)
        note, message = self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]
        body = json.dumps({"drafts": [{"n": 1, "note": note, "message": message}]})
        return LlmResult(text=body, provider=self.name, model=self.model)


def lead(kind: WorkspaceKind = WorkspaceKind.SELLER) -> LinkedInLead:
    return LinkedInLead({"company_name": "Ledgerly"}, "Brightwell", {}, kind=kind)


def test_a_pair_that_follows_the_rules_is_written_once() -> None:
    llm = Replies((GOOD_NOTE, GOOD_MESSAGE))
    [draft] = write_linkedin_many(llm, lead(), [("Priya", "Finance Director")])
    assert draft is not None and draft.issues == () and len(llm.users) == 1


def test_a_text_that_does_not_start_with_the_first_name_is_written_again() -> None:
    llm = Replies(("Saw the new plant in Gdansk.", GOOD_MESSAGE), (GOOD_NOTE, GOOD_MESSAGE))
    [draft] = write_linkedin_many(llm, lead(), [("Priya", "Finance Director")])
    assert draft is not None and draft.issues == () and draft.note == GOOD_NOTE
    assert "first name, Priya" in llm.users[1]


def test_a_note_still_too_long_on_the_last_try_is_cut_to_whole_sentences() -> None:
    long = (
        f"{GOOD_NOTE} I work on invoice matching for manufacturers and follow how finance"
        " teams handle that split between two sites in two countries today."
    )
    assert len(long) > 200
    llm = Replies((long, GOOD_MESSAGE))
    [draft] = write_linkedin_many(llm, lead(), [("Priya", "Finance Director")])
    assert draft is not None and draft.note == GOOD_NOTE and draft.issues == ()


def test_a_seeker_text_is_also_held_to_the_seeker_word_list() -> None:
    passionate = GOOD_MESSAGE.replace("word word", "passionate word", 1)
    llm = Replies((GOOD_NOTE, passionate))
    [draft] = write_linkedin_many(llm, lead(WorkspaceKind.JOB_SEEKER), [("Priya", "CTO")])
    assert draft is not None and any("passionate" in i for i in draft.issues)
    seller = Replies((GOOD_NOTE, passionate))
    [ok] = write_linkedin_many(seller, lead(), [("Priya", "CTO")])
    assert ok is not None and ok.issues == ()
