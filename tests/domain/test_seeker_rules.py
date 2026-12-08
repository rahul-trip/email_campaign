"""The rules a job seeker's engine changes (phase 6j, S3), and the proof that a seller's did not:
screening, where to look, India's cities, the fallback brief, and the words of a fit."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.brief import Brief
from outbound.domain.discovery import (
    ARTICLES,
    CH,
    EXA,
    INDIA_CITIES,
    TECHEU,
    YC,
    SourceYield,
    plan_sources,
    with_india,
)
from outbound.domain.enums import WorkspaceKind
from outbound.domain.qualification import qualify
from outbound.services.brief import fallback_brief
from outbound.services.discovery import (
    SCREEN_MIN,
    UNCLEAR_MIN,
    Found,
    plan_queries,
    screen,
    source_query,
)
from tests.seeker_support import KindLlm

SEEKER = WorkspaceKind.JOB_SEEKER
SELLER = WorkspaceKind.SELLER
BOTH = [SEEKER, SELLER]
ALL = {YC, TECHEU, CH, EXA, ARTICLES}

# ----------------------------------------------------------------------------- case 5: screening

BRIEF = Brief.from_json({"keywords": ["payments"], "regions": ["India"]})


def verdict(
    role: str, core: str, score: int, disqualified: list[str] | None = None
) -> dict[str, Any]:
    return {
        "role": role,
        "core": core,
        "score": score,
        "matched": ["x"],
        "disqualified_by": disqualified or [],
        "reason": "because",
    }


CASES: list[tuple[str, dict[str, Any], bool]] = [
    ("a buyer shown at 60", verdict("buyer", "shown", 60), True),
    ("a buyer shown at exactly the pass mark", verdict("buyer", "shown", SCREEN_MIN), True),
    ("a buyer shown just under it", verdict("buyer", "shown", SCREEN_MIN - 1), False),
    ("a buyer shown at 49", verdict("buyer", "shown", 49), False),
    ("a vendor (an agency) at 95", verdict("vendor", "shown", 95), False),
    ("an adviser or media (a recruiter) at 95", verdict("adviser_or_media", "shown", 95), False),
    ("a competitor at 95", verdict("competitor", "shown", 95), False),
    ("an investor at 95", verdict("investor", "shown", 95), False),
    ("a buyer whose core is the opposite at 95", verdict("buyer", "opposite", 95), False),
    ("a buyer whose core is not shown at 95", verdict("buyer", "not_shown", 95), False),
    ("a buyer that hits a disqualifier at 95", verdict("buyer", "shown", 95, ["agency"]), False),
    ("an unclear company at 59", verdict("unclear", "shown", UNCLEAR_MIN - 1), False),
    ("an unclear company at 60", verdict("unclear", "shown", UNCLEAR_MIN), True),
]


@pytest.mark.parametrize("kind", BOTH, ids=["seeker", "seller"])
@pytest.mark.parametrize(("label", "reply", "fits"), CASES, ids=[c[0] for c in CASES])
def test_screening_keeps_the_same_thresholds_for_both_kinds(
    kind: WorkspaceKind, label: str, reply: dict[str, Any], fits: bool
) -> None:
    llm = KindLlm({"screen": {"companies": [{"n": 1, **reply}]}})
    result = screen(llm, BRIEF, [Found(key="acme.io", name="Acme", domain="acme.io")], kind)
    assert result["acme.io"].fits is fits, label
    assert llm.kinds("screen") == {"seeker" if kind is SEEKER else "seller"}


def test_a_vendor_the_seeker_screen_refuses_says_why_in_its_reason() -> None:
    llm = KindLlm({"screen": {"companies": [{"n": 1, **verdict("vendor", "shown", 95)}]}})
    result = screen(llm, BRIEF, [Found(key="a.io", name="Acme", domain="a.io")], SEEKER)
    assert result["a.io"].reason.startswith("vendor")


def test_the_screening_pass_marks_are_those_the_seller_always_had() -> None:
    assert (SCREEN_MIN, UNCLEAR_MIN) == (50, 60)


# ----------------------------------------------------------------------------- case 7: sources

UK = Brief.from_json(
    {"company_type": "startup", "keywords": ["fintech"], "regions": ["UK"],
     "industry_codes": ["62012"]}
)  # fmt: skip
EUROPE = Brief.from_json({"company_type": "startup", "keywords": ["x"], "regions": ["Europe"]})
US_SME = Brief.from_json({"company_type": "sme", "keywords": ["x"], "regions": ["US"]})
ANY = Brief()
BRIEFS = {"uk": UK, "europe": EUROPE, "us_sme": US_SME, "any": ANY}


def test_a_seeker_is_never_sent_to_companies_house_even_with_uk_and_sic_codes() -> None:
    assert CH in plan_sources(UK, available=ALL, kind=SELLER)
    assert CH not in plan_sources(UK, available=ALL, kind=SEEKER)
    assert CH in plan_sources(UK, available=ALL)  # a call with no kind is a seller's


def test_a_seekers_other_sources_are_those_of_a_seller_in_the_same_order() -> None:
    seller = plan_sources(UK, available=ALL, kind=SELLER)
    assert plan_sources(UK, available=ALL, kind=SEEKER) == [s for s in seller if s != CH]


@pytest.mark.parametrize("name", sorted(BRIEFS))
def test_the_startup_and_europe_rules_are_the_same_for_both_kinds(name: str) -> None:
    brief = BRIEFS[name]
    seller = plan_sources(brief, available=ALL, kind=SELLER)
    seeker = plan_sources(brief, available=ALL, kind=SEEKER)
    assert seeker == [s for s in seller if s != CH]
    assert (YC in seeker) == (brief.company_type.value in {"startup", "any"})
    assert (TECHEU in seeker) == (name in {"uk", "europe", "any"} and TECHEU in seller)


def test_the_europe_only_tech_eu_source_is_left_out_of_a_us_brief_for_both() -> None:
    brief = Brief.from_json({"company_type": "startup", "regions": ["US"], "keywords": ["x"]})
    for kind in BOTH:
        assert TECHEU not in plan_sources(brief, available=ALL, kind=kind)
        assert YC in plan_sources(brief, available=ALL, kind=kind)


def test_the_yield_ordering_is_the_same_for_both_kinds() -> None:
    yields = {
        YC: SourceYield(found=20, qualified=1),
        EXA: SourceYield(found=20, qualified=15),
        ARTICLES: SourceYield(found=20, qualified=8),
    }
    seller = plan_sources(EUROPE, available=ALL, yields=yields, kind=SELLER)
    assert plan_sources(EUROPE, available=ALL, yields=yields, kind=SEEKER) == seller
    assert seller[0] == EXA


# ----------------------------------------------------------------------------- case 8: India

CITIES = ["Bengaluru", "Bangalore", "Hyderabad", "Pune", "Mumbai", "Delhi", "Chennai"]


MORE_PLACES = ["New Delhi", "Gurugram", "Gurgaon", "Noida", "Kolkata", "Ahmedabad", "Delhi NCR"]


def test_the_cities_are_exactly_those_named() -> None:
    assert {c.lower() for c in [*CITIES, *MORE_PLACES]} == set(INDIA_CITIES)


@pytest.mark.parametrize("city", CITIES)
def test_a_city_adds_india_once_and_stays(city: str) -> None:
    assert with_india([city]) == (city, "India")
    assert with_india(["Berlin", city]) == ("Berlin", city, "India")


@pytest.mark.parametrize("city", CITIES)
def test_with_india_already_named_nothing_is_added(city: str) -> None:
    assert with_india([city, "India"]) == (city, "India")
    assert with_india(["India", city]) == ("India", city)
    assert with_india(["india"]) == ("india",)
    assert with_india(["Bharat", city]) == ("Bharat", city)


def test_it_is_idempotent() -> None:
    once = with_india(["Pune", "UK"])
    assert with_india(once) == once == ("Pune", "UK", "India")


@pytest.mark.parametrize("place", ["Indiana", "Indianapolis", "Indian Ocean", "Indio"])
def test_a_place_that_only_starts_like_india_does_not_count_as_india(place: str) -> None:
    # Right: "Indiana" is a US state. It is not India, and it must not hide that India is missing.
    assert with_india([place]) == (place,)
    assert with_india([place, "Pune"]) == (place, "Pune", "India")


def test_a_region_that_is_only_a_hyphenated_description_is_not_a_city() -> None:
    # Right: "Pune-based" is a description, not a place name; the brief's regions are places.
    assert with_india(["Pune-based"]) == ("Pune-based",)


@pytest.mark.parametrize("written", ["PUNE", "  pune  ", "Pune ", "the Pune", "BENGALURU"])
def test_case_spaces_and_a_leading_the_are_handled(written: str) -> None:
    assert with_india([written]) == (written, "India")


@pytest.mark.parametrize("written", ["INDIA", " india ", "The India", "bharat"])
def test_india_in_any_case_is_not_repeated(written: str) -> None:
    assert with_india([written, "Pune"]) == (written, "Pune")


def test_no_regions_and_other_places_stay_as_they_were() -> None:
    assert with_india([]) == ()
    assert with_india(["UK", "Berlin"]) == ("UK", "Berlin")


def test_new_delhi_is_delhi() -> None:
    # Right: the capital is most often written "New Delhi"; a brief naming it names an Indian
    # city, so India should be added. The code only knows the bare "Delhi".
    assert with_india(["New Delhi"]) == ("New Delhi", "India")


@pytest.mark.parametrize(
    "city",
    ["New Delhi", "Gurugram", "Gurgaon", "Noida", "Kolkata", "Ahmedabad", "Delhi NCR", "noida"],
)
def test_the_other_main_indian_places_add_india(city: str) -> None:
    assert with_india([city]) == (city, "India")


def test_a_city_with_its_country_in_one_string_adds_no_second_india() -> None:
    # Right: "Bengaluru, India" already says India.
    assert with_india(["Bengaluru, India"]) == ("Bengaluru, India",)


def test_a_seekers_searches_cover_the_added_india() -> None:
    brief = Brief.from_json({"keywords": ["payments"], "regions": list(with_india(["Pune"]))})
    queries = [p.q for p in plan_queries(llm=None, brief=brief, used=[], count=4, kind=SEEKER)]
    assert any("India" in q for q in queries) and any("Pune" in q for q in queries)


def test_a_seller_brief_naming_bengaluru_is_planned_and_queried_as_it_was_before_6j() -> None:
    # Values taken from the code at commit 5500797, before job seekers existed.
    brief = Brief.from_json(
        {"summary": "Payment start-ups", "company_type": "startup",
         "keywords": ["payments", "fintech"], "segments": ["start-ups"],
         "regions": ["UK", "Bengaluru"], "industry_codes": ["62012"],
         "source_hints": ["funding round-ups"]}
    )  # fmt: skip
    assert plan_sources(brief, available=ALL) == [YC, TECHEU, CH, EXA, ARTICLES]
    assert plan_sources(brief, available=ALL, kind=SELLER) == [YC, TECHEU, CH, EXA, ARTICLES]
    planned = plan_queries(llm=None, brief=brief, used=[], count=5)
    assert [(p.q, p.angle) for p in planned] == [
        ("payments start-ups in UK", "from the brief"),
        ("payments start-ups in Bengaluru", "from the brief"),
        ("fintech start-ups in UK", "from the brief"),
        ("fintech start-ups in Bengaluru", "from the brief"),
        ("UK payments start-ups list", "from the brief"),
    ]
    assert plan_queries(llm=None, brief=brief, used=[], count=5, kind=SELLER) == planned
    query = source_query(brief, examples=("x.io",), known=("y.io",))
    dumped = {
        k: v
        for k, v in query.model_dump(mode="json").items()
        if k not in ("hiring_only", "sizes", "remote", "track")
    }
    assert dumped == {
        "exclude_domains": ["y.io"], "founded_after": None, "industry_codes": ["62012"],
        "keywords": ["payments", "fintech"], "regions": ["UK", "Bengaluru"],
        "seed_domains": ["x.io"], "segments": ["start-ups"], "text": "Payment start-ups",
    }  # fmt: skip
    assert query.hiring_only is False


def test_a_sellers_regions_are_never_passed_through_with_india() -> None:
    assert "India" not in {r for p in plan_queries(
        llm=None, brief=Brief.from_json({"keywords": ["x"], "regions": ["Pune"]}),
        used=[], count=4, kind=SELLER,
    ) for r in p.q.split()}  # fmt: skip


# ----------------------------------------------------------------------------- case 16: fallback


class Campaign:  # stands in for outbound.domain.entities.Campaign
    icp_description = "Payment start-ups that hire engineers"


PROFILE = {
    "narrative": "Backend engineer.",
    "roles_sought": ["Backend engineer", "Platform engineer"],
    "technologies": ["Python", "Postgres"],
    "target_verticals": ["fintech", "payments"],
    "geographic_focus": "India, UK",
    "industry": "software",
}


def test_a_seekers_fallback_brief_uses_roles_skills_industries_and_places() -> None:
    brief = fallback_brief(Campaign(), PROFILE, SEEKER)  # type: ignore[arg-type]
    assert brief.summary == "Payment start-ups that hire engineers"
    assert brief.keywords == ("Backend engineer", "Platform engineer", "Python", "Postgres")
    assert brief.segments == ("fintech", "payments")
    assert set(brief.regions) == {"India", "UK"}
    assert brief.disqualifiers == ("staffing or recruitment agency",)


def test_a_seekers_fallback_without_a_campaign_description_falls_back_to_the_narrative() -> None:
    class Bare:
        icp_description = ""

    brief = fallback_brief(Bare(), PROFILE, SEEKER)  # type: ignore[arg-type]
    assert brief.summary == "Backend engineer."


def test_a_seekers_fallback_keeps_at_most_eight_keywords() -> None:
    many = {**PROFILE, "roles_sought": [f"role{i}" for i in range(6)],
            "technologies": [f"tech{i}" for i in range(6)]}  # fmt: skip
    brief = fallback_brief(Campaign(), many, SEEKER)  # type: ignore[arg-type]
    assert len(brief.keywords) == 8


def test_a_sellers_fallback_brief_is_unchanged() -> None:
    seller = {
        "narrative": "We forecast output.",
        "technologies": ["Python"],
        "target_verticals": ["utilities"],
        "geographic_focus": "UK",
        "roles_sought": ["Backend engineer"],  # a stray seeker key a seller's profile ignores
    }
    brief = fallback_brief(Campaign(), seller)  # type: ignore[arg-type]
    assert brief == fallback_brief(Campaign(), seller, SELLER)  # type: ignore[arg-type]
    assert "staffing or recruitment agency" not in brief.disqualifiers
    assert "Backend engineer" not in brief.keywords
    assert brief.segments == ("utilities",)


# ----------------------------------------------------------------------------- case 18: reason

SIGNALS = Brief.from_json(
    {"must_haves": [{"text": "has engineers", "weight": 3}], "buying_signals": ["open role"]}
)
MET = {"verdict": "met", "evidence": "x", "source": ""}


def test_a_seekers_fit_says_signs_they_may_be_hiring() -> None:
    result = qualify(SIGNALS, {"M1": MET, "S1": MET}, SEEKER)
    assert result.reason == "Meets 1 of 1 must-haves; signs they may be hiring: open role"


def test_a_sellers_fit_sentence_is_unchanged() -> None:
    expected = "Meets 1 of 1 must-haves; signs they may buy now: open role"
    assert qualify(SIGNALS, {"M1": MET, "S1": MET}).reason == expected
    assert qualify(SIGNALS, {"M1": MET, "S1": MET}, SELLER).reason == expected


@pytest.mark.parametrize("kind", BOTH)
def test_the_score_is_the_same_for_both_kinds(kind: WorkspaceKind) -> None:
    assert qualify(SIGNALS, {"M1": MET, "S1": MET}, kind).score == 90


def test_without_a_met_signal_neither_kind_has_a_signs_sentence() -> None:
    for kind in BOTH:
        assert "signs" not in qualify(SIGNALS, {"M1": MET}, kind).reason


def test_a_sellers_query_has_no_sizes_and_a_job_seekers_follows_the_company_type() -> None:
    assert source_query(Brief.from_json({"company_type": "startup"})).sizes == ()
    startup = Brief.from_json({"keywords": ["x"], "company_type": "startup"})
    assert source_query(startup, hiring_only=True).sizes == ("startup", "scaleup")
    assert source_query(Brief.from_json({"keywords": ["x"]}), hiring_only=True).sizes == ()


def test_remote_reaches_a_job_seekers_query_only() -> None:
    brief = Brief.from_json({"keywords": ["x"], "remote": True})
    assert source_query(brief, hiring_only=True).remote is True
    assert source_query(brief).remote is False
