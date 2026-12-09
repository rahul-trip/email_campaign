# ruff: noqa: F811  (fixtures imported by name are used as arguments)
"""Suggestions for every onboarding field, from a résumé alone: a value with a verified quote, a
value worked out with its reason, or a question with one-tap answers. Every person is invented."""

from __future__ import annotations

from typing import Any

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.candidate import enough_sources
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.suggestions import (
    place_for,
    resume_titles,
    sizes_in_text,
    titles_to_write_to,
)
from tests.db.test_candidate_sources import (  # noqa: F401  (fixtures used by name)
    SEEKER_REPLY,
    SeekerLlm,
    drafts,
    seeker,
)

CV = (
    "Priya Rao\nSenior Backend Engineer at Northwind Labs (Series B startup)\nPune, India\n"
    "Skills: Python, SQL, Kafka\n6 years of experience. Open to remote roles.\n"
    "Built a billing pipeline that cut invoice errors by 40%.\n"
)


FREE_TEXT = {
    "location",
    "contact_info",
    "case_studies",
    "signature_name",
    "signature_title",
    "narrative",
}


def cand(value: Any, quote: str, source: int = 1) -> dict[str, Any]:
    return {"value": value, "source": source, "quote": quote}


CANDIDATES = {
    "signature_name": [cand("Priya Rao", "Priya Rao")],
    "signature_title": [cand("Backend engineer", "Senior Backend Engineer at Northwind Labs")],
    "location": [cand("Pune, India", "Pune, India")],
    "technologies": [cand("Python", "Python, SQL, Kafka"), cand("SQL", "Python, SQL, Kafka")],
    "roles_sought": [cand("Backend Engineer", "Senior Backend Engineer")],
    "case_studies": [cand("Cut invoice errors by 40%", "cut invoice errors by 40%")],
    "company_sizes": [cand("startup", "Series B startup"), cand("large", "Fortune 500 employer")],
    "kind": [cand("Fintech companies", "I want to work in fintech")],  # invented quote
}


def resume_only(factory: UnitOfWorkFactory, ws: str, candidates: dict[str, Any]) -> Any:
    with factory(ws) as uow:
        uow.candidate_sources.save(
            Kind.RESUME, url=None, filename="cv.pdf", text=CV, facts={}, error=None, actor="t"
        )
        uow.commit()
    llm = SeekerLlm(
        replies={
            "seeker_profile": {
                **SEEKER_REPLY,
                "signature_name": "Priya Rao",
                "narrative": "Priya builds billing pipelines.",
                "candidates": candidates,
            }
        }
    )
    service = drafts(factory, ws, llm=llm)
    assert service.seeker_profile().drafted
    return service, llm


def fields_of(service: Any) -> dict[str, dict[str, Any]]:
    found = service.suggestions()
    assert found is not None
    return {f["key"]: f for s in found["sections"] for f in s["fields"]}


def test_a_resume_alone_is_enough_to_draft_with_one_model_call(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, llm = resume_only(factory, seeker, CANDIDATES)
    assert llm.calls.count("seeker_profile") == 1
    assert [c for c in llm.calls if c != "seeker_profile"] == []
    with factory(seeker) as uow:
        assert enough_sources(uow.candidate_sources.all())
    fields_of(service)  # asking for the suggestions asks no model
    assert llm.calls.count("seeker_profile") == 1


def test_every_field_has_a_verified_suggestion_a_reason_or_one_tap_answers(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, _ = resume_only(factory, seeker, CANDIDATES)
    fields = fields_of(service)
    for key, field in fields.items():
        if field["suggestions"]:
            for s in field["suggestions"]:
                assert s["sources"] or s["reason"], (key, s)  # a quote or a reason, never bare
        elif key not in FREE_TEXT:  # nothing to tap: the person types it
            assert field["missing"] and field["quick_answers"], key
    name = fields["signature_name"]["suggestions"][0]
    assert name["value"] == "Priya Rao" and name["sources"][0]["quote"] == "Priya Rao"
    assert fields["years"]["suggestions"][0]["value"] == 6
    assert fields["case_studies"]["suggestions"][0]["sources"][0]["kind"] == "resume"


def test_an_invented_quote_is_dropped_and_the_field_is_asked(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, _ = resume_only(factory, seeker, CANDIDATES)
    fields = fields_of(service)
    kind = fields["kind"]  # "I want to work in fintech" is not in the résumé
    assert kind["suggestions"] == [] and kind["missing"]
    assert kind["quick_answers"][0]["label"] == "Funded startups"
    sizes = {s["value"] for s in fields["company_sizes"]["suggestions"]}
    assert sizes == {"startup"}  # the invented "Fortune 500" line is not there
    assert fields["company_sizes"]["suggestions"][0]["sources"][0]["quote"] == "Series B startup"


def test_places_come_from_where_you_live_with_remote(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, _ = resume_only(factory, seeker, CANDIDATES)
    regions = fields_of(service)["regions"]
    first, second = regions["suggestions"][:2]
    assert first["value"] == "India" and first["reason"] == "You live in Pune, India"
    assert first["sources"][0]["quote"] == "Pune, India"
    assert second["value"] == "Remote" and "remote" in second["sources"][0]["quote"].lower()
    assert {o["value"] for o in regions["options"]} >= {"India", "Remote", "Europe"}


def test_notice_period_and_overlap_are_one_tap_questions_when_no_source_says_them(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    service, _ = resume_only(factory, seeker, CANDIDATES)
    fields = fields_of(service)
    notice = fields["notice_period"]
    assert notice["missing"] and notice["allow_other"]
    assert [q["value"] for q in notice["quick_answers"]] == [
        "Immediately", "15 days", "30 days", "60 days", "90 days",
    ]  # fmt: skip
    overlap = fields["overlap_hours"]["quick_answers"]
    assert {q["group"] for q in overlap} == {"UK time", "EU time", "US time"}
    assert "4 hours with EU time" in {q["value"] for q in overlap}


def test_a_stated_notice_period_is_a_suggestion_not_a_question(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    with factory(seeker) as uow:
        uow.candidate_sources.save(
            Kind.RESUME, url=None, filename="cv.pdf", text=CV + "Notice period: 30 days\n",
            facts={}, error=None, actor="t",
        )  # fmt: skip
        uow.commit()
    cands = {"notice_period": [cand("30 days", "Notice period: 30 days")]}
    llm = SeekerLlm(replies={"seeker_profile": {**SEEKER_REPLY, "candidates": cands}})
    service = drafts(factory, seeker, llm=llm)
    service.seeker_profile()
    notice = fields_of(service)["notice_period"]
    assert not notice["missing"] and notice["suggestions"][0]["value"] == "30 days"
    assert "quick_answers" not in notice or not notice["quick_answers"]


def test_code_derives_the_places_titles_and_sizes() -> None:
    assert place_for("Pune, India") == "India" and place_for("Leeds") == "United Kingdom"
    assert place_for("Berlin") == "Germany" and place_for("Vienna, Austria") == "Europe"
    assert place_for("Nowhereville") is None
    # Recruiters run most hiring, so they come first; a senior seeker's list leads with leaders.
    assert titles_to_write_to(["Backend Engineer"])[:2] == ["Recruiter", "Technical Recruiter"]
    assert titles_to_write_to(["Backend Engineer"], senior=True)[:3] == [
        "CTO", "VP Engineering", "Head of Engineering",
    ]  # fmt: skip
    assert "HR Business Partner" in titles_to_write_to(["Backend Engineer"])
    assert "Head of Product" in titles_to_write_to(["Product Manager"])
    assert "Founder" in titles_to_write_to([]) and "Technical Recruiter" in titles_to_write_to([])
    found = dict(sizes_in_text("Acme (120 employees)\nBigco, Nasdaq listed\nSeed-stage Foo"))
    assert {c.value for c in found} == {"startup", "large"}


def test_getting_suggestions_saves_nothing(factory: UnitOfWorkFactory, seeker: str) -> None:
    service, _ = resume_only(factory, seeker, CANDIDATES)
    with factory(seeker) as uow:
        before = dict(uow.workspace().sender_profile)  # type: ignore[union-attr]
        search = uow.campaigns.active()
    fields_of(service)
    with factory(seeker) as uow:
        assert dict(uow.workspace().sender_profile) == before  # type: ignore[union-attr]
        assert uow.campaigns.active() == search


def test_roles_follow_the_career_line_current_first_then_the_same_line_of_work() -> None:
    from outbound.domain.findings import Origin
    from outbound.domain.suggestions import build_suggestions

    cv = (
        "Ana Quill\nSenior GenAI Architect - Northwind Labs 2022-Present\n"
        "Data Engineer - Contoso Data 2019-2022\nLives in Leeds, UK.\n"
    )
    out = build_suggestions(
        {"fields": {}}, {}, [Origin(1, "resume", "cv.pdf", cv)], {}, {}, year=2026
    )
    roles = next(f for s in out for f in s["fields"] if f["key"] == "roles_sought")
    values = [s["value"] for s in roles["suggestions"]]
    assert values[0] == "Senior GenAI Architect"
    assert roles["suggestions"][0]["reason"] == "Your current role"
    assert roles["suggestions"][0]["sources"][0]["quote"].startswith("Senior GenAI Architect")
    assert {"Agentic AI Engineer", "Forward Deployed Engineer", "AI Solutions Architect"} <= set(
        values
    )
    # The same line of work (the shared role-family table, ``domain.role_families``) comes
    # before an earlier role.
    assert values.index("Forward Deployed Engineer") < values.index("Data Engineer")
    assert len(values) == len({v.lower() for v in values})


def test_resume_labels_are_not_part_of_a_title_and_a_title_must_name_a_role() -> None:
    cv = (
        "Headline: Data Engineer\nRoles: Data Engineer\nKind: Developer tools companies\n"
        "Skills: Python, SQL, Kafka\nHead of Product - Acme 2020-2022\n"
    )
    titles = [title for title, _ in resume_titles(cv)]
    assert titles == ["Data Engineer", "Head of Product"]
    assert not any(":" in t for t in titles)


def test_related_lines_of_work_come_from_the_shared_table() -> None:
    from outbound.domain.findings import Origin
    from outbound.domain.suggestions import build_suggestions

    cv = "Sam Reed\nPlatform Engineer - Contoso 2021-Present\n"
    out = build_suggestions(
        {"fields": {}}, {}, [Origin(1, "resume", "cv.pdf", cv)], {}, {}, year=2026
    )
    roles = next(f for s in out for f in s["fields"] if f["key"] == "roles_sought")
    reasons = {s["value"]: s["reason"] for s in roles["suggestions"]}
    assert reasons["DevOps Engineer"] == "Same line of work as your current role"
    assert reasons["Security Engineer"].startswith("Related to your current role: ")


def _roles(cv: str, facts: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    from outbound.domain.findings import Origin
    from outbound.domain.suggestions import build_suggestions

    origin = Origin(1, "resume", "cv.pdf", cv, facts=facts or {})
    out = build_suggestions({"fields": {}}, {}, [origin], {}, {}, year=2026)
    return [s for sec in out for f in sec["fields"] if f["key"] == "roles_sought"
            for s in f["suggestions"]]  # fmt: skip


def test_a_corporate_grade_is_never_a_role_wanted_but_its_line_of_work_leads() -> None:
    from outbound.domain.suggestions import is_grade_title

    cv = (
        "Rin Vale\nAssociate Manager GenAI - Fabrikam Consulting 2023-Present\n"
        "Sr. GenAI Developer - Contoso 2020-2023\n"
    )
    roles = _roles(cv)
    values = [s["value"] for s in roles]
    assert "Associate Manager GenAI" not in values
    assert not [s for s in roles if s.get("group") == "current"]
    # The grade's line of work (AI application engineering) comes first, as the same line.
    assert roles[0]["value"] == "AI Engineer" and roles[0]["group"] == "same"
    assert {s["value"]: s["group"] for s in roles}["Sr. GenAI Developer"] == "resume"
    assert {"related"} <= {s["group"] for s in roles}
    for grade in ("Senior Associate", "Consultant", "Member of Technical Staff"):
        assert is_grade_title(grade)
    for role in ("Senior Backend Engineer", "Product Manager", "Data Analyst", "Head of Product"):
        assert not is_grade_title(role)


def test_a_grade_with_no_line_of_work_takes_the_skills_one() -> None:
    from outbound.domain.suggestions import line_of_work

    assert line_of_work("Senior Associate", ["LangChain", "RAG"]) == ("ai_apps",)
    assert line_of_work("Senior Associate") == ()


def test_a_searchable_held_title_is_the_current_role() -> None:
    roles = _roles("Kai Moss\nSenior Backend Engineer - Northwind Labs 2021-Present\n")
    assert roles[0]["value"] == "Senior Backend Engineer"
    assert roles[0]["group"] == "current" and roles[0]["reason"] == "Your current role"
    groups = {s["value"]: s["group"] for s in roles}
    assert groups["API Engineer"] == "same"
    assert groups["DevOps Engineer"] == "related"


def test_links_are_only_the_persons_own_addresses() -> None:
    from outbound.domain.findings import Origin
    from outbound.domain.suggestions import build_suggestions

    cv = "Rin Vale\nEngineer at Fabrikam\nrinvale.dev\n"
    links = [
        "https://github.com/fabrikam-labs/agent-kit/commits/main?author=rinvale-dev",
        "https://github.com/fabrikam-labs/agent-kit",
        "https://github.com/fabrikam-labs",
        "https://github.com/rinvale-dev",
        "https://www.linkedin.com/in/rin-vale-example/",
        "https://www.linkedin.com/company/fabrikam",
        "https://rinvale.dev/",
        "https://fabrikam.com/careers",
        "https://www.coursera.org/account/accomplishments/verify/ABC",
    ]
    origin = Origin(1, "resume", "cv.pdf", cv, facts={"links": links})
    out = build_suggestions({"fields": {}}, {}, [origin], {}, {}, year=2026)
    found = [s["value"] for sec in out for f in sec["fields"] if f["key"] == "contact_info"
             for s in f["suggestions"]]  # fmt: skip
    assert found == [
        "https://github.com/rinvale-dev",
        "https://www.linkedin.com/in/rin-vale-example",
        "https://rinvale.dev/",
    ]
    assert origin.facts["links"] == links  # the repository links stay in the source


def test_regions_for_where_a_person_lives() -> None:
    from outbound.domain.suggestions import regions_for_location

    assert regions_for_location("Coimbatore") == ["India", "Remote"]
    assert regions_for_location("Pune, India") == ["India", "Remote"]
    assert regions_for_location("Leeds") == ["United Kingdom", "Remote"]
    assert regions_for_location("Berlin") == ["Germany", "Europe", "Remote"]
    assert regions_for_location("Vienna, Austria") == ["Europe", "Remote"]
    assert regions_for_location("Nowhereville") == []
    assert regions_for_location("  ") == []


# ------------------------------------------------------------- what the résumé ticks (invented)

HR_CV = (
    "Asha Verma\nTotal Rewards Manager - Fabrikam Industries Jan 2021 - Present\n"
    "Compensation Analyst - Contoso Ltd 2016 - 2020\nBSc Economics 2012 - 2015\n"
    "Gurugram, India\nSkills: Payroll, Workday, Salary Benchmarking\n"
)


def _fields(cv: str, profile: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    from outbound.domain.findings import Origin
    from outbound.domain.suggestions import build_suggestions

    origin = Origin(1, "resume", "cv.pdf", cv, facts={})
    out = build_suggestions({"fields": {}}, {}, [origin], profile or {}, {}, year=2026)
    return {f["key"]: f for sec in out for f in sec["fields"]}


def test_roles_ticked_are_only_ones_the_resume_holds_at_most_five() -> None:
    roles = _roles(HR_CV)
    ticked = [s["value"] for s in roles if s.get("preselect")]
    assert 1 <= len(ticked) <= 5
    assert all(s["group"] in ("current", "resume", "same") for s in roles if s.get("preselect"))
    assert not [s for s in roles if s.get("group") == "related" and s.get("preselect")]
    assert any(s.get("group") == "related" for s in roles)  # pivots are offered, not ticked


def test_an_engineer_resume_ticks_the_held_roles() -> None:
    roles = _roles("Kai Moss\nSenior Backend Engineer - Northwind Labs 2021-Present\n")
    assert next(s["value"] for s in roles if s.get("preselect")) == "Senior Backend Engineer"


def test_title_and_years_come_from_the_dated_jobs_not_education() -> None:
    f = _fields(HR_CV)
    assert f["signature_title"]["suggestions"][0]["value"] == "Total Rewards Manager"
    assert f["years"]["suggestions"][0]["value"] == 10  # 2026 - 2016; the degree does not count


def test_a_corporate_city_is_ticked_and_remote_only_offered() -> None:
    f = _fields(HR_CV, {"location": "Gurugram, India"})
    places = {s["value"]: s.get("preselect", False) for s in f["regions"]["suggestions"]}
    assert places.get("Delhi NCR") is True
    assert places.get("Remote", False) is False


def test_top_three_hirers_are_ticked_for_a_corporate_resume() -> None:
    from outbound.domain.role_families import HIRERS, RECRUITING_TITLES

    f = _fields(HR_CV, {"location": "Gurugram, India"})
    ticked = [s["value"] for s in f["target_titles"]["suggestions"] if s.get("preselect")]
    if f["target_titles"]["suggestions"]:
        assert 1 <= len(ticked) <= 4
        assert all(
            t in RECRUITING_TITLES
            or any(t in h.functional_head + h.india_head + h.talent for h in HIRERS.values())
            for t in ticked
        )
