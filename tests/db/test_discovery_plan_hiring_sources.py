"""The discovery plan (S7): a seller's plan never mentions the hiring sources; a job seeker's
lists them, first among the suited ones after the directory. Both are free."""

from __future__ import annotations

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from outbound.providers.pricing import DEFAULT_PRICES
from outbound.services.reports import ReportService
from outbound.services.workspaces import create_workspace

HIRING = {"hn_hiring", "hiring_boards"}


def test_a_sellers_plan_does_not_list_the_hiring_sources(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = create_workspace(factory, platform, "Sell Co", kind=WorkspaceKind.SELLER).id
    names = {s.source for s in ReportService(factory, ws).discovery_plan().sources}
    assert names == {"yc_directory", "techeu", "companies_house", "exa", "articles"}


def test_a_job_seekers_plan_lists_them_as_suited(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    sources = ReportService(factory, ws).discovery_plan().sources
    by_name = {s.source: s for s in sources}
    assert set(by_name) >= HIRING
    assert all(by_name[n].suited and by_name[n].why_not is None for n in HIRING)
    assert by_name["companies_house"].suited is False


def test_the_hiring_sources_are_free() -> None:
    assert DEFAULT_PRICES["hn_hiring:find"] == 0
    assert DEFAULT_PRICES["hiring_boards:find"] == 0


def test_a_plan_for_chosen_places_offers_the_briefs_places_and_says_where_it_looks(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    from outbound.domain.brief import Brief

    ws = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    with factory(ws) as uow:
        [campaign] = uow.campaigns.all()
        brief = Brief.from_json({"regions": ["India"], "remote": True, "company_type": "startup",
                                 "segments": ["AI"]})  # fmt: skip
        uow.campaigns.update(campaign.id, {"icp_brief": brief.to_json()})
        uow.commit()
    whole = ReportService(factory, ws).discovery_plan()
    assert whole.places == ["India", "Remote"] and whole.looking_in == ["India", "Remote"]
    techeu = next(s for s in whole.sources if s.source == "techeu")
    assert techeu.suited is False  # India and Remote: not Europe
    germany = ReportService(factory, ws).discovery_plan(["Germany"])
    assert germany.places == ["India", "Remote"]  # what can be chosen does not change
    assert germany.looking_in == ["Germany"]
    assert next(s for s in germany.sources if s.source == "techeu").suited is True
