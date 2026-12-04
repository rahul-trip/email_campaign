"""What code reads from a résumé at a glance. Every person here is invented."""

from outbound.domain.resume_glance import glance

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
