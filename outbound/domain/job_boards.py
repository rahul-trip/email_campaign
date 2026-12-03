"""Which public job board a company uses, found from a link and never guessed (no I/O).

Three applicant-tracking systems publish a company's open roles as a public, key-free feed:
Ashby, Greenhouse and Lever. A company's own site (or a careers search result) links to its
board at one of a few exact addresses. Only such a link names a board:

- the host must be exactly one of ``BOARD_HOSTS`` (a look-alike such as ``jobs.lever.co.evil.com``
  or ``notjobs.lever.co`` is not one), the scheme https (or http), no user name and no odd port;
- the board's name is the first part of the path (Greenhouse's embed form names it in ``for=``),
  decoded once, and must be 1 to 80 letters, digits, dots, dashes or underscores;
- a link on the company's own pages always counts; a link in a search result counts only when
  the board's name plausibly is this company's (``plausibly_theirs``), because a search for
  "Acme careers" also returns another company's board;
- the feed is then asked at a fixed address of ours (``api_url``), never at the link.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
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
}
# The one public page a board's roles are listed on, by system and region.
_PAGE_HOST = {
    ("ashby", False): "jobs.ashbyhq.com",
    ("greenhouse", False): "boards.greenhouse.io",
    ("greenhouse", True): "boards.eu.greenhouse.io",
    ("lever", False): "jobs.lever.co",
    ("lever", True): "jobs.eu.lever.co",
}
_NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
MIN_CONTAINED = 4  # characters a company's name must share with a board's name to count


@dataclass(frozen=True)
class BoardRef:
    vendor: str  # "ashby", "greenhouse" or "lever"
    name: str
    eu: bool = False

    @property
    def page_host(self) -> str:
        """The host this board's own role links are on."""
        return _PAGE_HOST[(self.vendor, self.eu)]

    def api_url(self) -> str:
        """The feed's address: fixed hosts, the name only as a path part (it is checked)."""
        if self.vendor == "ashby":
            return f"https://api.ashbyhq.com/posting-api/job-board/{self.name}"
        if self.vendor == "greenhouse":
            host = "boards-api.eu.greenhouse.io" if self.eu else "boards-api.greenhouse.io"
            return f"https://{host}/v1/boards/{self.name}/jobs"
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
        if (vendor, eu) not in _PAGE_HOST or not isinstance(name, str) or not valid_name(name):
            return None
        return cls(str(vendor), name, eu)


def valid_name(name: str) -> bool:
    return bool(_NAME.match(name)) and name.strip(".") != ""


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
    known = BOARD_HOSTS.get(host)
    if known is None:
        return None
    vendor, eu = known
    segments = [s for s in parts.path.split("/") if s]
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


def find_board(
    company: str, domain: str, *, page_links: Iterable[str], hit_urls: Iterable[str]
) -> BoardRef | None:
    """The company's board: the first link on its own pages that names one, else the first
    careers search result whose board plausibly is theirs; None when neither does."""
    for url in page_links:
        if (ref := board_of(url)) is not None:
            return ref
    for url in hit_urls:
        ref = board_of(url)
        if ref is not None and plausibly_theirs(ref.name, company, domain):
            return ref
    return None
