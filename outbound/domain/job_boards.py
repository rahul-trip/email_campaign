"""Which public job board a company uses, found from a link and never guessed (no I/O).

Six applicant-tracking systems publish a company's open roles as a public, key-free feed:
Ashby, Greenhouse, Lever, Workable, Keka and Workday. A company's own site
links to its board at one of a few exact addresses. Only such a link names a board:

- the host must be exactly one of ``BOARD_HOSTS`` (a look-alike such as ``jobs.lever.co.evil.com``
  or ``notjobs.lever.co`` is not one), the scheme https (or http), no user name and no odd port;
- the board's name is the first part of the path (Greenhouse's embed form names it in ``for=``),
  decoded once, and must be 1 to 80 letters, digits, dots, dashes or underscores;
- only a link on the company's own pages counts (or the curated list's row for its domain): a
  search result for "Acme careers" also returns a namesake's board;
- the feed is then asked at a fixed address of ours (``api_url``), never at the link.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlsplit

from outbound.domain.domains import registrable_domain

# host -> (system, in the EU's data region)
BOARD_HOSTS: dict[str, tuple[str, bool]] = {
    "jobs.ashbyhq.com": ("ashby", False),
    "boards.greenhouse.io": ("greenhouse", False),
    "job-boards.greenhouse.io": ("greenhouse", False),
    "boards.eu.greenhouse.io": ("greenhouse", True),
    "job-boards.eu.greenhouse.io": ("greenhouse", True),
    "jobs.lever.co": ("lever", False),
    "jobs.eu.lever.co": ("lever", True),
    "apply.workable.com": ("workable", False),
}
# Keka gives each company its own host, ``{name}.keka.com``: one DNS label, never ``www``.
_KEKA_SUFFIX = ".keka.com"
_KEKA_LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
# The one public page a board's roles are listed on, by system and region.
_PAGE_HOST = {
    ("ashby", False): "jobs.ashbyhq.com",
    ("greenhouse", False): "boards.greenhouse.io",
    ("greenhouse", True): "boards.eu.greenhouse.io",
    ("lever", False): "jobs.lever.co",
    ("lever", True): "jobs.eu.lever.co",
    ("workable", False): "apply.workable.com",
}
# Workday gives each company ``{tenant}.wd{N}.myworkdayjobs.com/[{locale}/]{site}``; the board's
# name is ``{tenant}.wd{N}.{site}`` (none of the three parts holds a dot).
_WORKDAY_SUFFIX = ".myworkdayjobs.com"
_WD_TENANT = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_WD_POD = re.compile(r"^wd[0-9]{1,3}$")
_WD_SITE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_WD_LOCALE = re.compile(r"^[a-z]{2}(-[A-Za-z]{2,4})?$")
MAX_WORKDAY_TERMS = 3
_VENDORS = frozenset(_PAGE_HOST) | {("keka", False), ("workday", False)}
_NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
MIN_CONTAINED = 4  # characters a company's name must share with a board's name to count


@dataclass(frozen=True)
class BoardRef:
    vendor: str  # "ashby", "greenhouse", "lever", "workable", "keka" or "workday"
    name: str
    eu: bool = False
    # Words to search a very large board for (Workday only); never stored, never compared.
    terms: tuple[str, ...] = field(default=(), compare=False)

    @property
    def workday(self) -> tuple[str, str, str] | None:
        """(tenant, pod, site) of a Workday board, else None."""
        return workday_parts(self.name) if self.vendor == "workday" else None

    @property
    def page_host(self) -> str:
        """The host this board's own role links are on."""
        if self.vendor == "keka":
            return f"{self.name}{_KEKA_SUFFIX}"
        if (wd := self.workday) is not None:
            return f"{wd[0]}.{wd[1]}{_WORKDAY_SUFFIX}"
        return _PAGE_HOST[(self.vendor, self.eu)]

    @property
    def page_url(self) -> str:
        """The public page where this board's roles are listed."""
        if self.vendor == "keka":
            return f"https://{self.page_host}/careers/"
        if self.vendor == "workable":
            return f"https://{self.page_host}/{self.name}/"
        if (wd := self.workday) is not None:
            return f"https://{self.page_host}/{wd[2]}"
        return f"https://{self.page_host}/{self.name}"

    def api_url(self) -> str:
        """The feed's address: fixed hosts, the name only as a path part (it is checked)."""
        if self.vendor == "ashby":
            return f"https://api.ashbyhq.com/posting-api/job-board/{self.name}"
        if self.vendor == "greenhouse":
            host = "boards-api.eu.greenhouse.io" if self.eu else "boards-api.greenhouse.io"
            return f"https://{host}/v1/boards/{self.name}/jobs"
        if self.vendor == "workable":
            return f"https://apply.workable.com/api/v1/widget/accounts/{self.name}"
        if (wd := self.workday) is not None:  # a POST (search words in the body) lists the jobs
            return f"https://{self.page_host}/wday/cxs/{wd[0]}/{wd[2]}/jobs"
        if self.vendor == "keka":  # step one of two: the careers page names the job list
            return f"https://{self.page_host}/careers/"
        host = "api.eu.lever.co" if self.eu else "api.lever.co"
        return f"https://{host}/v0/postings/{self.name}?mode=json"

    def to_json(self) -> dict[str, object]:
        return {"vendor": self.vendor, "name": self.name, "eu": self.eu}

    @classmethod
    def from_json(cls, data: object) -> BoardRef | None:
        """A stored board, checked again (a stored value is not trusted either)."""
        if not isinstance(data, dict):
            return None
        vendor, name, eu = data.get("vendor"), data.get("name"), bool(data.get("eu"))
        if (vendor, eu) not in _VENDORS or not isinstance(name, str) or not valid_name(name):
            return None
        if vendor == "keka" and not _KEKA_LABEL.match(name):
            return None
        if vendor == "workday" and workday_parts(name) is None:
            return None
        return cls(str(vendor), name, eu)


def valid_name(name: str) -> bool:
    return bool(_NAME.match(name)) and name.strip(".") != ""


def workday_parts(name: str) -> tuple[str, str, str] | None:
    """(tenant, pod, site) from a Workday board's name ``tenant.wdN.site``, else None."""
    parts = name.split(".")
    if len(parts) != 3:
        return None
    tenant, pod, site = parts
    if _WD_TENANT.match(tenant) and _WD_POD.match(pod) and _WD_SITE.match(site):
        return tenant, pod, site
    return None


def workday_terms(roles: Iterable[str]) -> tuple[str, ...]:
    """Up to ``MAX_WORKDAY_TERMS`` distinct role titles to search a Workday board for."""
    seen: dict[str, str] = {}
    for role in roles:
        text = " ".join(str(role).split())[:60]
        if text:
            seen.setdefault(text.casefold(), text)
    return tuple(seen.values())[:MAX_WORKDAY_TERMS]


def board_of(url: str) -> BoardRef | None:
    """The board a link points at, or None for anything else."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or parts.username or parts.password:
        return None
    if port not in (None, 443, 80):
        return None
    segments = [s for s in parts.path.split("/") if s]
    if host.endswith(_WORKDAY_SUFFIX):
        labels = host[: -len(_WORKDAY_SUFFIX)].split(".")
        if len(labels) != 2 or not _WD_TENANT.match(labels[0]) or not _WD_POD.match(labels[1]):
            return None
        if segments and _WD_LOCALE.match(segments[0]):
            segments = segments[1:]
        if not segments or not _WD_SITE.match(segments[0]):
            return None
        return BoardRef("workday", f"{labels[0]}.{labels[1]}.{segments[0]}")
    if host.endswith(_KEKA_SUFFIX):
        label = host[: -len(_KEKA_SUFFIX)]
        if label == "www" or not _KEKA_LABEL.match(label):  # also refuses "a.b.keka.com"
            return None
        return BoardRef("keka", label) if segments[:1] == ["careers"] else None
    known = BOARD_HOSTS.get(host)
    if known is None:
        return None
    vendor, eu = known
    if vendor == "greenhouse" and segments[:2] == ["embed", "job_board"]:
        values = parse_qs(parts.query).get("for", [])
        raw = values[0] if values else ""
    else:
        raw = segments[0] if segments else ""
    name = unquote(raw)
    return BoardRef(vendor, name, eu) if valid_name(name) else None


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def plausibly_theirs(board_name: str, company: str, domain: str) -> bool:
    """Whether a board's name could be this company's: the name or the domain's first label,
    squashed to letters and digits, equals the board's or holds it (or is held by it) with at
    least ``MIN_CONTAINED`` characters in common."""
    board = _squash(board_name)
    root = registrable_domain(domain) or domain
    wanted = [_squash(company), _squash(root.split(".")[0])]
    for other in wanted:
        if not board or not other:
            continue
        if board == other:
            return True
        small, big = sorted((board, other), key=len)
        if len(small) >= MIN_CONTAINED and small in big:
            return True
    return False


def curated_board(domain: str, curated: Mapping[str, BoardRef] | None) -> BoardRef | None:
    """The board the hand-kept list names for this registrable domain. Each row's ownership was
    proven when it was added (``scripts/check_hiring_boards.py``), so a match is trusted."""
    root = registrable_domain(domain) or domain.strip().lower()
    return curated.get(root) if curated and root else None


def find_board(
    domain: str,
    *,
    page_links: Iterable[str],
    curated: Mapping[str, BoardRef] | None = None,
) -> BoardRef | None:
    """The company's board: the first link on its own pages that names one, else the curated
    list's row for its registrable domain (``curated``: domain -> board). A search result never
    names one: two companies share a name far more often than a website."""
    for url in page_links:
        if (ref := board_of(url)) is not None:
            return ref
    return curated_board(domain, curated)


# --------------------------------------------------------------------------- link-only sites

# Job sites we may not read: no page and no API of theirs is ever requested. (Workday's tenants
# are listed here too, so a web-search hit on one is only linked; a Workday board named by the
# company's own page is read through ``BoardRef`` and its public feed, never through this list.)
# A search hit's own
# words are all that is used, and the person is linked there. Under these domains only a tenant's
# host counts: the vendor's own site (the bare domain, "www") is an ordinary company website.
_TENANT_DOMAINS = (
    "myworkdayjobs.com",
    "myworkdaysite.com",
    "darwinbox.in",
    "darwinbox.com",
    "zohorecruit.in",
    "zohorecruit.com",
    "zohorecruit.eu",
    "peoplestrong.com",
    "successfactors.com",
    "successfactors.eu",
)
_SMARTRECRUITERS = frozenset(f"{label}.smartrecruiters.com" for label in ("jobs", "careers", "api"))
# SuccessFactors sites on the employer's own domain: only these hosts are known.
_OWN_DOMAIN_HOSTS = frozenset({"careers.wipro.com", "careers.hcltech.com", "careers.ey.com"})


def link_only_host(url: str) -> str:
    """The key of the link-only job site an address is on, else "": the host, and for
    SmartRecruiters (one host for every employer) the host and the employer's part of the path."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if host in _SMARTRECRUITERS:
        segments = [s for s in parts.path.split("/") if s]
        return f"{host}/{segments[0].lower()}" if segments else host
    if host in _OWN_DOMAIN_HOSTS:
        return host
    for domain in _TENANT_DOMAINS:
        if host.endswith(f".{domain}") and host != f"www.{domain}":
            return host
    if host.endswith(".oraclecloud.com") and "fa" in host.split("."):  # Oracle's HR cloud
        return host
    return ""


# --------------------------------------------------------------------------- Y Combinator

YC_HOST = "www.ycombinator.com"
_YC_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")


def yc_jobs_url(url: str) -> str:
    """A company's jobs page on Y Combinator ("Work at a Startup"), from its directory page
    (``https://www.ycombinator.com/companies/{slug}``), else "". The page is only linked for the
    person to open, never read: YC's terms of use forbid automated reading (R-72)."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return ""
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or host not in {YC_HOST, "ycombinator.com"}:
        return ""
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) < 2 or segments[0] != "companies" or not _YC_SLUG.match(segments[1]):
        return ""
    return f"https://{YC_HOST}/companies/{segments[1]}/jobs"
