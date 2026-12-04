"""What a LinkedIn connection note and first message may and may not say (message standard,
section 7.3)."""

from __future__ import annotations

import pytest

from outbound.domain.linkedin import MESSAGE_WORDS, NOTE_MAX_CHARS, lint_linkedin

NOTE = "Daniel, I read about the new Leeds battery site. I work on grid forecasting."
FIRST = " ".join(["word"] * 40) + "."
MESSAGE = f"Daniel, {FIRST}\n\n{' '.join(['word'] * 20)}. How do you handle it today?"


def lint(note: str = NOTE, message: str = MESSAGE, **kw: object) -> list[str]:
    return lint_linkedin(note, message, first_name="Daniel", **kw)  # type: ignore[arg-type]


def test_a_note_and_a_message_that_follow_every_rule_pass() -> None:
    assert lint() == []


# ------------------------------------------------------------------ the connection note


def test_a_note_of_exactly_the_limit_passes_and_one_character_more_fails() -> None:
    at_limit = "Daniel, " + "x" * (NOTE_MAX_CHARS - len("Daniel, "))
    assert len(at_limit) == NOTE_MAX_CHARS and lint(at_limit) == []
    (issue,) = lint(at_limit + "x")
    assert str(NOTE_MAX_CHARS) in issue


def test_an_empty_note_is_flagged() -> None:
    assert "empty" in lint("")[0]


def test_the_note_and_the_message_must_start_with_the_first_name() -> None:
    assert any("start with their first name" in i for i in lint("Saw the Leeds site."))
    assert any("start with their first name" in i for i in lint(message=MESSAGE[8:]))
    assert lint(message="Hi " + MESSAGE) == []  # a greeting word before the name is fine
    assert lint_linkedin("Saw the Leeds site.", MESSAGE) == []  # no name known: not checked


@pytest.mark.parametrize(
    "bad",
    [
        "Daniel, see https://acme.example for the story.",
        "Daniel, write to jane@acme.example about it.",
        "Daniel, call me on +44 7700 900123 about it.",
        "Daniel, our site acme.com has the numbers.",
    ],
)
def test_links_addresses_and_phone_numbers_are_flagged_in_the_note(bad: str) -> None:
    assert any("link, an address or a phone" in i for i in lint(bad))


@pytest.mark.parametrize(
    "bad",
    [
        "Daniel, the Leeds site is new — I work on forecasting.",
        "Daniel, the Leeds site is new \N{EN DASH} I work on forecasting.",
    ],
)
def test_a_dash_used_as_punctuation_is_flagged(bad: str) -> None:
    assert any("dash" in i for i in lint(bad))


@pytest.mark.parametrize(
    "bad",
    [
        "Daniel, congrats on the Leeds site.",
        "Daniel, I love what you're doing with storage.",
        "Daniel, your Leeds site is impressive.",
        "Daniel, an amazing battery site in Leeds.",
    ],
)
def test_flattery_is_flagged(bad: str) -> None:
    assert any("flatters" in i for i in lint(bad))


@pytest.mark.parametrize(
    "bad",
    [
        "Daniel, the Leeds site is new! I work on forecasting.",
        "Daniel, the Leeds site is new \U0001f680 I work on forecasting.",
        "Daniel, the **Leeds** site is new.",
        "Daniel, the Leeds site is new #energy",
        "Daniel, the Leeds site is new, @acme.",
    ],
)
def test_exclamations_emoji_markdown_hashtags_and_mentions_are_flagged(bad: str) -> None:
    assert lint(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "Daniel, can we book a call about the Leeds site?",
        "Daniel, I would like a quick chat about the Leeds site.",
        "Daniel, can I show you a demo of our forecasting?",
        "Daniel, here is our deck on the Leeds site.",
        "Daniel, our forecasting costs $500 a month.",
    ],
)
def test_a_meeting_ask_a_demo_or_a_price_is_flagged(bad: str) -> None:
    assert lint(bad)


def test_a_number_of_minutes_that_is_a_fact_is_not_a_meeting_ask() -> None:
    assert lint("Daniel, the Leeds site cut a 40 minutes job to five. I work on forecasting.") == []


def test_template_openers_are_flagged() -> None:
    assert lint("Daniel, I came across your profile and the Leeds site.")
    assert lint("Daniel, I'd like to add you to my professional network.")
    assert lint("Daniel, quick question about the Leeds site.")


# ------------------------------------------------------------------ the first message


def test_the_message_word_range_is_the_standard_s() -> None:
    assert MESSAGE_WORDS == (40, 90)


def test_a_message_that_is_too_short_or_too_long_is_flagged() -> None:
    assert any("words" in i for i in lint(message="Daniel, too short?"))
    long = f"Daniel, {' '.join(['word'] * 100)}.\n\nHow is it going?"
    assert any("words" in i for i in lint(message=long))


def test_a_message_of_exactly_40_and_90_words_passes() -> None:
    def make(total: int) -> str:
        filler = " ".join(["word"] * (total - 5))
        return f"Daniel, {filler}.\n\nHow is it going?"  # Daniel(1) + 4 closing words

    assert lint(message=make(40)) == []
    assert lint(message=make(90)) == []
    assert lint(message=make(91))
    assert lint(message=make(39))


def test_a_message_needs_two_or_three_short_paragraphs() -> None:
    one = f"Daniel, {FIRST} How do you handle it today?"
    assert any("paragraph" in i for i in lint(message=one))
    four = "\n\n".join(["Daniel, " + FIRST, "word. word.", "word word.", "How is it?"])
    assert any("paragraph" in i for i in lint(message=four))


def test_a_message_asks_exactly_one_question() -> None:
    none = MESSAGE.replace("?", ".")
    two = MESSAGE.replace("word. How", "word? Why? How")
    assert any("0 questions" in i for i in lint(message=none))
    assert any("2 questions" in i or "3 questions" in i for i in lint(message=two))


def test_the_message_has_no_call_demo_calendar_or_worth_20_minutes() -> None:
    for ask in (
        "Worth 20 minutes next week?",
        "Could we hop on a call?",
        "Here is my calendar.",
        "Want a demo?",
    ):
        assert lint(message=MESSAGE.replace("How do you handle it today?", ask)), ask


def test_the_message_is_checked_for_the_same_wording_as_the_note() -> None:
    for bad in (
        "Congrats on the site.",
        "I am reaching out about it.",
        "See https://acme.example.",
        "It is **big**.",
        "It is big — really big.",
    ):
        assert lint(message=MESSAGE.replace("word.\n\n", f"word. {bad}\n\n", 1)), bad


def test_a_job_seeker_may_not_say_passionate_but_a_seller_may_not_care() -> None:
    message = MESSAGE.replace("word.\n\n", "word. I am passionate about it.\n\n", 1)
    assert any("passionate" in i for i in lint(message=message, seeker=True))
    assert not any("passionate" in i for i in lint(message=message, seeker=False))


def test_a_language_name_with_a_hash_is_not_a_hashtag() -> None:
    message = MESSAGE.replace("word.\n\n", "word. I write C# and F#.\n\n", 1)
    assert lint(message=message) == []


def test_a_note_that_opens_with_saw_or_noticed_is_flagged() -> None:
    assert any("saw" in i for i in lint("Daniel, saw the new Leeds site. I follow grid news."))
    assert any("saw" in i for i in lint("Daniel, noticed the new Leeds site."))
    assert lint("Daniel, the new Leeds site pairs storage with solar.") == []


def test_a_guess_about_their_insides_is_flagged() -> None:
    assert lint("Daniel, the Leeds site probably doubles your scheduling work.")
    assert lint("Daniel, I'd guess the Leeds site is a lot to schedule.")
    assert lint("Daniel, the Leeds site must be a lot to trade.")


def test_stock_filler_is_flagged() -> None:
    assert lint(message=MESSAGE.replace("word.\n\n", "word. I keep thinking about it.\n\n", 1))


def test_a_note_that_is_too_long_loses_its_last_sentences_to_fit() -> None:
    from outbound.domain.linkedin import shorten_note

    first = "Daniel, the new Leeds battery site pairs storage with two solar farms."
    note = f"{first} I work on solar and wind forecasting for grid operators and follow trading."
    long = note + " " + "A long final sentence that would take the note well past the limit. " * 3
    assert len(long) > NOTE_MAX_CHARS
    assert shorten_note(long) == note
    assert shorten_note(note) == note  # fits: unchanged
    assert shorten_note("x " * 150) == ("x " * 150).strip()  # no sentence fits: unchanged
