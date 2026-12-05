"""What a job seeker gives to describe themselves (phase 6j).

Sources of five kinds: a résumé, websites, a LinkedIn profile, GitHub accounts and other
documents. At least two of the four kinds (résumé, website, LinkedIn, GitHub) must count before
the profile can be confirmed: two GitHub accounts are one kind, and other documents are none. A
source counts when it has a link or a file and no error. What is read is kept as text (never the
uploaded file) and is shown only as a count of characters; GitHub's public facts are shown in
full. The same link twice is one source, and a person may keep up to ``LIMITS`` of each kind.

LinkedIn is never fetched: its address is only checked, and its "Save to PDF" export is read like
a résumé. A website is read through the metered search provider, GitHub through the metered code
host. No transaction is open while the network is used. A source that cannot be read is saved
with a plain reason on it, so the person sees what to fix; a malformed link or file is refused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any
from urllib.parse import urlsplit

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWork, UnitOfWorkFactory
from outbound.domain.actors import OPERATOR
from outbound.domain.candidate import (
    LIMITS,
    NEEDED,
    enough_sources,
    github_account_link,
    github_username,
    kinds_counted,
    limit_sentence,
    link_key,
    linkedin_profile_url,
    named_in_text,
    not_a_personal_site,
)
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind as Kind
from outbound.domain.enums import WorkspaceKind
from outbound.domain.errors import InvalidInput
from outbound.logging import get_logger
from outbound.providers.errors import ProviderError
from outbound.providers.ports import CodeHost, SearchProvider
from outbound.services.documents import MAX_TEXT_CHARS, read_document_with_links

log = get_logger(__name__)

_Read = tuple[str | None, str | None, str | None, dict[str, Any], str | None]
_HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}$")


@dataclass(frozen=True)
class SourcesView:
    sources: list[CandidateSource]
    counted: int

    @property
    def ready(self) -> bool:
        return enough_sources(self.sources)

    @property
    def needed(self) -> int:
        """Kinds still wanted: one with a résumé (it alone is enough), else two."""
        has_resume = any(s.kind is Kind.RESUME and s.counted for s in self.sources)
        return 1 if has_resume else NEEDED


def is_job_seeker(uow: UnitOfWork) -> bool:
    workspace = uow.workspace()
    return workspace is not None and workspace.kind is WorkspaceKind.JOB_SEEKER


def counted_sources(sources: list[CandidateSource]) -> int:
    """How many of the four kinds count (``domain.candidate.kinds_counted``)."""
    return kinds_counted(sources)


def website_url(text: str) -> str | None:
    """A site address as ``https://host/path``, or None when it is not a public web address."""
    value = text.strip()
    if not value or " " in value or len(value) > 500:
        return None
    parts = urlsplit(value if "//" in value else f"https://{value}")
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or parts.username or not _HOST.match(host):
        return None
    path = parts.path.rstrip("/")
    url = f"https://{host.removeprefix('www.')}{path}" + (f"?{parts.query}" if parts.query else "")
    return url if len(url) <= 500 else None  # the column holds 500


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f]")  # C0 controls except tab and newline


def _clean(value: str | None) -> str | None:
    return None if value is None else _CONTROL.sub("", value)


def _clean_facts(value: Any) -> Any:
    if isinstance(value, str):
        return _CONTROL.sub("", value)
    if isinstance(value, list):
        return [_clean_facts(v) for v in value]
    if isinstance(value, dict):
        return {_CONTROL.sub("", str(k)): _clean_facts(v) for k, v in value.items()}
    return value


MAX_SUGGESTED_WEBSITES = 3


@dataclass(frozen=True)
class SuggestedLink:
    kind: Kind
    url: str
    label: str


def suggest_links(sources: list[CandidateSource]) -> list[SuggestedLink]:
    """Links found in the résumé that are worth adding as sources: a GitHub account (only a bare
    github.com/{user} link: a link into a repository names its owner, often an organisation the
    person contributed to, never their account), a LinkedIn profile and up to three
    personal-looking websites (no platform, course or certificate site, and no site named in the
    résumé's text, which is an employer). What the person already added is left out. The links
    were only listed from the file, never fetched."""
    resume = next((s for s in sources if s.kind is Kind.RESUME), None)
    found = [str(x) for x in (resume.facts.get("links") or [])] if resume else []
    words = (resume.text or "") if resume else ""
    held = {k: [link_key(s.url) for s in sources if s.kind is k] for k in Kind}
    out: list[SuggestedLink] = []
    seen: set[str] = set()
    sites = 0
    for raw in found:
        parts = urlsplit(raw)
        host = (parts.hostname or "").lower().removeprefix("www.")
        if host == "github.com":
            name = github_account_link(raw)
            url = f"https://github.com/{name.lower()}" if name else None
            kind, label = Kind.GITHUB, f"github.com/{name}"
        elif host == "linkedin.com" or host.endswith(".linkedin.com"):
            url = linkedin_profile_url(raw)
            kind, label = Kind.LINKEDIN, "linkedin.com/in/" + (url or "").rsplit("/", 1)[-1]
        elif not_a_personal_site(host) or named_in_text(host, words):
            continue
        else:
            kind, label = Kind.WEBSITE, host
            url = website_url(f"https://{host}{parts.path}")
        if not url or len(held[kind]) >= LIMITS[kind]:
            continue
        key = link_key(url)
        if kind is Kind.WEBSITE:
            key = host  # one suggestion per site
        if key in seen or link_key(url) in held[kind]:
            continue
        if kind is Kind.WEBSITE and (
            sites >= MAX_SUGGESTED_WEBSITES
            or any(link_key(u).partition("/")[0] == host for u in held[kind])
        ):
            continue
        if kind is Kind.LINKEDIN and held[kind]:
            continue
        seen.add(key)
        sites += kind is Kind.WEBSITE
        out.append(SuggestedLink(kind, url, label))
    return out


class CandidateProfile:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        workspace_id: str,
        *,
        search: SearchProvider | None,
        code_host: CodeHost | None,
        actor: str = OPERATOR,
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        self._search = search
        self._code_host = code_host
        self._actor = actor

    def job_seeker(self) -> bool:
        with self._uow(self._workspace_id) as uow:
            return is_job_seeker(uow)

    def view(self) -> SourcesView:
        with self._uow(self._workspace_id) as uow:
            sources = uow.candidate_sources.all()
        return SourcesView(sources, counted_sources(sources))

    # ------------------------------------------------------------------ change

    def set_link(self, kind: Kind, value: str) -> SourcesView:
        """Add a website or GitHub account (the same link again is read again, not added twice),
        or set the LinkedIn address, and read what can be read."""
        if kind is Kind.WEBSITE:
            url = website_url(value)
            if url is None:
                raise InvalidInput("Give the address of your website, like https://example.com.")
            existing = self._link(kind, url)
            self._replace(kind, existing, self._read_website(url))
        elif kind is Kind.LINKEDIN:
            existing = self._existing(kind)
            url = linkedin_profile_url(value)
            if url is None:
                raise InvalidInput(
                    "Give your LinkedIn profile address, like https://www.linkedin.com/in/your-name."
                )
            # Never fetched. A "Save to PDF" export already added stays with it.
            self._save(
                kind, url=url, filename=existing.filename if existing else None,
                text=existing.text if existing else None, facts={}, error=None,
            )  # fmt: skip
        elif kind is Kind.GITHUB:
            name = github_username(value)
            if name is None:
                raise InvalidInput(
                    "Give your GitHub username, like octocat, or your profile address."
                )
            existing = self._link(kind, f"https://github.com/{name}")
            self._replace(kind, existing, self._read_github(name))
        else:
            raise InvalidInput("Upload your résumé as a PDF or Word file.")
        return self.view()

    def _link(self, kind: Kind, url: str) -> CandidateSource | None:
        """The source this link already is; when there is none, refuse if the person already
        holds as many of ``kind`` as they may."""
        with self._uow(self._workspace_id) as uow:
            held = uow.candidate_sources.of_kind(kind)
        found = next((s for s in held if link_key(s.url) == link_key(url)), None)
        if found is None and len(held) >= LIMITS[kind]:
            raise InvalidInput(limit_sentence(kind))
        return found

    def _replace(self, kind: Kind, existing: CandidateSource | None, read: _Read) -> None:
        """Save a link just read. When the same link that already counts fails to read again,
        keep what is held and say why, so an outage never costs the person a source."""
        url, _, _, _, error = read
        if (
            error
            and existing is not None
            and existing.counted
            and link_key(existing.url) == link_key(url)
        ):
            raise InvalidInput(error)
        self._save(kind, *read)

    def upload(self, kind: Kind, data: bytes, filename: str | None) -> SourcesView:
        """Read a résumé, LinkedIn's "Save to PDF" export, or another document (PDF, Word, TXT
        or MD). Only the text is kept. A résumé or export replaces the one held; a document is
        added, and a file already held under the same name and text is not added again."""
        if kind not in (Kind.RESUME, Kind.LINKEDIN, Kind.DOCUMENT):
            raise InvalidInput(
                "Only a résumé, a LinkedIn export or another document can be uploaded."
            )
        document = kind is Kind.DOCUMENT
        name = (PurePath(filename or "").name or ("document" if document else "resume"))[:300]
        held: list[CandidateSource] = []
        if document:
            with self._uow(self._workspace_id) as uow:
                held = uow.candidate_sources.of_kind(kind)
            if len(held) >= LIMITS[kind]:  # said before the file is read
                raise InvalidInput(limit_sentence(kind))
        # raises InvalidInput; nothing is saved then
        read = read_document_with_links(data, filename, text_files=document)
        text = read.text
        existing = self._existing(kind)
        if document and any(s.filename == name and s.text == _clean(text) for s in held):
            return self.view()  # the same file again
        self._save(
            kind,
            url=existing.url if existing and kind is Kind.LINKEDIN else None,
            filename=name, text=text, error=None,
            facts={"links": list(read.links)} if kind is Kind.RESUME and read.links else {},
        )  # fmt: skip
        log.info("candidate_source_read", kind=kind.value, characters=len(text))
        return self.view()

    def remove(self, kind: Kind) -> SourcesView:
        """Remove every source of ``kind``."""
        with self._uow(self._workspace_id) as uow:
            uow.candidate_sources.remove(kind, actor=self._actor)
            uow.commit()
        return self.view()

    def remove_source(self, source_id: str) -> SourcesView:
        """Remove one source. ``NotFound`` for another workspace's, as for one that is not there."""
        with self._uow(self._workspace_id) as uow:
            if not uow.candidate_sources.remove_by_id(source_id, actor=self._actor):
                raise NotFound(f"Source {source_id}")
            uow.commit()
        return self.view()

    # ------------------------------------------------------------------ reading

    def _read_website(self, url: str) -> _Read:
        unreadable = "We could not read that website. Check the address, or add another source."
        if self._search is None:
            return url, None, None, {}, "Reading websites is not available right now."
        try:  # no transaction is open while the network is used
            pages = self._search.extract([url])
        except ProviderError as error:
            log.warning("candidate_source_failed", kind="website", reason=str(error)[:200])
            return url, None, None, {}, unreadable
        text = "\n\n".join(p.text.strip() for p in pages if p.text.strip())[:MAX_TEXT_CHARS]
        if not text:
            return url, None, None, {}, unreadable
        return url, None, text, {}, None

    def _read_github(self, name: str) -> _Read:
        url = f"https://github.com/{name.lower()}"
        if self._code_host is None:
            return url, None, None, {}, "Reading GitHub is not available right now."
        try:
            profile = self._code_host.profile(name)
        except ProviderError as error:
            log.warning("candidate_source_failed", kind="github", reason=str(error)[:200])
            return (
                url,
                None,
                None,
                {},
                "GitHub could not be read right now. Try again soon.",
            )
        if profile is None:
            return url, None, None, {}, "We could not find that GitHub user."
        return url, None, None, profile.model_dump(mode="json"), None

    # ------------------------------------------------------------------ storage

    def _existing(self, kind: Kind) -> CandidateSource | None:
        with self._uow(self._workspace_id) as uow:
            return uow.candidate_sources.get(kind)

    def _save(
        self,
        kind: Kind,
        url: str | None,
        filename: str | None,
        text: str | None,
        facts: dict[str, Any],
        error: str | None,
    ) -> None:
        # Postgres refuses NUL in text and JSONB: control characters go before anything is stored.
        url, filename, text, error = (_clean(v) for v in (url, filename, text, error))
        facts = _clean_facts(facts)
        with self._uow(self._workspace_id) as uow:
            uow.candidate_sources.save(
                kind, url=url, filename=filename, text=text, facts=facts, error=error,
                actor=self._actor,
            )  # fmt: skip
            uow.commit()
