"""What code reads from a résumé at a glance. Every person here is invented."""

from outbound.domain.enums import Track
from outbound.domain.resume_glance import employer_name, glance, site_glance

RESUME = """Jo Onboard
Senior Backend Engineer | Pune, India
jo@example.com

Experience
Gridco — Senior Backend Engineer, 2019 \u2013 Present
Built forecasting pipelines in Python and Go on AWS; Kafka and PostgreSQL.
Paperworks — Software Developer, 2016 \u2013 2019
Skills: Python, Go, PostgreSQL, Kubernetes, Docker, Python
"""


def test_reads_name_role_years_and_skills() -> None:
    seen = glance(RESUME, 2026)
    assert seen.name == "Jo Onboard"
    assert seen.role == "Senior Backend Engineer"
    assert seen.years == 10  # 2016 to now
    assert seen.skills[:2] == ["Python", "PostgreSQL"]  # most named first
    assert "Go" in seen.skills
    assert len(seen.skills) <= 5


def test_years_the_resume_states_win_over_dates() -> None:
    seen = glance("Ana Example\nData engineer with 7+ years of experience.\n2010 - 2012 BSc", 2026)
    assert seen.years == 7
    assert seen.role == "Data engineer"


def test_name_and_role_on_one_line() -> None:
    seen = glance("Jo Onboard, backend engineer\nSix years in Python and Go.", 2026)
    assert seen.name == "Jo Onboard"
    assert seen.role == "Backend engineer"


def test_ordinary_words_are_not_skills() -> None:
    seen = glance("Kim Sample\nI like to go to market early. C grade in art.", 2026)
    assert "Go" not in seen.skills and "C" not in seen.skills


def test_nothing_readable_is_empty() -> None:
    assert glance("", 2026).empty
    assert glance("   \n", 2026).empty
    assert glance("curriculum vitae\n12345", 2026).empty


def test_role_and_employer_on_one_line_are_told_apart() -> None:
    for line in (
        "Associate Manager GenAI - Gridco Technologies LLC",
        "Associate Manager GenAI | Gridco Technologies Pvt Ltd",
        "Associate Manager GenAI at Gridco Technologies, Inc.",
        "Associate Manager GenAI \u2013 Gridco Technologies Ltd",
    ):
        seen = glance(f"Ana Example\n{line}\n2019 - Present", 2026)
        assert (seen.role, seen.employer) == ("Associate Manager GenAI", "Gridco Technologies"), (
            line
        )


def test_what_follows_a_role_is_an_employer_only_when_it_reads_as_one() -> None:
    assert glance("Ana Example\nBackend Engineer | Pune, India", 2026).employer == ""
    assert glance("Ana Example\nBackend Engineer - Remote", 2026).employer == ""
    assert glance("Ana Example\nBackend Engineer | Python | Go", 2026).employer == ""
    assert glance("Ana Example\nBackend Engineer - 2019 to 2024", 2026).employer == ""
    assert glance(RESUME, 2026).employer == ""  # the role's own line names no employer


def test_employer_name_drops_only_the_legal_form() -> None:
    assert employer_name("Gridco Private Limited") == "Gridco"
    assert employer_name("Gridco GmbH") == "Gridco"
    assert employer_name("Inclusive Labs") == "Inclusive Labs"  # "Inc" inside a word stays


def test_a_website_is_read_as_its_first_sentence() -> None:
    text = (
        "Home\nAbout\n\nAna builds data tools for energy teams. She writes about them here.\nMore"
    )
    assert site_glance(text) == "Ana builds data tools for energy teams."
    long = "Ana builds " + "very " * 40 + "long tools"
    cut = site_glance(long, limit=60)
    assert len(cut) <= 61 and cut.endswith("…") and not cut.endswith(" …")
    assert site_glance("Home\nAbout") == "" and site_glance(None) == ""


# ---------------------------------------------------------------- employers (made-up people)

CORPORATE_RESUME = """Jo Example
Total Rewards Manager - Total Rewards (Global Equity)
Acme Industries  2021 - Present
Led equity plans for 40 countries.
Analyst, Compensation
Globex Ltd  2016 - 2021
"""


def test_a_job_title_phrase_is_not_an_employer() -> None:
    from outbound.domain.resume_glance import employer_name

    assert employer_name("Total Rewards (Global Equity)", Track.CORPORATE) == ""
    assert employer_name("Global Equity", Track.CORPORATE) == ""
    assert employer_name("Acme Industries", Track.CORPORATE) == "Acme Industries"


def test_employers_come_from_the_dated_jobs_newest_first() -> None:
    from outbound.domain.resume_glance import employers_in

    assert employers_in(CORPORATE_RESUME, 2026) == [("Acme Industries", True), ("Globex", False)]


def test_the_draft_proposes_the_real_employers_not_the_title_phrase() -> None:
    from outbound.services.setup_draft import _avoid_proposals

    got = _avoid_proposals(
        [{"name": "Total Rewards (Global Equity)", "current": True}], CORPORATE_RESUME
    )
    named = {row["name"]: row["relation"] for row in got}
    assert named == {"Acme Industries": "current", "Globex": "former"}


def test_the_prompt_profile_hides_employers_in_the_about_text() -> None:
    from outbound.domain.profile_lists import for_prompt

    profile = {
        "track": "corporate",
        "narrative": "I run total rewards at Acme Corp and before at Globex.",
        "avoid_companies": [
            {"name": "Acme Corp", "domain": "acme.example", "relation": "current", "avoid": True},
            {"name": "Globex", "domain": "", "relation": "former", "avoid": False},
        ],
    }
    seen = for_prompt(profile)
    assert "Acme" not in seen["narrative"] and "Globex" not in seen["narrative"]
    assert "my current employer" in seen["narrative"]
    engineer = for_prompt({**profile, "track": "engineering"})
    assert "Acme Corp" in engineer["narrative"]


def test_only_the_newest_open_job_is_current() -> None:
    from outbound.domain.resume_glance import employers_in

    text = (
        "Total Rewards Manager | Acme Industries | 2022 - Present\n"
        "Compensation Analyst | Globex | 2018 - Present\n"
        "Analyst | Initech | 2015 - 2018\n"
    )
    got = employers_in(text, 2026)
    assert [c for _, c in got].count(True) == 1
    assert got[0][1] is True
