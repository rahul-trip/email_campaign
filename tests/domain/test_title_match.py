"""Matching a wanted title against a found one. Every title here is invented."""

import pytest

from outbound.domain.title_match import MATCH_MIN, agency_like, best_match, match_title, parse


def score(wanted: str, found: str, company: str | None = None) -> int:
    return match_title(wanted, found, company).score


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        ("Talent Acquisition Manager", "TA Manager"),
        ("Talent Acquisition Manager", "Talent Acquisition - Manager"),
        ("Head of Engineering", "Engineering Head"),
        ("Head of HR", "Head, Human Resources"),
        ("Chief Human Resources Officer", "CHRO"),
        ("HR Business Partner", "HRBP"),
        ("Recruiter", "Talent Partner"),
        ("Recruiter", "Talent Scout"),
        ("Recruiter", "Sourcer"),
        ("Recruiter", "Recruiting"),
        ("People Operations", "People Ops"),
        ("VP Engineering", "Vice President of Engineering"),
        ("CTO", "Chief Technology Officer"),
        ("Head of Learning and Development", "Head of L&D"),
    ],
)
def test_synonyms_and_word_order_are_exact(wanted: str, found: str) -> None:
    assert score(wanted, found) >= 92


def test_exact_beats_synonym_beats_related_function() -> None:
    exact = score("Talent Acquisition Manager", "Talent Acquisition Manager")
    near = score("Talent Acquisition Manager", "Recruiting Manager")
    related = score("Talent Acquisition Manager", "HR Manager")
    assert exact == 100 and near > related >= MATCH_MIN - 10
    assert related < near


def test_function_counts_more_than_seniority() -> None:
    same_function_lower = score("Head of Talent Acquisition", "Talent Acquisition Manager")
    other_function_same_level = score("Head of Talent Acquisition", "Head of Engineering")
    assert same_function_lower >= MATCH_MIN > other_function_same_level == 0


def test_a_junior_does_not_stand_in_for_a_manager() -> None:
    assert not match_title("Engineering Manager", "Software Engineer").matches
    assert match_title("Engineering Manager", "Director of Engineering").matches
    assert score("Engineering Manager", "VP Engineering") > score(
        "Engineering Manager", "Software Engineer"
    )


def test_a_senior_title_scores_a_little_lower_than_the_exact_tier() -> None:
    assert score("Recruiter", "Recruiter") > score("Recruiter", "Head of Talent")


@pytest.mark.parametrize(
    "found",
    [
        "Talent Show Producer",
        "Talent Booker",
        "Casting Director, Talent",
        "Strategic Sourcing Manager",
        "Procurement Sourcing Lead",
        "Supply Chain Sourcing Manager",
        "People Analytics Data Scientist",
    ],
)
def test_false_friends_do_not_match_recruiting(found: str) -> None:
    assert not match_title("Talent Acquisition Manager", found).matches
    assert not match_title("Recruiter", found).matches


def test_business_partner_alone_is_not_hr() -> None:
    assert parse("Business Partner").function is None
    assert parse("HR Business Partner").function == "hr"
    assert parse("HR Business Partner").tier == 1


def test_recruiters_do_not_answer_for_engineering() -> None:
    assert score("Head of Engineering", "Technical Recruiter") == 0
    assert score("CTO", "Head of Talent") == 0
    assert score("Head of Talent", "CTO") == 0


def test_engineering_seekers_may_write_to_recruiters_and_leaders_alike() -> None:
    wanted = ["Technical Recruiter", "Head of Engineering"]
    assert best_match(wanted, "Senior Recruiter").wanted == "Technical Recruiter"
    assert best_match(wanted, "VP Engineering").wanted == "Head of Engineering"


def test_corporate_families_and_chiefs() -> None:
    assert score("Head of Total Rewards", "Chief People Officer") == 0  # no rewards function here
    assert match_title("Head of HR", "Chief People Officer").matches
    assert match_title("Head of HR", "CPO").matches
    assert match_title("Head of Learning and Development", "Training Manager").matches
    assert not match_title("Head of Learning and Development", "Sales Manager").matches
    assert match_title("Finance Director", "Head of Finance").matches


def test_abbreviations_in_other_shapes() -> None:
    assert match_title("Head of HR India", "HR Head - India").matches
    assert match_title("Talent Acquisition Lead", "TA Lead").score >= 90
    assert match_title("Head of Engineering", "Dir. Eng.").matches
    assert match_title("Hiring Manager", "Hiring Manager").score == 100


def test_founders_match_founders_only() -> None:
    assert score("Founder", "Co-founder") >= 90
    assert score("Founder", "Co Founder & CEO") >= 80
    assert not match_title("Founder", "Software Engineer").matches


def test_empty_titles_never_match() -> None:
    assert match_title("Recruiter", None).score == 0
    assert match_title("Recruiter", "  ").score == 0
    assert match_title("", "Recruiter").score == 0
    assert best_match([], "Recruiter").score == 0


def test_agency_sounding_company_ranks_lower_and_says_so() -> None:
    inhouse = match_title("Recruiter", "Recruiter", "Acme Robotics")
    agency = match_title("Recruiter", "Technical Recruiter", "Northwind Staffing Solutions")
    assert agency_like("Northwind Staffing Solutions") and not agency_like("Acme Robotics")
    assert inhouse.score > agency.score
    assert "agency" in agency.reason


def test_the_reason_names_the_wanted_title() -> None:
    m = match_title("Talent Acquisition Manager", "Senior Recruiting Manager")
    assert m.reason.startswith("Matches 'Talent Acquisition Manager'")
    assert match_title("Recruiter", "Sales Manager").reason == ""


def test_customer_side_engineering_titles_do_not_match_engineering_leaders() -> None:
    assert not match_title("Head of Engineering", "Head of Solutions Engineering").matches
    assert not match_title("Engineering Manager", "Customer Support Engineering Manager").matches


def test_a_synonym_title_can_be_written_to_for_a_seeker() -> None:
    from outbound.domain.ranking import is_decision_maker

    wanted = ["Technical Recruiter", "Head of Engineering"]
    assert is_decision_maker("Talent Partner", wanted, seeker=True)
    assert is_decision_maker("Engineering Head", wanted, seeker=True)
    assert not is_decision_maker("Talent Show Producer", wanted, seeker=True)
    assert not is_decision_maker("Account Executive", wanted, seeker=True)


def test_defaults_tick_a_recruiter_a_head_and_a_talent_leader() -> None:
    from outbound.domain.enums import Track
    from outbound.domain.suggestions import mark_preselected_titles, titles_to_write_to

    for senior in (False, True):
        titles = [{"value": t} for t in titles_to_write_to(["Backend Engineer"], senior=senior)]
        mark_preselected_titles(titles, ["Backend Engineer"], Track.ENGINEERING)
        ticked = [t["value"] for t in titles if t.get("preselect")]
        assert ticked == ["Recruiter", "CTO", "Head of Talent Acquisition"] or set(ticked) == {
            "Recruiter", "CTO", "Head of Talent Acquisition"
        }  # fmt: skip
