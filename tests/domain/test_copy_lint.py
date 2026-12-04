from __future__ import annotations

import dataclasses

import pytest

from outbound.domain.copy_lint import (
    ADVISORY_RULES,
    LintReport,
    LintRules,
    count_words,
    lint,
    reading_grade,
    unwrap,
)
from outbound.domain.editing import edit_distance
from outbound.domain.enums import WorkspaceKind
from tests.stages.fakes import GOOD_BODY as CORE

FOOTER = (
    "If this isn't relevant, reply 'no' and I won't email again.\nQuantra Ltd, 1 High St, Leeds."
)
GREETING, SIGNATURE = "Hi Jane,\n\n", "\n\nBest,\nSam Lee\nCPO, Quantra"
SUBJECT = "Leeds solar forecasts"


def issues(report: LintReport) -> set[str]:
    return {i.rule for i in report.issues}


def check(
    core: str = CORE,
    subject: str = SUBJECT,
    step: int = 0,
    footer: str | None = FOOTER,
    with_footer: bool = True,
    rules: LintRules | None = None,
) -> LintReport:
    """Lint the writer's paragraphs, in the whole email code would assemble around them."""
    body = f"{GREETING}{core}{SIGNATURE}"
    if footer is not None and with_footer:
        body = f"{body}\n\n-- \n{footer}"
    return lint(
        body=body, subject=subject, step=step, footer=footer, core=core, rules=rules or LintRules()
    )


def swapped(
    sentence: str, old: str = "The models plug into your dispatch tools in days, not months."
) -> str:
    assert old in CORE
    return CORE.replace(old, sentence)


def test_a_good_first_email_has_no_issues() -> None:
    report = check()
    assert issues(report) == set(), report.feedback()
    assert not report.flagged
    assert 50 <= report.word_count <= 90


def test_greeting_signature_and_footer_are_not_counted_towards_the_length() -> None:
    long_footer = "word " * 200
    report = check(footer=long_footer.strip())
    assert "length" not in issues(report)
    assert report.word_count == count_words(CORE)


@pytest.mark.parametrize(
    ("words", "step", "bad"),
    [
        (30, 0, True),
        (49, 0, True),
        (50, 0, False),
        (90, 0, False),
        (91, 0, True),
        (30, 1, False),
        (60, 1, True),
        (10, 1, True),
    ],
)
def test_length_limits_differ_for_a_first_email_and_a_follow_up(
    words: int, step: int, bad: bool
) -> None:
    core = ("word " * (words - 3)).strip() + " Can we talk?"
    assert ("length" in issues(check(core, step=step))) is bad


def test_the_first_email_length_follows_the_workspace_setting() -> None:
    short = ("word " * 37).strip() + " Can we talk?"  # 40 words
    assert "length" in issues(check(short))
    assert "length" not in issues(check(short, rules=LintRules.with_length(30, 100)))
    # A workspace that saved the old limits keeps them: a 55-word email is short for it.
    assert "length" in issues(check(CORE, rules=LintRules.with_length(120, 200)))


@pytest.mark.parametrize(
    ("subject", "bad"),
    [
        ("Leeds solar forecasts", False),
        ("Your Rotterdam site", False),
        ("Forecasts", False),
        ("Leeds solar forecasts and grid", True),  # five words
        ("This subject is much too long to read on a phone", True),
        ("solar forecast error", True),  # lower case
        ("Leeds Solar Forecasts", True),  # Title Case
        ("Re: Leeds forecasts", True),
        ("FWD: Leeds forecasts", True),
        ("Leeds forecasts!", True),
        ("Leeds forecasts?", True),
        ("Quick question", True),
        ("Cut costs 30%", True),
        ("Leeds SOLAR forecasts", True),
        ("Leeds API forecasts", False),  # an acronym is fine
        ("Leeds forecasts \U0001f680", True),
        ("", True),
    ],
)
def test_the_subject_is_one_to_four_sentence_case_words(subject: str, bad: bool) -> None:
    assert ("subject" in issues(check(subject=subject))) is bad


def test_a_job_seekers_subject_names_the_role_in_two_to_six_words() -> None:
    rules = LintRules.with_length(50, 125, WorkspaceKind.JOB_SEEKER)
    ok = "Backend engineer, payments"
    assert "subject" not in issues(check(subject=ok, rules=rules))
    assert "subject" in issues(check(subject="Hello", rules=rules))  # one word
    assert "subject" in issues(check(subject="Job application", rules=rules))
    assert "subject" in issues(check(subject="Opportunity at your company", rules=rules))


def test_a_dense_email_fails_the_reading_level() -> None:
    dense = (
        "Notwithstanding considerable methodological heterogeneity, organisational "
        "decarbonisation trajectories necessitate probabilistic generation forecasting "
        "infrastructure; consequently, interconnected stakeholders increasingly prioritise "
        "operationalised optimisation capabilities across heterogeneous portfolios, whereas "
        "institutional counterparties characteristically require interoperability. "
        "Would a conversation be worthwhile?"
    )
    found = issues(check(dense))
    assert {"reading_level", "sentence_length", "jargon"} <= found


def test_the_reading_grade_limit_is_eight_for_a_seller() -> None:
    assert reading_grade(CORE) <= 8
    heavy = swapped("Our organisation provides comprehensive operational forecasting capabilities.")
    assert "reading_level" in issues(check(heavy))


def test_a_sentence_over_25_words_fails_and_the_average_over_16_fails() -> None:
    long = swapped(
        "The models plug into your dispatch tools in days and not in months, so that your team "
        "can use them before the next quarter starts and the board asks again."
    )
    assert "sentence_length" in issues(check(long))
    assert "sentence_length" not in issues(check())


def test_a_paragraph_has_at_most_three_sentences_and_the_email_four_paragraphs() -> None:
    crowded = CORE.replace("\n\n", " ")
    assert "structure" in issues(check(crowded))
    five = "\n\n".join(
        [
            "One short line here.",
            "Two short lines here.",
            "Three here.",
            "Four here.",
            "Five here, ok?",
        ]
    )
    assert "structure" in issues(check(five))
    assert "structure" not in issues(check())


@pytest.mark.parametrize(("questions", "bad"), [(0, True), (1, False), (2, True), (3, True)])
def test_there_is_exactly_one_question(questions: int, bad: bool) -> None:
    core = CORE.replace("?", ".") + " Is it?" * questions
    assert ("call_to_action" in issues(check(core))) is bad


def test_the_question_is_the_last_sentence_and_not_a_bare_thoughts() -> None:
    moved = (
        CORE.replace(
            "Do you want better forecasts across the new sites this year?",
            "Do you want better forecasts?",
        )
        + " We are in Leeds."
    )
    assert "call_to_action" in issues(check(moved))
    assert "call_to_action" in issues(
        check(
            CORE.replace(
                "Do you want better forecasts across the new sites this year?", "Thoughts?"
            )
        )
    )


@pytest.mark.parametrize(
    "opener",
    [
        "I saw that Acme opened a Leeds office.",
        "We help fleets like yours.",
        "My team builds forecasts.",
        "Our models help.",
    ],
)
def test_a_sellers_opener_is_about_them_not_about_the_sender(opener: str) -> None:
    core = CORE.replace(
        "Acme's Leeds office opened last month, so your solar fleet now runs across more sites.",
        opener,
    )
    assert "opener" in issues(check(core))
    assert "opener" not in issues(check())


def test_a_job_seekers_note_may_open_with_i_saw() -> None:
    rules = LintRules.with_length(50, 125, WorkspaceKind.JOB_SEEKER)
    core = CORE.replace("Acme's Leeds office", "I saw that Acme's Leeds office")
    assert "opener" not in issues(check(core, rules=rules))


@pytest.mark.parametrize(
    "guess",
    [
        "I'd guess your team is stretched.",
        "That usually means more work.",
        "You probably feel it.",
        "I imagine it is hard.",
        "It must be busy.",
    ],
)
def test_a_guess_about_their_business_is_refused(guess: str) -> None:
    assert "banned_phrase" in issues(check(swapped(guess)))


def test_the_pattern_the_writer_repeated_is_refused() -> None:
    assert "banned_phrase" in issues(check(swapped("That changes the shape of what you schedule.")))
    assert "banned_phrase" in issues(check(swapped("Which is the interesting part.")))


def test_a_first_email_must_not_contain_a_link_but_a_follow_up_may() -> None:
    linked = CORE.replace("in days", "in days (see https://quantra.example/demo)")
    assert "links" in issues(check(linked))
    assert "links" in issues(check(CORE.replace("dispatch tools", "www.quantra.example")))
    assert "links" not in issues(check(linked, step=1))
    assert "links" in issues(check(CORE + " Book: bit.ly/x", step=1))
    assert "links" in issues(check(CORE + " See quantra.example/a?utm_source=x", step=1))


@pytest.mark.parametrize(
    "phrase",
    [
        "I hope this email finds you well",
        "Let's touch base",
        "leverage",
        "We see strong potential here",
        "Potential synergies include these",
        "It integrates seamlessly",
        "to empower your team",
        "I'm reaching out about this",
        "your impressive growth",
        "it is amazing",
        "a game-changer",
        "world-class forecasts",
        "the ROI is clear",
        "act now",
        "as we discussed",
        "just following up",
        "it is free",
        "I\u2019m reaching out",  # a curly apostrophe is read as straight
    ],
)
def test_phrases_that_read_as_machine_written_are_flagged(phrase: str) -> None:
    assert "banned_phrase" in issues(check(swapped(f"{phrase}.")))


def test_a_banned_word_inside_another_word_is_not_a_hit() -> None:
    innocent = swapped("Your Android users avoid the delays and the paradise.")
    assert "banned_phrase" not in issues(check(innocent))


@pytest.mark.parametrize(
    "bullet", ["• Forecasting", "- Forecasting", "* Forecasting", "1. Forecasting", "2) Dispatch"]
)
def test_a_list_is_flagged_but_a_hyphenated_word_is_not(bullet: str) -> None:
    assert "bullets" in issues(check(CORE + f"\n\n{bullet}\n{bullet}"))
    assert "bullets" not in issues(check(CORE.replace("day-ahead", "day-ahead and well-known")))


def test_markdown_is_flagged() -> None:
    assert "markdown" in issues(check(swapped("We work on **exactly** that.")))
    assert "markdown" in issues(check(swapped("We work on `that`.")))


def test_more_than_one_em_dash_is_flagged() -> None:
    one = CORE.replace("so your", "\u2014 so your")
    two = one.replace("For a UK", "\u2014 For a UK")
    assert "dashes" not in issues(check(one))
    assert "dashes" in issues(check(two))


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("Great news!", "typography"),
        ("Great news \U0001f680.", "typography"),
        ("Wait... really.", "typography"),
        ("The FORECAST is late.", "caps"),
        ("Our API is fast.", None),
        ("Hello\u00a0there.", "typography"),
        ("Dear {first_name}.", "placeholder"),
        ("TODO fix this.", "placeholder"),
        ("See [Company].", "placeholder"),
        ("Her wife is nice.", "personal"),
    ],
)
def test_typography_tokens_and_personal_facts(text: str, rule: str | None) -> None:
    found = issues(check(swapped(text)))
    if rule:
        assert rule in found
    else:
        assert not found & {"typography", "caps", "placeholder", "personal"}


def test_an_acronym_the_research_uses_is_not_shouting() -> None:
    core = swapped("The SCADA feeds plug in within days.")
    assert "caps" in issues(check(core))
    rules = dataclasses.replace(LintRules(), extra_caps=frozenset({"SCADA"}))
    assert "caps" not in issues(check(core, rules=rules))


def test_a_number_the_research_and_sender_do_not_give_is_invented() -> None:
    rules = dataclasses.replace(LintRules(), known_text="we cut error by a quarter, 12 sites")
    assert "number" in issues(check(swapped("We cut error by 47% for a UK trader."), rules=rules))
    assert "number" not in issues(check(swapped("We cut it across 12 sites."), rules=rules))
    assert "number" not in issues(check(rules=rules))  # no digits at all


def test_hard_wrapped_lines_are_joined_unless_it_is_a_list() -> None:
    assert (
        unwrap("One line\nstill the same paragraph.\n\nNext.")
        == "One line still the same paragraph.\n\nNext."
    )
    assert unwrap("Areas:\n- one\n- two") == "Areas:\n- one\n- two"


def test_the_old_three_liner_template_now_fails_on_length_only_as_advice() -> None:
    old = (
        "I saw that Acme opened a new Leeds office to run its solar fleet. Forecast errors on a "
        "fleet that size turn straight into trading losses. We cut forecast error by about a "
        "quarter for a UK trader. Would a short call next week make sense?"
    )
    assert "opener" in issues(check(old))


def test_a_missing_footer_is_flagged_but_none_expected_is_fine() -> None:
    assert "footer" in issues(check(with_footer=False))
    assert "footer" not in issues(check(footer=None))


def test_without_a_core_the_whole_body_minus_the_footer_is_measured() -> None:
    body = f"{GREETING}{CORE}{SIGNATURE}\n\n-- \n{FOOTER}"
    report = lint(body=body, subject=SUBJECT, step=0, footer=FOOTER)
    assert report.word_count == count_words(CORE)  # greeting, sign-off and signature are cut
    assert not report.flagged, report.feedback()


def test_custom_rules_change_the_limits() -> None:
    rules = LintRules(first_touch_words=(5, 20), banned_phrases=())
    report = lint(body="Hi Jane, can we talk?", subject="Hello there", step=0, rules=rules)
    assert issues(report) == set()


def test_the_report_serialises_for_storage_and_explains_itself() -> None:
    report = check(subject="Bad Subject Line")
    data = report.to_json()
    assert data["issues"][0]["rule"] == "subject"
    assert data["flagged"] is False  # a subject alone is advice, never a flag
    assert "sentence case" in report.feedback()


# ------------------------------------------------------------------ what may stop an approval


def old_style_email() -> str:
    """A draft the engine wrote before the message standard: long, lowercase subject."""
    paragraph = (
        "Acme's Leeds office opened last month, and from the outside it looks like the solar "
        "fleet is about to get a lot bigger, which usually shows up first in the forecasts and "
        "in the numbers that the people running dispatch are given every single morning."
    )
    return "\n\n".join([paragraph] * 3) + "\n\nWould a short call next week work?"


def test_style_rules_alone_never_flag_a_draft() -> None:
    report = check(old_style_email(), subject="leeds solar forecasts")
    assert {"length", "subject", "sentence_length"} <= issues(report)
    assert issues(report) <= ADVISORY_RULES
    assert not report.flagged  # approvable without a tick
    assert report.issues and not any(i.blocks for i in report.issues)


@pytest.mark.parametrize(
    ("core", "rule"),
    [
        (CORE + " See https://quantra.example/demo", "links"),
        (CORE + " Write to sam@quantra.example.", "address_in_body"),
        (swapped("We cut error by 47% for a UK trader."), "number"),
        (swapped("I hope this email finds you well."), "banned_phrase"),
    ],
)
def test_truth_and_safety_rules_still_flag_a_draft(core: str, rule: str) -> None:
    rules = dataclasses.replace(LintRules(), known_text="a quarter, 20 minutes")
    report = check(core, rules=rules)
    assert rule in issues(report)
    assert report.flagged


def test_a_missing_footer_still_flags() -> None:
    assert check(with_footer=False).flagged


# ------------------------------------------------------------------ edit distance


def test_an_unchanged_email_has_distance_zero_even_if_whitespace_differs() -> None:
    assert edit_distance("Hi Jane,\n\nHello.", "Hi Jane,   Hello. ") == 0.0


def test_a_small_edit_is_a_small_distance_and_a_rewrite_is_large() -> None:
    small = edit_distance(CORE, CORE.replace("Leeds", "Manchester"))
    big = edit_distance(CORE, "Completely different text about something else entirely.")
    assert 0 < small < 0.1
    assert big > 0.7


def test_distance_is_bounded() -> None:
    assert 0.0 <= edit_distance("abc", "xyz") <= 1.0
    assert edit_distance("", "") == 0.0


def test_an_email_address_in_the_body_is_flagged() -> None:
    assert "address_in_body" in issues(check(CORE + " Write to sam@quantra.example."))
    assert "address_in_body" not in issues(check())
