import json

from outbound.domain.private_terms import (
    MAX_TERM_CHARS,
    MAX_TERMS,
    PrivateTerm,
    found_in,
    parse_terms,
    replace,
    verified_terms,
)

RESUME = "Led Project Bluebird,\nthe pay review tool at Examplecorp."
SHORT = PrivateTerm("Bluebird", "an internal tool")
LONG = PrivateTerm("Project Bluebird", "a pay review programme")


def row(term: str, phrase: str = "an internal tool", quote: str = "") -> dict[str, str]:
    return {"term": term, "safe_phrase": phrase, "quote": quote}


def test_bad_rows_are_dropped_and_good_ones_kept() -> None:
    stored = [
        None,
        "text",
        {"term": 3, "safe_phrase": "x"},
        row("a"),
        row("x" * (MAX_TERM_CHARS + 1)),
        row("Nophrase", ""),
        row("Echo", "the echo system"),
        row("  Blue   Bird "),
        row("blue bird", "second"),
    ]
    assert parse_terms(json.dumps(stored)) == [PrivateTerm("Blue Bird", "an internal tool")]
    assert parse_terms("{not json") == []
    assert parse_terms({"term": "x"}) == []
    assert parse_terms(None) == []


def test_a_phrase_that_says_another_term_is_dropped() -> None:
    rows = [row("Bluebird"), row("Kestrel", "the Bluebird successor")]
    assert [t.term for t in parse_terms(rows)] == ["Bluebird"]


def test_the_number_of_terms_is_capped() -> None:
    assert len(parse_terms([row(f"term{i}") for i in range(MAX_TERMS + 5)])) == MAX_TERMS


def test_only_proposals_quoted_from_the_resume_are_kept() -> None:
    proposals = [
        row("Project Bluebird", quote="led project bluebird, the pay"),
        row("Kestrel", quote="Built Kestrel"),
        row("Examplecorp"),
    ]
    assert [t.term for t in verified_terms(proposals, RESUME)] == ["Project Bluebird"]


def test_replacement_is_whole_word_any_case_longest_first() -> None:
    text = "PROJECT  bluebird and Bluebird, not Bluebirds."
    assert replace(text, [SHORT, LONG]) == (
        "a pay review programme and an internal tool, not Bluebirds."
    )
    assert replace(text, []) == text
    assert replace("Used C++.", [PrivateTerm("C++", "a language")]) == "Used a language."


def test_found_in_lists_what_is_still_there() -> None:
    assert found_in("our project bluebird", [SHORT, LONG]) == ["Bluebird", "Project Bluebird"]
    assert found_in(replace(RESUME, [SHORT, LONG]), [SHORT, LONG]) == []
