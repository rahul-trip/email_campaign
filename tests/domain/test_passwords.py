"""The password rule: 8 to 128 characters with the four kinds, one plain message."""

import pytest

from outbound.domain.passwords import MAX_LENGTH, MIN_LENGTH, password_problem


def test_the_limits_are_the_common_rule() -> None:
    assert (MIN_LENGTH, MAX_LENGTH) == (8, 128)


@pytest.mark.parametrize(
    "password",
    ["Abcdef1!", "Plum kettle 7 lantern", "Ünï-cödé-9-Ab", "Zq9 mxtpw"],
)
def test_good_passwords_pass(password: str) -> None:
    assert password_problem(password, email="pat@example.com") is None


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("abcdefg1!", "Add an uppercase letter."),
        ("ABCDEFG1!", "Add a lowercase letter."),
        ("Abcdefgh!", "Add a number."),
        ("Abcdefg12", "Add a special character."),
        ("abcdefgh1!", "Add an uppercase letter."),
        ("abcdefghij", "Add an uppercase letter, a number and a special character."),
        ("Abcdefghi", "Add a number and a special character."),
        ("Ab1!", "Use at least 8 characters."),
        (
            "abc",
            "Use at least 8 characters. "
            "Also add an uppercase letter, a number and a special character.",
        ),
    ],
)
def test_one_message_names_what_is_missing(password: str, message: str) -> None:
    assert password_problem(password) == message


def test_a_space_inside_counts_as_special_and_unicode_letters_as_cased() -> None:
    assert password_problem("Éclair 9x") is None
    assert password_problem("éclair 9x") == "Add an uppercase letter."


def test_the_length_limit_is_128() -> None:
    ok = "Aa1!" + "x" * (MAX_LENGTH - 4)
    assert len(ok) == MAX_LENGTH and password_problem(ok) is None
    assert password_problem(ok + "x") == "Use at most 128 characters."


def test_common_and_simple_passwords_are_refused() -> None:
    assert "too common" in (password_problem("Password1!") or "")
    assert "too common" in (password_problem("P@ssw0rd") or "")
    assert "too common" in (password_problem("Aaaa1111!!!!") or "")


def test_the_email_name_is_refused() -> None:
    assert password_problem("Pat.Jones-1!", email="pat.jones@example.com") == (
        "Do not use your email address in the password."
    )
