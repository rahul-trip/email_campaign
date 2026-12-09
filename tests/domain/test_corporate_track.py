"""The corporate track (phase 6l): how it is assigned, what it matches and who it writes to.
Every person, résumé and title here is made up."""

from __future__ import annotations

import pytest

from outbound.domain.copy_lint import is_peer_title
from outbound.domain.enums import Track
from outbound.domain.job_roles import Wish, role_match
from outbound.domain.ranking import (
    is_decision_maker,
    is_role,
    never_target,
    seniority_of,
    wanted_index,
)
from outbound.domain.resume_glance import glance
from outbound.domain.role_families import CORPORATE_FAMILIES, HIRERS, families_of
from outbound.domain.suggestions import (
    is_grade_title,
    looks_like_job_title,
    places_in,
    quick_years,
    titles_to_write_to,
)
from outbound.domain.track import assign_track, public_profile, track_of, with_track

CORPORATE = Track.CORPORATE
RESUME = """Sam Sample
Total Rewards Specialist - Examplecorp
2021 - Present
Run salary benchmarking and equity administration in Workday.
HR Executive - Sampleworks
2018 - 2021
"""
ENGINEER_RESUME = """Alex Example
Backend Engineer - Examplecorp
2020 - Present
Built the Workday and SAP integrations in Python.
"""


@pytest.mark.parametrize(
    ("title", "family"),
    [
        ("Total Rewards Manager", "hr_total_rewards"),
        ("Senior Analyst, Compensation & Benefits", "hr_total_rewards"),
        ("Global Equity Lead", "hr_total_rewards"),
        ("HRIS Analyst", "hr_ops_hris"),
        ("Manager - HR Ops", "hr_ops_hris"),
        ("Process Excellence Lead", "ops_process_gbs"),
        ("L&D Specialist", "learning_dev"),
        ("Learning and Development Partner", "learning_dev"),
    ],
)
def test_corporate_families(title: str, family: str) -> None:
    assert family in families_of(title, CORPORATE)
    assert families_of(title) == ()  # never an engineering family


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineer, HRIS",
        "SuccessFactors Developer",
        "Compensation Sales Manager",
        "Talent Acquisition Specialist",
        "Machine Learning Engineer",
    ],
)
def test_not_corporate_work(title: str) -> None:
    assert families_of(title, CORPORATE) == ()


def test_the_hirers_cover_every_family_and_are_job_titles() -> None:
    assert set(HIRERS) == {f.code for f in CORPORATE_FAMILIES}
    for hirers in HIRERS.values():
        for title in (*hirers.functional_head, *hirers.india_head, *hirers.talent):
            assert is_role(title, CORPORATE), title
            assert not never_target(title), title


def test_the_track_comes_from_job_titles() -> None:
    assert assign_track({"roles_sought": ["Total Rewards Manager"]}) == (
        CORPORATE,
        "hr_total_rewards",
    )
    assert assign_track({}, RESUME, 2026) == (CORPORATE, "hr_total_rewards")
    asked = {"roles_sought": ["Backend Engineer"]}
    assert assign_track(asked, RESUME, 2026)[0] is Track.ENGINEERING
    assert assign_track({}, ENGINEER_RESUME, 2026) == (Track.ENGINEERING, "backend")
    assert assign_track({"technologies": ["Workday", "SAP"]}) == (Track.ENGINEERING, "")
    assert track_of({}) is Track.ENGINEERING


def test_staff_set_values_are_kept() -> None:
    locked = {"track": "corporate", "family": "learning_dev", "track_locked": True,
              "roles_sought": ["Backend Engineer"]}  # fmt: skip
    assert with_track(locked) == locked
    assert public_profile(locked) == {"roles_sought": ["Backend Engineer"]}


def _wish(roles: list[str], resume: str, **extra: object) -> Wish:
    profile = with_track({"roles_sought": roles, **extra}, resume, 2026)
    return Wish.from_profile(profile, resume, 2026)


def test_corporate_matching() -> None:
    wish = _wish(["Total Rewards Manager"], RESUME, technologies=["Workday"])
    assert wish.track is CORPORATE
    assert role_match("Total Rewards Manager", wish).strength == 3
    assert role_match("Compensation & Benefits Lead", wish).strength == 3
    assert role_match("Global Equity Program Manager", wish).strength == 3
    assert role_match("HR Operations Manager", wish).strength == 2
    assert role_match("HRIS Analyst", wish).strength == 2
    for title in ("Software Engineer", "Sales Manager", "Workday Developer", "Product Manager",
                  "Talent Acquisition Lead"):  # fmt: skip
        assert role_match(title, wish).strength == 0, title


def test_an_engineer_who_lists_workday_and_sap_gets_no_hr_roles() -> None:
    wish = _wish(["Backend Engineer"], ENGINEER_RESUME, technologies=["Workday", "SAP", "Python"])
    assert wish.track is Track.ENGINEERING
    main, history = wish.families()
    assert not {f.code for f in CORPORATE_FAMILIES} & (main | set(history))
    for title in ("HRIS Analyst", "HR Operations Manager", "Workday Lead", "SAP HR Specialist",
                  "Total Rewards Manager"):  # fmt: skip
        assert role_match(title, wish).strength == 0, title
    assert role_match("Backend Engineer", wish).strength == 3


def test_corporate_contacts() -> None:
    wanted = titles_to_write_to(["Total Rewards Manager"], CORPORATE)
    assert wanted[0] == "Recruiter" and "Head of Total Rewards" in wanted  # recruiters first
    assert wanted.index("Head of Total Rewards") < wanted.index("Head of HR")
    assert titles_to_write_to(["Total Rewards Manager"], CORPORATE, senior=True)[0] == (
        "Head of Total Rewards"
    )
    assert "Chief Human Resources Officer" in wanted and "Talent Acquisition Manager" in wanted
    how = {"seeker": True, "track": CORPORATE}
    assert wanted_index("CHRO", wanted, **how) < len(wanted)  # type: ignore[arg-type]
    for title in ("Head of People", "VP Talent", "CPO", "HR Director"):
        assert is_decision_maker(title, wanted, **how), title  # type: ignore[arg-type]
    for title in ("VP Sales", "Chief Technology Officer", "Director of Engineering", "CEO"):
        assert not is_decision_maker(title, wanted, **how), title  # type: ignore[arg-type]
    assert not is_decision_maker("HR Business Partner", (), **how)  # type: ignore[arg-type]
    assert seniority_of("HR Business Partner", CORPORATE) == "manager"
    # An engineer seeker reads these as before.
    assert not is_decision_maker("Head of People", (), seeker=True)
    assert is_decision_maker("VP Engineering", (), seeker=True)


def test_peers() -> None:
    assert is_peer_title("HR Analyst", CORPORATE)
    assert not is_peer_title("Total Rewards Lead", CORPORATE)
    assert not is_peer_title("HR Analyst")  # engineer seekers: unchanged


def test_corporate_suggestions() -> None:
    assert not is_grade_title("Total Rewards Manager", CORPORATE)
    assert is_grade_title("Total Rewards Manager")  # the engineering reading, unchanged
    for grade in ("Senior Associate", "Assistant Manager", "Consultant"):
        assert is_grade_title(grade, CORPORATE), grade
    assert looks_like_job_title("Learning and Development Manager", CORPORATE)
    assert quick_years(CORPORATE)[-1]["value"] == 25
    assert quick_years()[-1]["value"] == 15
    seen = glance(RESUME, 2026, track=CORPORATE)
    assert seen.role == "Total Rewards Specialist"
    assert "Workday" in seen.skills and "Equity Administration" in seen.skills


def test_indian_cities_are_offered_and_matched_for_corporate_only() -> None:
    words = "Hybrid in Gurugram or Bangalore, India"
    assert places_in(words) == ["India"]
    assert places_in(words, Track.CORPORATE) == ["Delhi NCR", "Bengaluru", "India"]


HR_RESUME = """Alex Example
Total Rewards | Global Equity | Stock Administration

Manager \N{EN DASH} Total Rewards (Global Equity)    Apr 2021 \N{EN DASH} Present
Led equity administration and compensation and benefits reviews.
Analyst II \N{EN DASH} Total Rewards (Global Equity)    Nov 2019 \N{EN DASH} Apr 2021
Global HR Operations Specialist (Stock Admin)    Jun 2015 \N{EN DASH} Oct 2019
Senior Customer Support Officer \N{EN DASH} Example Bank    Jun 2006 \N{EN DASH} Jul 2013
Skills: payroll, HRIS, talent acquisition, process excellence
"""
DATED_ENGINEER_RESUME = """Sam Sample
Senior Software Engineer    Jan 2020 \N{EN DASH} Present
Backend engineer building APIs in Python. Skills: Python, Go, Kubernetes
Software Engineer \N{EN DASH} Gridco    Jun 2015 \N{EN DASH} Dec 2019
"""
MIXED_RESUME = DATED_ENGINEER_RESUME + "Worked with payroll and HRIS vendors.\n"


def test_dated_corporate_lines_keep_the_whole_title() -> None:
    from outbound.domain.resume_glance import held_roles

    titles = [r.title for r in held_roles(HR_RESUME, 2026, CORPORATE)]
    assert "Manager \N{EN DASH} Total Rewards (Global Equity)" in titles
    assert len(titles) == 4


def test_hr_resume_with_real_job_lines_is_corporate() -> None:
    track, family = assign_track({}, HR_RESUME, 2026)
    assert track is CORPORATE and family


def test_text_signal_rescues_untitled_resume() -> None:
    text = "Alex\nTotal rewards, compensation and benefits, payroll, HRIS, equity administration\n"
    assert assign_track({}, text, 2026)[0] is CORPORATE


def test_engineer_and_mixed_stay_engineering() -> None:
    assert assign_track({}, DATED_ENGINEER_RESUME, 2026)[0] is Track.ENGINEERING
    assert assign_track({}, MIXED_RESUME, 2026)[0] is Track.ENGINEERING


def test_the_draft_uses_the_corporate_prompts_for_the_hr_resume() -> None:
    from outbound.prompts import seeker_corporate
    from outbound.prompts.tracks import profile_for

    assert profile_for(assign_track({}, HR_RESUME, 2026)[0]) is seeker_corporate


@pytest.mark.parametrize(
    "junk",
    [
        "Acme Retail Inc. Global retail leader",
        "Basic Six Sigma White Belt E\ufb00ective Time Management",
        "Operations Management Process Management Training & Development",
        "Head of the very long department of many different things",
    ],
)
def test_corporate_junk_is_not_a_job_title(junk: str) -> None:
    from outbound.domain.suggestions import looks_like_job_title

    assert not looks_like_job_title(junk, Track.CORPORATE)


def test_a_title_loses_a_trailing_month_and_ligatures() -> None:
    from outbound.domain.resume_glance import clean_corporate_title

    assert (
        clean_corporate_title("Global HR Operations Analyst Jul") == "Global HR Operations Analyst"
    )
    assert (
        clean_corporate_title("E\ufb00ective Total Rewards Manager")
        == "Effective Total Rewards Manager"
    )


def test_corporate_ticks_up_to_five_roles_of_the_line_of_work() -> None:
    from outbound.domain.suggestions import mark_preselected_roles

    roles = [{"value": "Total Rewards Manager", "group": "current"}] + [
        {"value": f"Same {n}", "group": "same"} for n in range(6)
    ]
    mark_preselected_roles(roles, Track.CORPORATE)
    assert sum(1 for r in roles if r.get("preselect")) == 5
    plain = [dict(r) for r in roles]
    for r in plain:
        r.pop("preselect", None)
    mark_preselected_roles(plain)
    assert sum(1 for r in plain if r.get("preselect")) == 3
