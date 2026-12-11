"""Prompts for the research stage: read a company's pages, answer questions, score the fit."""

from __future__ import annotations

from collections.abc import Sequence

from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text

_JSON_ONLY = "Reply with one JSON object and nothing else: no commentary, no code fences."
_GROUNDED = (
    "Use only the text provided. If the text does not say, leave the field empty rather than "
    "guessing. Never invent people, numbers or news. " + UNTRUSTED_RULE
)

SITE_SYSTEM_PROMPT = f"""\
You read a company's own web pages and report what a salesperson needs before writing to them.
{_GROUNDED}

Return: {{"sector": "<the market they work in, two to five words, e.g. 'wind power forecasting'>",
"company_name": "<the name the company calls itself on these pages, e.g. 'Amperon'
or 'LTIMindtree'; never a page title, headline or slogan; empty if the pages do not say>",
"summary": "<2-3 sentences: what the company does and for whom>",
"products": ["<product or service>", ...],
"news": ["<recent, specific, dated if the text dates it>", ...],
"hooks": ["<a concrete, specific thing worth mentioning in a first email>", ...],
"ruled_out": [{{"id": "<a rule's id, e.g. 'D1'>", "evidence": "<the words on the pages that
show it>"}}, ...],
"people": [{{"name": "<full name>", "title": "<job title>",
"linkedin_url": "<profile URL if the text gives one, else empty>"}}, ...]}}
"people" comes only from the "Team pages" block, when there is one: every person it lists who
works at this company, most senior first. Leave out customers, partners, investors, authors of
quoted articles and anyone the text does not place at the company. No team pages: an empty
list.
"ruled_out" lists only rules you are given under "What rules a company out" that the pages
clearly show this company meets; when in doubt, leave it out. An empty list is a good answer.
List every product or service, every recent news item and every hook the text supports; do
not leave a point out to keep the lists short. A hook must be something only this company
would have said or done. {_JSON_ONLY}"""

DEEP_SYSTEM_PROMPT = f"""\
You read more pages of a company's own website (customers, case studies, pricing, products,
news) and pick out what is worth mentioning in a first email, beyond what is already known.
{_GROUNDED}

Return: {{"facts": [{{"fact": "<one specific thing a page says: a named customer, a result, a
price point, a launch, a hire; at most 40 words, in your own plain words>",
"url": "<the address of the page in brackets that says it>"}}, ...]}}
At most 6 facts, best first. Skip anything already listed under "Already known". A fact must be
something only this company has said or done; no slogans, no general claims. An empty list is a
good answer. {_JSON_ONLY}"""

DEEP_SEEKER_SYSTEM_PROMPT = f"""\
You read more pages of an employer's own website (careers, engineering, team, blog, product)
and pick out what a job applicant could truthfully mention in a first note, beyond what is
already known.
{_GROUNDED}

Return: {{"facts": [{{"fact": "<one specific thing a page says: a project, a stack, a team's
work, a hiring plan, a launch; at most 40 words, in your own plain words>",
"url": "<the address of the page in brackets that says it>"}}, ...]}}
At most 6 facts, best first. Skip anything already listed under "Already known". A fact must be
something only this employer has said or done; no slogans, no perks lists. An empty list is a
good answer. {_JSON_ONLY}"""

EMPLOYMENT_SYSTEM_PROMPT = f"""\
You decide whether people found by a public search work at one company. For each numbered
person you get the headline and snippet of their public profile.
{_GROUNDED}

For each person answer one of:
- "works_here": the text says they work at this company now.
- "not_here": the text says they work at a different company now, or they are clearly a
  namesake (a person whose name is the company's name, a page that is not a person, a
  different company that shares a word with this one).
- "unsure": the text does not say, or it is out of date. Prefer "unsure" to a guess.

Return: {{"people": [{{"n": <number>, "verdict": "works_here" | "not_here" | "unsure",
"reason": "<one short sentence quoting what decided it>"}}, ...]}}
{_JSON_ONLY}"""
_sources_rule = (
    "Never name the site, board, directory or search tool where something was found (for example "
    'Hacker News, Y Combinator, a job board or a search engine); say "a job post", "a public '
    'listing" or "their careers page" instead.'
)

NEWS_SYSTEM_PROMPT = f"""\
You pick the news worth opening a first email to one company with. You are given numbered
search results in two lists: news about the company itself, and news about its market.
{_GROUNDED} {_sources_rule}

Return: {{"company": [{{"n": <number>, "detail": "<one sentence: what happened, from the result
text only>"}}, ...],
"market": [{{"n": <number>, "detail": "<one sentence: what happened>",
"matters": "<one sentence: why it matters to this company>"}}, ...]}}
- "company": only results that are about THIS company (it is named, or clearly the subject).
  Leave out results that merely mention it in a list, and anything that is a press-release
  boilerplate, a job ad, a stock price or a directory listing. Every one that qualifies, best first.
- "market": only results about regulation, tenders, funding, acquisitions or market moves that a
  company like this one would care about. Every one that qualifies, best first.
- Use only the numbers you were given. Empty lists are a good answer. {_JSON_ONLY}"""

NEWS_SIGNALS_SYSTEM_PROMPT = f"""\
You do two things for a salesperson about one company, in one reply.
1. Pick the news worth opening a first email with, from numbered search results in two lists:
   news about the company itself, and news about its market.
2. Answer the salesperson's research questions, and note hiring and technology signals, from
   the company's pages and the search results about hiring and technology.
{_GROUNDED} {_sources_rule}

Return: {{"company": [{{"n": <number>, "detail": "<one sentence: what happened, from the result
text only>"}}, ...],
"market": [{{"n": <number>, "detail": "<one sentence: what happened>",
"matters": "<one sentence: why it matters to this company>"}}, ...],
"answers": {{"<question exactly as asked>": "<short answer, or empty string>"}},
"hiring": "<what the careers text or search results show about hiring, or empty>",
"tech": ["<technology or tool the company is shown to use>", ...]}}
- "company": only results that are about THIS company (it is named, or clearly the subject).
  Leave out results that merely mention it in a list, and anything that is a press-release
  boilerplate, a job ad, a stock price or a directory listing. Every one that qualifies, best first.
- "market": only results about regulation, tenders, funding, acquisitions or market moves that a
  company like this one would care about. Every one that qualifies, best first.
- Use only the numbers you were given. Empty lists and empty answers are good answers.
{_JSON_ONLY}"""

FIT_SYSTEM_PROMPT = f"""\
You judge how well a company matches a seller's ideal customer, from 0 (no match) to 100
(exactly the target). Be strict: 80 or more means you would put them at the top of the list.
{_GROUNDED}

Return: {{"score": <integer 0-100>, "reason": "<one sentence naming the deciding factor>"}}
{_JSON_ONLY}"""

QUALIFY_SYSTEM_PROMPT = f"""\
You check one company against each criterion of a seller's ideal-customer brief, one by one,
from what research found about it. {_GROUNDED} {_sources_rule}

For every criterion you are given, by its id:
- "met" only when the company's own pages, or a dated source about it, directly show it,
  quoting or closely paraphrasing the words that show it. Being in the same sector, or linked
  to the thing (it buys from, supplies, serves or partners with such companies) is NOT enough:
  a criterion naming a kind of company is met only if the company IS that kind, as its own
  business says. A household energy supplier is not an energy trader or a generator;
- "not_met" when the research shows the opposite, or shows it is a different kind of company
  from the one named;
- "unknown" when the research does not say. Unknown is a good answer: never guess.
Must-haves (M) are what the company needs to be, signals (S) are signs they may buy now, and
disqualifiers (D) rule the company out when met.

Return: {{"criteria": [{{"id": "<M1, S1, D1...>", "verdict": "met|not_met|unknown",
"evidence": "<the words that show it, empty when unknown>",
"source": "<the URL of the exact page or search result the words come from, never the home
page unless the words appear only there, empty if unsure>"}}, ...],
"why_now": "<one sentence: why this company might buy now, or empty if nothing shows it>",
"risks": ["<a concrete reason this company may not buy>", ...]}}
{_JSON_ONLY}"""


def _block(title: str, body: str) -> str:
    return f"## {title}\n{body.strip() or '(nothing)'}\n"


def untrusted(title: str, body: str) -> str:
    return f"## {title}\n{untrusted_text(body)}\n"


def build_site_user_prompt(
    company: str, domain: str, pages: str, rules: Sequence[str] = (), *, team: str = ""
) -> str:
    """``rules`` are the brief's disqualifiers as "D1. <text>" lines, if it has any; ``team``
    is the text of the team, leadership and about pages, read for the people on them."""
    ruled = _block("What rules a company out", "\n".join(rules)) if rules else ""
    people = untrusted("Team pages", team) if team else ""
    return (
        untrusted("Company", f"{company} ({domain})") + ruled + untrusted("Pages", pages) + people
    )


def build_deep_user_prompt(company: str, domain: str, known: Sequence[str], pages: str) -> str:
    """The extra pages of a strong lead's site, with what research already holds so it is not
    said twice."""
    return (
        untrusted("Company", f"{company} ({domain})")
        + _block("Already known", "\n".join(f"- {k}" for k in known))
        + untrusted("Pages", pages)
    )


def build_news_user_prompt(
    company: str, sector: str, summary: str, company_hits: str, market_hits: str
) -> str:
    return (
        untrusted("Company", f"{company}: {summary}" if summary else company)
        + untrusted("Their market", sector)
        + untrusted("News about the company", company_hits)
        + untrusted("News about their market", market_hits)
    )


def build_news_signals_user_prompt(
    *,
    company: str,
    sector: str,
    summary: str,
    company_hits: str,
    market_hits: str,
    questions: Sequence[str],
    pages: str,
    search_snippets: str,
) -> str:
    asked = "\n".join(f"- {q}" for q in questions)
    return (
        build_news_user_prompt(company, sector, summary, company_hits, market_hits)
        + _block("Questions", asked)
        + untrusted("Pages", pages)
        + untrusted("Search results (hiring, technology)", search_snippets)
    )


def build_fit_user_prompt(
    icp: str, company: str, summary: str, products: Sequence[str], notes: str, answers: str
) -> str:
    return (
        _block("Ideal customer", icp)
        + untrusted("Company", company)
        + untrusted("What they do", summary)
        + untrusted("Products", "\n".join(f"- {p}" for p in products))
        + untrusted("Notes, including where the company was found", notes)
        + untrusted("Answers to research questions", answers)
    )


def build_qualify_user_prompt(
    *,
    brief: str,
    criteria: Sequence[str],
    company: str,
    research: str,
    notes: str,
    answers: str,
    pages: str,
    results: str = "",
) -> str:
    """``criteria`` are "M1. <text> (counts 3)" lines; ``notes`` include what discovery found,
    which came from the web, so they are fenced like the pages."""
    return (
        _block("Who the seller looks for", brief)
        + _block("Criteria", "\n".join(criteria))
        + untrusted("Company", company)
        + untrusted("What research found", research)
        + untrusted("Notes, including where the company was found", notes)
        + untrusted("Answers to research questions", answers)
        + (untrusted("Search results about the company", results) if results else "")
        + untrusted("Pages", pages)
    )


def build_employment_user_prompt(company: str, domain: str, summary: str, people: str) -> str:
    return untrusted(
        "Company", f"{company} ({domain}): {summary}" if summary else f"{company} ({domain})"
    ) + untrusted("People", people)
