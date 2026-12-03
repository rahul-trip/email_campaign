"""The Tech.eu Funding Explorer: European start-ups found by their recent funding rounds.

Docs: https://funding.tech.eu/api-docs and https://funding.tech.eu/api/v1/openapi.json (no key,
no account). Data licensed CC BY 4.0: wherever it is shown, cite "Tech.eu Funding Explorer" and
link the page it came from, which every mention does in its ``evidence`` and ``source_url``.
Per-IP limits: 120 requests a minute, 600 an hour, 2,000 a day.

``/rounds`` lists rounds newest first and filters by one country and one sector at a time, so a
search asks for at most ``MAX_PAGES`` pages of rounds: one per (country, sector) pair when there
are few enough, else per sector with the countries checked here. Rounds name the company but
not its website or what it does, so the first ``MAX_DETAILS`` companies are read from
``/companies/{id}``; the rest come without a website, which discovery finds later.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from outbound.domain.discovery import TECHEU
from outbound.domain.domains import registrable_domain
from outbound.providers.errors import ProviderError
from outbound.providers.http import HttpClient
from outbound.providers.ports import CompanyMention, SourceQuery

BASE_URL = "https://funding.tech.eu"
API = "/api/v1"
PAGE_SIZE = 100  # the most /rounds gives at once
MAX_PAGES = 3  # pages of rounds per search
MAX_DETAILS = 10  # company profiles read per search, for the website and description
RECENT_DAYS = 2 * 365  # rounds this recent say a company is active and growing
ATTRIBUTION = "Tech.eu Funding Explorer"

# The Explorer's sectors (its /sectors taxonomy), and the words of a brief that mean each.
_SECTOR_WORDS: dict[str, tuple[str, ...]] = {
    "AI": ("ai", "artificial intelligence", "machine learning", "ml", "llm", "genai",
           "generative"),
    "Fintech": ("fintech", "payment", "banking", "bank", "lending", "insurance", "insurtech",
                "wealth", "crypto", "regtech", "finance", "financial"),
    "Healthtech": ("health", "healthcare", "healthtech", "medtech", "medical", "biotech",
                   "pharma", "clinical"),
    "Software": ("software", "saas", "devtool", "developer"),
    "Cleantech": ("cleantech", "climate", "climatetech", "carbon", "sustainability",
                  "renewable", "solar", "wind"),
    "Energy": ("energy", "grid", "battery", "power", "utility", "electricity"),
    "Cybersecurity": ("security", "cybersecurity", "cyber"),
    "Edtech": ("education", "edtech", "learning"),
    "Proptech": ("property", "real estate", "proptech", "construction"),
    "HRtech": ("hr", "hiring", "recruiting", "recruitment", "payroll", "hrtech"),
    "Legaltech": ("legal", "legaltech", "law"),
    "Marketing": ("marketing", "adtech", "advertising", "martech"),
    "E-commerce": ("ecommerce", "e-commerce", "retail", "commerce", "marketplace"),
    "Foodtech": ("food", "foodtech", "restaurant"),
    "Agritech": ("agriculture", "agritech", "agtech", "farming"),
    "Transportation": ("mobility", "transport", "transportation", "logistic", "automotive"),
    "Deeptech": ("deeptech", "quantum"),
    "Semiconductors": ("semiconductor", "chip"),
    "Robotics": ("robotic", "robot", "automation"),
    "Space": ("space", "satellite"),
    "Gaming": ("gaming", "game"),
    "Cloud": ("cloud", "infrastructure"),
    "Telecom": ("telecom", "telco"),
    "Hardware": ("hardware", "iot"),
    "Defence": ("defence", "defense"),
    "Travel": ("travel", "tourism"),
    "Media": ("media", "publishing"),
}  # fmt: skip
MAX_SECTORS = 3

# A brief's place, as the Explorer names the country (None: all of its coverage).
_EUROPE_WIDE = {"europe", "eu", "european union", "emea", "central europe", "eastern europe",
                "western europe", "northern europe", "southern europe", "cee"}  # fmt: skip
_COUNTRIES: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(
        ("uk", "gb", "united kingdom", "great britain", "britain", "england", "scotland",
         "wales", "northern ireland"),
        ("UK",),
    ),
    "czechia": ("Czech Republic",), "holland": ("Netherlands",), "turkey": ("Türkiye",),
    "turkiye": ("Türkiye",),
    "nordics": ("Sweden", "Denmark", "Norway", "Finland", "Iceland"),
    "nordic": ("Sweden", "Denmark", "Norway", "Finland", "Iceland"),
    "scandinavia": ("Sweden", "Denmark", "Norway"),
    "dach": ("Germany", "Austria", "Switzerland"),
    "benelux": ("Belgium", "Netherlands", "Luxembourg"),
    "baltics": ("Estonia", "Latvia", "Lithuania"),
    **{
        c.lower(): (c,)
        for c in ("Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czech Republic",
                  "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
                  "Iceland", "Ireland", "Israel", "Italy", "Latvia", "Lithuania", "Luxembourg",
                  "Malta", "Netherlands", "Norway", "Poland", "Portugal", "Romania", "Serbia",
                  "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland", "Türkiye",
                  "Ukraine")
    },
}  # fmt: skip


class TechEuFunding:
    name = TECHEU

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._http = HttpClient(self.name, BASE_URL, client=client)
        self._today = today

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        """Companies with a recent round in the brief's European countries and sectors, newest
        round first. No sector the Explorer knows, or no European place, means no search."""
        sectors = sectors_for(query.keywords)
        countries = countries_for(query.regions)
        if not sectors or countries == ():
            return []
        rounds = self._rounds(sectors, countries, since=self._since(query.founded_after),
                              want=limit + len(query.exclude_domains))  # fmt: skip
        found: dict[str, dict[str, Any]] = {}  # company id -> its newest round
        for item in rounds:
            company = item.get("company") or {}
            cid, founded = str(company.get("id") or ""), company.get("founded")
            if not cid or not company.get("name") or cid in found:
                continue
            if countries and company.get("country") not in countries:
                continue
            if query.founded_after and isinstance(founded, int) and founded < query.founded_after:
                continue
            found[cid] = item
        skip = {d.lower() for d in query.exclude_domains}
        mentions: list[CompanyMention] = []
        for n, (cid, item) in enumerate(found.items()):
            if len(mentions) >= limit:
                break
            detail = self._company(cid) if n < MAX_DETAILS else {}
            mention = _mention(item, detail)
            if mention.domain and mention.domain in skip:
                continue
            mentions.append(mention)
        return mentions

    def _since(self, founded_after: int | None) -> date:
        recent = self._today() - timedelta(days=RECENT_DAYS)
        return max(recent, date(founded_after, 1, 1)) if founded_after else recent

    def _rounds(
        self, sectors: list[str], countries: tuple[str, ...] | None, *, since: date, want: int
    ) -> list[dict[str, Any]]:
        """At most ``MAX_PAGES`` pages of rounds, taking turns between the filters."""
        if countries and len(countries) * len(sectors) <= MAX_PAGES:
            filters = [{"country": c, "sector": s} for c in countries for s in sectors]
        else:  # too many pairs: ask by sector, keep the countries here
            filters = [{"sector": s} for s in sectors]
        queue: list[tuple[dict[str, str], str | None]] = [(f, None) for f in filters]
        rounds: list[dict[str, Any]] = []
        companies: set[str] = set()
        for _ in range(MAX_PAGES):
            if not queue or len(companies) >= want:
                break
            params, after = queue.pop(0)
            page = self._http.get_object(
                f"{API}/rounds",
                {**params, "from": since.isoformat(), "limit": PAGE_SIZE,
                 **({"after": after} if after else {})},
            )  # fmt: skip
            data = [r for r in page.get("data") or [] if isinstance(r, dict)]
            rounds += data
            companies |= {str((r.get("company") or {}).get("id")) for r in data}
            if page.get("nextCursor"):
                queue.append((params, str(page["nextCursor"])))
        rounds.sort(key=lambda r: str(r.get("date") or ""), reverse=True)  # newest first
        return rounds

    def _company(self, cid: str) -> dict[str, Any]:
        """The company's profile; one that is gone (404) leaves only the round's facts. Any
        other failure (rate limit, outage) fails the search, to be tried another run."""
        try:
            return self._http.get_object(f"{API}/companies/{cid}")
        except ProviderError as error:
            if error.status_code != 404:
                raise
            return {}


def _stem(word: str) -> str:
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


def sectors_for(keywords: Iterable[str]) -> list[str]:
    """The Explorer's sectors that the brief's words name, in the brief's order, at most
    ``MAX_SECTORS``: a whole phrase first ("real estate"), then its words one by one."""
    found: dict[str, None] = {}
    for keyword in keywords:
        text = keyword.lower().strip()
        whole = [s for s, names in _SECTOR_WORDS.items() if text in (s.lower(), *names)]
        words = {f(w) for w in re.findall(r"[a-z0-9-]+", text) for f in (str, _stem)}
        # "machine learning" is AI, not "learning" (Edtech) as well
        found.update(dict.fromkeys(whole or [
            s for s, names in _SECTOR_WORDS.items() if any(w in (s.lower(), *names) for w in words)
        ]))  # fmt: skip
    return list(found)[:MAX_SECTORS]


def countries_for(regions: Iterable[str]) -> tuple[str, ...] | None:
    """The countries to ask for: ``None`` for all (no region, or Europe as a whole), ``()``
    when every region is outside the Explorer's coverage (the US, India)."""
    places = [re.sub(r"^the ", "", r.strip().lower()) for r in regions]
    if not places or any(p in _EUROPE_WIDE for p in places):
        return None
    return tuple(dict.fromkeys(c for p in places for c in _COUNTRIES.get(p, ())))


def page_url(path: str) -> str:
    return f"{BASE_URL}{path}" if path.startswith("/") else path


def _money(amount: object) -> str:
    if not isinstance(amount, int | float) or amount <= 0:
        return ""
    if amount >= 1_000_000:
        return f"€{amount / 1_000_000:.1f}M".replace(".0M", "M")
    return f"€{round(amount / 1000)}k"


def _mention(item: dict[str, Any], detail: dict[str, Any]) -> CompanyMention:
    company = item.get("company") or {}
    cid = str(company["id"])
    sectors = [str(s) for s in (detail.get("sectors") or company.get("sectors") or [])]
    country = str(detail.get("country") or company.get("country") or "")
    city = str(detail.get("city") or company.get("city") or "")
    founded = detail.get("founded") or company.get("founded")
    url = page_url(str(detail.get("canonicalUrl") or f"/companies/{cid}"))
    return CompanyMention(
        name=str(detail.get("name") or company["name"]),
        domain=registrable_domain(str(detail.get("website") or "")) or None,
        description=str(detail.get("description") or "")[:1_000],
        tags=tuple(sectors)[:10],
        country=country,
        founded=founded if isinstance(founded, int) else None,
        stage=str(item.get("stage") or ""),
        source=TECHEU,
        source_url=url,
        evidence=_evidence(item, sectors, city, country, founded),
    )


def _evidence(
    item: dict[str, Any], sectors: list[str], city: str, country: str, founded: object
) -> str:
    """The round in one line for screening, citing the Explorer as its licence asks."""
    stage = str(item.get("stage") or "funding")
    amount = _money(item.get("amountEur"))
    investors = ", ".join(str(i) for i in (item.get("investors") or [])[:3])
    head = f"{ATTRIBUTION}: {stage} round" + (f" of {amount}" if amount else "")
    head += f" on {item['date']}" if item.get("date") else ""
    head += f" from {investors}" if investors else ""
    facts = [
        ", ".join(p for p in (city, country) if p),
        ", ".join(sectors[:4]),
        f"founded {founded}" if isinstance(founded, int) else "",
        f"round {page_url(str(item['url']))}" if item.get("url") else "",
    ]
    detail = "; ".join(f for f in facts if f)
    return f"{head}. {detail}" if detail else head
