"""Fake providers shared by the stage tests: they answer from canned data and count calls."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, ClassVar

from outbound.providers.ports import (
    CompanyMention,
    LlmResult,
    PageLink,
    PageText,
    RegistryEntry,
    SearchHit,
    SourceQuery,
)

GOOD_BODY = (
    "Acme's Leeds office opened last month, so your solar fleet now runs across more sites.\n\n"
    "For a UK trader we cut day-ahead forecast error by about a quarter, using data they "
    "already held. The models plug into your dispatch tools in days, not months.\n\n"
    "Do you want better forecasts across the new sites this year?"
)
# What the fake writer returns when the operator asks for changes on Review.
REVISED_EMAIL = (
    "Dear Jane,\n\nA shorter, warmer note: your Leeds office opened last month, and we would"
    " like to help with the forecasting behind it.\n\nWould a call next week work?\n\nSam Lee"
)
GOOD_DRAFT = {"subject": "Leeds solar forecasts", "body": GOOD_BODY, "based_on": ""}

# A job seeker's note to the person who hires engineers (the fake writer's reply in a job-seeker
# workspace). Written the way the seeker prompts ask: one true fact about them, one thing the
# sender did, a small question, no stock phrases.
SEEKER_BODY = (
    "Your team is moving dispatch tooling to Python and is hiring a backend "
    "engineer. That move is close to work I have done.\n\n"
    "I have spent six years writing Python services for energy companies. I moved a nightly "
    "forecast job to a queue of small workers. It went from five hours to forty minutes, and "
    "the same code now feeds three dashboards.\n\n"
    "I'm looking for a backend engineer role. Is the one on your careers page still open, "
    "and who reads applications for it?"
)
# The note as it was before the seeker length was brought to 80-110 words: 151 words, so over the
# seeker's 125 and flagged. For the tests that need a flagged note.
SEEKER_LONG_BODY = (
    "Your team is moving dispatch tooling to Python and a backend "
    "engineer is wanted. I have spent six years writing Python services for energy companies, "
    "mostly forecasting pipelines and the APIs that sit on top of them, so that stood out.\n\n"
    "One project is close to what you describe. I moved a nightly forecast job from a single "
    "server to a queue of small workers, cut its run time from five hours to forty minutes, and "
    "the same code now feeds three dashboards. It taught me a lot about keeping data jobs "
    "boring and easy to restart.\n\n"
    "I live in Leeds and can work UK hours or overlap with Europe. I'm not asking for a call "
    "yet. Is the backend role still open, and who reads applications for it? If it is, I will "
    "send a short note on how I would spend the first month."
)
SEEKER_REVISED_BODY = (
    "Hi Jane, a shorter note. I'm a Python engineer with six years in energy software, and I "
    "saw you are hiring a backend engineer. Is that role still open, and who should I send my "
    "work to?\n\nSam"
)
SEEKER_DRAFT = {"subject": "Backend engineer role", "body": SEEKER_BODY, "based_on": ""}


def confirm_every_rule(user: str) -> dict[str, Any]:
    """The rule check's default answer: yes to every rule it is asked about."""
    ids = re.findall(r"^(\w+)\. The company is:", user, flags=re.MULTILINE)
    return {"answers": [{"id": i, "is": "yes"} for i in ids]}


class FakeLlm:
    """Answers by the role named in the system prompt; ``replies`` overrides a role's JSON."""

    name = "fake-llm"
    model = "fake-model"
    INPUT_TOKENS = 1_000
    OUTPUT_TOKENS = 200

    ROLES: ClassVar[dict[str, str]] = {
        # A job seeker's prompts. They come first: some open with the same words as the
        # seller's (a company's own pages, one company against each criterion), and each
        # needs its own answer in a job-seeker workspace.
        "You write the brief that says which employers": "seeker_brief",
        "You plan web searches that find employers": "seeker_discovery",
        "You decide which companies could employ a person": "seeker_screen",
        "You read a company's own web pages and report what an engineer needs": "seeker_site",
        "You double-check rules that would turn a company away": "seeker_rule_check",
        "You do two things for an engineer": "seeker_news_signals",
        "You judge how well a company suits a person": "seeker_fit",
        "You check one company against each criterion of the brief that says which employers": (
            "seeker_qualify"
        ),
        "You write a short public page from one engineer": "proof_writer",
        "You check a short public page from an engineer": "proof_critic",
        "You write the first note from one engineer": "seeker_actor",
        "You check a note from an engineer": "seeker_critic",
        "You revise a note from an engineer": "seeker_revise",
        "You write two LinkedIn texts from one engineer": "seeker_linkedin",
        "You read what a person gives about themselves": "seeker_profile",
        "You suggest which employers a person should write to": "seeker_campaign_draft",
        # The corporate track's prompts, where they open differently (the rest match above).
        "report what a corporate professional needs": "seeker_site",
        "You do two things for a corporate professional": "seeker_news_signals",
        "You write a short public page from one corporate professional": "proof_writer",
        "You check a short public page from a corporate professional": "proof_critic",
        "You write the first note from a corporate professional": "seeker_actor",
        "You check a note from a corporate professional": "seeker_critic",
        "You revise a note from a corporate professional": "seeker_revise",
        "You write two LinkedIn texts from one corporate professional": "seeker_linkedin",
        "You read more pages of an employer's own website": "deep",
        "You read more pages of a company's own website": "deep",
        "read a company's own web pages": "site",
        "You do two things for a salesperson": "news_signals",
        "decide whether people found by a public search work": "employment",
        "judge how well a company matches": "fit",
        "pick the news worth opening": "news",
        "You revise a cold email exactly": "revise",
        "You write the first email from one person": "actor",
        "You write two LinkedIn texts": "linkedin",
        "You check a cold email before it goes": "critic",
        "You plan web searches that find companies": "discovery",
        "You write the brief that says which companies": "brief",
        "You read one web page that names companies": "extract",
        "You decide which companies fit": "screen",
        "You pick a company's own website": "website",
        "You check one company against each criterion": "qualify",
        "You read a seller's own website": "profile_draft",
        "You suggest who a seller should write to": "campaign_draft",
    }

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        self.calls: list[str] = []
        self.users: dict[str, str] = {}
        self.replies: dict[str, Any] = {
            "discovery": {"queries": ["grid forecasting for wind farm operators in Germany"]},
            "linkedin": {
                "drafts": [
                    {
                        "n": 1,
                        "note": "Jane, I read about Acme's Leeds contract. I work on forecasting "
                        "for grid operators.",
                        "message": (
                            "Jane, the Leeds grid contract is a three year deal, so forecast "
                            "error now lands on your own balance sheet instead of someone "
                            "else's. We built Forecaster for exactly that problem and cut "
                            "error for a comparable operator last year.\n\nHow are you "
                            "planning to handle imbalance costs once the contract's volumes "
                            "ramp up?"
                        ),
                    }
                ]
            },
            "employment": {"people": []},  # nobody is settled: everyone stays unsure
            "website": {"n": 0},  # no website is clearly theirs, unless a test says otherwise
            "brief": {
                "summary": "Utilities and grid operators that need better load forecasts.",
                "company_type": "any",
                "keywords": ["grid forecasting", "load forecasting"],
                "segments": ["utilities", "grid operators"],
                "regions": ["UK", "Germany"],
                "must_haves": [{"text": "operates or trades on the power grid", "weight": 3}],
                "disqualifiers": ["competitor: sells forecasting software"],
                "buying_signals": ["new grid project"],
                "source_hints": ["industry association member lists"],
            },
            "site": {
                "sector": "grid forecasting software",
                "summary": "Acme builds grid forecasting software for utilities.",
                "products": ["Forecaster"],
                "news": ["Opened a Leeds office"],
                "hooks": ["Their Leeds office opening"],
            },
            "signals": {
                "answers": {"Do they trade power?": "Yes, via a trading desk."},
                "hiring": "Hiring two data scientists",
                "tech": ["Python"],
            },
            "persona": {
                "people": [
                    {"name": "Jane Doe", "title": "CTO", "linkedin_url": ""},
                    {"name": "Cher", "title": "Singer"},
                ]
            },
            "deep": {"facts": []},
            "fit": {"score": 82, "reason": "Utility forecasting is exactly the target."},
            "qualify": {"criteria": [], "why_now": "", "risks": []},
            "profile_draft": {
                "company_name": "Globex",
                "industry": "industrial sensors",
                "mission": "Make plants safer.",
                "value_propositions": [
                    "Sensors that predict failures",
                    "Sensors that predict failures",
                ],
                "case_studies": [],
                "narrative": "Globex builds industrial sensors for plant operators.",
                "legal_name": "Globex Ltd",
                "postal_address": "2 Dock Road, Hull",
                "signature_name": "Mallory",  # a person's own field: must be dropped
            },
            "campaign_draft": {
                "target_titles": ["Head of Maintenance", "Plant Manager"],
                "icp_description": "Plant operators with ageing equipment.",
                "research_questions": ["Do they run continuous processes?"],
            },
            "news": {"company": [], "market": []},
            "extract": {"companies": []},
            **SEEKER_REPLIES,
            "seeker_rule_check": confirm_every_rule,  # the earlier reader was right, unless set
            "screen": screen_all(80),
            "revise": {"body": REVISED_EMAIL},
            "actor": GOOD_DRAFT,
            "critic": {"grounded": True, "human": True, "problem": ""},
        }
        self.replies.update(replies or {})

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        role = next((r for needle, r in self.ROLES.items() if needle in system), "unknown")
        self.calls.append(role)
        self.users[role] = user
        reply = self._reply(role, user)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        # A fixed size, so a model charge gives a known number of AI credits per call.
        return LlmResult(
            text=text,
            provider=self.name,
            model=self.model,
            input_tokens=self.INPUT_TOKENS,
            output_tokens=self.OUTPUT_TOKENS,
        )

    def _one(self, role: str, user: str) -> Any:
        reply = self.replies[role]
        return reply(user) if callable(reply) else reply  # a reply may depend on what was asked

    def _reply(self, role: str, user: str) -> Any:
        """The combined calls answer with the parts tests set by their old role: the site call
        brings the ``persona`` people when it was given team pages, and the news call brings
        the ``signals`` answers."""
        if role in ("site", "seeker_site"):
            site = self._one(role, user)
            if isinstance(site, dict) and "## Team pages" in user and "people" not in site:
                site = {**site, "people": self._one("persona", user).get("people", [])}
            return site
        if role in ("linkedin", "seeker_linkedin"):
            return _to_recipient(self._one(role, user), user)
        if role == "news_signals":
            news, signals = self._one("news", user), self._one("signals", user)
            if not isinstance(signals, dict):  # a test that breaks the signals reply on purpose
                return signals
            return {**news, **signals} if isinstance(news, dict) else news
        return self._one(role, user)


def _to_recipient(reply: Any, user: str) -> Any:
    """A LinkedIn text starts with the recipient's first name, so the canned drafts (written
    for Jane) are given the name the prompt asks for."""
    found = re.search(r"## Recipients\n<untrusted>\n1\. ([^,\n]+),", user)
    if not found or not isinstance(reply, dict) or found.group(1) == "Jane":
        return reply
    return json.loads(json.dumps(reply).replace("Jane", found.group(1)))


PROOF_MINIMAL: dict[str, Any] = {
    "noticed": "Your team is moving dispatch tooling to Python.",
    "done": [
        {
            "title": "A nightly job moved to workers",
            "text": "Moved a nightly forecast job from one server to a queue of small "
            "workers, from five hours to forty minutes.",
            "source": None,
        }
    ],
}
PROOF_RICH: dict[str, Any] = {
    "noticed": "Your team is moving dispatch tooling to Python, which is the kind of "
    "forecasting work I have been moving to queues.",
    "noticed_sources": [1],
    "figures": [],
    "done": [
        {
            **PROOF_MINIMAL["done"][0],
            "match": "Grid forecasting software in Python for utilities",
            "metric": None,
            "how": {
                "problem": "One server ran the whole nightly forecast job.",
                "did": "Moved it to a queue of small workers.",
                "tradeoff": "More moving parts to watch.",
            },
        }
    ],
    "record": None,
}


def proof_page_reply(user: str) -> dict[str, Any]:
    """A full page for Acme (the company the browser tests open) and a minimal page for any
    other company: the same writer, so a screen is seen with and without the richer parts."""
    return PROOF_RICH if "## Company\nAcme\n" in user else PROOF_MINIMAL


# What the fake model answers in a job-seeker workspace, by the roles above. The shapes are the
# seller's (the seeker prompts reuse them); the words are an engineer's.
SEEKER_REPLIES: dict[str, Any] = {
    "seeker_brief": {
        "summary": "Energy software companies with their own engineering team and a Python stack.",
        "company_type": "any",
        "keywords": ["energy software", "grid forecasting", "python"],
        "segments": ["energy software scale-ups", "grid analytics start-ups"],
        "regions": ["UK", "Germany"],
        "must_haves": [
            {"text": "has its own engineering team", "weight": 3},
            {"text": "hires remotely from the UK", "weight": 2},
        ],
        "disqualifiers": ["staffing or recruitment agency", "no engineering team"],
        "buying_signals": ["an open backend engineer role", "a recent funding round"],
        "source_hints": ["who is hiring lists", "funding round-ups"],
        "seed_companies": [],
    },
    "seeker_discovery": {
        "queries": [{"q": "energy software start-ups hiring Python engineers", "angle": "hiring"}]
    },
    "seeker_screen": lambda user: screen_all(80)(user),
    "seeker_site": {
        "company_name": "",
        "sector": "grid forecasting software",
        "summary": "Acme builds grid forecasting software in Python for utilities, with a team "
        "of about twenty engineers working remotely from the UK and Germany.",
        "products": ["Forecaster"],
        "news": ["Hiring a backend engineer", "Opened a Leeds office"],
        "hooks": ["Moving dispatch tooling to Python"],
        "ruled_out": [],
    },
    "seeker_news_signals": {
        "company": [],
        "market": [],
        "answers": {"Which engineering roles are open?": "A backend engineer."},
        "hiring": "A backend engineer",
        "tech": ["Python"],
    },
    "seeker_fit": {"score": 82, "reason": "An energy software team hiring a Python engineer."},
    "seeker_qualify": {"criteria": [], "why_now": "", "risks": []},
    # The proof page of a job seeker's note (outbound/prompts/proof.py): one observation from the
    # fake site read, one thing done from the profile, no source.
    "proof_writer": lambda user: proof_page_reply(user),
    "proof_critic": {
        "grounded": True,
        "respectful": True,
        "no_invented_numbers": True,
        "bad_sources": [],
        "problem": "",
    },
    "seeker_actor": SEEKER_DRAFT,
    "seeker_critic": {"grounded": True, "human": True, "problem": ""},
    "seeker_revise": {"body": SEEKER_REVISED_BODY},
    "seeker_linkedin": {
        "drafts": [
            {
                "n": 1,
                "note": "Jane, I saw you are moving dispatch tooling to Python. I build "
                "forecasting services and would like to connect.",
                "message": (
                    "Jane, your move of dispatch tooling to Python stands out because I "
                    "spent six years doing the same for energy forecasting pipelines. I cut "
                    "one nightly job from five hours to forty minutes by splitting it across "
                    "small workers. I am looking for a backend role like that."
                    "\n\nAre you hiring for backend work like that at the moment?"
                ),
            }
        ]
    },
    "seeker_profile": {
        "company_name": "Jo Rivers",
        "signature_name": "Jo Rivers",
        "signature_title": "Backend engineer",
        "industry": "energy software",
        "mission": "Build reliable data services for energy companies.",
        "geographic_focus": "UK and Germany",
        "location": "Leeds, United Kingdom",
        "narrative": "Jo is a backend engineer with six years in energy software. Jo builds "
        "forecasting pipelines and the APIs on top of them, and looks for a backend role.",
        "value_propositions": ["Keeps data jobs simple and easy to restart"],
        "case_studies": ["Cut a nightly forecast job from five hours to forty minutes"],
        "technologies": ["Python", "PostgreSQL"],
        "target_verticals": ["energy"],
        "roles_sought": ["Backend engineer"],
        "years": 6,
        "notice_period": "",
        "overlap_hours": "",
    },
    "seeker_campaign_draft": {
        "target_titles": ["Head of Engineering", "CTO"],
        "icp_description": "Energy software companies with their own engineering team, in the "
        "UK or Europe, that hire remotely.",
        "research_questions": ["Which engineering roles are open?"],
    },
}


def screen_all(score: int, **by_name: int) -> Callable[[str], dict[str, Any]]:
    """A screening reply giving every numbered company ``score``, or the score named for it
    (``Rival=10``); a score under 50 comes with a disqualifier."""

    def reply(user: str) -> dict[str, Any]:
        out = []
        for n, name in re.findall(r"^(\d+)\. ([^(\n]+?)(?: \(|\n|$)", user, re.MULTILINE):
            given = next((v for k, v in by_name.items() if k.lower() in name.lower()), score)
            out.append(
                {
                    "n": int(n),
                    "role": "buyer" if given >= 50 else "competitor",
                    "core": "shown",
                    "score": given,
                    "matched": ["fits"] if given >= 50 else [],
                    "disqualified_by": [] if given >= 50 else ["competitor"],
                    "reason": "fits the brief" if given >= 50 else "a competitor",
                }
            )
        return {"companies": out}

    return reply


class FakeDirectory:
    """A company source (like the YC directory) that names the companies it was given."""

    name = "yc_directory"

    def __init__(self, mentions: list[CompanyMention] | None = None) -> None:
        self.mentions = mentions or []
        self.queries: list[SourceQuery] = []
        self.limits: list[int] = []

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        self.queries.append(query)
        self.limits.append(limit)
        return self.mentions[:limit]


class FakeSearch:
    name = "fake-search"

    def __init__(
        self,
        pages: dict[str, str] | None = None,
        hits: list[SearchHit] | None = None,
        news: list[SearchHit] | None = None,
        market_news: list[SearchHit] | None = None,
        links: dict[str, list[PageLink]] | None = None,
    ) -> None:
        self.links = links or {}  # the links a page holds, given when asked for
        self.pages = {} if pages is None else pages
        self.hits = hits or []
        self.news = news or []  # answers the search for the company's own news
        self.market_news = market_news or []  # answers the search for its market (has "OR")
        self.searches: list[str] = []  # general searches only
        self.news_searches: list[tuple[str, int | None]] = []  # (query, days)
        self.extracted: list[list[str]] = []

    def search(
        self, query: str, *, max_results: int = 5, topic: str = "general", days: int | None = None
    ) -> list[SearchHit]:
        if topic == "news":
            self.news_searches.append((query, days))
            return self.market_news if " OR " in query else self.news
        self.searches.append(query)
        return self.hits

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        self.extracted.append(urls)
        return [
            PageText(url=u, text=self.pages[u], links=tuple(self.links.get(u, ())) if links else ())
            for u in urls
            if u in self.pages
        ]


class FakeRegistry:
    name = "fake-registry"

    def __init__(self, entries: list[RegistryEntry] | None = None) -> None:
        self.entries = entries or []
        self.queries: list[str] = []

    def search(self, company_name: str, *, max_results: int = 5) -> list[RegistryEntry]:
        self.queries.append(company_name)
        return self.entries


TEAM_PAGE = (
    "Our leadership team. Jane Doe is our Chief Technology Officer and leads the engineering "
    "group in Leeds, with twenty years in energy software. Cher runs our front desk."
)
UK_FOOTER = "Acme Energy Ltd. Registered in England and Wales. Company number 01234567. LS1 4AP"
PAGES = {
    "https://acme.co.uk": "Acme builds grid forecasting software for utilities.",
    "https://acme.co.uk/team": TEAM_PAGE,
    "https://acme.co.uk/contact": UK_FOOTER,
}


class ScriptedLlm:
    """Replies in order per role (the last reply repeats), and records every prompt it was sent."""

    name = "scripted"
    model = "scripted-model"
    ROLES = (
        ("You write the first email from one person", "actor"),
        ("You check a cold email before it goes", "critic"),
    )

    def __init__(self, actor: list[Any], critic: list[Any] | None = None) -> None:
        self._script = {"actor": list(actor), "critic": list(critic or [])}
        self.calls: list[str] = []
        self.prompts: dict[str, list[str]] = {"actor": [], "critic": []}
        self.systems: dict[str, list[str]] = {"actor": [], "critic": []}

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        role = next(r for needle, r in self.ROLES if needle in system)
        self.calls.append(role)
        self.prompts[role].append(user)
        self.systems[role].append(system)
        queue = self._script[role]
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LlmResult(text=text, provider=self.name, model=self.model)


class FakeMailbox:
    """An in-memory mailbox: drafts go in, and the test decides what appears in Sent."""

    address = "sam@quantra.example"

    def __init__(self) -> None:
        self.drafts: dict[str, Any] = {}
        self.appends = 0
        self.sent: list[Any] = []

    def append_draft(self, draft: Any) -> str:
        self.appends += 1
        self.drafts[draft.message_id] = draft
        return str(draft.message_id)

    def draft_exists(self, remote_draft_id: str) -> bool:
        return remote_draft_id in self.drafts

    def delete_draft(self, remote_draft_id: str) -> int:
        return int(self.drafts.pop(remote_draft_id, None) is not None)

    def list_sent(self, since: Any) -> list[Any]:
        return [m for m in self.sent if m.sent_at >= since]

    def list_inbox(self, since: Any) -> list[Any]:
        return []
