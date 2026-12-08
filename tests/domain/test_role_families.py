"""Matching a title to a person's line of work (role families), not to literal words."""

from __future__ import annotations

import pytest

from outbound.domain.job_roles import Wish, match_strength, role_match
from outbound.domain.resume_glance import held_roles
from outbound.domain.role_families import families_of, normalise, related, titles_in, unplaced

PROFILE = {
    "roles_sought": ["GenAI Architect"],
    "technologies": ["LangChain", "LangGraph", "Python", "RAG"],
    "narrative": "Ten years building software; earlier, data engineering. Now LLM platforms.",
    "signature_title": ["GenAI Architect"],
}
GENAI = Wish.from_profile(PROFILE)
BACKEND = Wish.from_profile({"roles_sought": ["Backend Engineer"], "technologies": ["Go"]})

RESUME = """Ada Example
Agentic AI Engineer - Northwind Labs
2023 - Present
Built multi-agent systems.
Data Engineer, Contoso Data
2016 - 2019
Pipelines and warehouses.
Skills: Python, Spark, LangChain
"""


@pytest.mark.parametrize(
    "title",
    [
        "Agentic AI Engineer",
        "Forward Deployed Engineer (FDE)",
        "Forward-Deployed Engineer",
        "Senior Applied AI Engineer",
        "Staff Gen-AI Engineer",
        "LLM Platform Engineer",
        "AI Solutions Architect",
        "Machine Learning Engineer II",
        "Principal Agents Engineer",
        "Conversational AI Engineer",
        "Sr. NLP Engineer",
    ],
)
def test_the_same_line_of_work_is_close(title: str) -> None:
    assert match_strength(title, GENAI) == 3


def test_an_adjacent_family_is_related() -> None:
    assert match_strength("Data Engineer", GENAI) == 2
    assert match_strength("ML Platform Engineer", GENAI) == 2


@pytest.mark.parametrize(
    "title", ["Account Executive", "Sales Engineer", "AI Sales Engineer", "Technical Recruiter",
              "Marketing Manager", "Solutions Architect"]
)  # fmt: skip
def test_customer_side_and_unrelated_titles_stay_out(title: str) -> None:
    assert match_strength(title, GENAI) == 0


def test_a_backend_profile_does_not_get_ai_roles_close() -> None:
    assert match_strength("Agentic AI Engineer", BACKEND) < 3
    assert match_strength("Backend Engineer", BACKEND) == 3
    assert match_strength("Senior Staff Backend Engineer III", BACKEND) == 3


def test_a_skill_in_the_team_is_a_hint() -> None:
    wish = Wish(roles=("Backend Engineer",), skills=("Go",))
    assert match_strength("Engineer", wish, "Go services") == 1  # no family: the skill decides
    assert match_strength("Engineer", wish, "Payments") == 0


def test_the_resume_reads_titles_with_years() -> None:
    jobs = held_roles(RESUME, 2026)
    assert [(j.title, j.start, j.end) for j in jobs] == [
        ("Agentic AI Engineer", 2023, 2026),
        ("Data Engineer", 2016, 2019),
    ]


def test_a_resume_gives_the_current_line_close_and_the_older_one_related() -> None:
    wish = Wish.from_profile({}, RESUME, 2026)
    assert match_strength("LLM Engineer", wish) == 3
    assert match_strength("Analytics Data Engineer", wish) == 2
    assert match_strength("Frontend Engineer", wish) == 0


def test_saved_roles_win_over_the_resume() -> None:
    wish = Wish.from_profile({"roles_sought": ["Data Engineer"]}, RESUME, 2026)
    assert match_strength("Data Engineer", wish) == 3
    assert match_strength("Agentic AI Engineer", wish) == 2


# ------------------------------------------------------------------ the family table


@pytest.mark.parametrize(
    ("title", "family"),
    [
        ("Senior Software Engineer, Applied AI", "ai_apps"),
        ("Softwareentwickler Backend (m/w/d)", "backend"),
        ("Backend-Entwickler:in", "backend"),
        ("SDE-2", "software"),
        ("Sr. Data Engineer II", "data_eng"),
        ("MLOps Engineer", "ml_eng"),
        ("iOS Developer", "mobile"),
        ("SRE", "platform"),
        ("Engineering Manager", "eng_lead"),
        ("Forward-Deployed Software Engineer", "fde"),
    ],
)
def test_a_title_is_placed_in_its_family(title: str, family: str) -> None:
    assert family in families_of(title)


@pytest.mark.parametrize(
    "title", ["Sales Engineer", "Field Service Engineer", "Civil Engineer", "Data Entry Operator",
              "Security Guard", "AI Trainer", "Technical Recruiter"]
)  # fmt: skip
def test_false_friends_have_no_family(title: str) -> None:
    assert families_of(title) == ()


def test_seniority_and_levels_are_not_the_work() -> None:
    assert normalise("Staff Machine Learning Engineer III") == normalise("ML Engineer")


def test_related_families_carry_a_reason_and_titles_are_listed() -> None:
    assert "data_eng" in related("ml_eng") and related("ml_eng")["data_eng"]
    assert "fde" not in related("ai_apps")  # close, not merely related
    assert "Agentic AI Engineer" in titles_in("ai_apps")
    assert titles_in("nothing") == ()


def test_an_engineering_title_with_no_family_is_counted_for_the_table() -> None:
    families_of("Quantum Widget Engineer")
    assert any(t == "quantum widget engineer" for t, _ in unplaced(500))


def test_every_match_says_why() -> None:
    assert role_match("Agentic AI Engineer", GENAI).why.startswith("Same line of work")
    assert "Related" in role_match("Data Engineer", GENAI).why
    assert role_match("Account Executive", GENAI).why == ""


def test_a_job_beside_engineering_is_not_a_match_unless_it_is_asked_for() -> None:
    architect = Wish(roles=("GenAI Architect",))
    for title in (
        "Forward Deployed Product Manager",
        "AI Product Manager",
        "QA Data Analyst, GenAI",
        "Technical Program Manager, AI",
        "QA Engineer, AI",
    ):
        assert role_match(title, architect).strength == 0, title
    assert role_match("Forward Deployed Engineer", architect).strength == 3
    assert role_match("AI Product Manager", Wish(roles=("AI Product Manager",))).strength == 3
