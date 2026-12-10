"""Where a fit criterion's evidence really came from (no I/O).

A source link is shown only when it points to the page that holds the evidence: a deep page on
the company's site or a third-party page that research read. A bare homepage is dropped, so a
quote is never dressed up with a link that proves nothing. The model's own URL is trusted only
when it is one research actually read; otherwise the page that contains the quoted words is
used, else nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from urllib.parse import urlsplit

from outbound.domain.domains import registrable_domain

_QUOTES = re.compile("[\"\u201c\u201d\u2018\u2019'\u00ab\u00bb]")
_DASHES = re.compile("[\u2010-\u2015\u2212]")
_SPACE = re.compile(r"\s+")
_QUOTED = re.compile(
    '["\u201c\u00ab]([^"\u201c\u201d\u00ab\u00bb]{12,})["\u201d\u00bb]|\u2018([^\u2018\u2019]{12,})\u2019'
)
MIN_FRAGMENT = 12
# Never linked: how the engine finds companies, and the shared directory (ADR 0057).
_HIDDEN = (
    "ycombinator.com", "yc-oss", "companieshouse", "company-information.service.gov.uk",
    "tavily.com", "exa.ai", "news.ycombinator.com", "hn.algolia.com", "hacker-news.firebaseio.com",
)  # fmt: skip


def _parts(url: str) -> tuple[str, str] | None:
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.hostname:
        return None
    host = p.hostname.lower().removeprefix("www.")
    path = p.path.rstrip("/")
    return host, path


def _key(url: str) -> str | None:
    parts = _parts(url)
    return f"{parts[0]}{parts[1]}" if parts else None


def is_homepage(url: str, domain: str) -> bool:
    """True for the company's own front page: its registrable domain and no path."""
    parts = _parts(url)
    if not parts:
        return False
    host, path = parts
    own = registrable_domain(domain) or domain.lower()
    if registrable_domain(host) != own:
        return False
    return path.lower() in ("", "/index.html", "/index.htm", "/index.php")


def _hidden(url: str) -> bool:
    return any(h in url.lower() for h in _HIDDEN)


def _norm(text: str) -> str:
    text = _DASHES.sub("-", _QUOTES.sub("'", text.lower()))
    return _SPACE.sub(" ", text).strip()


def _fragments(evidence: str) -> list[str]:
    found = [a or b for a, b in _QUOTED.findall(evidence)]
    found.append(evidence)
    out = [f for f in (_norm(x) for x in found) if len(f) >= MIN_FRAGMENT]
    return list(dict.fromkeys(out))


def _pages_with(evidence: str, pages: Mapping[str, str]) -> list[str]:
    fragments = _fragments(evidence)
    if not fragments:
        return []
    return [u for u, t in pages.items() if any(f in _norm(t) for f in fragments)]


def find_page(evidence: str, pages: Mapping[str, str], domain: str) -> str:
    """The first page that is not the homepage and contains the evidence's words; else ''."""
    for url in _pages_with(evidence, pages):
        if _parts(url) and not is_homepage(url, domain) and not _hidden(url):
            return url
    return ""


def evidence_source(
    source: str,
    evidence: str,
    pages: Mapping[str, str],
    known_urls: Iterable[str],
    domain: str,
) -> str:
    """The link to store for one criterion: '' when there is no specific page to point at."""
    if not evidence:
        return ""
    known = {k for k in (_key(u) for u in known_urls) if k}
    url = (source or "").strip()
    key = _key(url)
    if key and key in known and not is_homepage(url, domain) and not _hidden(url):
        return url
    return find_page(evidence, pages, domain)


def from_their_site(
    source: str, evidence: str, pages: Mapping[str, str], domain: str, linked: str
) -> bool:
    """True when evidence exists, no page is linked, and it came from the homepage (the model
    named it, or the quoted words are found there)."""
    if linked or not evidence:
        return False
    if source and is_homepage(source, domain):
        return True
    return any(is_homepage(u, domain) for u in _pages_with(evidence, pages))
