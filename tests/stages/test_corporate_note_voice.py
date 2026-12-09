"""A corporate note's voice follows the family of the open role found at the company."""

from __future__ import annotations

from outbound.prompts import seeker_corporate as sc
from outbound.prompts.seeker import build_seeker_actor_user_prompt as engineer_prompt

SENDER = {"roles_sought": ["HR Operations Manager"], "signature_name": "Asha Verma"}


def _research(*titles: str) -> dict[str, object]:
    return {"open_roles": [{"title": t, "match": True} for t in titles]}


def test_the_matched_roles_family_picks_the_voice() -> None:
    assert sc.voice_family(SENDER, _research("Total Rewards Manager")) == "hr_total_rewards"
    assert sc.voice_family(SENDER, _research("HRIS Analyst")) == "hr_ops_hris"


def test_without_a_matched_role_the_senders_own_roles_pick_it() -> None:
    assert sc.voice_family(SENDER, {}) == "hr_ops_hris"
    sender = {"roles_sought": ["Learning and Development Manager"]}
    assert sc.voice_family(sender, {}) == "learning_dev"


def test_no_family_means_no_voice_note() -> None:
    assert sc.voice_note({"roles_sought": ["Astronaut"]}, _research("Pilot")) == ""


def test_the_voice_section_is_in_the_corporate_prompt_only() -> None:
    research = _research("Total Rewards Manager")
    text = sc.build_seeker_actor_user_prompt(
        sender=SENDER, recipient="Ravi", title="Head of Rewards", company="Acme",
        research=research, answers={}, notes="", examples=[], feedback="",
    )  # fmt: skip
    assert "## Voice for this note" in text and "rewards or compensation" in text
    plain = engineer_prompt(
        sender=SENDER, recipient="Ravi", title="CTO", company="Acme",
        research=research, answers={}, notes="", examples=[], feedback="",
    )  # fmt: skip
    assert "Voice for this note" not in plain
