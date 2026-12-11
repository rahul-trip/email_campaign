"""A workspace's buying signals across every company (GET /api/signals).

Research stores what it noticed on each company: dated news and market triggers
(``news_items``, ``triggers``), and undated hooks, hiring and technology notes. This flattens
them into one list, newest first with the undated last, so a person can see who has something
happening now. Read only: nothing is read from the web and nothing is written.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.proof_page import safe_url

Kind = Literal["news", "trigger", "hiring", "tech", "hook"]
KINDS: tuple[Kind, ...] = ("news", "trigger", "hiring", "tech", "hook")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class SignalItem:
    company_id: str
    company_name: str
    domain: str
    kind: Kind
    headline: str
    detail: str
    matters: str
    url: str
    date: str  # "" when research gave none
    seen: str  # when the company's research last changed, ISO


@dataclass(frozen=True)
class SignalsPage:
    items: list[SignalItem]
    total: int
    companies: int
    by_kind: dict[str, int]  # counts under the other filters, before the kind filter


def _text(value: Any, size: int = 300) -> str:
    return " ".join(value.split())[:size] if isinstance(value, str) else ""


def _day(value: Any) -> str:
    match = _DATE.match(str(value or "").strip())
    return match.group(0) if match else ""


class Signals:
    def __init__(self, uow_factory: UnitOfWorkFactory, workspace_id: str) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id

    def list(
        self,
        *,
        kind: Kind | None = None,
        text: str | None = None,
        since_days: int | None = None,
        limit: int = 50,
        offset: int = 0,
        company_id: str | None = None,
    ) -> SignalsPage:
        """Every company's signals, or one company's with ``company_id``."""
        with self._uow(self._workspace_id) as uow:
            rows = uow.companies.with_signals(company_id)
        found: list[SignalItem] = []
        for company_id, name, domain, news, triggers, hooks, hiring, tech, updated in rows:
            seen = updated.isoformat() if isinstance(updated, datetime) else ""

            def add(
                k: Kind,
                headline: str,
                *,
                detail: str = "",
                matters: str = "",
                url: str = "",
                date: str = "",
                _id: str = company_id,
                _name: str = name or domain,
                _domain: str = domain,
                _seen: str = seen,
            ) -> None:
                if headline:
                    found.append(
                        SignalItem(
                            _id, _name, _domain, k, headline, detail, matters, url, date, _seen
                        )
                    )

            for k, items in (("news", news), ("trigger", triggers)):
                for item in items if isinstance(items, list) else []:
                    if isinstance(item, Mapping):
                        add(
                            k,  # type: ignore[arg-type]
                            _text(item.get("headline"), 200),
                            detail=_text(item.get("detail"), 500),
                            matters=_text(item.get("matters"), 300),
                            url=safe_url(item.get("url")) or "",
                            date=_day(item.get("date")),
                        )
            for hook in hooks if isinstance(hooks, list) else []:
                add("hook", _text(hook))
            add("hiring", _text(hiring))
            for tool in tech if isinstance(tech, list) else [tech]:
                add("tech", _text(tool, 200))

        needle = (text or "").strip().casefold()
        since = (datetime.now(UTC) - timedelta(days=since_days or 0)).date().isoformat()
        counts: dict[str, int] = dict.fromkeys(KINDS, 0)
        kept: list[SignalItem] = []
        for s in found:
            if needle and needle not in f"{s.company_name} {s.domain} {s.headline}".casefold():
                continue
            if since_days and (not s.date or s.date < since):  # undated are not "within"
                continue
            counts[s.kind] += 1
            if kind is None or s.kind == kind:
                kept.append(s)
        # Newest first, undated last, then company and headline (stable sorts, strongest last).
        kept.sort(key=lambda s: (s.company_name.casefold(), s.headline.casefold()))
        kept.sort(key=lambda s: s.date, reverse=True)
        kept.sort(key=lambda s: s.date == "")
        return SignalsPage(
            items=kept[offset : offset + limit],
            total=len(kept),
            companies=len({s.company_id for s in kept}),
            by_kind=counts,
        )
