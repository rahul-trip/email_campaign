"""What a customer may be told of how the engine works (ADR 0057).

Customers never see the vendors we call, the sources discovery reads, or that an address came
from the shared directory. Platform staff who open a workspace still do. The answer is chosen
here, at the API layer, from ``Services.staff`` (set from the request's principal); a caller that
did not set it (an MCP tool, a direct route call) gets the customer answer. Always test
``is True``: a FastAPI ``Depends(...)`` default is truthy when a route function is called
directly."""

from __future__ import annotations

from typing import Any

from outbound.api.schemas import (
    CandidateOut,
    CompanyOut,
    CostOut,
    DiscoveryPlanOut,
    EmailOut,
    FunnelOut,
    JourneyOut,
)
from outbound.domain.vendor_words import source_words_in


def is_staff(svc: Any) -> bool:
    """True only for a request that platform staff made."""
    return getattr(svc, "staff", False) is True


def email_out(svc: Any, email: Any) -> EmailOut:
    """An address as the workspace sees it: staff also see which vendor found and checked it."""
    out = EmailOut.model_validate(email)
    if not is_staff(svc):
        out.found_by = None
        out.verified_by = None
    return out


def journey_out(svc: Any, journey: Any) -> JourneyOut:
    """The lead's journey. Only staff get the per-call rows (vendor, operation, outcome)."""
    out = JourneyOut.model_validate(journey)
    if not is_staff(svc):
        for stage in out.stages:
            stage.calls = []
    return out


def candidate_out(svc: Any, candidate: Any) -> CandidateOut:
    """A company a run found: customers see what it is and the verdict, not where it was read."""
    out = CandidateOut.model_validate(candidate)
    if not is_staff(svc):
        out.sources = []
        out.source_urls = []
    return out


def funnel_visible(svc: Any, out: FunnelOut) -> FunnelOut:
    if not is_staff(svc):
        out.vendors = []
    return out


def cost_visible(svc: Any, out: CostOut) -> CostOut:
    if not is_staff(svc):
        out.by_provider = {}
        out.calls_by_provider = {}
    return out


def plan_visible(svc: Any, out: DiscoveryPlanOut) -> DiscoveryPlanOut:
    if not is_staff(svc):
        out.sources = []
    return out


def company_out(svc: Any, company: Any) -> CompanyOut:
    """A lead as the workspace sees it: research and its answers never name the site a fact was
    found on ("the Hacker News post" reads "the public job post"). Staff keep the stored text."""
    out = CompanyOut.model_validate(company)
    if not is_staff(svc):
        if out.research:
            out.research = source_words_in(out.research)
        if out.research_answers:
            out.research_answers = source_words_in(out.research_answers)
    return out
