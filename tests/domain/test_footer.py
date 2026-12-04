"""The default footer (decision 49): never fails, the address is optional."""

from outbound.domain.enums import WorkspaceKind
from outbound.domain.footer import (
    FOOTER_MARK,
    JOB_SEEKER_OPT_OUT,
    OPT_OUT,
    default_footer,
    signature_block,
    split_footer,
)


def test_the_default_footer_names_the_legal_name_and_address_when_given() -> None:
    sender = {"legal_name": "Globex Ltd", "company_name": "Globex", "postal_address": "2 Dock Road"}
    assert default_footer(sender) == f"{OPT_OUT}\nGlobex Ltd, 2 Dock Road"


def test_without_a_legal_name_the_company_name_is_used_and_the_address_is_optional() -> None:
    assert default_footer({"company_name": "Globex", "postal_address": " "}) == f"{OPT_OUT}\nGlobex"


def test_with_nothing_given_the_footer_is_just_the_way_out() -> None:
    assert default_footer({}) == OPT_OUT


def test_the_opt_out_is_plain_and_the_privacy_page_joins_the_identity_line() -> None:
    assert OPT_OUT == "If this isn't relevant, reply 'no' and I won't email again."
    sender = {
        "company_name": "Globex",
        "postal_address": "2 Dock Road",
        "privacy_url": "globex.example/privacy",
    }
    assert default_footer(sender).splitlines() == [
        OPT_OUT,
        "Globex, 2 Dock Road \u00b7 Privacy: globex.example/privacy",
    ]


def test_a_job_seekers_footer_is_only_the_way_out() -> None:
    sender = {"company_name": "Ana", "postal_address": "1 Road", "legal_name": "Ana Ltd"}
    assert default_footer(sender, WorkspaceKind.JOB_SEEKER) == JOB_SEEKER_OPT_OUT


def test_the_signature_is_a_sign_off_and_at_most_four_lines() -> None:
    sender = {
        "signature_name": "Maya Okoye",
        "signature_title": "Co-founder",
        "company_name": "Gridsense",
        "contact_info": "+44 20 7946 0000",
    }
    assert signature_block(sender).splitlines() == [
        "Best,",
        "Maya Okoye",
        "Co-founder",
        "Gridsense",
        "+44 20 7946 0000",
    ]
    # The company is not repeated when the title already says it; no contact line when none given.
    assert signature_block(
        {**sender, "signature_title": "CPO, Gridsense", "contact_info": ""}
    ).splitlines() == ["Best,", "Maya Okoye", "CPO, Gridsense"]
    assert len(signature_block(sender).splitlines()) - 1 <= 4


def test_a_job_seeker_signs_with_a_name_and_a_title_if_any() -> None:
    sender = {"signature_name": "Ana Souza", "signature_title": "", "company_name": "Ana Souza"}
    assert signature_block(sender, WorkspaceKind.JOB_SEEKER) == "Best,\nAna Souza"


def test_the_delimiter_has_a_trailing_space_and_old_drafts_are_still_split() -> None:
    assert FOOTER_MARK == "\n\n-- \n"
    assert split_footer(f"Hi\n\nBest,\nSam{FOOTER_MARK}the footer") == (
        "Hi\n\nBest,\nSam",
        FOOTER_MARK,
        "the footer",
    )
    assert split_footer("Hi\n\nSam\n\n--\nold footer")[2] == "old footer"  # saved before 2026-12-04
    assert split_footer("no footer here") == ("no footer here", "", "")
