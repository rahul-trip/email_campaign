"""Size classes: which a brief accepts, and which a stage word names."""

from __future__ import annotations

import pytest

from outbound.domain.brief import Brief
from outbound.domain.company_size import (
    DESCRIPTIONS,
    LABELS,
    SizeClass,
    class_of_stage,
    size_classes,
)

S, M, L = SizeClass.STARTUP, SizeClass.SCALEUP, SizeClass.LARGE


def brief(**kw: str) -> Brief:
    return Brief.from_json(kw)


def test_every_class_has_a_label_and_a_description() -> None:
    assert set(LABELS) == set(DESCRIPTIONS) == set(SizeClass)


@pytest.mark.parametrize(
    ("company_type", "expected"),
    [
        ("startup", (S, M)),
        ("sme", (S, M)),
        ("enterprise", (L,)),
        ("public_sector", (L,)),
        ("any", ()),
    ],
)
def test_company_type_gives_its_classes(company_type: str, expected: tuple[SizeClass, ...]) -> None:
    assert size_classes(brief(company_type=company_type)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10-200 employees", (S,)),
        ("under 500", (S, M)),
        ("1000+", (M, L)),
        ("more than 5,000", (L,)),
        ("over 2,000 people", (L,)),
        ("at least 250", (M, L)),
        ("5,000+", (L,)),
        ("50 to 1,000 people", (S, M)),
        ("1-10", (S,)),
        ("500 to 10,000", ()),
        ("", ()),
        ("small team", ()),
        ("more than 50", ()),
    ],
)
def test_size_range_gives_its_classes(text: str, expected: tuple[SizeClass, ...]) -> None:
    assert size_classes(brief(size_range=text)) == expected


def test_both_give_their_intersection_in_enum_order() -> None:
    assert size_classes(brief(company_type="startup", size_range="50 to 1,000 people")) == (S, M)
    assert size_classes(brief(company_type="startup", size_range="1-10")) == (S,)
    assert size_classes(brief(company_type="sme", size_range="1000+")) == (M,)


def test_an_empty_intersection_takes_the_size_ranges_classes() -> None:
    assert size_classes(brief(company_type="startup", size_range="more than 5,000")) == (L,)
    assert size_classes(brief(company_type="enterprise", size_range="10-100")) == (S,)


def test_a_company_type_alone_is_used_when_the_range_gives_nothing() -> None:
    assert size_classes(brief(company_type="enterprise", size_range="small team")) == (L,)


@pytest.mark.parametrize(
    ("stage", "expected"),
    [
        ("Pre-seed", S), ("pre seed", S), ("Seed", S), ("Series A", S), ("series b", S),
        ("YC S21", S), ("YC W24", S), ("YC", S),
        ("Series C", M), ("Series D", M), ("Growth", M),
        ("Public", L), ("IPO", L), ("Listed", L), ("NASDAQ", L), ("NYSE", L), ("NSE", L),
        ("BSE", L),
        ("", None), ("Bootstrapped", None), ("seedling", None), ("Series", None),
    ],
)  # fmt: skip
def test_class_of_stage(stage: str, expected: SizeClass | None) -> None:
    assert class_of_stage(stage) == expected


def test_a_brief_round_trips_size_classes_and_leaves_the_key_out_when_empty() -> None:
    assert "size_classes" not in Brief().to_json()
    assert "size_classes" not in Brief.from_json({"size_classes": []}).to_json()
    chosen = Brief.from_json({"size_classes": ["large", "startup"]})
    assert chosen.size_classes == ("startup", "large")
    assert Brief.from_json(chosen.to_json()) == chosen


def test_bad_and_repeated_size_classes_are_dropped() -> None:
    assert Brief.from_json({"size_classes": ["Large", "huge", "large", 3, ""]}).size_classes == (
        "large",
    )
    assert Brief.from_json({"size_classes": "large"}).size_classes == ()


def test_a_chosen_size_wins_over_company_type_and_size_range() -> None:
    chosen = brief_with(["large"], company_type="startup", size_range="10-100")
    assert size_classes(chosen) == (L,)
    assert size_classes(brief_with(["scaleup", "startup"], company_type="enterprise")) == (S, M)


def test_all_three_chosen_means_any_size() -> None:
    assert size_classes(brief_with(["startup", "scaleup", "large"], company_type="startup")) == ()


def brief_with(chosen: list[str], **kw: str) -> Brief:
    return Brief.from_json({**kw, "size_classes": chosen})


def test_remote_is_read_as_a_real_bool_and_written_only_when_true() -> None:
    assert "remote" not in Brief().to_json()
    assert Brief.from_json({"remote": "yes"}).remote is False
    assert Brief.from_json({"remote": 1}).remote is False
    on = Brief.from_json({"remote": True})
    assert on.remote and on.to_json()["remote"] is True
    assert Brief.from_json(on.to_json()) == on
