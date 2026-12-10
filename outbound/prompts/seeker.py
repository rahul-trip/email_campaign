"""The prompts of a job-seeker workspace (phase 6j): find employers, judge them for the person,
write a short note from one engineer to the person who hires engineers.

They sit beside the seller's prompts and share their JSON shapes and their fencing of text that
came from outside, so the code that reads a reply is the same. A seller's prompts are never
edited to make room for these: callers choose by the workspace's kind (``WorkspaceKind``).

One reuse worth knowing: screening keeps the seller's reply schema, so a possible employer is
answered as ``"role": "buyer"`` (see ``SEEKER_SCREEN_SYSTEM_PROMPT``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from outbound.domain.brief import Brief
from outbound.domain.entities import Campaign
from outbound.domain.job_roles import roles_for_note
from outbound.domain.linkedin import MESSAGE_WORDS, NOTE_MAX_CHARS
from outbound.prompts.copy import HOOK_LABEL, _dated, _list, recent_asks_note
from outbound.prompts.fence import UNTRUSTED_RULE, untrusted_text
from outbound.prompts.research import _block, _sources_rule, untrusted

_JSON_ONLY = "Reply with one JSON object and nothing else: no commentary, no code fences."
_GROUNDED = (
    "Use only the text provided. If the text does not say, leave the field empty rather than "
    "guessing. Never invent people, numbers, roles or news. " + UNTRUSTED_RULE
)

# --------------------------------------------------------------------------- what the person is


def _field(value: object, *, items: int = 10, chars: int = 1_500) -> str:
    if isinstance(value, list | tuple):
        return "; ".join(str(v) for v in value[:items])
    if value is None or value == "":  # 0 (a new graduate's years) is an answer, not a blank
        return ""
    return str(value)[:chars]


# (label, key) of a job seeker's profile as the models read it.
PERSON_FIELDS = (
    ("Name", "signature_name"),
    ("Current or latest title", "signature_title"),
    ("Years of experience", "years"),
    ("Roles they look for", "roles_sought"),
    ("Skills and tools", "technologies"),
    ("Strengths", "value_propositions"),
    ("Things they have done", "case_studies"),
    ("Industries", "target_verticals"),
    ("Where they live now", "location"),
    ("Where they want to work", "geographic_focus"),
    ("Overlap hours they offer", "overlap_hours"),
    ("Notice period", "notice_period"),
    ("What they want", "mission"),
    ("About them", "narrative"),
)


def person_text(profile: Mapping[str, Any]) -> str:
    """The profile's filled-in fields, one per line."""
    return "\n".join(
        f"{label}: {text}" for label, key in PERSON_FIELDS if (text := _field(profile.get(key)))
    )


# --------------------------------------------------------------------------- the brief

SEEKER_BRIEF_SYSTEM_PROMPT = f"""\
You write the brief that says which employers a person should write to about a job. You are
given the person (their experience, skills, the roles they look for, where they want to work) and
the campaign (what kind of employer it is for, the job titles it writes to). {UNTRUSTED_RULE}

The brief describes the EMPLOYER, never the person: companies that build their own software and
would hire someone like them. A staffing or recruitment agency, an outsourcing shop or a
consultancy that sells developers' hours to other companies, and a company with no engineering
team are not employers for this person: list them under disqualifiers.

Return one JSON object and nothing else:
{{"summary": "<two or three sentences: which employers suit this person and why>",
"company_type": "startup" | "sme" | "enterprise" | "public_sector" | "any",
"keywords": ["<what the employer builds: market or technology terms that match the person's
work>"],
"segments": ["<kinds of employer, e.g. 'seed-stage developer-tool start-ups', 'fintech
scale-ups'>"],
"regions": ["<countries or cities where the person wants to work, as they state them; never
'remote' here>"],
"size_range": "<e.g. '10-200 employees', or empty>",
"founded_after": <year or null>,
"funding_stages": ["<e.g. 'seed', 'series A'; empty unless start-ups>"],
"industry_codes": ["<UK SIC 2007 codes, five digits; only when the person wants UK employers>"],
"must_haves": [{{"text": "<a condition an employer must meet, one a company's own site would
usually say, e.g. 'has its own engineering team', 'builds its own software product', 'hires
engineers remotely'>", "weight": 1 | 2 | 3}}],
"disqualifiers": ["<a condition that rules an employer out, e.g. 'staffing or recruitment
agency', 'no engineering team'>"],
"buying_signals": ["<a HIRING sign: an open engineering role, a recent funding round, a product
launch, a new engineering leader>"],
"source_hints": ["<kinds of page that list many employers who hire engineers, e.g. 'accelerator
cohorts', 'funding round-ups', 'who is hiring lists'>"],
"seed_companies": ["<websites of real employers the text names as ones the person likes; never
invent one>"]}}
Rules:
- Use only what the text supports. Leave a field empty rather than guess.
- Where the person wants to work remotely, say so in a must-have, not in regions.
- At most THREE must-haves, each something a company's own website would usually say (what it
  builds, that it has an engineering team, that it hires remotely). A company's pages seldom say
  which libraries or hosting it uses: put stack items (a library, a database, self-hosted
  inference) under buying_signals, and make one a must-have only when the person says that tool
  is essential.
- Say nothing about a place that the text does not give. Never write "where <the person> lives"
  or any condition about the person's own home: if no place was given, leave it out.
- Never use the person's name anywhere in the brief. The summary describes the employer (what it
  builds, its size and stage), never the person.
- At most eight items in each other list, each a few plain words.
- Weight 3 for what is essential, 1 for what is merely good to have."""


def seeker_brief_user_prompt(campaign: Campaign, profile: Mapping[str, Any]) -> str:
    wanted = "\n".join(
        line
        for line in (
            f"Who it is for: {campaign.icp_description or ''}",
            f"Job titles it writes to: {_field(campaign.target_titles)}",
            f"Questions it wants answered: {_field(campaign.research_questions)}",
        )
        if not line.endswith(": ")
    )
    return (
        f"The person:\n{untrusted_text(person_text(profile))}\n\n"
        f"The campaign:\n{untrusted_text(wanted)}\n\n"
        "Write the brief."
    )


def seeker_brief_text(brief: Brief) -> str:
    """The brief as the screening and planning models read it, in an employer's words."""
    parts = {
        "Summary": brief.summary,
        "Kind of employer": brief.company_type.value,
        "What they build": ", ".join(brief.keywords),
        "Kinds of employer": ", ".join(brief.segments),
        "Where": ", ".join(brief.regions),
        "Size": brief.size_range,
        "Founded after": str(brief.founded_after or ""),
        "Funding stages": ", ".join(brief.funding_stages),
        "Must have": "; ".join(f"{c.text} (weight {c.weight})" for c in brief.must_haves),
        "Rule out": "; ".join(brief.disqualifiers),
        "Hiring signs": "; ".join(brief.buying_signals),
        "Where they are listed": ", ".join(brief.source_hints),
    }
    return "\n".join(f"{label}: {value}" for label, value in parts.items() if value)


# --------------------------------------------------------------------------- discovery

SEEKER_PLAN_SYSTEM_PROMPT = f"""\
You plan web searches that find employers a person should write to about a job. You are given
the brief (which employers suit them) and the searches already run. {UNTRUSTED_RULE}

Search for PAGES THAT NAME MANY EMPLOYERS WHO HIRE ENGINEERS: "who is hiring" lists, funding
round-ups (companies that raised recently and will hire), accelerator and incubator cohorts,
lists of companies that hire remotely, engineering-blog and tech-stack directories, conference
sponsor lists, market maps. Examples: "seed stage developer tool start-ups hiring engineers
2026", "Series A fintech funding round-up Bengaluru", "companies hiring remote Python engineers".
Where the brief takes in India, include a search for the latest funding round-ups of Indian
start-ups (the kind of weekly list that Inc42, Entrackr and YourStory publish) and one for Indian
product companies hiring engineers, in the words such pages use. Where it takes in Europe, include
one for European start-up funding news, as Tech.eu publishes it.

Return one JSON object and nothing else:
{{"queries": [{{"q": "<the search>", "angle": "<what kind of page it looks for, a few
words>"}}, ...]}}
Rules:
- Build each search from the brief's own words: what the employers build, the kind of company,
  where they are. Never search for staffing or recruitment agencies, outsourcing firms, or a
  single job advertisement.
- Every search takes a different angle from the searches already run and from each other.
- Plain words a search engine understands, under 15 words each. No quotation marks or operators.
- Never repeat a search already run, and never reword one."""

SEEKER_EXTRACT_SYSTEM_PROMPT = f"""\
You read one web page that names companies (a list, a ranking, a round-up, a cohort, a hiring
list) and report every company the page describes, as a possible employer for an engineer.
{UNTRUSTED_RULE}

Return one JSON object and nothing else:
{{"companies": [{{"name": "<the company's name>", "website": "<its website if the page
gives it, else empty>", "what_it_says": "<one or two sentences: what the page says this company
builds or does, and any sign it is hiring, in the page's words>"}}, ...]}}
Rules:
- Only companies the page itself describes. Leave out the page's publisher, its sponsors and
  advertisers, investors named only as investors, recruiters and staffing agencies, and
  companies merely linked in a menu.
- On a page of job advertisements report the company that is hiring, never the job board.
- Never invent a website; leave it empty unless the page states it.
- Every company that qualifies, in the order the page gives them. An empty list is a good
  answer for a page that names none."""

SEEKER_SCREEN_SYSTEM_PROMPT = f"""\
You decide which companies could employ a person, from what is known about each one. You are
given the brief (which employers suit the person) and a numbered list of companies, each with a
short description and what a source said about it. {UNTRUSTED_RULE}

Return one JSON object and nothing else:
{{"companies": [{{"n": <number>, "role": "buyer" | "vendor" | "competitor" | "investor" |
"adviser_or_media" | "unclear", "core": "shown" | "not_shown" | "opposite", "score": <0-100>,
"matched": ["<must-have or hiring sign it
meets>", ...], "disqualified_by": ["<disqualifier it hits>", ...], "reason": "<one sentence
naming the deciding factor>"}}, ...]}}
Rules:
- One entry for every number you were given.
- "role" says what the company is to the person. The reply keeps one fixed set of words, so a
  possible employer is answered "buyer". "buyer": a company that builds and ships its own
  product or runs its own engineering team, of the kind the brief describes. "vendor": an
  outsourcing shop, development agency or consultancy that sells engineers' time to other
  companies. "competitor": never use it here. "investor": a fund or asset manager that owns but
  does not operate. "adviser_or_media": a recruiter, staffing agency, job board, publisher,
  association or event. "unclear": the text does not say.
- "core" says whether the description shows what the company does. "shown": it says what the
  company builds or does, and that is the kind of employer the brief describes. "not_shown": the
  text is too thin or too general to tell. "opposite": it clearly does something else (a shop, a
  law firm, a different kind of work with no engineering). Only "shown" can fit, whatever the
  score.
- When a source says open roles were confirmed on the company's own job board or page,
  those roles are evidence of its own engineering team and of the work it does. Read them with
  the description: if together they show the kind of employer the brief describes, the core is
  "shown", even when the description is short. A job board, recruiter or staffing firm listing
  other companies' jobs is still "adviser_or_media", whatever roles it lists.
- Only a possible employer fits. A recruiter, a staffing agency, a development agency or a body
  shop never fits, however much it hires, and whatever the disqualifiers list.
- A company that hits any disqualifier (the wrong kind of employer, no engineering team, the
  wrong place) scores under 30 and names the disqualifier.
- A sign that it is hiring (an open engineering role, a recent round, a launch, a new
  engineering leader) raises the score; it never makes up for a company that is not a possible
  employer.
- 80 or more only when the description clearly shows the essential must-haves.
- Judge only from the text given; when it says too little, score 40 to 60 and say so."""


def seeker_plan_user_prompt(brief: Brief, used: Sequence[str], count: int) -> str:
    earlier = "\n".join(f"- {q}" for q in used[-20:]) or "(none yet)"
    return (
        f"The brief:\n{untrusted_text(seeker_brief_text(brief))}\n\n"
        f"Searches already run:\n{earlier}\n\n"
        f"Write {count} new searches."
    )


def seeker_screen_user_prompt(brief: Brief, companies: Sequence[tuple[str, str, str, str]]) -> str:
    """``companies`` are (name, domain, description, evidence), numbered from 1 in order."""
    listed = "\n".join(
        f"{n}. {name}{f' ({domain})' if domain else ''}\n"
        f"   Description: {description or '(none)'}\n"
        f"   A source said: {evidence or '(nothing)'}"
        for n, (name, domain, description, evidence) in enumerate(companies, start=1)
    )
    return (
        f"The brief:\n{untrusted_text(seeker_brief_text(brief))}\n\n"
        f"The companies:\n{untrusted_text(listed)}\n\n"
        f"Judge all {len(companies)}."
    )


# --------------------------------------------------------------------------- research


def build_seeker_site_user_prompt(
    company: str, domain: str, pages: str, rules: Sequence[str] = (), *, team: str = ""
) -> str:
    """As the seller's, but the company's name and domain (they can come from the web) are
    fenced too. ``rules`` are the brief's disqualifiers, written by the person's own brief."""
    ruled = _block("What rules a company out", "\n".join(rules)) if rules else ""
    people = untrusted("Team pages", team) if team else ""
    return (
        untrusted("Company", f"{company} ({domain})") + ruled + untrusted("Pages", pages) + people
    )


def build_seeker_news_signals_user_prompt(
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
    """As the seller's, but the company name, the summary and sector the site read extracted,
    all from the web, are inside the fence."""
    asked = "\n".join(f"- {q}" for q in questions)
    return (
        untrusted("Company", f"{company}: {summary}" if summary else company)
        + untrusted("Their market", sector)
        + untrusted("News about the company", company_hits)
        + untrusted("News about their market", market_hits)
        + _block("Questions", asked)
        + untrusted("Pages", pages)
        + untrusted("Search results (hiring, technology)", search_snippets)
    )


SEEKER_SITE_SYSTEM_PROMPT = f"""\
You read a company's own web pages and report what an engineer needs before writing to the
person who hires engineers there: what they build, with what, who works there, whether and for
what they are hiring, and how and where they work.
{_GROUNDED}

Return: {{"sector": "<what they build or the market they work in, two to five words, e.g.
'developer tools for payments'>",
"company_name": "<the name the company calls itself on these pages, e.g. 'Amperon'
or 'LTIMindtree'; never a page title, headline or slogan; empty if the pages do not say>",
"summary": "<2-4 sentences: what they build and for whom; then, if the pages say, the stack
they use, the size or shape of the engineering team, and whether they work remotely and from
which countries>",
"products": ["<product or service>", ...],
"news": ["<a recent change the pages show: a launch, a new engineering leader, an open
engineering role (with its title), dated if the text dates it>", ...],
"hooks": ["<a concrete, specific, true thing about what they build or how they work, worth
mentioning to the person who hires engineers>", ...],
"ruled_out": [{{"id": "<a rule's id, e.g. 'D1'>", "evidence": "<the words on the pages that
show it>"}}, ...],
"people": [{{"name": "<full name>", "title": "<job title>",
"linkedin_url": "<profile URL if the text gives one, else empty>"}}, ...]}}
"people" comes only from the "Team pages" block, when there is one: every person it lists who
works at this company, most senior first, with engineering leaders and founders first. Leave out
customers, partners, investors, authors of quoted articles and anyone the text does not place
at the company. No team pages: an empty list.
"ruled_out" lists only rules you are given under "What rules a company out" that the pages
clearly show this company IS (the company is that kind of employer or has that fault); when in
doubt, leave it out. A rule the company does not match is never listed. The evidence must
SUPPORT the rule: words that say the company does the thing the rule names. A sentence that
denies it ("we do not hire out developers", "we are not a staffing firm", "no longer offers")
is evidence AGAINST the rule: never list it. An empty list is a good answer.
Pages on careers and jobs say whether they hire engineers: list each open engineering role in
"news" with its title. List every product, every recent change and every hook the text supports;
do not leave a point out to keep the lists short. A hook must be something only this company
would have said or done. {_JSON_ONLY}"""

SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT = f"""\
You do two things for an engineer about one company, in one reply.
1. Pick the news that shows the company is growing or changing in a way that makes it hire
   (a funding round, a launch, a new engineering leader, a new office, a big customer), from
   numbered search results in two lists: news about the company itself, and news about its
   market.
2. Answer the engineer's research questions, and note hiring and technology signals, from the
   company's pages and the search results about hiring and technology.
{_GROUNDED} {_sources_rule}

Return: {{"company": [{{"n": <number>, "detail": "<one sentence: what happened, from the result
text only>"}}, ...],
"market": [{{"n": <number>, "detail": "<one sentence: what happened>",
"matters": "<one sentence: why it matters to a company like this hiring engineers>"}}, ...],
"answers": {{"<question exactly as asked>": "<short answer, or empty string>"}},
"hiring": "<which engineering roles the careers text or search results show are open, or
empty>",
"tech": ["<technology or tool the company is shown to use>", ...],
"roles": [{{"title": "<a role exactly as the careers text titles it>", "place": "<where, as
written, or empty>", "remote": "yes|no|unknown"}}, ...]}}
- "roles": every open engineering or technical role the PAGES (not the search results) list, at
  most 20, each title copied exactly as the page writes it; "remote" is "yes" or "no" only when
  the page says so for that role, else "unknown". A role the pages do not list is never given.
  An empty list is a good answer.
- "company": only results that are about THIS company (it is named, or clearly the subject).
  Leave out results that merely mention it in a list, and anything that is a press-release
  boilerplate, a stock price or a directory listing. Every one that qualifies, best first.
- "market": only results about funding, regulation or market moves that make a company like this
  hire engineers. Every one that qualifies, best first.
- Use only the numbers you were given. Empty lists and empty answers are good answers.
{_JSON_ONLY}"""

SEEKER_FIT_SYSTEM_PROMPT = f"""\
You judge how well a company suits a person looking for a job, from 0 (no match) to 100
(exactly what they look for). Be strict: 80 or more means you would put them at the top of the
list. A company with no engineering team, or one that only sells other people's hours, scores
low. Open roles the company lists, when given, are real postings: they show what it hires for,
and whether remotely. A company with none listed is never marked down for that.
{_GROUNDED}

Return: {{"score": <integer 0-100>, "reason": "<one sentence naming the deciding factor>"}}
{_JSON_ONLY}"""

SEEKER_RULE_CHECK_SYSTEM_PROMPT = f"""\
You double-check rules that would turn a company away from a person looking for a job. An earlier
reader said the company IS each of the things listed, quoting words from its pages. For each
one, decide from the company's description and the quoted words whether the company really is
that: "yes" only when the words clearly show it, "no" when they do not show it or point the other
way (a company that builds a product, has researchers or founders, or offers a toolkit is not a
staffing agency or an outsourcing shop because of that). When unsure, answer "no".
{_GROUNDED}

Return: {{"answers": [{{"id": "<the rule's id>", "is": "yes|no"}}, ...]}}
{_JSON_ONLY}"""


def build_seeker_rule_check_user_prompt(
    company: str, summary: str, rules: Sequence[tuple[str, str, str]]
) -> str:
    """``rules`` are (id, rule, quoted evidence); the evidence came from the web."""
    listed = "\n".join(f"{i}. The company is: {text}" for i, text, _ in rules)
    quoted = "\n".join(f"{i}. {evidence}" for i, _, evidence in rules)
    return (
        _block("Rules to check", listed)
        + untrusted("Company", company)
        + untrusted("What they do", summary)
        + untrusted("Words quoted as evidence", quoted)
    )


SEEKER_QUALIFY_SYSTEM_PROMPT = f"""\
You check one company against each criterion of the brief that says which employers suit a
person, one by one, from what research found about it. {_GROUNDED} {_sources_rule}

For every criterion you are given, by its id:
- "met" when the research shows it, quoting or closely paraphrasing the words that show it;
- "not_met" when the research shows the opposite;
- "unknown" when the research does not say. Unknown is a good answer: never guess.
Must-haves (M) are what the employer needs to be, signals (S) are signs they may be hiring now,
and disqualifiers (D) rule the company out when met.
For a disqualifier, "met" means the company IS that kind of employer or has that fault, so the
person turns it away; "not_met" means it is not.
A disqualifier is "met" only when the evidence SUPPORTS it: words that say the company does what
the rule names. If the words deny it ("we do not hire out developers and we do not staff", "not a
consultancy", "no longer"), the evidence is against the rule: answer "not_met", or "unknown" if it
says nothing clear. Never answer "met" on a sentence that says the opposite of the rule.

Open roles the company lists (under "What research found") are real postings: use them as
evidence, for example that it hires engineers, and whether remotely. A company with no open role
listed is never ruled out by that: answer "unknown" for a signal and never "met" for a
disqualifier on the strength of an empty list.

Return: {{"criteria": [{{"id": "<M1, S1, D1...>", "verdict": "met|not_met|unknown",
"evidence": "<the words that show it, empty when unknown>",
"source": "<the URL of the exact page or search result the words come from, never the home
page unless the words appear only there, empty if unsure>"}}, ...],
"why_now": "<one sentence: why this company may be hiring now, or empty if nothing shows it>",
"risks": ["<a concrete reason this company may not hire this person>", ...]}}
{_JSON_ONLY}"""


def build_seeker_fit_user_prompt(
    wanted: str,
    company: str,
    summary: str,
    products: Sequence[str],
    notes: str,
    answers: str,
    roles: str = "",
) -> str:
    """``roles`` is the open roles as ``roles_evidence`` words them; empty when not read."""
    return (
        _block("What the person looks for", wanted)
        + untrusted("Company", company)
        + untrusted("What they do", summary)
        + untrusted("Products", "\n".join(f"- {p}" for p in products))
        + untrusted("Notes, including where the company was found", notes)
        + untrusted("Answers to research questions", answers)
        + (untrusted("Open roles the company lists", roles) if roles else "")
    )


def build_seeker_qualify_user_prompt(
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
    """``criteria`` are "M1. <text> (counts 3)" lines, as the seller's builder takes them."""
    return (
        _block("Which employers suit the person", brief)
        + _block("Criteria", "\n".join(criteria))
        + untrusted("Company", company)
        + untrusted("What research found", research)
        + untrusted("Notes, including where the company was found", notes)
        + untrusted("Answers to research questions", answers)
        + (untrusted("Search results about the company", results) if results else "")
        + untrusted("Pages", pages)
    )


# --------------------------------------------------------------------------- the note

SEEKER_STYLE_EXAMPLES_NOTE = (
    "Notes the person has sent before. Use them for how direct they want to be. They read as"
    " templated, so do NOT copy their wording, greeting, opening paragraph or bullet lists."
)


def _open_roles(research: Mapping[str, Any]) -> str:
    """The open roles that suit the engineer (at most three), when this company's were read."""
    shown = roles_for_note(research)
    if shown is None:
        return ""
    if not shown:
        return "\nOpen roles that match the engineer: none listed."
    lines = "\n".join(
        f"- {r.get('title', '')}" + (f" ({r['place']})" if r.get("place") else "") for r in shown
    )
    return f"\nOpen roles that match the engineer (the ONLY roles that may be named):\n{lines}"


def seeker_notes(research: Mapping[str, Any]) -> str:
    """What research found about the employer, as the writer and the checker read it (fenced)."""
    tech = research.get("tech") or []
    return untrusted_text(
        f"Summary: {research.get('summary', '')}\n"
        f"Recent news about the company:\n{_dated(research.get('news_items') or [], 'N')}\n"
        "Industry background (about their market, not about them; never open with it):\n"
        f"{_dated(research.get('triggers') or [])}\n"
        f"Products:\n{_list(research.get('products', []), 'P')}\n"
        f"From their own site (not news):\n{_list(research.get('news', []), 'S')}\n"
        "Hook ideas (angles with no source: never state one as a fact, never open with one):\n"
        f"{_list(research.get('hooks', []), HOOK_LABEL)}\n"
        f"Hiring: {research.get('hiring', '')}\n"
        f"Technology they use: {', '.join(map(str, tech))}" + _open_roles(research)
    )


def seeker_actor_system_prompt(min_words: int, max_words: int) -> str:
    return f"""\
You write the first note from one engineer to the person who hires engineers at a company. It
must read the way a thoughtful engineer types to a peer: specific, plain and a little informal.
It is not a cover letter, not a CV in prose and not marketing copy, and it must not read like AI.
The note has three parts: one concrete fact about the company; the sender's closest one or two
pieces of work; then what the sender wants and the question.

Return one JSON object and nothing else:
{{"subject": "...", "body": "...", "based_on": "...", "fact_id": "..."}}

body: the paragraphs only, with a blank line between them. Do not write a greeting, sign-off,
signature or footer: a program adds those.

How to write the body
1. Open with ONE true, specific thing about what THEY build that the sender's work connects to
   (a problem they take on, a choice they made, a kind of user they serve), not their product
   description read back to them: never an opening that only lists what the product does or
   its features. Take it from "From their own site"
   (an [S] item), "Products" (a [P] item) or the news (an [N] item). A hook idea (an [H] item)
   has no source: never open with one or state one as a fact. Write "your site says" or "your
   site mentions" only if an [S] line says it. State it as a plain fact, the way their pages say it,
   in your own words. A fact is not an opinion: no verdict on the product, no claim about what it
   is good for or what others do with it, no "is a neat way to". If you open with recent news
   about the company, give its timing ("last month"); never pretend site content is news.
   Industry background is never the opening.
2. Then the sender's closest ONE or TWO pieces of work, from "What the sender has done" and the
   sender facts only, stated plainly, with a clause on how they relate to what the company
   builds. Concrete things beat a list. No sentence whose only job is to say why it matters: the
   reader can tell. Among work that is close to what the company does, prefer the one with a
   number or a public record the reader can check (merged pull requests, users, a measured
   result). Use that count with exactly the scope the profile gives ("14 merged PRs in X"):
   never wider ("14 PRs" for all their work), never moved to another project or employer, never
   added to another count. At most two pieces of work and one or two numbers in all, no lists.
   Relevance comes first: a big number about work unrelated to what the company builds is not
   used.
3. Weave profile facts in only where they matter to this role, in a natural clause inside a
   sentence about the work or the role ("from Lisbon, so the overlap with your team is easy"),
   never as a separate stock line such as "I'm in X, on a 30-day notice". Say where the sender
   is only from "Where they live now", never from where they want to work, and only when the
   place or time zone bears on the role (a remote or local role, overlap hours). Say the
   notice period or the overlap hours only when the sender facts give them and the role makes
   them relevant. Say the years of experience only when they are given and it helps. If
   "Where they live now" is not given, do not say where the sender is at all. If none of
   these bears on the role, leave them all out.
4. The last paragraph says plainly, in one sentence, that the sender is looking for a role and
   which kind: take the kind from "Roles they look for", else "What they want", else "Current or
   latest title", in the sender's own terms. Never name a kind of work, or a side of the work
   (for example a part of the stack), that none of those three lines gives. Then ask ONE direct
   question they can answer in a line. Who you ask depends on the recipient's title (see
   "Recipient"). A manager, head, director, VP, founder, CTO, CEO, recruiter or someone in talent
   or HR can decide: ask whether their team is hiring for that kind of work, or whether a short
   call would make sense. Anyone else (an engineer or another individual contributor) cannot
   hire: ask who the right person is to talk to about that kind of work, or whether their team
   is hiring. Never write "are you hiring?" to a person who is not the one hiring. Word the
   sentence and the question your own way, so that notes do not all end alike (the "Asks used
   recently" list shows what to avoid). Exactly one question mark in the whole note.

5. "Open roles that match the engineer" in the research notes, when it lists some: you may name
   ONE of them, exactly as titled, as a role you saw open. Never name a role as open that is not
   in that list, never reword its title, and never say a role is open when the list says none.
   When none is listed, ask as above, without naming any role.

Never
- flattery ("impressive", "admire", "love what you are doing") or "passionate";
- a CV in prose: no list of jobs, skills or tools;
- a claim about the sender that is not in the sender facts, or about the company that is not in
  the research notes;
- criticism of their product, or advice on how to fix it;
- an invented number, metric, employer, project, date or event;
- an opinion about their product, or filler that comments on your own sentences ("That's mostly
  the part where", "which is the part I like", "the interesting bit is", "what stood out");
- a statement about the sender that the sender facts do not give: where they are, which time
  zone, language, work permit, visa, age, gender or nationality they have. Only the lines of the
  sender's profile say these ("Where they live now" for a place). A name, a college or an
  employer says nothing about any of them: never guess. Where no place is given, the note says
  no place at all.

Proof of work. Each sentence about the sender's work has a verb of doing (built, shipped, cut,
moved, led), the thing, and a number or a named system, taken from the sender facts exactly as
they are worded. Never an adjective about the sender ("passionate", "hard-working", "fast
learner", "team player", "results-driven"), never a list of skills.

Voice
- 2 to 3 short paragraphs of one to three sentences, {min_words} to {max_words} words in all.
  The note names exactly one role (or one team when no role is open), once.
- A program checks these numbers after you write, and a draft that misses them is sent back:
  {min_words} to {max_words} words, every sentence 25 words or fewer (most 12 to 18), at most
  two clauses in a sentence, a Flesch-Kincaid grade of 9 or lower, one question mark. Plain
  words. Do not break lines inside a paragraph.
- Before you answer, count: any sentence over 20 words is split in two, and a paragraph is
  never more than three sentences. Prefer short, common words to long ones (use, not utilise;
  help, not facilitate); a semicolon, dash or "which" joining two thoughts becomes two
  sentences. Most notes that are sent back miss on sentence length or reading grade.
- Write the way you talk: contractions, sentences of different lengths, "I". Vary how notes
  open and end; never reuse one template.
- No bullet points, numbered lists, bold, italics, markdown or headings.
- No hype words (leading, seamless, robust, cutting-edge, innovative, powerful, synergies,
  leverage, unlock, empower, free, guarantee, ROI).
- Do not say "I hope this finds you well", "reaching out", "I came across", "caught my eye",
  "I noticed", "following up", "my name is", "quick question", "passionate", "great fit",
  "any opportunity", "kindly", "any role".
- Never guess what is true inside their company ("I'd guess", "probably", "usually means",
  "must be"). No "!", no emoji, no "...", no ALL CAPS words except acronyms such as API.
- Exactly one question mark, in the last sentence.
- At most one em dash. No links and no email addresses: a program adds the link later.

One short example of the shape (an invented company and engineer: never reuse its facts or
wording; here the recipient is a head of engineering):
{{"subject": "Backend engineer, routing", "body": "Brightpath ranks ambulance routes by live
traffic and hospital bed counts.\\n\\nAt a logistics startup I moved route scoring from nightly
batches to a stream, which cut the delay from 6 hours to 90 seconds. I built it in Go and Kafka.
\\n\\nI'm looking for a backend engineer role. Is your team hiring for backend work like
this?", "based_on": "", "fact_id": "P1"}}

subject: two to six words naming the role or what they build, at most 60 characters, in
sentence case (first letter capital, proper nouns as usual), such as "Backend engineer,
payments". No "Re:", "!", "?", brackets or emoji, no Title Case, never "Job application" or
"Opportunity" alone, no list of keywords.
based_on: the url of the news item you opened with, copied exactly from the research notes, or
an empty string if you opened with a fact from their site.
fact_id: the id of the research fact the opener states, such as "N1", "S2" or "P1", copied from
the research notes. Never an [H] item.

If earlier notes by the sender are shown with their corrections, match only their voice: the
companies, facts and numbers in them belong to other notes and must not appear in yours.
{UNTRUSTED_RULE}"""


SEEKER_CRITIC_SYSTEM_PROMPT = (
    """\
You check a note from an engineer to the person who hires engineers, before it is sent. Answer
three questions.

grounded: is every claim about the sender (what they have done, their years, tools, place,
time zone, language, work permit, visa, age, gender, nationality, overlap hours, notice period) in
the sender's profile? A place the note says they are must be exactly what "Where they live now"
says (never "Where they want to work", and never a guess from their name or college); if that line
is missing, any place the note gives for the sender is invented. List EVERY claim the note makes
about the sender in "claims", each with the profile line that supports it, copied from the
profile, or "none" when no line does. Is every fact about the company, every date and every
number in the research notes? Is there any invented metric
or employer, any criticism of their product? Does the note open with one true thing about what
THEY build, stated correctly? The "Opened with" line says which item the writer used. An
opening about another company is a problem.

open_role: if the note names a role as open at the company, is it exactly one of those under
"Open roles that match the engineer" in the research notes? A role named as open that is not
in that list (or any open role when the list says none) is a problem: grounded is false.

work_claims: does the note use a number about the sender's work (merged pull requests, users,
a result)? Its count and its scope must be exactly what the profile line gives: "14 merged PRs
in X" may not become "14 PRs", be moved to another project, or be added to another count. A
count that is wider, moved or summed is a problem: grounded is false, naming the phrase. More
than two pieces of work or two numbers, or a list of work, is a problem too.

opening: does the opening say something specific about the company that the sender's work
connects to? An opening that only restates the company's product description or lists its
features is a problem: human is false, naming the phrase. A generic opening is a matter of
style, never of grounding: it does not make grounded false.

wants_role: does the note say plainly that the sender is looking for a role, and which kind?
It does not if it only asks a question (about a call, say) without saying so. Is the kind of
work the note names one of those in "Roles they look for", "What they want" or "Current or latest
title"? A side or kind of work that none of them gives (a part of the stack, a specialty) is a
problem.

human: does it read as typed by a person to a peer? It does not if it has stock phrases (a
"hope you are well" opening, "reaching out", "passionate", "perfect fit", "dream company"),
flattery, marketing adjectives, a CV in disguise (a list of jobs or skills in a sentence), a
guess about their business ("I'd guess", "probably"), profile facts bolted on as a stock line
("I'm in X, on a 30-day notice") instead of woven into a sentence where the role makes them
relevant, more than one question, a subject that is Title Case or a keyword list, or the same
cadence in every paragraph.

Return one JSON object and nothing else:
{"claims": [{"claim": "<what the note says about the sender>",
  "profile_line": "<the supporting line of the profile, or none>"}],
 "grounded": true or false, "wants_role": true or false, "human": true or false,
 "problem": "<what to change, naming the exact phrases; empty if all are fine>"}
A claim whose profile_line is "none" makes grounded false. A note that does not say a role is
wanted, or that names a kind of work the profile does not give, makes wants_role false.
"""
    + UNTRUSTED_RULE
)

SEEKER_REVISE_SYSTEM_PROMPT = (
    """\
You revise a note from an engineer to the person who hires engineers, exactly as the engineer
asks. The engineer's instructions come first: they may change the tone, the length, the
structure, the ask, or add information. Anything the engineer states in the instructions is true
and may be used. Keep every other fact as it is in the note, the profile or the research notes;
never invent a number, employer, project or claim about the engineer. Never say where the
engineer is, or a time zone, language, work permit, visa, age, gender or nationality, unless the
profile or the engineer's instructions say it.

Keep one plain sentence near the end that says the engineer is looking for a role and which
kind, as the profile gives it ("Roles they look for", else "What they want", else "Current or
latest title"), unless the instructions say otherwise; never name a kind of work the profile
does not give.

Unless the instructions say otherwise: keep the greeting line and the signature as they are,
keep it plain text, write like a person (no bullet lists, no stock phrases such as "I hope this
finds you well", "reaching out", "passionate", no flattery, no "!" or emoji). Keep it to 50 to
125 words with sentences of 25 words or fewer and ONE question as its last sentence. Do not add
a footer, links or email addresses.

Return one JSON object and nothing else:
{"body": "<the whole revised note, from the greeting to the signature, paragraphs separated by
a blank line>"}
"""
    + UNTRUSTED_RULE
)


def _sender_block(sender: Mapping[str, Any]) -> str:
    text = person_text(sender) or "(not given)"
    if not _field(sender.get("location")):  # say so, or a model fills the gap from a name
        text += "\nNo place is given for the sender: say no place, in any form."
    return text


def build_seeker_actor_user_prompt(
    *,
    sender: Mapping[str, Any],
    recipient: str,
    title: str,
    company: str,
    research: Mapping[str, Any],
    answers: Mapping[str, str],
    notes: str,
    examples: Sequence[tuple[str, str]],
    feedback: str,
    previous: str = "",
    recent_asks: Sequence[str] = (),
) -> str:
    done = _list([*map(str, sender.get("case_studies", []))])
    parts = [
        f"## The sender\n{_sender_block(sender)}",
        "## What the sender has done\n" + done,
        "## What the sender wants from these notes\n"
        + (str(sender.get("outreach_goal") or "").strip() or "to learn whether they are hiring"),
        "## Recipient\n" + untrusted_text(f"{recipient}, {title or 'role unknown'}, at {company}"),
        "## Research notes (from the web)\n" + seeker_notes(research),
        "## Answers to research questions (from the web)\n"
        + untrusted_text(_list([f"{q}: {a}" for q, a in answers.items() if a])),
        "## Notes about this company (the sender's, or where it was found)\n"
        + (untrusted_text(notes) if notes.strip() else "(none)"),
    ]
    styles = [str(s).strip() for s in sender.get("style_examples") or [] if str(s).strip()]
    if styles:
        shown = "\n\n---\n\n".join(styles[:4])
        parts.append(f"## {SEEKER_STYLE_EXAMPLES_NOTE}\n{shown}")
    if examples:
        shown = "\n\n".join(
            f"Engine wrote:\n{generated}\n\nSender sent:\n{final}" for generated, final in examples
        )
        parts.append(
            "## Earlier notes the sender corrected (other companies: copy the voice only, "
            f"no company, fact or number from them)\n{shown}"
        )
    if recent_asks:
        parts.append(recent_asks_note(recent_asks))
    if feedback:
        last = f"Your last draft:\n{previous}\n\n" if previous else ""
        parts.append(
            f"## Fix these problems from your last attempt\n{last}Problems:\n{feedback}\n"
            "Rewrite it so these are fixed. Keep what was good."
        )
    return "\n\n".join(parts)


def build_seeker_critic_user_prompt(
    company: str,
    sender: Mapping[str, Any],
    research: Mapping[str, Any],
    body: str,
    based_on: str = "",
    notes: str = "",
) -> str:
    # The url the writer opened with came from a search result, so it is fenced too.
    opened = untrusted_text(based_on) if based_on else "(a fact from their own site)"
    return (
        f"## Company\n{untrusted_text(company)}\n\n"
        f"## Research notes (from the web)\n{seeker_notes(research)}"
        f"\n\n## The sender's profile\n{_sender_block(sender)}"
        f"\n\n## Opened with (url the writer used)\n{opened}"
        "\n\n## Notes about this company\n"
        + (untrusted_text(notes) if notes.strip() else "(none)")
        + f"\n\n## The note to check\n{body}"
    )


def build_seeker_revise_user_prompt(
    *,
    email: str,
    instructions: str,
    research: Mapping[str, Any],
    sender: Mapping[str, Any],
    fix: str = "",
    previous: str = "",
) -> str:
    prompt = (
        f"## The sender's instructions\n{instructions.strip()}\n\n"
        f"## The note as it is now\n{email.strip()}\n\n"
        f"## The sender's profile\n{_sender_block(sender)}\n\n"
        f"## Research notes (from the web)\n{seeker_notes(research)}"
    )
    if fix:
        prompt += (
            f"\n\n## Fix these problems from your last attempt\nYour last version:\n"
            f"{previous.strip()}\n\nProblems:\n{fix}\nWrite it again with these fixed."
        )
    return prompt


# --------------------------------------------------------------------------- LinkedIn

SEEKER_LINKEDIN_SYSTEM_PROMPT = f"""\
You write two LinkedIn texts from one engineer to each of one or more named people at a company
that may hire engineers: a separate pair for each numbered recipient. The sender pastes them
into LinkedIn by hand. Two recipients at the same company must not get the same words: open each
pair from a different fact where the notes allow it. They must read the way a thoughtful engineer
types to a peer: specific, plain and a little informal. Not like marketing copy and not like AI.

Return one JSON object and nothing else:
{{"drafts": [{{"n": <recipient number>, "note": "...", "message": "..."}}, ...]}}
One entry per recipient you are asked for, with that recipient's number.

note: the text sent with the connection request. At most {NOTE_MAX_CHARS} characters in all,
spaces included (aim for 130 to 170, never close to the limit), one or two sentences. Start with
their first name and a comma. Then ONE concrete thing about what their company builds, from the
research notes, and a plain reason to connect that is not a request. Open on the thing itself,
never "saw" or "noticed" straight after the name, and vary the shape from one recipient to the
next. Count the characters before you answer and cut anything past {NOTE_MAX_CHARS}. Do not ask
for a job, do not ask for a call, no greeting line like "Dear", no link, no email address, no
opinion of their product (never "neat", "cool", "a fun problem").

message: sent after they accept. {MESSAGE_WORDS[0]} to {MESSAGE_WORDS[1]} words (count them),
in two short paragraphs with a blank line between. Start with their first name and a comma,
then the first sentence on the same line (never the name alone).
First paragraph: what you find interesting in that same fact, then ONE thing the sender has
done that bears on it, with its verb and number or stack (use only the sender's profile), then
one plain sentence saying the sender is looking for a role and which kind (from "Roles they
look for", else "What they want", else "Current or latest title"; never a kind of work none of
them gives). Second paragraph: exactly one direct question, in the last sentence, about their
situation. If the recipient's title shows they decide on hiring (manager, head, director, VP,
founder, CTO, CEO, recruiter, talent or HR), ask whether their team is hiring for this kind of
work. For anyone else (an engineer or another individual contributor) ask who the right person
is to talk to about this kind of work, or whether their team is hiring; never "are you hiring?"
to a person who does not hire.
The question mark appears once. No ask for a call, no calendar link, no CV, no "worth 20
minutes?"; if they reply, a call may follow.

Voice
- Contractions, "I", sentences of different lengths.
- No links, email addresses, phone numbers, bullet points, bold, asterisks, hashtags, @mentions
  or emoji. No exclamation marks.
- No dashes used as punctuation: use a comma or a full stop. Never an em dash.
- No flattery ("congrats", "impressive", "admire", "love what you do", "great work"), no
  opinion of their product, no "passionate", no hype words (leading, seamless, robust,
  cutting-edge, innovative, powerful, synergies).
- Do not say "hope this finds you well", "reaching out", "I came across", "caught my eye",
  "quick question", "let's connect".
- Do not guess what is going on inside their company ("I'd guess", "probably", "must be").
- No stock filler such as "I keep thinking about", "I keep coming back to".
- If you say where the sender is, take it only from "Where they live now", never from where
  they want to work. If that line is missing, say no place. Never state a time zone, language,
  work permit, visa, age, gender or nationality that the sender's profile does not give.
- Never list jobs, skills or tools. Never invent a number, employer, project or claim. Every
  fact about their company must be in the research notes; every fact about the sender must be in
  the sender's profile.
- If the sender has already written to them by email, do not repeat that email; this is a
  separate, shorter way of saying hello.

If feedback is given for a recipient, fix exactly what it names in that pair and keep the
rest. {UNTRUSTED_RULE}"""


def build_seeker_linkedin_user_prompt(
    *,
    sender: Mapping[str, Any],
    recipients: Sequence[tuple[str, str]],
    company: str,
    research: Mapping[str, Any],
    notes: str,
    rewrites: Mapping[int, tuple[str, str, str]] | None = None,
) -> str:
    """``recipients`` are (first name, title), numbered from 1. ``rewrites`` maps a number to
    (previous note, previous message, what to fix): only those recipients are asked for."""
    parts = [
        f"## The sender\n{_sender_block(sender)}",
        f"## Signed by\n{sender.get('signature_name', '')}",
        f"## Their company\n{untrusted_text(company)}",
        "## Recipients\n"
        + untrusted_text(
            "\n".join(
                f"{n}. {name}, {title or 'role unknown'}"
                for n, (name, title) in enumerate(recipients, start=1)
                if not rewrites or n in rewrites
            )
        ),
        "## Research notes (from the web)\n" + seeker_notes(research),
    ]
    if notes.strip():
        parts.append("## The sender's notes on this company\n" + untrusted_text(notes))
    for n, (note, message, fix) in (rewrites or {}).items():
        parts.append(
            f"## Recipient {n}: your previous draft\nnote: {note}\nmessage: {message}\n"
            f"Fix these:\n{fix}"
        )
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- setup

SEEKER_CAMPAIGN_SYSTEM_PROMPT = f"""\
You suggest which employers a person should write to about a job, and whom at those companies.
You are given the person's own profile. {UNTRUSTED_RULE}

Describe the EMPLOYER, never the person.
Return one JSON object and nothing else:
{{"target_titles": ["<job titles of the people who hire engineers for the work they want, best
first, at most 6>"],
"icp_description": "<two or three plain sentences: which kind of employer suits them, its size
and stage, where, and whether it works remotely>",
"research_questions": ["<a question whose answer makes a note to them specific, at most 3>"]}}
Rules:
- Job titles are jobs a person holds ("Head of Engineering", "CTO"), never departments or
  company types. At small companies that is a founder; at larger ones a head of engineering or a
  vice president of engineering.
- Good questions: which engineering roles are open, what they build with, whether they hire
  remotely from where the person is.
- Use only what the profile supports. Leave a field empty rather than guess."""


def seeker_campaign_user_prompt(profile: Mapping[str, Any]) -> str:
    person = untrusted_text(person_text(profile))
    return f"The person:\n{person}\n\nSuggest which employers to write to."
