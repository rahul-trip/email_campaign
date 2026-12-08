"""The corporate track's prompts are a drop-in for the engineer track's: the same names,
arguments and reply keys, with none of the engineer's wording."""

from __future__ import annotations

import inspect
import re
from types import ModuleType
from typing import Any

import pytest

from outbound.domain.brief import Brief
from outbound.domain.proof_page import Fact, Option
from outbound.prompts import proof, seeker, setup
from outbound.prompts import seeker_corporate as corporate

BANNED = re.compile(r"engineer|github|repositor|accelerator|developer", re.IGNORECASE)
KEY = re.compile(r'"(\w+)":')
ADDED_KEYS = {
    "SEEKER_PROFILE_SYSTEM_PROMPT": {
        "private_terms", "term", "safe_phrase", "employers", "name", "current",
    }
}  # fmt: skip


def _constants(module: ModuleType, wanted: str) -> list[tuple[ModuleType, str]]:
    return [
        (module, name)
        for name, value in vars(module).items()
        if re.fullmatch(wanted, name) and isinstance(value, str)
    ]


ORIGINALS = [
    *_constants(seeker, r"SEEKER_\w+"),
    *_constants(proof, r"PROOF_\w+"),
    (setup, "SEEKER_PROFILE_SYSTEM_PROMPT"),
]


@pytest.mark.parametrize(("module", "name"), ORIGINALS, ids=[n for _, n in ORIGINALS])
def test_each_constant_has_a_counterpart_with_the_same_reply_keys(
    module: ModuleType, name: str
) -> None:
    mine = getattr(corporate, name)
    original = getattr(module, name)

    assert not BANNED.search(mine)
    assert set(KEY.findall(mine)) == set(KEY.findall(original)) | ADDED_KEYS.get(name, set())


def test_the_actor_prompt_takes_the_same_word_limits() -> None:
    mine = corporate.seeker_actor_system_prompt(47, 113)
    original = seeker.seeker_actor_system_prompt(47, 113)

    assert "47 to 113 words" in mine
    assert not BANNED.search(mine)
    assert set(KEY.findall(mine)) == set(KEY.findall(original))


def test_every_public_function_exists_with_the_same_arguments() -> None:
    for module in (seeker, proof, setup):
        for name, value in vars(module).items():
            if not inspect.isfunction(value) or value.__module__ != module.__name__:
                continue
            if name.startswith("_") or name in {"profile_user_prompt", "campaign_user_prompt"}:
                continue  # private, or the seller's
            assert inspect.signature(getattr(corporate, name)) == inspect.signature(value), name


def test_user_prompts_use_the_corporate_labels_and_offer_no_code_projects() -> None:
    brief = Brief.from_json({"summary": "Large employers", "keywords": ["shared services"]})
    research: dict[str, Any] = {"summary": "Foods", "open_roles": []}
    sender = {"signature_name": "Asha Rao", "location": "Noida"}
    options = [
        Option(1, "a-code-project", "https://example.com/a", repo=True),
        Option(2, "my site", "https://example.com/b", text="payroll"),
    ]
    facts = [Fact("github_repos", "12 projects")]
    common: dict[str, Any] = {
        "profile": sender,
        "options": options,
        "company": "Northfield",
        "research": research,
    }
    prompts = [
        corporate.seeker_plan_user_prompt(brief, [], 3),
        corporate.seeker_screen_user_prompt(brief, [("Northfield", "", "Foods", "")]),
        corporate.build_seeker_critic_user_prompt("Northfield", sender, research, "Hello"),
        corporate.build_proof_writer_user_prompt(**common, facts=facts),
        corporate.build_proof_critic_user_prompt(**common),
    ]

    for text in prompts:
        assert not BANNED.search(text), text
        assert "a-code-project" not in text and "12 projects" not in text
    assert "What they do: shared services" in prompts[0]
    assert "2. my site" in prompts[3] and "## The person\n" in prompts[3]
