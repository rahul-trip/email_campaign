"""Choosing where to look for companies, and how a company found twice is recognised."""

from __future__ import annotations

import pytest

from outbound.domain.brief import Brief
from outbound.domain.discovery import (
    ARTICLES,
    CH,
    EXA,
    HIRING_BOARDS,
    HN_HIRING,
    ROLE_SEARCH,
    SEEKER_SOURCES,
    SOURCE_ORDER,
    TECHEU,
    YC,
    SourceYield,
    aims_at,
    article_queries,
    cover_regions,
    is_europe,
    name_key,
    plan_sources,
    search_terms,
    share,
    website_from_links,
)
from outbound.domain.enums import CandidateVerdict, WorkspaceKind

STARTUPS = Brief.from_json(
    {
        "company_type": "startup",
        "keywords": ["energy forecasting", "grid analytics"],
        "segments": ["start-ups"],
        "regions": ["Europe", "US"],
        "source_hints": ["funding round-ups"],
    }
)


def test_a_company_is_recognised_whatever_its_legal_suffix_or_case() -> None:
    assert name_key("Acme Energy Ltd.") == name_key("ACME energy") == "acme energy"
    assert name_key("Grid & Co GmbH") == name_key("grid and co")
    assert name_key("  ") == ""


def test_start_ups_are_looked_for_in_the_yc_directory_before_articles() -> None:
    assert plan_sources(STARTUPS, available={YC, ARTICLES}) == [YC, ARTICLES]


def test_a_brief_for_established_firms_skips_start_up_directories() -> None:
    sme = Brief.from_json({"company_type": "sme", "keywords": ["utilities"]})
    assert plan_sources(sme, available={YC, ARTICLES}) == [ARTICLES]
    assert plan_sources(Brief(), available={YC, ARTICLES}) == [YC, ARTICLES]  # "any"
    assert plan_sources(STARTUPS, available={YC}) == [YC]  # no web search set up


def test_article_searches_combine_what_they_do_who_they_are_and_where() -> None:
    queries = article_queries(STARTUPS, used=[], limit=3)
    assert queries[0] == "energy forecasting start-ups in Europe"
    assert queries[1] == "energy forecasting start-ups in US"
    assert queries[2] == "grid analytics start-ups in Europe"
    later = article_queries(STARTUPS, used=queries, limit=10)
    assert not set(later) & set(queries)
    assert "funding round-ups energy forecasting start-ups" in later  # a kind of list page


def test_a_brief_with_nothing_to_search_gives_no_queries() -> None:
    assert article_queries(Brief(), used=[], limit=3) == []


def test_verdicts_are_the_closed_set_stored_with_each_candidate() -> None:
    assert {v.value for v in CandidateVerdict} == {
        "accepted",
        "rejected",
        "unresolved",
        "already_lead",
        "over_limit",
        "unscreened",
    }


ALL = {YC, CH, EXA, ARTICLES}
UK_SME = Brief.from_json(
    {"company_type": "sme", "regions": ["United Kingdom"], "industry_codes": ["35110"]}
)


def test_the_uk_register_is_searched_only_for_a_uk_brief_with_industry_codes() -> None:
    assert plan_sources(UK_SME, available=ALL) == [CH, EXA, ARTICLES]
    no_codes = Brief.from_json({"company_type": "sme", "regions": ["UK"]})
    assert CH not in plan_sources(no_codes, available=ALL)
    abroad = Brief.from_json({"regions": ["Germany"], "industry_codes": ["35110"]})
    assert CH not in plan_sources(abroad, available=ALL)
    for place in ("GB", "England", "Scotland", "the UK"):
        brief = Brief.from_json({"regions": [place], "industry_codes": ["35110"]})
        assert CH in plan_sources(brief, available=ALL), place


def test_lookalike_search_is_used_whenever_its_key_is_set() -> None:
    assert plan_sources(STARTUPS, available=ALL) == [YC, EXA, ARTICLES]
    assert EXA not in plan_sources(STARTUPS, available={YC, ARTICLES})


def test_sources_whose_leads_qualify_more_often_are_asked_first() -> None:
    yields = {YC: SourceYield(found=40, qualified=2), ARTICLES: SourceYield(found=40, qualified=12)}
    assert plan_sources(STARTUPS, available=ALL, yields=yields) == [ARTICLES, EXA, YC]


def test_too_little_history_does_not_change_the_order() -> None:
    yields = {YC: SourceYield(found=3, qualified=0), ARTICLES: SourceYield(found=4, qualified=4)}
    assert plan_sources(STARTUPS, available=ALL, yields=yields) == [YC, EXA, ARTICLES]


def test_a_good_source_gets_a_bigger_share_and_a_poor_one_a_smaller_but_never_none() -> None:
    yields = {
        YC: SourceYield(found=50, qualified=1),  # 2%
        ARTICLES: SourceYield(found=50, qualified=39),  # 78%
        EXA: SourceYield(found=50, qualified=20),  # 40%, the average
    }
    assert share(ARTICLES, yields) == pytest.approx(1.95)
    assert share(YC, yields) == 0.5  # 0.05 of the average, but never less than half
    assert share(EXA, yields) == pytest.approx(1.0)
    assert share(CH, yields) == 1.0  # nothing known yet
    assert share(YC, {}) == 1.0


PAGE = "https://list.example/grid-operators"


@pytest.mark.parametrize(
    ("name", "links", "expected"),
    [
        # The link's own domain is the company's name.
        ("Fingrid", [("Finland", "https://www.fingrid.fi/en/")], "fingrid.fi"),
        # The name's words on a link to a site's front page.
        ("Austrian Power Grid AG", [("Austrian Power Grid", "https://www.apg.at/")], "apg.at"),
        # The same words on a link into somebody else's article are not the company's site.
        ("Statkraft", [("Statkraft", "https://news.example/story/statkraft-profits")], None),
        # Links to the page's own site, to platforms, and to free mail never count.
        (
            "Fingrid",
            [
                ("Fingrid", "https://list.example/fingrid"),
                ("Fingrid", "https://www.linkedin.com/company/fingrid"),
            ],
            None,
        ),
        # Two sites that both fit the name are not clear enough to take.
        ("Acme", [("Acme", "https://acme.com/"), ("Acme", "https://acme.io/")], None),
        # A domain that is the name beats a front-page link that only says it.
        ("Acme", [("Acme", "https://other.com/"), ("see", "https://acme.com/about")], "acme.com"),
        ("", [("x", "https://x.com/")], None),
        # A name too short to tell sites apart (the live run matched "E" to e.org).
        ("E", [("E", "https://www.e.org/")], None),
        ("RWE", [("RWE", "https://www.rwe.com/")], "rwe.com"),
    ],
)
def test_a_companys_own_website_is_taken_from_the_page_that_names_it_only_when_clear(
    name: str, links: list[tuple[str, str]], expected: str | None
) -> None:
    assert website_from_links(name, PAGE, links) == expected


EVERY = {YC, TECHEU, CH, EXA, ARTICLES}


def _startups(*regions: str) -> Brief:
    return Brief.from_json(
        {"company_type": "startup", "keywords": ["fintech"], "regions": list(regions)}
    )


def test_the_european_index_is_asked_only_when_the_brief_takes_in_europe() -> None:
    assert plan_sources(_startups("US", "India"), available=EVERY) == [YC, EXA, ARTICLES]
    assert plan_sources(_startups("Europe"), available=EVERY) == [YC, TECHEU, EXA, ARTICLES]
    assert TECHEU in plan_sources(_startups("US", "Germany"), available=EVERY)
    assert TECHEU in plan_sources(_startups("the UK"), available=EVERY)  # Tech.eu covers the UK
    assert TECHEU in plan_sources(_startups("Nordics"), available=EVERY)
    assert TECHEU not in plan_sources(_startups(), available=EVERY)  # nowhere said
    sme = Brief.from_json({"company_type": "sme", "regions": ["Europe"]})
    assert TECHEU not in plan_sources(sme, available=EVERY)  # a start-up index


def test_europe_is_recognised_by_its_name_parts_and_countries() -> None:
    assert is_europe(["EU"]) and is_europe(["the Netherlands"]) and is_europe(["DACH"])
    assert is_europe(["Scotland"]) and not is_europe(["US", "India", "Singapore"])


def test_every_region_of_the_brief_gets_a_list_search_aimed_at_it() -> None:
    brief = _startups("US", "India")
    queries = article_queries(brief, used=[], limit=10)
    assert "Indian fintech start-ups list" in queries
    assert "US fintech start-ups list" in queries
    europe = article_queries(_startups("US", "Europe"), used=[], limit=10)
    assert "European fintech start-ups list" in europe


def test_a_search_names_a_region_by_its_name_adjective_or_a_main_city() -> None:
    assert aims_at("Bengaluru fintech start-ups", "India")
    assert aims_at("Indian SaaS list", "India") and aims_at("fintech in the U.S.", "USA")
    assert aims_at("European climate tech", "EU") and aims_at("British fintech", "UK")
    assert not aims_at("Russian fintech", "US")  # "us" only as a whole word


def test_regions_no_planned_search_aims_at_take_the_place_of_later_searches() -> None:
    brief = _startups("US", "India")
    planned = ["fintech startups in the US", "top fintech companies"]
    assert cover_regions(brief, planned, used=[], limit=2) == [
        "fintech startups in the US",
        "Indian fintech start-ups list",
    ]
    # The only search aimed at the US is kept; one aimed at nowhere goes first.
    assert cover_regions(brief, ["top fintech", "US fintech"], used=[], limit=2) == [
        "US fintech",
        "Indian fintech start-ups list",
    ]
    covered = ["US fintech", "Mumbai fintech"]
    assert cover_regions(brief, covered, used=[], limit=2) == covered
    # A list already run is not run again: the next run keeps the model's searches.
    used = ["Indian fintech start-ups list"]
    assert cover_regions(brief, planned, used=used, limit=2) == planned


def test_a_directory_is_searched_for_the_brief_keywords_when_it_has_any() -> None:
    assert search_terms(STARTUPS) == ("energy forecasting", "grid analytics")


def test_without_keywords_the_telling_words_of_segments_and_summary_are_searched() -> None:
    brief = Brief.from_json(
        {
            "summary": "Energy start-ups",
            "segments": ["VPP/DER platforms", "Grid analytics start-ups"],
        }
    )
    # "start-ups" and "platforms" fit every company, so they pick none out.
    assert search_terms(brief) == ("vpp", "der", "grid", "analytics", "energy")
    assert search_terms(Brief()) == ()
    assert search_terms(Brief.from_json({"summary": "Companies and platforms"})) == ()


def test_a_job_seeker_is_offered_the_hiring_sources_after_the_yc_directory() -> None:
    plan = plan_sources(STARTUPS, available=SOURCE_ORDER, kind=WorkspaceKind.JOB_SEEKER)
    # role-first discovery first; no UK register
    assert plan == [ROLE_SEARCH, YC, HN_HIRING, HIRING_BOARDS, TECHEU, EXA, ARTICLES]


def test_a_job_seeker_gets_them_for_any_company_type() -> None:
    established = Brief.from_json({"company_type": "enterprise", "regions": ["India"]})
    plan = plan_sources(established, available=SOURCE_ORDER, kind=WorkspaceKind.JOB_SEEKER)
    assert plan == [ROLE_SEARCH, HN_HIRING, HIRING_BOARDS, EXA, ARTICLES]


@pytest.mark.parametrize("brief", [STARTUPS, Brief(), Brief.from_json({"company_type": "any"})])
def test_a_seller_is_never_offered_the_hiring_sources(brief: Brief) -> None:
    for plan in (
        plan_sources(brief, available=SOURCE_ORDER),  # the default kind is a seller
        plan_sources(brief, available=SOURCE_ORDER, kind=WorkspaceKind.SELLER),
        plan_sources(brief, available=[HN_HIRING, HIRING_BOARDS], kind=WorkspaceKind.SELLER),
    ):
        assert not set(plan) & SEEKER_SOURCES


def test_the_hiring_sources_sit_between_the_directory_and_the_funding_index_in_the_order() -> None:
    # Role-first discovery (open roles found by web search) is asked before anything else.
    assert SOURCE_ORDER == (ROLE_SEARCH, YC, HN_HIRING, HIRING_BOARDS, TECHEU, CH, EXA, ARTICLES)
    assert {ROLE_SEARCH, HN_HIRING, HIRING_BOARDS} == SEEKER_SOURCES


def test_role_search_stays_first_and_in_full_whatever_its_record() -> None:
    # The first live run (R-77): role search's companies were screened out by a fault, so its
    # record was 1 of 25 and the yield ordering sent it last at half share.
    yields = {
        ROLE_SEARCH: SourceYield(found=25, qualified=1),  # 4%
        YC: SourceYield(found=25, qualified=9),  # 36%
        HN_HIRING: SourceYield(found=20, qualified=8),  # 40%
    }
    plan = plan_sources(STARTUPS, available=SOURCE_ORDER, yields=yields,
                        kind=WorkspaceKind.JOB_SEEKER)  # fmt: skip
    assert plan[0] == ROLE_SEARCH
    assert plan[1:3] == [HN_HIRING, YC]  # the rest still by record
    assert share(ROLE_SEARCH, yields) == 1.0
    assert share(YC, yields) != 1.0 or share(HN_HIRING, yields) != 1.0  # others still weighted
