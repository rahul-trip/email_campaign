"""A corporate person's draft proposes private terms and employers not to contact.
Synthetic data only."""

from __future__ import annotations

from outbound.services.setup_draft import _avoid_proposals

RESUME = """Asha Verma
Total Rewards Manager | Walmart Global Tech India | 2021 - present
HR Operations Specialist | Initech Private Limited | 2017 - 2021
"""


def test_the_current_group_is_ticked_and_former_employers_are_not() -> None:
    got = _avoid_proposals(
        [
            {"name": "Walmart Global Tech India", "current": True},
            {"name": "Initech Private Limited", "current": False},
            {"name": "Hooli", "current": False},  # not in the résumé
        ],
        RESUME,
    )
    current = [r for r in got if r["relation"] == "current"]
    assert {"walmart.com", "flipkart.com", "phonepe.com"} <= {r["domain"] for r in current}
    assert all(r["avoid"] for r in current)
    assert [r for r in got if r["relation"] == "former"] == [
        {"name": "Initech Private Limited", "domain": "", "relation": "former", "avoid": False}
    ]


def test_without_a_current_employer_from_the_model_the_resumes_latest_is_taken() -> None:
    got = _avoid_proposals(None, RESUME)
    current = [r for r in got if r["relation"] == "current"]
    assert current and all(
        r["avoid"] for r in current
    )  # a former employer may be listed too, not avoided
