"""Which pages of a company's own website are worth reading next. Pure: it ranks the links a
page already holds (``pick_pages``) and names no vendor. Shared by the profile draft (the
seller's own site) and the deeper read of a strong lead."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence

from outbound.domain.domains import registrable_domain

MAX_DEPTH = 2  # a path with this many slashes or more (three segments) is an article

# Words that say what a page is, best first, for each purpose.
OWN_SITE_WORDS = (
    "customers", "clients", "case-stud", "case stud", "success-stor", "success stor", "pricing",
    "solutions", "industries", "use-cases", "use cases", "team", "about", "platform", "product",
)  # fmt: skip
SELLER_LEAD_WORDS = (
    "customers", "case-stud", "case stud", "success-stor", "success stor", "clients", "pricing",
    "solutions", "products", "product", "platform", "news", "press", "newsroom", "announce",
)  # fmt: skip
SEEKER_LEAD_WORDS = (
    "careers", "engineering", "team", "tech", "blog", "product", "platform", "culture", "life",
)  # fmt: skip

_ASSETS = frozenset(
    {"pdf", "jpg", "jpeg", "png", "gif", "svg", "webp", "zip", "mp4", "mp3", "xml", "css", "js",
     "ico", "woff", "woff2", "json", "txt", "csv", "doc", "docx", "xls", "xlsx", "ppt", "pptx"}
)  # fmt: skip
# Never worth a read: sign-in, legal and account pages, feeds, and tag or page-number listings.
_SKIP_WORDS = (
    "login", "log-in", "signin", "sign-in", "signup", "sign-up", "register", "account", "cart",
    "checkout", "privacy", "terms", "legal", "cookie", "imprint", "gdpr", "disclaimer", "sitemap",
    "unsubscribe", "feed", "/tag/", "/tags/", "/category/", "/page/", "/author/", "/search",
)  # fmt: skip
_CAREERS = ("career", "jobs", "job-", "hiring", "join-us", "vacanc", "work-with-us")


def pick_pages(
    links: Iterable[tuple[str, str]],
    base_domain: str,
    wanted_keywords: Sequence[str],
    limit: int,
    exclude: Collection[str] = (),
    *,
    allow_careers: bool = False,
) -> list[str]:
    """Up to ``limit`` addresses from ``links`` ((words, address) pairs) worth reading: on the
    registrable domain of ``base_domain`` only, not already in ``exclude`` (full addresses),
    each once, no files, sign-in, legal or account pages, no deep article paths, and no careers
    pages unless ``allow_careers``. A link ranks by the first of ``wanted_keywords`` its path or
    words hold (earlier is better); a link holding none is left out. Ties go by the shorter
    path, then alphabetically, so the answer never depends on the order of the links."""
    own = registrable_domain(base_domain)
    if not own or limit <= 0:
        return []
    seen = {_key(u) for u in exclude}
    best: dict[str, tuple[int, int]] = {}
    for words, raw in links:
        url = raw.split("#")[0].split("?")[0].strip()
        if not url.lower().startswith(("http://", "https://")):
            continue
        key = _key(url)
        path = key.partition("/")[2]
        if key in seen or not path or registrable_domain(url) != own:
            continue
        last = path.rsplit("/", 1)[-1]
        if "." in last and last.rsplit(".", 1)[-1] in _ASSETS:
            continue
        if path.count("/") >= MAX_DEPTH:
            continue
        text = f"/{path} {words.lower()}"
        if any(w in text for w in _SKIP_WORDS):
            continue
        if not allow_careers and any(w in text for w in _CAREERS):
            continue
        hits = [i for i, w in enumerate(wanted_keywords) if w in text]
        if hits:
            rank = (min(hits), len(path))
            if key not in best or rank < best[key]:
                best[key] = rank
    ordered = sorted(best, key=lambda k: (*best[k], k))
    return [f"https://{k}" for k in ordered[:limit]]


def _key(url: str) -> str:
    """An address without scheme, ``www.``, query, fragment or trailing slash, lower-cased."""
    bare = url.split("#")[0].split("?")[0].strip().lower().rstrip("/")
    bare = bare.split("://", 1)[-1]
    return bare.removeprefix("www.")
