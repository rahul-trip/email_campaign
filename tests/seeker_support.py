"""Shared helpers for the job-seeker engine tests (phase 6j, S3): a model that records which
system prompt each call got and for which kind of workspace, a seeker's profile and note, and a
whole fake outside world that speaks both ways. Only new code: it wraps ``tests/stages/fakes.py``
and ``tests/stages/world.py`` and never edits them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from outbound.domain.copy_lint import count_words
from outbound.prompts import proof as proof_prompts
from outbound.prompts import seeker as seeker_prompts
from outbound.providers.ports import LlmResult
from tests.stages.fakes import GOOD_DRAFT, FakeLlm
from tests.stages.world import PROFILE, World

# The words a seller's prompts speak in, which a job seeker's must never hold as instructions.
SELLER_WORDS = re.compile(
    r"\b(customers?|prospects?|buying|sell(s|ing|er)?|salesperson|our product|book a demo)\b",
    re.IGNORECASE,
)

SEEKER_PROFILE: dict[str, Any] = {
    "reviewed_at": "2026-10-18T00:00:00+00:00",
    "company_name": "Jo Rao",
    "narrative": "Backend engineer who builds payment systems.",
    "value_propositions": ["Fast reliable services"],
    "case_studies": ["Cut settlement time from two days to ten minutes"],
    "technologies": ["Python", "Postgres"],
    "target_verticals": ["fintech"],
    "signature_name": "Jo Rao",
    "signature_title": "",  # a person's current title may be empty
    "legal_name": "Rao Software Pvt Ltd",
    "postal_address": "12 MG Road, Bengaluru",
    "registration_details": "",
    "contact_info": "",
    "years": 7,
    "notice_period": "30 days",
    "overlap_hours": "UK mornings",
    "roles_sought": ["Backend engineer"],
    "location": "Pune, India",
    "geographic_focus": "Remote, Europe",
}


def filler(words: int) -> str:
    """Exactly ``words`` plain words in short sentences, one question mark at the very end."""
    base = [
        "we",
        "build",
        "small",
        "useful",
        "tools",
        "for",
        "grid",
        "teams",
        "and",
        "ship",
        "them",
        "every",
        "week",
    ]
    tokens = [base[i % len(base)] for i in range(words)]
    sentences = [" ".join(tokens[i : i + 8]) for i in range(0, words, 8)]
    text = ". ".join(s.capitalize() for s in sentences[:-1])
    text = (text + ". " if text else "") + sentences[-1].capitalize() + "?"
    assert count_words(text) == words
    return text


SEEKER_BODY = (
    "Your payments API handles refunds in one call, and that is the part I would enjoy working "
    "on.\n\n"
    "I spent the last few years on settlement services in Python. One change cut settlement "
    "time from two days to ten minutes, and the same approach would fit refunds.\n\n"
    "Are you hiring backend engineers, or would a short call make sense?"
)
SEEKER_DRAFT = {"subject": "payments api refunds", "body": SEEKER_BODY, "based_on": ""}
assert 50 <= count_words(SEEKER_BODY) <= 125

_SEEKER_CONSTANTS = {
    value
    for name, value in {**vars(seeker_prompts), **vars(proof_prompts)}.items()
    if name.startswith(("SEEKER_", "PROOF_"))
    and name.endswith("_PROMPT")
    and isinstance(value, str)
}
_SEEKER_ACTOR = "You write the first note from one engineer"


def kind_of(system: str) -> str:
    """ "seeker" when ``system`` is exactly one of the job-seeker constants (or an actor prompt
    built by ``seeker_actor_system_prompt``), else "seller"."""
    if system in _SEEKER_CONSTANTS or system.startswith(_SEEKER_ACTOR):
        return "seeker"
    return "seller"


@dataclass(frozen=True)
class Call:
    role: str
    kind: str
    system: str
    user: str


class KindLlm(FakeLlm):
    """The shared fake model, taught the job seeker's prompts too, that records each call with
    the kind of the system prompt it got. Replies are the fake model's, by role."""

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        super().__init__(None)
        self._defaults = dict(self.replies)
        self.replies.update(replies or {})
        self.log: list[Call] = []

    @property
    def given(self) -> dict[str, Any]:
        """Replies a test set by a plain role name ("actor"), at construction or afterwards."""
        return {k: v for k, v in self.replies.items() if v is not self._defaults.get(k, self)}

    def _one(self, role: str, user: str) -> Any:
        plain = role.removeprefix("seeker_")
        if role != plain and plain in self.given:
            reply = self.given[plain]
            return reply(user) if callable(reply) else reply
        return super()._one(role, user)

    def _reply(self, role: str, user: str) -> Any:
        # A test that sets the old "news" or "signals" reply gets them laid over the seeker's
        # combined answer, as the seller's combined call does.
        if role == "seeker_news_signals" and ("news" in self.given or "signals" in self.given):
            both = super()._reply(role, user)
            parts = [self.given[k] for k in ("news", "signals") if k in self.given]
            if isinstance(both, dict) and all(isinstance(p, dict) for p in parts):
                for part in parts:
                    both = {**both, **part}
            return both if all(isinstance(p, dict) for p in parts) else parts[-1]
        return super()._reply(role, user)

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        result = super().complete(
            system, user, json_mode=json_mode, temperature=temperature, max_tokens=max_tokens
        )
        role = self.calls[-1].removeprefix("seeker_")
        self.calls[-1] = role  # tests name a role plainly, whatever the kind
        self.users[role] = user
        self.log.append(Call(role, kind_of(system), system, user))
        return result

    def kinds(self, role: str) -> set[str]:
        return {c.kind for c in self.log if c.role == role}

    def of(self, role: str) -> list[Call]:
        return [c for c in self.log if c.role == role]


def seeker_replies(**more: Any) -> dict[str, Any]:
    """Replies that suit a job seeker's workspace: a short note, not a 120 word email."""
    return {"actor": SEEKER_DRAFT, **more}


class SeekerWorld(World):
    """A whole fake outside world whose model answers a seeker's prompts as well as a seller's."""

    llm: KindLlm

    def __init__(self, *, seeker: bool = True, replies: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.llm = KindLlm(seeker_replies(**(replies or {})) if seeker else (replies or {}))


__all__ = [
    "GOOD_DRAFT",
    "PROFILE",
    "SEEKER_BODY",
    "SEEKER_DRAFT",
    "SEEKER_PROFILE",
    "SELLER_WORDS",
    "Call",
    "KindLlm",
    "SeekerWorld",
    "filler",
    "kind_of",
    "seeker_replies",
]
