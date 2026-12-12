"""Corporate-track role matching: a manager title of another line is not a match."""

import pytest

from outbound.domain.job_roles import Wish, role_match

WISH = Wish.from_profile(
    {
        "track": "corporate",
        "roles_sought": [
            "Total Rewards Manager",
            "HR Operations Manager",
            "HRIS Manager",
            "People Operations Manager",
        ],
        "narrative": "Ten years in HR operations and rewards, with Training & Development.",
    }
)


@pytest.mark.parametrize(
    "title",
    [
        "Program Manager - Global Expansion",
        "Supply Chain Program Manager - Rack Integration",
        "General Manager - Corporate Development",
        "Senior Technical Program Manager",
        "Workplace Operations Manager",
        "Operations Manager, Strategic Partnerships",
        "Procurement Operations Lead",
        "Process Trainer - TL - Lending",
        "Senior Leadership Development Manager",
        "Learning and Development Manager",
    ],
)
def test_unrelated_titles_do_not_match(title: str) -> None:
    assert role_match(title, WISH).strength == 0


@pytest.mark.parametrize(
    "title",
    [
        "Manager - Compensation & Benefits",
        "Senior Manager, Total Rewards Operations",
        "Compensation Program Manager",
        "Manager, HR Operations (APJC)",
        "Manager, People Operations (APJC)",
        "Global People Operations - Systems Administrator",
        "Senior Director, Global HR Operations",
        "People Operations Specialist (Payroll & Compensation)",
        "Senior Associate, HR Shared Services",
        "Director, Total Rewards, Systems & Analytics",
        "Head of Global Payroll and Stock Admin",
    ],
)
def test_close_titles_match(title: str) -> None:
    assert role_match(title, WISH).strength > 0


def test_general_manager_wish_still_matches_management() -> None:
    wish = Wish.from_profile({"track": "corporate", "roles_sought": ["Operations Head"]})
    assert role_match("General Manager", wish).strength > 0
