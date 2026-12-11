"""Prompts that suggest a new workspace's profile and campaign (``services.setup_draft``).

Both only suggest: the person reads, corrects and confirms before anything is saved.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.prompts.brief import PROFILE_FIELDS
from outbound.prompts.fence import UNTRUSTED_RULE, safe_inline, untrusted_text

PROFILE_SYSTEM_PROMPT = f"""\
You read a seller's own website and fill in their company profile. {UNTRUSTED_RULE}

Everything you write will be shown to the seller to check, and may later be quoted in emails
sent under their name. So:
- Use only what the pages state. Leave a field empty ("" or []) rather than guess.
- A proof point is a customer, number or result the pages themselves show. Never invent one.
- Copy the legal name, postal address and registration details only if a page prints them
  (usually the footer, contact or imprint page). Never build an address from a city name.
- Write in plain words, as the seller would say it to a customer. No slogans.

Return one JSON object and nothing else:
{{"company_name": "<as the site writes it>",
"industry": "<a few words>",
"mission": "<one sentence, or empty>",
"geographic_focus": "<where they sell, as the site says, or empty>",
"value_propositions": ["<what they offer, one short line each, at most 6>"],
"case_studies": ["<a proof point the site shows, at most 6>"],
"technologies": ["<technologies the site names, at most 8>"],
"target_verticals": ["<kinds of customer the site says it serves, at most 8>"],
"narrative": "<three to five sentences: what they do, for whom, what sets them apart>",
"legal_name": "", "postal_address": "", "registration_details": "", "contact_info": ""}}"""

SEEKER_PROFILE_SYSTEM_PROMPT = f"""\
You read what a person gives about themselves (a résumé, their website, LinkedIn, GitHub) and
fill in their profile for writing to employers about a job. {UNTRUSTED_RULE}

Everything you write will be shown to them to check, and may later be quoted in messages sent
under their name. So:
- Use only facts the sources state. Never invent a number, an employer, a title, a school or a
  year. Leave a field empty ("", [] or null) rather than guess.
- "years" is the number of years of work experience only if the sources state it or its dates
  make it plain; otherwise null.
- Achievements are things the sources themselves show (a result, a project, a number).
- One achievement per line, each with ONE proof (a number or a public record), at most about
  160 characters, a complete thought: never a line that stops mid-phrase. Two proofs are two
  lines. Keep a count in the source's own words and scope ("32 merged PRs in projects A and B"):
  say what it covers, never add counts together and never widen or move a count to another
  project or employer.
- Each source is labelled: a résumé, a website, a LinkedIn export, a GitHub account or another
  document. There may be several accounts or sites, and a number belongs to the source that
  states it (one account, one site). Never add numbers from different sources together unless a
  source itself states the total.
- Another document (a certificate, a recommendation letter, a performance review, talk notes)
  may be written by or about other people. Use it only for facts about this person. Never take
  another person's name, title, employer, school, result or number as theirs, and take the
  name, signature and current title from the résumé, website, LinkedIn export or GitHub, never
  from a document that is about someone else.
- Never infer where they live, their nationality, languages, work permit, age or gender from
  their name, school, employer or the language of the text. "location" only when a source states
  where they live; the narrative and every other field never say where the person is unless a
  source does.
- Write in plain first-person-neutral words, as they would say it to an employer. No slogans.
- Each source starts with its number in brackets, like "[2]". Besides the fields, "candidates"
  lists every value the sources give for a name, title, location, years, skill, wanted role,
  achievement, notice period, overlap or place to work, each with the number of the source and
  a short QUOTE copied word for word from that source (at most 160 characters). When two sources
  disagree (two different titles, say) list both. Never quote text that is not in the source.
  Under "signature_title" list the headline you wrote first, with the quote that best shows it,
  and then every job title a source gives (their employer's title for them), each with its quote.
- Three more candidate lists help to search for jobs, each value with its quote: "company_sizes"
  (the size of an employer the person has worked for, only when a source shows it, as one of
  "startup", "scaleup" or "large": a stage, a headcount or a well-known listed group), "kind"
  (a kind of company the person says they want, in a few words) and "avoid" (what they say they
  want to stay away from). Leave a list empty when no source says it; never infer them from a
  name, a school or a city.

Return one JSON object and nothing else:
{{"company_name": "<their full name>",
"signature_name": "<their name as they sign>",
"signature_title": "<a headline for a hiring manager: what they build or do, in a few words, \
like 'AI engineer building agentic products'; only from what the sources say; not the job title \
their employer gave them; empty if the sources do not show it>",
"industry": "<their field, a few words>",
"mission": "<one sentence on the work they want, only if a source says so, or empty>",
"geographic_focus": "<where they want to work, only if a source says so, or empty>",
"location": "<where they live now (city and country), only if a source states it, or empty>",
"narrative": "<three to five sentences: who they are, what they do best, what they look for>",
"value_propositions": ["<a strength, one short line each, at most 6>"],
"case_studies": ["<one achievement a source shows, with its one proof, at most 6>"],
"technologies": ["<skills and tools the sources name, at most 8>"],
"target_verticals": ["<industries they have worked in or want, at most 8>"],
"roles_sought": ["<job titles a source says they want, at most 10: a job a person is hired \
into, like 'Backend Engineer' or 'Engineering Manager', never a service they offer or a kind of \
work, like 'architecture reviews and advisory' or 'consulting'>"],
"years": null, "notice_period": "", "overlap_hours": "",
"candidates": {{"signature_name": [{{"value": "<name>", "source": 1, "quote": "<verbatim>"}}],
"signature_title": [], "location": [], "years": [], "technologies": [], "roles_sought": [],
"case_studies": [], "geographic_focus": [], "notice_period": [], "overlap_hours": [],
"company_sizes": [], "kind": [], "avoid": []}}}}
(one entry per value, one per item for the lists; an empty list when no source says it)"""

CAMPAIGN_SYSTEM_PROMPT = f"""\
You suggest who a seller should write to. You are given the seller's own profile. {UNTRUSTED_RULE}

Describe the BUYER, never the seller.
Return one JSON object and nothing else:
{{"target_titles": ["<job titles of the people who decide to buy this, best first, at most 6>"],
"icp_description": "<two or three plain sentences: what kind of company buys it, size, where>",
"research_questions": ["<a question whose answer makes an email to them specific, at most 3>"]}}
Rules:
- Job titles are jobs a person holds ("Head of Trading"), never departments or company types.
- Use only what the profile supports. Leave a field empty rather than guess."""

PAGE_CHARS = 6_000
TOTAL_CHARS = 48_000  # ten pages: the five fixed ones and up to five the site's links name
SEEKER_SOURCE_CHARS = 12_000  # a résumé is the main source, so it gets more room
SEEKER_TOTAL_CHARS = 50_000  # all sources and their labels together


def profile_user_prompt(domain: str, pages: Mapping[str, str]) -> str:
    parts: list[str] = []
    used = 0
    for url, text in pages.items():
        chunk = f"--- {url}\n{text.strip()[:PAGE_CHARS]}"
        if used + len(chunk) > TOTAL_CHARS:
            break
        parts.append(chunk)
        used += len(chunk)
    site = safe_inline(domain)
    return f"The website {site}:\n{untrusted_text(chr(10).join(parts))}\n\nFill in the profile."


def seeker_profile_user_prompt(sources: Sequence[tuple[str, str]]) -> str:
    """The person's sources, one fenced block each (the label, which may hold a link or a file
    name, is inside the fence with the text), in the order given: résumé and website first. The
    total is at most ``SEEKER_TOTAL_CHARS``: every source is guaranteed a share (half of an
    equal one), and what is left goes to the sources in order, each up to
    ``SEEKER_SOURCE_CHARS``, so one long file never pushes the others out."""
    heads = [
        f"--- [{n}] {' '.join(label.split())[:120]}\n" for n, (label, _) in enumerate(sources, 1)
    ]
    texts = [text.strip() for _, text in sources]
    fence = len("<untrusted>\n\n</untrusted>") + 1  # and the line break between blocks
    wanted = [min(len(t), SEEKER_SOURCE_CHARS) for t in texts]
    over = [len(h) + fence for h in heads]
    shares = list(wanted)
    if sum(w + o for w, o in zip(wanted, over, strict=True)) > SEEKER_TOTAL_CHARS and sources:
        floor = SEEKER_TOTAL_CHARS // (2 * len(sources))
        shares = [min(w, max(0, floor - o)) for w, o in zip(wanted, over, strict=True)]
        left = SEEKER_TOTAL_CHARS - sum(sh + o for sh, o in zip(shares, over, strict=True))
        for i, want in enumerate(wanted):
            extra = min(want - shares[i], max(0, left))
            shares[i] += extra
            left -= extra
    blocks = [
        untrusted_text(f"{head}{text[:share]}")
        for head, text, share in zip(heads, texts, shares, strict=True)
    ]
    return f"What the person gave:\n{chr(10).join(blocks)}\n\nFill in the profile."


def campaign_user_prompt(profile: Mapping[str, Any]) -> str:
    def field(value: object) -> str:
        if isinstance(value, list | tuple):
            return "; ".join(str(v) for v in value[:10])
        return str(value or "")[:1_500]

    seller = "\n".join(
        f"{label}: {field(profile.get(key))}"
        for label, key in PROFILE_FIELDS
        if field(profile.get(key))
    )
    return f"The seller:\n{untrusted_text(seller)}\n\nSuggest who to write to."
