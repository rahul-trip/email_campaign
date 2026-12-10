"""A job seeker's workspace speaks a job seeker's words, everywhere the API answers (phase 6j,
S4), and a seller's answers are exactly what they were.

``seeker_walk.seed`` fills a workspace with data in every state with the real engine over a whole
fake outside world; ``walk`` reads every route a person reads. Two tests then read the answers:

* for a job seeker, no string holds one of the seller's words, except where the word is not
  the product's to choose (a key, an enum value, an address, a person's own text) and is listed
  in ``ALLOWED`` with its reason;
* for a seller, the answers equal ``fixtures/seller_walk.json``, recorded with the code as it was
  before the job seeker's words were made (ids, times and run-to-run noise normalised). If a
  seller's text changes on purpose, record it again:
  ``REGENERATE_SELLER_WALK=1 uv run pytest tests/api/test_seeker_words.py -k seller``.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from tests.api.conftest import *  # noqa: F403  (the database fixtures, by name)
from tests.api.seeker_walk import canonical, normal, seed, strings, walk

SELLER_WORDS = re.compile(
    r"\b(leads?|campaigns?|customers?|prospects?|buyers?|salesperson|vendors?|catch-all)\b",
    re.IGNORECASE,
)
GOLDEN = Path(__file__).parent / "fixtures" / "seller_walk.json"

# Where a seller's word may stay in a job seeker's answer: (a pattern for the path of the string
# inside its answer, why). Everything else must be in a job seeker's words.
ALLOWED: list[tuple[str, str]] = [
    (r"\.items\[\]\.(key|where)$", "GET /api/setup: the step's id and where it opens, not text"),
    (r"\.(lead_url|do_it_at|web_url)$", "an address inside the app (/leads/<id>), not text"),
]


def path_shape(path: str) -> str:
    return re.sub(r"\[\d+\]", "[]", path)


def allowed(answer: str, path: str) -> bool:
    return any(re.search(pattern, path_shape(path)) for pattern, _ in ALLOWED)


def seeded(
    kind: WorkspaceKind,
    engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> tuple[dict[str, Any], Any]:
    found = seed(kind, engine, factory, platform)
    return walk(found), found


def test_the_walk_holds_every_state_a_person_meets(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    answers, found = seeded(WorkspaceKind.JOB_SEEKER, engine, factory, platform)
    companies = answers["/api/companies"]["json"]["items"]
    statuses = {c["status"] for c in companies}
    assert {"copy_ready", "in_sequence", "held", "failed", "disqualified", "qualified"} <= statuses
    assert {"discovery", "manual"} <= {c["source"] for c in companies}
    assert {c["failure_kind"] for c in companies if c["status"] == "failed"} == {
        "no_person",
        "no_email",
    }
    assert any(c.get("hot") for c in companies)  # a hot company is on the triage page
    assert answers["/api/triage/hot-leads"]["json"]["items"]
    queue = answers["/api/review"]["json"]
    flagged = [r for r in queue if r.get("flagged")]
    assert flagged and len(flagged) < len(queue)  # a flagged note and a clean one wait
    linked = next(c["id"] for c in companies if c["domain"] == "linked.io")
    assert len(answers[f"/api/companies/{linked}/linkedin"]["json"]) == 2  # one of them sent
    assert any(r["json"] for p, r in answers.items() if p.endswith("/candidates"))
    # Only a company that never got a note has no proof page, and no customer has a directory
    # page (ADR 0057); nothing else is refused.
    refused = {p: r["status"] for p, r in answers.items() if r["status"] != 200}
    other = {p: s for p, s in refused.items() if not p.endswith(("/proof-page", "/directory"))}
    assert refused and other == {}, other
    assert len(answers) > 100 and found.message_ids and found.run_ids


def test_no_job_seeker_answer_speaks_in_a_sellers_words(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    answers, _ = seeded(WorkspaceKind.JOB_SEEKER, engine, factory, platform)
    found = [
        f"{route} {path}: {text}"
        for route, answer in normal(answers).items()
        for path, text in strings(answer["json"])
        if SELLER_WORDS.search(text) and not allowed(route, path)
    ]
    assert found == [], "\n" + "\n".join(sorted(set(found)))


def test_every_allowed_word_is_still_needed(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    """An entry nobody uses any more is dropped, so the list cannot hide a new seller word."""
    answers, _ = seeded(WorkspaceKind.JOB_SEEKER, engine, factory, platform)
    used = {
        pattern
        for answer in answers.values()
        for path, text in strings(answer["json"])
        if SELLER_WORDS.search(text)
        for pattern, _ in ALLOWED
        if re.search(pattern, path_shape(path))
    }
    assert used == {pattern for pattern, _ in ALLOWED}


def test_a_sellers_answers_are_what_they_were(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    answers, _ = seeded(WorkspaceKind.SELLER, engine, factory, platform)
    now = canonical(answers)
    if os.environ.get("REGENERATE_SELLER_WALK"):
        GOLDEN.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n")
        pytest.skip("recorded again")
    before = json.loads(GOLDEN.read_text())
    assert sorted(now) == sorted(before)
    changed = [route for route in before if before[route] != now[route]]
    shown = "\n".join(
        line
        for route in changed
        for line in difflib.unified_diff(
            json.dumps(before[route], indent=1, sort_keys=True).splitlines(),
            json.dumps(now[route], indent=1, sort_keys=True).splitlines(),
            route,
            "now",
            lineterm="",
            n=0,
        )
    )
    assert changed == [], f"a seller's answer changed:\n{shown}"


def test_the_checker_sees_a_seller_word() -> None:
    assert SELLER_WORDS.search("Add a few leads to start")
    assert SELLER_WORDS.search("an address on a catch-all domain")
    assert SELLER_WORDS.search("No Campaigns yet")
    assert not SELLER_WORDS.search("Add a few companies to start; the lead_url is a key")
    assert not SELLER_WORDS.search("misleading and leadership")
