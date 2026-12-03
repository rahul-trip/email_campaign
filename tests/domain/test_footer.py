"""The default footer (decision 49): never fails, the address is optional."""

from outbound.domain.footer import OPT_OUT, default_footer


def test_the_default_footer_names_the_legal_name_and_address_when_given() -> None:
    sender = {"legal_name": "Globex Ltd", "company_name": "Globex", "postal_address": "2 Dock Road"}
    assert default_footer(sender) == f"Globex Ltd, 2 Dock Road. {OPT_OUT}"


def test_without_a_legal_name_the_company_name_is_used_and_the_address_is_optional() -> None:
    assert default_footer({"company_name": "Globex", "postal_address": " "}) == f"Globex. {OPT_OUT}"


def test_with_nothing_given_the_footer_is_just_the_way_out() -> None:
    assert default_footer({}) == OPT_OUT
