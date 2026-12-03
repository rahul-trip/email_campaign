"""Two small rules of a person's edit: emptying an ask the page never had is still their edit, and
an achievement's title is cut at a clause or left for the person to write. Invented people."""

from __future__ import annotations

from outbound.domain.proof_edit import apply_edit, choices
from outbound.domain.proof_page import LIMITS, build_content
from tests.domain.test_proof_rich import PROFILE

OLD = build_content(
    person="Mira Test",
    headline="",
    company="Acme",
    noticed="Your team moves jobs to queues.",
    items=[("One", "Moved a job to workers.", None)],
    options=(),
    facts=(),
)
TITLE = LIMITS["done"]["title"]


def test_emptying_an_ask_the_page_never_had_counts_as_the_persons_edit() -> None:
    assert OLD.ask == "" and OLD.edited == ()
    new, _ = apply_edit(OLD, {"ask": ""}, PROFILE)
    assert new.ask == "" and "ask" in new.edited


def test_a_part_the_person_did_not_name_is_not_marked_edited() -> None:
    new, _ = apply_edit(OLD, {"looking_for": "Platform engineer"}, PROFILE)
    assert "ask" not in new.edited and "looking_for" in new.edited


def test_emptying_an_ask_that_was_there_marks_it_once() -> None:
    with_ask, _ = apply_edit(OLD, {"ask": "A call?"}, PROFILE)
    emptied, _ = apply_edit(with_ask, {"ask": ""}, PROFILE)
    assert emptied.ask == "" and emptied.edited.count("ask") == 1


def profile_with(*lines: str) -> dict[str, object]:
    return {**PROFILE, "case_studies": list(lines)}


def test_a_title_that_fits_is_kept_whole() -> None:
    [one] = choices(profile_with("Cut a nightly job from five hours to forty minutes."))
    assert one.title == "Cut a nightly job from five hours to forty minutes."


def test_a_long_title_is_cut_at_a_clause_end_never_mid_phrase() -> None:
    line = (
        "Rebuilt the billing export for a payments team, used by two hundred people every "
        "day across finance and support in its first year of running in production"
    )
    [one] = choices(profile_with(line))
    assert one.title == "Rebuilt the billing export for a payments team"
    assert len(one.title) <= TITLE


def test_a_long_title_with_no_clause_end_is_left_for_the_person_to_write() -> None:
    line = (
        "Built a forecasting service used by two hundred people every day across finance and "
        "support teams in its first year"
    )
    [one] = choices(profile_with(line))
    assert one.title == ""
    assert one.text.startswith("Built a forecasting service")  # the text is still offered
