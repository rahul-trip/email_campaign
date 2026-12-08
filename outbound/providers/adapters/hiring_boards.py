"""A curated list of companies' public job boards (Greenhouse, Lever, Ashby), read for open roles.

The list is ``providers/data/hiring_boards.json`` (kept by hand, checked by
``scripts/check_hiring_boards.py``): each row names a company, its website and the board it
uses, with the places it hires in. A search picks the rows that suit the query's regions
(a remote row suits any), ranks them by the query's words in their name and tags, reads at most
``MAX_BOARDS`` boards through ``JobBoards`` (public feeds, fixed hosts, no key, no charge) and
keeps the companies with an open engineering role or one that names a query word. A board that
fails is skipped; the search goes on.
"""

from __future__ import annotations

import contextvars
import json
import re
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import httpx

from outbound.domain.company_size import DESCRIPTIONS, LABELS, SizeClass
from outbound.domain.discovery import HIRING_BOARDS
from outbound.domain.domains import registrable_domain
from outbound.domain.enums import Track
from outbound.domain.job_boards import BoardRef, valid_name
from outbound.domain.role_families import families_of
from outbound.logging import get_logger
from outbound.providers.adapters.hn_hiring import suits_regions
from outbound.providers.adapters.jobboards import JobBoards
from outbound.providers.adapters.yc_directory import _stems, _terms, _word
from outbound.providers.errors import ProviderError
from outbound.providers.ports import CompanyMention, JobPosting, SourceQuery

log = get_logger(__name__)

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "hiring_boards.json"
MAX_BOARDS = 12  # boards read per search
MAX_TITLES = 3
READ_TOGETHER = 6  # boards read side by side: public feeds, each its own metered call
ENGINEERING_WORDS = (
    "engineer", "developer", "sre", "devops", "data", "ml", "backend", "frontend", "full stack",
    "fullstack", "platform", "mobile", "security",
)  # fmt: skip
_DOMAIN = re.compile(r"^[a-z0-9][a-z0-9.-]*\.[a-z0-9-]+$")


class _Boards(Protocol):
    def postings(self, board: BoardRef) -> list[JobPosting]: ...


@dataclass(frozen=True)
class Board:
    name: str
    domain: str
    ref: BoardRef
    size: SizeClass
    regions: tuple[str, ...] = ()
    remote: bool = False
    tags: tuple[str, ...] = ()


def _strings(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"{where} must be a list of non-empty strings")
    return tuple(v.strip() for v in value)


def load_boards(path: Path = DATA_FILE) -> list[Board]:
    """The list, every row checked; a bad row is an error that names it (a list is edited by
    hand, so a typo must be found at once, not skipped)."""
    rows = json.loads(path.read_text())
    if not isinstance(rows, list):
        raise ValueError("the hiring boards file must hold a list")
    boards: list[Board] = []
    for n, row in enumerate(rows):
        where = f"hiring boards row {n}"
        if not isinstance(row, dict):
            raise ValueError(f"{where} is not an object")
        name, domain, board = row.get("name"), row.get("domain"), row.get("board")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{where} has no name")
        where = f"hiring boards row {n} ({name})"
        if not isinstance(domain, str) or not _DOMAIN.match(domain.strip().lower()):
            raise ValueError(f"{where} has no valid domain")
        if not isinstance(board, str) or not valid_name(board):
            raise ValueError(f"{where} has no valid board name")
        eu = row.get("eu", False)
        if not isinstance(eu, bool):
            raise ValueError(f"{where}: eu must be true or false")
        if not isinstance(row.get("vendor"), str):
            raise ValueError(f"{where} has no vendor")
        ref = BoardRef.from_json({"vendor": row.get("vendor"), "name": board, "eu": eu})
        if ref is None:
            raise ValueError(f"{where} has an unknown vendor (or region) for its board")
        remote = row.get("remote", False)
        if not isinstance(remote, bool):
            raise ValueError(f"{where}: remote must be true or false")
        try:
            size = SizeClass(str(row.get("size")))
        except ValueError:
            raise ValueError(f"{where} has no valid size (startup, scaleup or large)") from None
        boards.append(
            Board(
                name.strip(),
                domain.strip().lower(),
                ref,
                size,
                _strings(row.get("regions", []), f"{where}: regions"),
                remote,
                _strings(row.get("tags", []), f"{where}: tags"),
            )
        )
    return boards


@lru_cache(maxsize=1)
def curated_boards() -> Mapping[str, BoardRef]:
    """The list as registrable domain -> board (the first row for a domain wins), loaded once."""
    found: dict[str, BoardRef] = {}
    for board in load_boards():
        found.setdefault(registrable_domain(board.domain) or board.domain, board.ref)
    return found


def board_for_domain(domain: str) -> BoardRef | None:
    """The curated board for a company's domain, or None."""
    root = registrable_domain(domain) or domain.strip().lower()
    return curated_boards().get(root)


def domain_for_board(ref: BoardRef) -> str | None:
    """The website of the company whose board this is, when the curated list holds it."""
    return _board_domains().get((ref.vendor, ref.name.lower()))


@lru_cache(maxsize=1)
def _board_domains() -> Mapping[tuple[str, str], str]:
    return {(b.ref.vendor, b.ref.name.lower()): b.domain for b in load_boards()}


class HiringBoards:
    name = HIRING_BOARDS

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        boards: _Boards | None = None,
        path: Path = DATA_FILE,
    ) -> None:
        self._boards = boards or JobBoards(client=client)
        self._list = load_boards(path)

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        terms = _terms(query.keywords)
        skip = {d.lower() for d in query.exclude_domains}
        candidates: list[tuple[int, int, int, Board]] = []
        for order, board in enumerate(self._list):
            if board.domain in skip:
                continue
            if query.sizes and board.size not in query.sizes:
                continue
            named = bool(query.regions) and suits_regions(query.regions, " ".join(board.regions))
            if query.regions and not (board.remote or named):
                continue
            stems = _stems(f"{board.name} {' '.join(board.tags)}")
            # keyword hits first, then rows that name the region before rows that only suit by
            # being remote, then the file's order
            # a remote search with no region puts the rows flagged remote first
            first = named or (query.remote and not query.regions and board.remote)
            candidates.append((-sum(t in stems for t in terms), 0 if first else 1, order, board))
        candidates.sort(key=lambda item: item[:3])
        counted: list[tuple[int, int, CompanyMention]] = []
        chosen = [board for *_, board in candidates[:MAX_BOARDS]]
        read = self._read_all(chosen)
        for rank, (board, postings) in enumerate(zip(chosen, read, strict=True)):
            if isinstance(postings, ProviderError):
                error = postings
                log.warning(
                    "hiring_board_failed",
                    board=board.ref.name,
                    vendor=board.ref.vendor,
                    reason=str(error)[:200],
                )
                continue
            titles = [
                p.title
                for p in postings
                if _counts(p, terms, query.regions, query.remote, query.track)
            ]
            titles.sort(key=lambda t: _example_rank(t, terms))  # stable: the feed's order last
            if titles:
                counted.append((-len(titles), rank, _mention(board, titles, query.track)))
        counted.sort(key=lambda item: item[:2])  # most roles first, then the rank
        return [mention for *_, mention in counted[:limit]]

    def _read_all(self, boards: Sequence[Board]) -> list[list[JobPosting] | ProviderError]:
        """Every board's postings, read side by side (each in a copy of the caller's context,
        so the ledger attributes it to the run); a board that fails gives its error."""

        def one(board: Board) -> list[JobPosting] | ProviderError:
            try:
                return self._boards.postings(board.ref)
            except ProviderError as error:
                return error

        if len(boards) <= 1:
            return [one(b) for b in boards]
        with ThreadPoolExecutor(max_workers=READ_TOGETHER, thread_name_prefix="boards") as pool:
            futures = [pool.submit(contextvars.copy_context().run, one, b) for b in boards]
        return [f.result() for f in futures]


NOT_ENGINEERING = re.compile(
    r"\b(?:sales|solutions?|support|customer|pre-?sales|field|it|success)\s+engineer",
    re.IGNORECASE,
)


# Not engineering roles unless a word of the query is in the title.
NOT_ENGINEERING_UNLESS_ASKED = re.compile(
    r"\b(?:consultants?|graduate\s+programs?|graduate\s+programmes?|interns?|internships?"
    r"|recruiters?)\b",
    re.IGNORECASE,
)
SENIOR = re.compile(
    r"\b(?:manager|director|head|vp|vice\s+president|lead)\b|\bheads?\s+of\b", re.IGNORECASE
)


def _example_rank(title: str, terms: Sequence[str]) -> tuple[bool, bool]:
    """Titles that name a query word first, then individual contributors before managers."""
    stems = _stems(title)
    return (not any(t in stems for t in terms), bool(SENIOR.search(title)))


def _wanted(title: str, terms: Sequence[str], track: Track = Track.ENGINEERING) -> bool:
    if track is Track.CORPORATE:  # the titles of a corporate family, whatever the query says
        return bool(families_of(title, track))
    if NOT_ENGINEERING.search(title):
        return False
    if NOT_ENGINEERING_UNLESS_ASKED.search(title) and not any(t in _stems(title) for t in terms):
        return False
    low = title.lower()
    if any(_word(w, low) for w in ENGINEERING_WORDS):
        return True
    stems = _stems(title)
    return any(t in stems for t in terms)


def _counts(
    posting: JobPosting,
    terms: Sequence[str],
    regions: Sequence[str],
    remote: bool = False,
    track: Track = Track.ENGINEERING,
) -> bool:
    """An engineering (or keyword) role whose place suits the regions: a remote role counts
    when its place names a region, or says worldwide, global or anywhere. A remote search with
    no regions counts only remote roles; with regions the rule is the same as without ``remote``."""
    if not _wanted(posting.title, terms, track):
        return False
    if not regions:
        return not remote or posting.remote == "yes" or "remote" in posting.place.lower()
    place = f"{posting.place} remote" if posting.remote == "yes" else posting.place
    return suits_regions(regions, place, remote_anywhere=True)


def _mention(board: Board, titles: list[str], track: Track = Track.ENGINEERING) -> CompanyMention:
    kind = "HR, operations or learning" if track is Track.CORPORATE else "engineering"
    shown = "; ".join(titles[:MAX_TITLES])
    ref = board.ref
    return CompanyMention(
        name=board.name,
        domain=board.domain,
        description=f"{LABELS[board.size]} ({DESCRIPTIONS[board.size]})."
        + (f" {', '.join(board.tags)}." if board.tags else ""),
        tags=board.tags[:10],
        size=LABELS[board.size],
        country=board.regions[0] if board.regions else "",
        source=HIRING_BOARDS,
        source_url=ref.page_url,
        evidence=f"{len(titles)} open {kind} roles on their job board, e.g. {shown}",
    )
