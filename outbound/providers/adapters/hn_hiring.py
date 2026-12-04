"""Hacker News "Ask HN: Who is hiring?", the monthly thread where companies post their roles.

Docs: https://hn.algolia.com/api (public, no key, 10,000 requests an hour per IP; no charge).
The newest thread is found by its poster (``whoishiring``) and its title, then read once through
``/items/{id}`` and kept in memory for six hours; each search filters it locally. Every top-level
comment is one company's post; replies are ignored. A post is a person's text: it is capped, its
links are only ever read as text (never followed) and the company's site is never fetched.

A post's first line is conventionally ``Company | role | place | REMOTE | link``. The company is
field one (a parenthesised stage such as ``(Series A)`` is kept apart), the website is the first
link on that line that is not a job board, a tracker or a social site, and the place is the rest
of the line. Only companies that are hiring ever appear here, so every post is a hiring signal.
"""

from __future__ import annotations

import html
import re
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any

import httpx

from outbound.domain.company_size import LABELS, class_of_stage
from outbound.domain.discovery import EUROPE_PLACES, HN_HIRING
from outbound.domain.domains import is_platform, registrable_domain
from outbound.providers.adapters.yc_directory import _in_place, _stems, _terms, _word
from outbound.providers.http import HttpClient
from outbound.providers.ports import CompanyMention, SourceQuery

BASE_URL = "https://hn.algolia.com/api/v1"
KEEP_SECONDS = 6 * 3600
MAX_AGE_DAYS = 45  # an older thread is not this month's: nobody there is hiring now
MAX_POSTS = 2000
MAX_POST_CHARS = 6000
TITLE = "ask hn: who is hiring?"  # not "Who wants to be hired?" and not "Freelancer?"
HN_ITEM = "https://news.ycombinator.com/item?id="

# Links on a post's first line that are never the company's own site.
NOT_A_SITE = frozenset(
    {
        "greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com",
        "breezy.hr", "recruitee.com", "bamboohr.com", "workday.com", "myworkdayjobs.com",
        "jobvite.com", "icims.com", "teamtailor.com", "personio.de", "personio.com",
        "join.com", "rippling.com", "wellfound.com", "angel.co", "ycombinator.com",
        "ycombinator.org", "linkedin.com", "google.com", "notion.so", "notion.site",
        "github.com", "bit.ly", "t.co", "twitter.com", "x.com", "forms.gle", "typeform.com",
    }
)  # fmt: skip
ROLE_WORDS = (
    "engineer", "backend", "frontend", "full stack", "fullstack", "data", "ml", "devops", "sre",
    "mobile", "security", "designer", "product", "ios", "android",
)  # fmt: skip
_REMOTE_ANYWHERE = ("worldwide", "global", "anywhere")
_EUROPE_WIDE = frozenset(
    {"europe", "eu", "european union", "emea", "nordics", "nordic", "scandinavia", "dach",
     "benelux", "baltics", "cee", "central europe", "eastern europe", "western europe",
     "northern europe", "southern europe"}
)  # fmt: skip
_US = ("us", "usa", "u.s.", "united states", "america")
_US_WORDS = ("usa", "u.s.", "u.s.a", "united states", "america")  # how a post says the US
# Whole words only: "us" is not in "Russia", "Columbus" or "status"; "Cambridge" alone is not
# the US (only "Cambridge, MA").
_US_NAMED = re.compile(r"(?<![\w.])(?:us|usa|u\.s\.|united states)(?![\w])")
_US_CITIES = re.compile(
    r"(?<![\w])(?:san francisco|sf bay area|bay area|palo alto|mountain view|menlo park|sunnyvale"
    r"|san jose|oakland|seattle|new york|nyc|brooklyn|boston|cambridge,\s*ma|austin|los angeles"
    r"|chicago|denver|boulder|atlanta|miami|washington,?\s*dc|philadelphia|pittsburgh|raleigh"
    r"|salt lake city|portland|san diego)(?![\w])"
)
# ", TX" after a city, in capitals (", in", ", de" and ", id" are also words and country codes).
_US_STATE = re.compile(
    r",\s*(?:AK|AL|AR|AZ|CA|CO|CT|DC|FL|GA|HI|IA|IL|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE"
    r"|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY)\b"
)

_URL = re.compile(r"https?://[^\s|<>\"')]+", re.IGNORECASE)
_BARE = re.compile(
    r"(?<![@\w./-])(?:www\.)?[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?![\w@-])"
)
_ANCHOR = re.compile(r"<a\s[^>]*?href=\"([^\"]*)\"[^>]*>.*?</a>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_CUT = re.compile(r"\s[\u2013\u2014-]\s|\s(?:is|are)\s+hiring\b", re.IGNORECASE)
_STAGE = re.compile(r"\(([^()]{1,40})\)")


class HnWhoIsHiring:
    name = HN_HIRING

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._http = HttpClient(self.name, BASE_URL, client=client)
        self._clock = clock
        self._wall = wall_clock
        self._posts: list[_Post] = []
        self._fetched_at: float | None = None

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        """Companies that posted this month, the ones whose post names most of the query's words
        first, then in the thread's order. A post must name at least one of the words when any
        were given, and its place must suit the query's regions when any were given."""
        terms = _terms(query.keywords)
        skip = {d.lower() for d in query.exclude_domains}
        scored: list[tuple[int, int, _Post]] = []
        for order, post in enumerate(self._thread()):
            if post.domain and post.domain in skip:
                continue
            if query.regions and not suits_regions(query.regions, post.line, remote_anywhere=True):
                continue
            if query.remote and not query.regions and not post.remote:
                continue
            size = class_of_stage(post.stage)
            if query.sizes and size is not None and size not in query.sizes:
                continue
            stems = _stems(post.text)
            hits = sum(t in stems for t in terms)
            if terms and not hits:
                continue
            scored.append((-hits, order, post))
        scored.sort(key=lambda item: item[:2])
        return [_mention(post) for *_, post in scored[:limit]]

    def _thread(self) -> list[_Post]:
        now = self._clock()
        if self._fetched_at is None or now - self._fetched_at > KEEP_SECONDS:
            self._posts = self._read()
            self._fetched_at = now
        return self._posts

    def _read(self) -> list[_Post]:
        found = self._http.get_json(
            "/search_by_date", {"tags": "story,author_whoishiring", "hitsPerPage": 5}
        )
        hits = found.get("hits") if isinstance(found, dict) else None
        threads = [
            h
            for h in hits or []
            if isinstance(h, dict)
            and str(h.get("title") or "").strip().lower().startswith(TITLE)
            and isinstance(h.get("created_at_i"), int)
            and str(h.get("objectID") or "").isdigit()
        ]
        if not threads:
            return []
        latest = max(threads, key=lambda h: h["created_at_i"])
        if self._wall() - latest["created_at_i"] > MAX_AGE_DAYS * 86400:
            return []
        month = datetime.fromtimestamp(latest["created_at_i"], UTC).strftime("%B %Y")
        item = self._http.get_json(f"/items/{latest['objectID']}")
        children = item.get("children") if isinstance(item, dict) else None
        posts = []
        for child in (children or [])[:MAX_POSTS]:
            post = _parse(child, month)
            if post is not None:
                posts.append(post)
        return posts


class _Post:
    __slots__ = ("comment_id", "domain", "line", "month", "name", "remote", "rest", "stage", "text")

    def __init__(self, comment_id: str, line: str, rest: str, month: str) -> None:
        self.comment_id = comment_id
        self.line = line
        self.rest = rest
        self.text = f"{line} {rest}"
        self.month = month
        fields = [f.strip() for f in line.split("|")]
        head = fields[0]
        if len(fields) == 1:  # no pipes: "Acme - Senior Engineer" or "Acme is hiring a ..."
            head = _CUT.split(head, maxsplit=1)[0].strip()[:80]
        stage = _STAGE.search(head)
        self.stage = stage.group(1).strip() if stage else ""
        head = _STAGE.sub("", head).strip(" -:,")
        self.domain = _website(line)
        if _URL.match(head) or _BARE.fullmatch(head.lower()):
            own = registrable_domain(head)
            head = own.split(".")[0].replace("-", " ").title() if own else ""
        self.name = head[:100]
        self.remote = "remote" in line.lower()


def _plain(markup: str) -> str:
    """HTML to text: anchors become their address, tags go, entities are decoded."""
    text = _ANCHOR.sub(lambda m: f" {html.unescape(m.group(1))} ", markup)
    return html.unescape(_TAG.sub(" ", text))


def _parse(child: Any, month: str) -> _Post | None:
    if not isinstance(child, dict) or child.get("dead") or child.get("deleted"):
        return None
    raw = child.get("text")
    comment_id = str(child.get("id") or "")
    if not isinstance(raw, str) or not raw.strip() or not comment_id.isdigit():
        return None
    first, _, tail = raw[:MAX_POST_CHARS].partition("<p>")
    first = first.split("\n", 1)[0]
    line = " ".join(_plain(first).split())[:500]
    rest = " ".join(_plain(tail.replace("<p>", " ")).split())
    if not line.split("|")[0].strip(" -:,"):
        return None
    post = _Post(comment_id, line, rest, month)
    return post if post.name else None


def _website(line: str) -> str | None:
    """The first link on the line that names a company's own site."""
    found = [(m.start(), m.group()) for m in _URL.finditer(line)]
    found += [(m.start(), m.group()) for m in _BARE.finditer(line.lower())]
    for _, link in sorted(found):
        domain = registrable_domain(link.rstrip(".,;"))
        if domain and domain not in NOT_A_SITE and not is_platform(domain):
            return domain
    return None


def suits_regions(regions: Iterable[str], places: str, *, remote_anywhere: bool = False) -> bool:
    """Whether any of the regions is named in ``places`` (a place or a post's first line), by
    the directory's own place logic; Europe (or a part of it) also takes any European country
    named there. With ``remote_anywhere``, a text that says remote and worldwide, global or
    anywhere suits all."""
    text = places.lower()
    if remote_anywhere and "remote" in text and any(_word(w, text) for w in _REMOTE_ANYWHERE):
        return True
    for region in regions:
        if _in_place(region.lower(), text):
            return True
        if region.strip().lower() in _US and (any(w in text for w in _US_WORDS) or _in_us(places)):
            return True
        if region.strip().lower() in _EUROPE_WIDE and any(_word(c, text) for c in EUROPE_PLACES):
            return True
    return False


def _in_us(places: str) -> bool:
    """A place that names the US, a major US tech city, or a city with a state code."""
    return bool(
        _US_NAMED.search(places.lower())
        or _US_CITIES.search(places.lower())
        or _US_STATE.search(places)
    )


def _mention(post: _Post) -> CompanyMention:
    roles = [w for w in ROLE_WORDS if _word(w, post.text.lower())]
    tags = (*(["remote"] if post.remote else []), *roles)
    return CompanyMention(
        name=post.name,
        domain=post.domain,
        description=post.rest[:300],
        tags=tuple(tags[:10]),
        stage=post.stage,
        size=LABELS[size] if (size := class_of_stage(post.stage)) else "",
        source=HN_HIRING,
        source_url=f"{HN_ITEM}{post.comment_id}",
        evidence=f"Posted in Ask HN: Who is hiring? ({post.month}): {post.line[:200]}",
    )
