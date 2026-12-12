"""Metered providers: every paid call goes through here, so none can skip the cache or the cap.

``Meter`` is the shared mechanism: look the request up in the ledger, refuse it if it would
break a cap, make the call, and record what it cost. The ``Metered*`` classes wrap a port so a
stage holds an ordinary ``EmailFinder`` (or verifier, resolver, search provider) and never knows
the ledger exists. Each ledger write happens in its own short transaction, so no database
connection is held open while a vendor answers.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.discovery import HIRING_BOARDS, HN_HIRING
from outbound.domain.enums import CallOutcome, Track
from outbound.domain.job_boards import BoardRef
from outbound.logging import get_logger
from outbound.metering.budget import PLATFORM_CAP, BudgetPolicy, check_budget, next_month
from outbound.providers.errors import BudgetExceeded, ProviderError, VendorLimitReached
from outbound.providers.http import capture_raw
from outbound.providers.keypool import capture_key
from outbound.providers.ports import (
    CatchAllResolver,
    CodeHost,
    CodeProfile,
    CompanyMention,
    CompanyRegistry,
    EmailFinder,
    EmailVerifier,
    FinderResult,
    GroupMember,
    GroupRegistry,
    JobBoard,
    JobPosting,
    LeadSource,
    LlmClient,
    LlmResult,
    PageLink,
    PageText,
    PersonQuery,
    RegistryEntry,
    ResolutionResult,
    ResolutionTicket,
    SearchHit,
    SearchProvider,
    SourceQuery,
    VerificationResult,
)
from outbound.providers.pricing import DEFAULT_LLM_PRICES, DEFAULT_PRICES, llm_cost, price_of

# How long a stored answer stays good. People change jobs, so addresses are re-checked after a
# quarter; web pages after a month.
FINDER_TTL = timedelta(days=90)
VERIFIER_TTL = timedelta(days=90)
RESOLVER_TTL = timedelta(days=90)
SEARCH_TTL = timedelta(days=30)
CODE_HOST_TTL = timedelta(days=7)
JOB_BOARD_TTL = timedelta(hours=6)  # open roles change daily; a re-check asks fresh
NEWS_TTL = timedelta(days=7)  # "recent" must stay recent when a lead is researched again
# Sources of who is hiring now are kept no longer than the hiring they report.
SOURCE_TTL = {HN_HIRING: timedelta(days=1), HIRING_BOARDS: JOB_BOARD_TTL}

log = get_logger(__name__)


# --------------------------------------------------------------------------- who the call is for


@dataclass(frozen=True)
class CallScope:
    """The run, company and contact a call is made for, so the ledger can attribute the cost."""

    run_id: str | None = None
    company_id: str | None = None
    contact_id: str | None = None
    fresh: bool = False  # ignore stored answers: the operator asked to try again


_scope: ContextVar[CallScope | None] = ContextVar("call_scope", default=None)


@contextmanager
def call_scope(
    *,
    run_id: str | None = None,
    company_id: str | None = None,
    contact_id: str | None = None,
    fresh: bool = False,
) -> Iterator[None]:
    """Attribute every metered call inside the block. Unnamed fields keep the outer value."""
    outer = current_scope()
    inner = replace(
        outer,
        run_id=run_id or outer.run_id,
        company_id=company_id or outer.company_id,
        contact_id=contact_id or outer.contact_id,
        fresh=fresh or outer.fresh,
    )
    token = _scope.set(inner)
    try:
        yield
    finally:
        _scope.reset(token)


def current_scope() -> CallScope:
    return _scope.get() or CallScope()


# --------------------------------------------------------------------------- the meter


def _canonical(value: Any) -> Any:
    """Make equivalent requests identical: case, spacing and key order do not matter."""
    if isinstance(value, str):
        return value.strip().casefold()
    if isinstance(value, Mapping):
        return {str(k): _canonical(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def request_hash(provider: str, operation: str, request: Mapping[str, Any]) -> str:
    payload = json.dumps(
        [provider, operation, _canonical(request)], sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_PUBLIC: ContextVar[bool] = ContextVar("public_data", default=False)


@contextmanager
def public_data() -> Iterator[None]:
    """Mark the calls made inside as asking only about public things (a company's name or its own
    pages, never a person). A wrapper allowed to share (ADR 0055) shares only inside this."""
    token = _PUBLIC.set(True)
    try:
        yield
    finally:
        _PUBLIC.reset(token)


class Meter:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        workspace_id: str,
        *,
        prices: Mapping[str, int | None] | None = None,
        budget: BudgetPolicy | None = None,
        clock: Callable[[], datetime] = utcnow,
        key_slots: Mapping[str, int] | None = None,
    ) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id
        # Vendor code -> slot, for the vendors that have exactly one live key (no pool to ask).
        self._key_slots = key_slots or {}
        self.prices: Mapping[str, int | None] = DEFAULT_PRICES if prices is None else prices
        self._budget = budget or BudgetPolicy()
        self._clock = clock

    def price(self, provider: str, operation: str) -> int:
        return price_of(dict(self.prices), provider, operation)

    def lookup(
        self,
        provider: str,
        operation: str,
        request: Mapping[str, Any],
        *,
        ttl: timedelta,
        decode: Callable[[dict[str, Any]], Any],
        asked: str = "",
        got: Callable[[Any], str] | None = None,
        shared: bool = False,
    ) -> Any | None:
        """A stored answer to this exact request, recorded as a free cache hit; else ``None``.
        ``shared`` also looks in the platform cache of public answers (ADR 0055)."""
        digest = request_hash(provider, operation, request)
        scope = current_scope()
        if scope.fresh:
            return None
        with self._uow(self._workspace_id) as uow:
            since = self._clock() - ttl
            stored = uow.calls.cached_response(provider, operation, digest, since)
            if stored is None and shared:
                stored = uow.shared_calls.get(provider, operation, digest, since)
            if stored is None:
                return None
            try:
                result = decode(stored)
            except (ValueError, KeyError):
                # An unreadable entry (say, after a schema change) is a miss, not an error. The
                # fresh answer is recorded newer, so it replaces this one.
                log.warning("cache_entry_unreadable", provider=provider, operation=operation)
                return None
            uow.calls.record(
                provider=provider,
                operation=operation,
                request_hash=digest,
                outcome=CallOutcome.CACHE_HIT,
                run_id=scope.run_id,
                company_id=scope.company_id,
                contact_id=scope.contact_id,
                detail=_detail(asked, got(result) if got else ""),
            )
            uow.commit()
        log.debug("provider_call", provider=provider, operation=operation, outcome="cache_hit")
        return result

    def record(
        self,
        provider: str,
        operation: str,
        request: Mapping[str, Any],
        *,
        outcome: CallOutcome,
        cost: int = 0,
        response: dict[str, Any] | None = None,
        latency_ms: int | None = None,
        reason: str | None = None,
        detail: dict[str, str] | None = None,
        tokens: tuple[str, int, int] | None = None,
        raw: list[Any] | None = None,
        key_slot: int | None = None,
        key_skipped: str | None = None,
    ) -> None:
        """Since ADR 0045 a call uses no AI credits (a customer pays per lead, ``lead_charges``):
        the row keeps only what it cost the platform. ``tokens`` is accepted for the callers that
        pass it and is not used."""
        scope = current_scope()
        credits = 0
        with self._uow(self._workspace_id) as uow:
            uow.calls.record(
                provider=provider,
                operation=operation,
                request_hash=request_hash(provider, operation, request),
                outcome=outcome,
                cost_micro_usd=cost,
                credits_milli=credits,
                response=response,
                latency_ms=latency_ms,
                run_id=scope.run_id,
                company_id=scope.company_id,
                contact_id=scope.contact_id,
                detail=detail,
                key_slot=key_slot if key_slot is not None else self._key_slots.get(provider),
                key_skipped=key_skipped,
                model=tokens[0] if tokens else None,
                tokens_in=tokens[1] if tokens else None,
                tokens_out=tokens[2] if tokens else None,
            )
            if raw:  # the vendor's whole answer, kept by the directory (ADR 0056)
                domain = uow.companies.get(scope.company_id).domain if scope.company_id else None
                uow.directory.archive(provider, operation, domain, raw, self._clock())
            uow.commit()
        emit = log.warning if outcome is CallOutcome.ERROR else log.info
        emit(
            "provider_call",
            provider=provider,
            operation=operation,
            outcome=outcome.value,
            cost_micro_usd=cost,
            credits_milli=credits,
            latency_ms=latency_ms,
            **({"reason": reason} if reason else {}),
        )

    def call[T](
        self,
        *,
        provider: str,
        operation: str,
        request: Mapping[str, Any],
        run: Callable[[], T],
        encode: Callable[[T], dict[str, Any]],
        decode: Callable[[dict[str, Any]], T],
        found: Callable[[T], bool] = lambda _: True,
        cost: Callable[[T], int] | None = None,
        ttl: timedelta | None = None,
        asked: str = "",
        got: Callable[[T], str] | None = None,
        tokens: Callable[[T], tuple[str, int, int]] | None = None,
        shared: bool = False,
        archive: bool = True,
    ) -> T:
        """Cache, cap, call, record. ``found`` false makes the entry a miss (still reusable).
        ``asked`` and ``got`` say in words what was asked and what came back; they are kept on
        the ledger row for the lead page."""
        if ttl is not None:
            cached: T | None = self.lookup(
                provider, operation, request, ttl=ttl, decode=decode, asked=asked, got=got,
                shared=shared,
            )  # fmt: skip
            if cached is not None:
                return cached

        self._enforce_cap(provider, operation, request, asked)

        started = time.monotonic()
        try:
            # everything the vendor said, kept (ADR 0056), and the key a pool used
            with capture_raw() as answers, capture_key() as slots:
                result = run()
        except Exception as error:
            self.record(
                provider,
                operation,
                request,
                outcome=CallOutcome.ERROR,
                response={"error": type(error).__name__},
                latency_ms=_elapsed_ms(started),
                key_slot=slots.used,
                key_skipped=slots.skipped_text,
                # A ProviderError's message never holds a key or an address (errors.py), so it
                # is safe to log; without it a cut-off model reply looked like any failure.
                reason=str(error)[:200] if isinstance(error, ProviderError) else None,
                detail=_detail(
                    asked, str(error)[:200] if isinstance(error, ProviderError) else "failed"
                ),
            )
            raise
        self.record(
            provider,
            operation,
            request,
            outcome=CallOutcome.HIT if found(result) else CallOutcome.MISS,
            cost=cost(result) if cost else self.price(provider, operation),
            response=encode(result),
            latency_ms=_elapsed_ms(started),
            detail=_detail(asked, got(result) if got else ""),
            tokens=tokens(result) if tokens else None,
            raw=answers if archive else None,
            key_slot=slots.used,
            key_skipped=slots.skipped_text,
        )
        if shared and ttl is not None:
            self._share(provider, operation, request, encode(result))
        return result

    def _share(
        self, provider: str, operation: str, request: Mapping[str, Any], response: dict[str, Any]
    ) -> None:
        """Keep a public answer for every workspace. Best effort: a failure here never fails
        the call that already succeeded."""
        try:
            with self._uow(self._workspace_id) as uow:
                uow.shared_calls.put(
                    provider, operation, request_hash(provider, operation, request),
                    response, self._clock(),
                )  # fmt: skip
                uow.commit()
        except SQLAlchemyError:
            log.warning("shared_cache_write_failed", provider=provider, operation=operation)

    def _enforce_cap(
        self, provider: str, operation: str, request: Mapping[str, Any], asked: str = ""
    ) -> None:
        scope = current_scope()
        with self._uow(self._workspace_id) as uow:
            reason = check_budget(
                self._budget,
                uow,
                provider=provider,
                expected_cost=self.price(provider, operation),
                company_id=scope.company_id,
                now=self._clock(),
            )
            if reason is None:
                return
            uow.calls.record(
                provider=provider,
                operation=operation,
                request_hash=request_hash(provider, operation, request),
                outcome=CallOutcome.BLOCKED_BY_CAP,
                run_id=scope.run_id,
                company_id=scope.company_id,
                contact_id=scope.contact_id,
                detail=_detail(asked, reason),
            )
            uow.commit()
        log.warning(
            "provider_call_blocked",
            provider=provider,
            operation=operation,
            outcome=CallOutcome.BLOCKED_BY_CAP.value,
            reason=reason,
        )
        if reason.startswith(PLATFORM_CAP):
            lifts = next_month(utcnow())  # the cap counts calendar months
            raise VendorLimitReached(
                provider, f"{reason} (resets {lifts:%Y-%m-%d})", resets_at=lifts
            )
        raise BudgetExceeded(provider, reason)


DETAIL_CHARS = 300


def _detail(asked: str, got: str = "") -> dict[str, str] | None:
    """What a call asked and what came back, in a line each, for the lead page. May name a
    person or an address, like the stored answer does, so it is erased with it."""
    if not asked and not got:
        return None
    return {"asked": asked[:DETAIL_CHARS], "got": got[:DETAIL_CHARS]}


def _quote(text: str, limit: int = 120) -> str:
    one = " ".join(text.split())
    return f'"{one[:limit]}{"…" if len(one) > limit else ""}"'


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


# --------------------------------------------------------------------------- wrapped ports


class MeteredFinder:
    def __init__(
        self, inner: EmailFinder, meter: Meter, *, ttl: timedelta | None = FINDER_TTL
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def find(self, person: PersonQuery, domain: str) -> FinderResult:
        price = self._meter.price(self.name, "find")
        return self._meter.call(
            provider=self.name,
            operation="find",
            request={"person": person.model_dump(exclude_none=True), "domain": domain},
            run=lambda: self._inner.find(person, domain),
            encode=lambda r: r.model_dump(mode="json"),
            decode=FinderResult.model_validate,
            found=lambda r: r.email is not None,
            cost=lambda r: price if r.billed else 0,
            ttl=self._ttl,
            asked=f"{person.first_name} {person.last_name} at {domain}",
            got=lambda r: "address found" if r.email else "nothing found",
        )


class MeteredVerifier:
    def __init__(
        self, inner: EmailVerifier, meter: Meter, *, ttl: timedelta = VERIFIER_TTL
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def verify(self, email: str) -> VerificationResult:
        price = self._meter.price(self.name, "verify")
        return self._meter.call(
            provider=self.name,
            operation="verify",
            request={"email": email},
            run=lambda: self._inner.verify(email),
            encode=lambda r: r.model_dump(mode="json"),
            decode=VerificationResult.model_validate,
            cost=lambda r: price if r.billed else 0,
            ttl=self._ttl,
            asked=email,
            got=lambda r: f"{r.status.value}{f' ({r.raw_status})' if r.raw_status else ''}",
        )


class MeteredResolver:
    """Submissions are paid and never replayed; finished answers are cached by address.

    A ticket is a promise that depends on the vendor's own state, so it is not cached. The
    answer it eventually yields is, under its own operation name, so asking again about the
    same address costs nothing.
    """

    def __init__(
        self, inner: CatchAllResolver, meter: Meter, *, ttl: timedelta = RESOLVER_TTL
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name
        self.realtime = bool(getattr(inner, "realtime", False))  # its answer comes with the call

    def submit(self, email: str) -> ResolutionTicket:
        known: ResolutionResult | None = self._meter.lookup(
            self.name, "resolve", {"email": email}, ttl=self._ttl, decode=_decode_resolution,
            asked=email, got=lambda r: r.status.value,
        )  # fmt: skip
        if known is not None:
            return ResolutionTicket(ref="cached", email=email, provider=self.name, result=known)

        price = self._meter.price(self.name, "resolve")
        ticket = self._meter.call(
            provider=self.name,
            operation="submit",
            request={"email": email},
            run=lambda: self._inner.submit(email),
            encode=lambda t: t.model_dump(mode="json"),
            decode=ResolutionTicket.model_validate,
            cost=lambda t: 0 if t.result is not None and not t.result.billed else price,
            asked=email,
            got=lambda t: t.result.status.value if t.result is not None else "queued",
        )
        if ticket.result is not None:
            self._remember(email, ticket.result)
        return ticket

    def poll(self, ticket: ResolutionTicket) -> ResolutionResult | None:
        result = self._inner.poll(ticket)
        if result is not None:
            self._remember(ticket.email, result)
        return result

    def _remember(self, email: str, result: ResolutionResult) -> None:
        self._meter.record(
            self.name,
            "resolve",
            {"email": email},
            outcome=CallOutcome.HIT,
            response=result.model_dump(mode="json"),
            detail=_detail(email, result.status.value),
        )


def _decode_resolution(stored: dict[str, Any]) -> ResolutionResult:
    return ResolutionResult.model_validate(stored)


class MeteredSearch:
    def __init__(
        self,
        inner: SearchProvider,
        meter: Meter,
        *,
        ttl: timedelta = SEARCH_TTL,
        shared: bool = False,
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self._shared = shared  # share answers asked inside ``public_data()`` (ADR 0055)
        self.name = inner.name

    def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        topic: str = "general",
        days: int | None = None,
    ) -> list[SearchHit]:
        request: dict[str, object] = {"query": query, "max_results": max_results}
        if topic != "general":  # only when set, so earlier cached searches still match
            request["topic"] = topic
        if days:
            request["days"] = days
        return self._meter.call(
            provider=self.name,
            operation="search",
            request=request,
            run=lambda: self._inner.search(query, max_results=max_results, topic=topic, days=days),
            encode=lambda hits: {"items": [h.model_dump(mode="json") for h in hits]},
            decode=lambda stored: [SearchHit.model_validate(i) for i in stored["items"]],
            found=bool,
            shared=self._shared and _PUBLIC.get(),
            ttl=NEWS_TTL if topic == "news" else self._ttl,
            asked=_quote(query)
            + (", news" if topic == "news" else "")
            + (f", last {days} days" if days else ""),
            got=lambda hits: f"{len(hits)} result{'s' if len(hits) != 1 else ''}",
        )

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        request: dict[str, object] = {"urls": sorted(urls)}
        if links:  # only when set, so earlier cached pages still match
            request["links"] = True
        return self._meter.call(
            provider=self.name,
            operation="extract",
            request=request,
            run=lambda: self._inner.extract(urls, links=links),
            encode=lambda pages: {"items": [p.model_dump(mode="json") for p in pages]},
            decode=lambda stored: [PageText.model_validate(i) for i in stored["items"]],
            found=bool,
            ttl=self._ttl,  # never shared: a company's /team and /contact pages name people
            asked=", ".join(sorted(urls)[:3])
            + (f" +{len(urls) - 3} more" if len(urls) > 3 else ""),
            got=lambda pages: f"{len(pages)} of {len(urls)} pages read",
        )


class BackedUpSearch:
    """Web search with a spare engine behind it: the spare answers when the first search fails,
    runs out of quota, or finds nothing. Both are metered, so each call is on the ledger under
    its own vendor. News and page reads stay with the first engine (the spare has neither). The
    workspace's own budget stop is never turned into a fallback."""

    def __init__(self, first: SearchProvider, spare: SearchProvider) -> None:
        self._first = first
        self._spare = spare
        self.name = first.name

    def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        topic: str = "general",
        days: int | None = None,
    ) -> list[SearchHit]:
        def ask(engine: SearchProvider) -> list[SearchHit]:
            return engine.search(query, max_results=max_results, topic=topic, days=days)

        if topic != "general":
            return ask(self._first)
        try:
            hits = ask(self._first)
        except VendorLimitReached:
            return self._spare_or_raise(ask, raising=True)
        except BudgetExceeded:
            raise
        except ProviderError:
            return self._spare_or_raise(ask, raising=True)
        return hits or self._spare_or_raise(ask, raising=False)

    def _spare_or_raise(
        self, ask: Callable[[SearchProvider], list[SearchHit]], *, raising: bool
    ) -> list[SearchHit]:
        """The spare's answer. When the first engine failed (``raising``) and the spare fails
        too, that failure is the answer; when the first found nothing, the spare's failure is
        ignored: nothing is what the caller had."""
        try:
            return ask(self._spare)
        except BudgetExceeded:
            raise
        except ProviderError as error:
            if raising:
                raise
            log.warning("spare_search_failed", reason=str(error)[:200])
            return []

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        return self._first.extract(urls, links=links)


class MeteredGroups:
    """A legal group register. The employer's name is not written on the ledger row."""

    def __init__(
        self, inner: GroupRegistry, meter: Meter, *, ttl: timedelta = timedelta(days=30)
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def members(self, legal_name: str) -> list[GroupMember]:
        return self._meter.call(
            archive=False,  # a person's own profile, or workspace text: never kept
            provider=self.name,
            operation="group",
            request={"name": legal_name},
            run=lambda: self._inner.members(legal_name),
            encode=lambda found: {"items": [m.model_dump(mode="json") for m in found]},
            decode=lambda stored: [GroupMember.model_validate(i) for i in stored["items"]],
            found=bool,
            ttl=self._ttl,
            asked="the current employer's group",
            got=lambda found: f"{len(found)} companies",
        )


class MeteredLeadSource:
    """A company directory or index, cached per query like a search (a directory changes
    slowly; a new run with the same brief asks the same question)."""

    def __init__(
        self, inner: LeadSource, meter: Meter, *, ttl: timedelta | None = None, shared: bool = False
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._shared = shared
        self._ttl = ttl or SOURCE_TTL.get(inner.name, SEARCH_TTL)
        self.name = inner.name

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        asked = query.model_dump(mode="json")
        if not query.hiring_only:
            del asked["hiring_only"]  # the request of every query made before it existed
        if not query.sizes:
            del asked["sizes"]
        if not query.remote:
            del asked["remote"]
        if query.track is Track.ENGINEERING:
            del asked["track"]
        return self._meter.call(
            provider=self.name,
            operation="find",
            request={**asked, "limit": limit},
            run=lambda: self._inner.find(query, limit=limit),
            encode=lambda found: {"items": [m.model_dump(mode="json") for m in found]},
            decode=lambda stored: [CompanyMention.model_validate(i) for i in stored["items"]],
            found=bool,
            shared=self._shared,
            ttl=self._ttl,
            asked=_quote(", ".join([*query.keywords, *query.regions]) or "the brief"),
            got=lambda found: f"{len(found)} companies",
        )


class MeteredCodeHost:
    """A person's public code profile, cached for a week (a profile changes slowly, and the
    same person is read again when they confirm or redraft). Free, but on the ledger."""

    def __init__(self, inner: CodeHost, meter: Meter, *, ttl: timedelta = CODE_HOST_TTL) -> None:
        self._inner = inner
        self._meter = meter
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def profile(self, username: str) -> CodeProfile | None:
        return self._meter.call(
            archive=False,  # a person's own profile, or workspace text: never kept
            provider=self.name,
            operation="profile",
            request={"username": username.lower()},
            run=lambda: self._inner.profile(username),
            encode=lambda p: {"profile": p.model_dump(mode="json") if p else None},
            decode=lambda stored: (
                CodeProfile.model_validate(stored["profile"]) if stored.get("profile") else None
            ),
            found=lambda p: p is not None,
            ttl=self._ttl,
            asked=_quote(username),
            got=lambda p: f"{len(p.repos)} repositories" if p else "no such user",
        )


class MeteredJobBoard:
    """A company's open roles from a public job board, cached for six hours (a re-check made
    inside ``call_scope(fresh=True)`` asks again). Free, but on the ledger."""

    def __init__(
        self, inner: JobBoard, meter: Meter, *, ttl: timedelta = JOB_BOARD_TTL, shared: bool = False
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._shared = shared
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def postings(self, board: BoardRef) -> list[JobPosting]:
        return self._meter.call(
            provider=self.name,
            operation="postings",
            request={
                "vendor": board.vendor,
                "board": board.name,
                "eu": board.eu,
                **({"terms": list(board.terms)} if board.terms else {}),
            },
            run=lambda: self._inner.postings(board),
            encode=lambda found: {"items": [p.model_dump(mode="json") for p in found]},
            decode=lambda stored: [JobPosting.model_validate(i) for i in stored["items"]],
            shared=self._shared,
            ttl=self._ttl,
            asked=_quote(f"{board.vendor}: {board.name}"),
            got=lambda found: f"{len(found)} open roles",
        )

    def careers_links(self, url: str) -> list[PageLink]:
        return self._meter.call(
            provider=self.name,
            operation="careers_links",
            request={"url": url},
            run=lambda: self._inner.careers_links(url),
            encode=lambda found: {"items": [x.model_dump(mode="json") for x in found]},
            decode=lambda stored: [PageLink.model_validate(i) for i in stored["items"]],
            shared=self._shared,
            ttl=self._ttl,
            asked=_quote(url),
            got=lambda found: f"{len(found)} links",
        )


class MeteredLlm:
    """Model calls are priced per token and, by default, never replayed.

    Two identical prompts are usually asked for two different drafts, so a cache would be wrong
    for copy. Pass ``ttl`` for a deterministic task such as classification; ``ask_json`` and
    ``ask_object`` call ``discard_last`` when a reply is unusable so it is never replayed.
    """

    def __init__(
        self,
        inner: LlmClient,
        meter: Meter,
        *,
        prices: Mapping[str, tuple[int, int]] | None = None,
        ttl: timedelta | None = None,
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._prices = dict(DEFAULT_LLM_PRICES if prices is None else prices)
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name
        self.model = inner.model
        self.max_tokens: int | None = getattr(inner, "max_tokens", None)
        self.slot: str = getattr(inner, "slot", "")

    def complete(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LlmResult:
        request = {
            "model": self.model,
            "system": system,
            "user": user,
            "json_mode": json_mode,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        self._last.request = request if self._ttl is not None else None
        return self._meter.call(
            archive=False,  # a person's own profile, or workspace text: never kept
            provider=self.name,
            operation="complete",
            request=request,
            run=lambda: self._inner.complete(
                system, user, json_mode=json_mode, temperature=temperature, max_tokens=max_tokens
            ),
            encode=lambda r: r.model_dump(mode="json"),
            decode=LlmResult.model_validate,
            cost=lambda r: llm_cost(self._prices, self.model, r.input_tokens, r.output_tokens),
            ttl=self._ttl,
            asked=f"{self.model}: {_quote(system, 80)}",
            got=lambda r: f"{r.input_tokens} tokens in, {r.output_tokens} out",
            tokens=lambda r: (self.model, r.input_tokens, r.output_tokens),
        )

    def discard_last(self) -> None:
        """The caller could not use this thread's last reply: stop it being replayed. A newer,
        empty entry is stored, which reads as unreadable, so the next identical ask is paid."""
        request = getattr(self._last, "request", None)
        if request is None:
            return
        self._last.request = None
        self._meter.record(
            self.name,
            "complete",
            request,
            outcome=CallOutcome.MISS,
            response={"discarded": True},
        )


class MeteredRegistry:
    """Registry lookups are free but rate-limited, so repeated names come from the ledger."""

    def __init__(
        self,
        inner: CompanyRegistry,
        meter: Meter,
        *,
        ttl: timedelta = SEARCH_TTL,
        shared: bool = False,
    ) -> None:
        self._inner = inner
        self._meter = meter
        self._shared = shared
        self._ttl = ttl
        self._last = threading.local()
        self.name = inner.name

    def search(self, company_name: str, *, max_results: int = 5) -> list[RegistryEntry]:
        return self._meter.call(
            provider=self.name,
            operation="lookup",
            request={"name": company_name, "max_results": max_results},
            run=lambda: self._inner.search(company_name, max_results=max_results),
            encode=lambda entries: {"items": [e.model_dump(mode="json") for e in entries]},
            decode=lambda stored: [RegistryEntry.model_validate(i) for i in stored["items"]],
            found=bool,
            shared=self._shared,
            ttl=self._ttl,
            asked=_quote(company_name),
            got=lambda entries: (
                f"{len(entries)} match{'es' if len(entries) != 1 else ''}"
                if entries
                else "no match"
            ),
        )
