"""The profile draft reads up to five more pages the site's own links name (one more credit)."""

from __future__ import annotations

from outbound.db.uow import UnitOfWorkFactory
from outbound.providers.errors import ProviderError
from outbound.providers.ports import PageLink, PageText
from tests.db.test_setup_draft import drafts, site, workspace  # noqa: F401
from tests.stages.fakes import FakeLlm, FakeSearch

HOME = "https://globex-sensors.com"


def linked_site() -> FakeSearch:
    return FakeSearch(
        pages={
            HOME: "Globex builds industrial sensors.",
            f"{HOME}/case-studies": "Case study: Initech cut downtime by 30 percent.",
            f"{HOME}/pricing": "Plans start at 500 pounds a month.",
        },
        links={
            HOME: [
                PageLink(text="Case studies", url=f"{HOME}/case-studies"),
                PageLink(text="Pricing", url=f"{HOME}/pricing"),
                PageLink(text="Log in", url=f"{HOME}/login"),
                PageLink(text="Partner", url="https://partner.com/customers"),
            ]
        },
    )


def test_pages_the_site_links_to_are_read_with_one_more_extract_and_reach_the_model(
    factory: UnitOfWorkFactory,
    workspace: str,  # noqa: F811
) -> None:
    search, llm = linked_site(), FakeLlm()
    result = drafts(factory, workspace, search=search, llm=llm).profile("globex-sensors.com")
    assert result.drafted
    assert len(search.extracted) == 2  # the five fixed pages, then at most one more credit
    assert sorted(search.extracted[1]) == [f"{HOME}/case-studies", f"{HOME}/pricing"]
    assert "Initech cut downtime" in llm.users["profile_draft"]
    assert f"{HOME}/pricing" in result.pages


def test_a_site_with_no_useful_links_is_read_from_the_five_fixed_pages_only(
    factory: UnitOfWorkFactory,
    workspace: str,  # noqa: F811
) -> None:
    search = site()
    assert drafts(factory, workspace, search=search).profile("globex-sensors.com").drafted
    assert len(search.extracted) == 1


def test_a_failed_extra_read_still_gives_a_draft(
    factory: UnitOfWorkFactory,
    workspace: str,  # noqa: F811
) -> None:
    class Failing(FakeSearch):
        def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
            if self.extracted:
                raise ProviderError("fake", "down")
            return super().extract(urls, links=links)

    base = linked_site()
    search = Failing(pages=base.pages, links=base.links)
    assert drafts(factory, workspace, search=search).profile("globex-sensors.com").drafted
