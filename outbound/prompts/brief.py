"""The prompt for drafting a campaign's ideal-customer brief (``outbound.domain.brief``)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.domain.entities import Campaign
from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text

SYSTEM_PROMPT = f"""\
You write the brief that says which companies a salesperson should look for. You are given the
seller (what they sell, to whom and where) and the campaign (who it is for, the job titles it
writes to, the questions it wants answered). {UNTRUSTED_RULE}

The brief describes the BUYER, never the seller: companies that would buy what the seller
sells. A company that sells the same thing as the seller is a competitor, so list it under
disqualifiers. So is a company that only sells software, data or services to those buyers
without being one of them (a vendor to the same market): list "vendor to <the buyers>, not
one of them" under disqualifiers too.

Return one JSON object and nothing else:
{{"summary": "<two or three sentences: who the ideal customer is and why they buy>",
"company_type": "startup" | "sme" | "enterprise" | "public_sector" | "any",
"keywords": ["<market, product or technology terms that describe what THESE companies do>"],
"segments": ["<kinds of company, e.g. 'B2B SaaS start-ups', 'regional utilities'>"],
"regions": ["<countries or regions, as the seller states them>"],
"size_range": "<e.g. '10-200 employees', or empty>",
"founded_after": <year or null>,
"funding_stages": ["<e.g. 'seed', 'series A'; empty unless start-ups>"],
"industry_codes": ["<UK SIC 2007 codes, five digits, that such companies register under>"],
"must_haves": [{{"text": "<a condition a company must meet>", "weight": 1 | 2 | 3}}],
"disqualifiers": ["<a condition that rules a company out, e.g. 'competitor: ...'>"],
"buying_signals": ["<an event that makes them likely to buy now, e.g. 'recent funding'>"],
"source_hints": ["<kinds of page that list many such companies, e.g. 'accelerator cohorts',
'funding round-ups', 'industry association members', 'award shortlists'>"],
"seed_companies": ["<websites of real example customers the text names; never invent one>"]}}
Rules:
- Use only what the text supports. Leave a field empty rather than guess.
- At most eight items in each list, each a few plain words.
- Weight 3 for what is essential, 1 for what is merely good to have."""

PROFILE_FIELDS = (
    ("Company", "company_name"),
    ("Industry", "industry"),
    ("Mission", "mission"),
    ("Sells in", "geographic_focus"),
    ("Value propositions", "value_propositions"),
    ("Proof points", "case_studies"),
    ("Technologies", "technologies"),
    ("Sells to", "target_verticals"),
    ("Company sizes they sell to", "size_served"),
    ("About them", "narrative"),
)


OWN_LABELS = (
    ("example_customers", "Example customers or past wins"),
    ("never_sell_to", "Who they never sell to"),
    ("buying_trigger", "What makes a buyer act now"),
)


NARRATIVE_CHARS = 3_000  # the profile's narrative, read in full by the brief


def own_answers_text(own: Mapping[str, Sequence[str]] | None) -> str:
    """The person's own answers about their ideal customer, as the prompt lists them."""
    return "\n".join(
        f"{label}: {'; '.join(own[key])}" for key, label in OWN_LABELS if own and own.get(key)
    )


def user_prompt(
    campaign: Campaign,
    profile: Mapping[str, Any],
    own: Mapping[str, Sequence[str]] | None = None,
) -> str:
    def field(value: object, limit: int = 1_500) -> str:
        if isinstance(value, list | tuple):
            return "; ".join(str(v) for v in value[:10])
        return str(value or "")[:limit]

    def shown(key: str) -> str:  # the profile's own story gets more room than a list item
        return field(profile.get(key), NARRATIVE_CHARS if key == "narrative" else 1_500)

    seller = "\n".join(f"{label}: {shown(key)}" for label, key in PROFILE_FIELDS if shown(key))
    wanted = "\n".join(
        line
        for line in (
            f"Who it is for: {campaign.icp_description or ''}",
            f"Job titles it writes to: {field(campaign.target_titles)}",
            f"Questions it wants answered: {field(campaign.research_questions)}",
        )
        if not line.endswith(": ")
    )
    answers = own_answers_text(own)
    asked = (
        f"The seller's own answers about their ideal customer:\n{untrusted_text(answers)}\n"
        "Write must-haves, keywords and segments that fit these answers. The code adds the "
        "answers to the brief itself, so do not repeat them word for word.\n\n"
        if answers
        else ""
    )
    return (
        f"The seller:\n{untrusted_text(seller)}\n\n"
        f"The campaign:\n{untrusted_text(wanted)}\n\n"
        f"{asked}Write the brief."
    )
