"""Drafting a campaign's ideal-customer brief (``outbound.domain.brief``).

One model call reads the campaign (who it is for, the job titles, the research questions) and
the part of the sender profile the writer may use (what they sell, where, to whom). When no
model is set up, or its answer is unusable, a plainer brief is built from those same fields so
discovery still has something to search with. The operator can edit either.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from outbound.domain.brief import Brief, for_seeker, with_own_answers
from outbound.domain.company_size import classes_from_text
from outbound.domain.discovery import regions
from outbound.domain.entities import Campaign
from outbound.domain.enums import WorkspaceKind
from outbound.domain.private_terms import scrubbed
from outbound.domain.profile_lists import for_prompt, terms_of
from outbound.domain.track import track_of
from outbound.logging import get_logger
from outbound.prompts.brief import SYSTEM_PROMPT, user_prompt
from outbound.prompts.tracks import seeker_for
from outbound.providers.errors import ProviderError
from outbound.providers.llm_json import ask_object
from outbound.providers.ports import LlmClient

log = get_logger(__name__)


@dataclass(frozen=True)
class Drafted:
    brief: Brief
    fell_back: bool  # the plain fallback was built: no model, or its answer was unusable


def draft(
    llm: LlmClient | None,
    *,
    campaign: Campaign,
    profile: Mapping[str, Any],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    own: Mapping[str, Sequence[str]] | None = None,
) -> Drafted:
    """``own`` is a seller's answers about their ideal customer (``example_customers``,
    ``never_sell_to``, ``buying_trigger``): the model is told them, and they are in the brief
    word for word whatever it wrote."""
    private = terms_of(profile)
    profile = for_prompt(profile)
    if private:
        campaign = replace(campaign, icp_description=scrubbed(campaign.icp_description, private))
    if llm is not None:
        try:
            seeker = kind is WorkspaceKind.JOB_SEEKER
            seeker_prompts = seeker_for(track_of(profile))
            reply = ask_object(
                llm,
                seeker_prompts.SEEKER_BRIEF_SYSTEM_PROMPT if seeker else SYSTEM_PROMPT,
                seeker_prompts.seeker_brief_user_prompt(campaign, profile)
                if seeker
                else user_prompt(campaign, profile, own),
                temperature=0.2,
            )
            brief = replace(
                Brief.from_json(reply),
                size_classes=() if seeker else _served(profile),
                remote=False,
            )  # a person's choices
            if seeker:  # no must-have nobody can judge
                brief = for_seeker(
                    brief,
                    location=str(profile.get("location") or ""),
                    name=str(profile.get("signature_name") or ""),
                )
            if private:  # its words are searched for
                brief = Brief.from_json(scrubbed(brief.to_json(), private))
            if not brief.is_empty:
                return Drafted(_with_own(brief, own, seeker), fell_back=False)
        except ProviderError as error:
            log.warning("brief_drafting_failed", reason=str(error)[:200])
    seeker = kind is WorkspaceKind.JOB_SEEKER
    return Drafted(_with_own(fallback_brief(campaign, profile, kind), own, seeker), fell_back=True)


def _served(profile: Mapping[str, Any]) -> tuple[str, ...]:
    """The size classes the seller said they serve (onboarding's company size), as a person's
    own choice."""
    served = profile.get("size_served")
    return classes_from_text(served if isinstance(served, list) else ())


def _with_own(brief: Brief, own: Mapping[str, Sequence[str]] | None, seeker: bool) -> Brief:
    if not own or seeker:
        return brief
    return with_own_answers(
        brief,
        seeds=own.get("example_customers", ()),
        rule_outs=own.get("never_sell_to", ()),
        signals=own.get("buying_trigger", ()),
    )


def draft_brief(
    llm: LlmClient | None,
    *,
    campaign: Campaign,
    profile: Mapping[str, Any],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
) -> Brief:
    return draft(llm, campaign=campaign, profile=profile, kind=kind).brief


def fallback_brief(
    campaign: Campaign, profile: Mapping[str, Any], kind: WorkspaceKind = WorkspaceKind.SELLER
) -> Brief:
    """What is known without a model: the description, the regions and industries sold to. A
    job seeker's is built from the roles sought, skills and industries, where they want to
    work, and rules out staffing agencies."""
    if kind is WorkspaceKind.JOB_SEEKER:
        words = [
            *map(str, profile.get("roles_sought") or []),
            *map(str, profile.get("technologies") or []),
        ]
        return Brief.from_json(
            {
                "summary": campaign.icp_description or str(profile.get("narrative") or ""),
                "keywords": words[:8],
                "regions": regions(profile),
                "segments": list(profile.get("target_verticals") or []),
                "disqualifiers": ["staffing or recruitment agency"],
            }
        )
    brief = Brief.from_json(
        {
            "summary": campaign.icp_description or str(profile.get("narrative") or ""),
            "regions": regions(profile),
            "segments": list(profile.get("target_verticals") or []),
        }
    )
    return replace(brief, size_classes=_served(profile))
