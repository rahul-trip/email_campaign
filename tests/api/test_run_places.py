"""A job seeker points one discovery run at places (decision 79): the plan offers the job
search's own places and Remote, and says where a run for chosen places would look."""

from __future__ import annotations

# ruff: noqa: F811  (fixtures are imported from test_open_roles, then used by name)
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.brief import Brief
from tests.api.conftest import Api
from tests.api.test_open_roles import app, board, jo, seeker_ws  # noqa: F401


def test_a_job_seekers_plan_for_chosen_places_says_where_it_looks(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    with factory(seeker_ws) as uow:
        [campaign] = uow.campaigns.all()
        brief = Brief.from_json({"regions": ["India"], "remote": True, "segments": ["AI"]})
        uow.campaigns.update(campaign.id, {"icp_brief": brief.to_json()})
        uow.commit()
    whole = jo.get("/api/runs/plan").json()
    assert whole["places"] == ["India", "Remote"] and whole["looking_in"] == ["India", "Remote"]
    germany = jo.get("/api/runs/plan", params=[("places", "Germany"), ("places", " germany ")])
    assert germany.status_code == 200, germany.text
    assert germany.json()["looking_in"] == ["Germany"]  # tidied, once
    assert germany.json()["places"] == ["India", "Remote"]  # what may be chosen is unchanged
    too_many = jo.get("/api/runs/plan", params=[("places", f"P{n}") for n in range(9)])
    assert too_many.status_code == 422
