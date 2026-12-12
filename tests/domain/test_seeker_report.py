"""The rules behind a job seeker's search report: role order, email badges, profile gaps and the
week's steps. Every person and company is invented."""

from __future__ import annotations

from outbound.domain.seeker_report import (
    EmailCheck,
    RoleRow,
    email_verdict,
    is_people_title,
    place_rank,
    profile_gaps,
    rank_roles,
    week_steps,
)


def role(
    title: str, place: str, strength: int, published: str = "", remote: str = "unknown"
) -> RoleRow:
    return RoleRow(
        company="Acme",
        domain="acme.example",
        title=title,
        place=place,
        remote=remote,
        published=published,
        url="https://acme.example/jobs/1",
        strength=strength,
        why="",
    )


WANTED = ["Pune", "India"]


def test_place_order_is_the_wanted_city_then_remote_then_the_country_then_abroad() -> None:
    assert place_rank("Pune", "no", WANTED) == 0
    assert place_rank("Remote", "yes", WANTED) == 1
    assert place_rank("Remote, India", "yes", WANTED) == 1
    assert place_rank("Chennai, India", "no", WANTED) == 2
    assert place_rank("Berlin, Germany", "no", WANTED) == 3
    assert place_rank("Remote, Germany", "yes", WANTED) == 3


def test_roles_are_ordered_by_strength_then_place_then_newest() -> None:
    rows = [
        role("Related abroad", "Berlin, Germany", 2, "2026-12-10"),
        role("Close abroad", "Berlin, Germany", 3, "2026-12-01"),
        role("Close remote", "Remote", 3, "2026-11-01", "yes"),
        role("Close in Pune old", "Pune", 3, "2026-10-01"),
        role("Close in Pune new", "Pune", 3, "2026-12-05"),
    ]
    order = [r.title for r in rank_roles(rows, WANTED)]
    assert order == [
        "Close in Pune new",
        "Close in Pune old",
        "Close remote",
        "Close abroad",
        "Related abroad",
    ]


def test_people_titles() -> None:
    assert is_people_title("Head of People Operations")
    assert is_people_title("HR Business Partner")
    assert is_people_title("Talent Acquisition Lead")
    assert not is_people_title("Chief Executive Officer")
    assert not is_people_title(None)


def test_an_email_to_the_wrong_kind_of_person_is_checked_first() -> None:
    verdict = email_verdict(EmailCheck("Chief Technology Officer", corporate=True))
    assert verdict.badge == "Check first"
    assert "not to HR" in verdict.reasons[0]
    assert email_verdict(EmailCheck("Chief Technology Officer", corporate=False)).ready


def test_a_clean_email_is_ready_and_flags_become_plain_reasons() -> None:
    assert email_verdict(EmailCheck("HR Director", corporate=True)).badge == "Ready"
    verdict = email_verdict(
        EmailCheck(
            "HR Director",
            corporate=True,
            flagged_reasons=("This note is too short.", "This note is too short."),
            proof_taken_down=True,
            skips=("the address is used without proof",),
        )
    )
    assert not verdict.ready
    assert verdict.reasons.count("This note is too short.") == 1
    assert any("taken down" in r for r in verdict.reasons)
    assert any("skipped" in r for r in verdict.reasons)


def test_a_draft_proof_page_is_not_a_problem() -> None:
    assert email_verdict(EmailCheck("HR Director", corporate=True, proof_taken_down=False)).ready


def test_profile_gaps_found_by_rules() -> None:
    gaps = profile_gaps(
        {
            "roles_sought": ["Total Rewards Manager"],
            "narrative": "A mid-level worker in operations looking for new work.",
            "signature_title": "Global Equity and HR Operations Manager for multinational firms",
            "value_propositions": ["Reliable and careful"],
        }
    )
    text = " ".join(g.what for g in gaps)
    assert "results with numbers" in text
    assert "mid-level" in text
    assert "Name the role you want" in text
    assert "Shorten your signature title" in text


def test_a_complete_profile_has_no_gaps() -> None:
    assert not profile_gaps(
        {
            "roles_sought": ["Total Rewards Manager"],
            "narrative": "I want to work as a Total Rewards Manager.",
            "signature_title": "Rewards Lead",
            "value_propositions": ["Cut payroll errors by 40%"],
        }
    )


def test_week_steps_only_those_that_apply() -> None:
    steps = week_steps(
        roles_to_apply=0, emails_ready=2, emails_to_check=0, linkedin_notes=0, gaps=0
    )
    assert len(steps) == 1 and "2 emails" in steps[0]
    assert (
        week_steps(roles_to_apply=0, emails_ready=0, emails_to_check=0, linkedin_notes=0, gaps=0)
        == []
    )
    full = week_steps(
        roles_to_apply=5, emails_ready=3, emails_to_check=1, linkedin_notes=20, gaps=2
    )
    assert len(full) == 5 and full[0].startswith("Fix 2 profile items")
    assert "15 LinkedIn notes" in full[-1]


def test_week_steps_use_singular_and_plural() -> None:
    one = week_steps(roles_to_apply=1, emails_ready=1, emails_to_check=1, linkedin_notes=1, gaps=0)
    assert "Read the 1 email marked Check first, and fix or reject it." in one
    assert "Send 1 LinkedIn note today, and mark it sent." in one
    many = week_steps(roles_to_apply=2, emails_ready=2, emails_to_check=2, linkedin_notes=2, gaps=0)
    assert "Read the 2 emails marked Check first, and fix or reject them." in many
    assert "Send 2 LinkedIn notes today, and mark them sent." in many
