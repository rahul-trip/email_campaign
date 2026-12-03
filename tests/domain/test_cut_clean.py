"""A drafted line is never cut inside a word or left half a clause (job seeker's profile).
Every name here is invented."""

from __future__ import annotations

import pytest

from outbound.domain.candidate import cut_clean, split_line

LIMIT = 60


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        # fits, so untouched (and exactly at the limit)
        (
            "Cut deploy time from an hour to five minutes",
            60,
            "Cut deploy time from an hour to five minutes",
        ),
        ("a" * 60, 60, "a" * 60),
        # one over: cut at the last whole word
        (
            "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu",
            40,
            "alpha beta gamma delta epsilon zeta eta",
        ),
        # a sentence end wins over the words after it
        (
            "Built the billing service. Then moved the queue to workers for speed.",
            45,
            "Built the billing service.",
        ),
        # the last "; " that fits
        (
            "Shipped a rate limiter used by 3 teams; reviewed 40 pull requests; mentored two "
            "interns",
            70,
            "Shipped a rate limiter used by 3 teams; reviewed 40 pull requests",
        ),
        # the last ", " that fits, the rest of the clause is not kept
        (
            "Led the move to a new queue, which cut costs by a third across all of the regions",
            45,
            "Led the move to a new queue",
        ),
        # non-ASCII is counted as characters and never split
        (
            "Réduit le temps de déploiement de façon notable pour les équipes à Zürich et Kraków",
            50,
            "Réduit le temps de déploiement de façon notable",
        ),
        ("日本語の説明 " * 30, 20, "日本語の説明 日本語の説明 日本語の説明"),
    ],
)
def test_the_cut_rule_table(text: str, limit: int, expected: str) -> None:
    assert cut_clean(text, limit) == expected
    assert len(cut_clean(text, limit)) <= limit


def test_a_long_line_with_no_separator_and_no_space_keeps_what_fits() -> None:
    assert cut_clean("x" * 100, 40) == "x" * 40


def test_a_cut_never_lands_inside_a_word() -> None:
    text = "Merged 14 pull requests into the some-org/some-repo project and reviewed many more"
    for limit in range(10, len(text)):
        cut = cut_clean(text, limit)
        assert len(cut) <= limit
        assert text.startswith(cut)
        assert text[len(cut) : len(cut) + 1] in ("", " ", ";", ",", ".")  # ended at a boundary


def test_the_paragraphs_of_a_text_that_fits_are_left_alone() -> None:
    assert cut_clean("One.\n\nTwo.  \n", 100) == "One.\n\nTwo."


def test_a_fact_is_split_not_lost_at_a_semicolon_or_sentence_end() -> None:
    line = (
        "Wrote the retry layer used by 5 services; 14 merged PRs in some-org/some-repo. "
        "Speaker at a meetup."
    )
    assert split_line(line, 55) == [
        "Wrote the retry layer used by 5 services",
        "14 merged PRs in some-org/some-repo.",
        "Speaker at a meetup.",
    ]
    assert all(len(p) <= 55 for p in split_line(line, 55))


def test_a_clause_after_a_comma_is_dropped_because_half_a_clause_says_something_else() -> None:
    assert split_line(
        "Cut the bill by half, mostly by moving the batch jobs to cheaper machines", 30
    ) == ["Cut the bill by half"]


def test_an_empty_or_blank_line_gives_nothing() -> None:
    assert split_line("   ", 40) == [] and cut_clean("  ", 40) == ""
