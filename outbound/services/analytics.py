"""Staff analytics: daily series and tables for the admin console (ADR 0057).

Vendor, source and directory statistics are shown to staff only. Every figure is a count, sum or
latency across workspaces; nothing here holds a person's data. Answers are plain dicts that the
API validates against its schemas.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from outbound.db.analytics import CallBucket, Scope, percentile
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain.directory import DIRECTORY
from outbound.domain.enums import CallOutcome, CandidateVerdict, LeadChargePart, WorkspaceKind
from outbound.domain.vendors import is_model_provider
from outbound.services.vendors import VendorService

FINDS, VERIFIES, RESOLVES = "find", "verify", "resolve"
_COUNTS = ("calls", "hits", "misses", "cache_hits", "errors", "blocked", "cost_micro_usd",
           "credits_milli")  # fmt: skip


def _cell(b: CallBucket) -> dict[str, Any]:
    lat = b.latencies or []
    return {f: getattr(b, f) for f in _COUNTS} | {
        "p50_ms": percentile(lat, 0.5),
        "p95_ms": percentile(lat, 0.95),
    }


def _merge(
    buckets: list[CallBucket], key: Callable[[CallBucket], tuple[Any, ...]]
) -> list[CallBucket]:
    """Fold buckets that share ``key`` into one (latencies pooled)."""
    out: dict[tuple[Any, ...], CallBucket] = {}
    for b in buckets:
        t = out.setdefault(
            key(b), CallBucket(b.day, b.provider, b.operation, b.key_slot, latencies=[])
        )
        for f in _COUNTS:
            setattr(t, f, getattr(t, f) + getattr(b, f))
        if t.latencies is not None:
            t.latencies.extend(b.latencies or [])
    return list(out.values())


class AnalyticsService:
    def __init__(
        self,
        platform: PlatformUnitOfWorkFactory,
        vendors: VendorService,
        *,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._platform = platform
        self._vendors = vendors
        self._now = now

    def scope(self, days: int, workspace_id: str | None, kind: WorkspaceKind | None) -> Scope:
        end = self._now()
        today = end.replace(hour=0, minute=0, second=0, microsecond=0)
        return Scope(
            today - timedelta(days=days - 1), end + timedelta(seconds=1), workspace_id, kind
        )

    @staticmethod
    def _meta(scope: Scope, days: int) -> dict[str, Any]:
        return {"days": days, "since": scope.since, "workspace_id": scope.workspace_id,
                "kind": scope.kind}  # fmt: skip

    # ------------------------------------------------------------------ vendors

    def vendors(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            buckets = p.analytics.call_buckets(scope, exclude_operations=("complete",))
        daily = _merge(buckets, lambda b: (b.day, b.provider, b.operation))
        totals = _merge(buckets, lambda b: (b.provider, b.operation))
        return self._meta(scope, days) | {
            "series": [
                {"day": b.day, "provider": b.provider, "operation": b.operation} | _cell(b)
                for b in daily
            ],
            "totals": [
                {"provider": b.provider, "operation": b.operation} | _cell(b)
                for b in sorted(totals, key=lambda b: -b.cost_micro_usd)
            ],
        }

    # ------------------------------------------------------------------ the email waterfall

    def waterfall(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            rows = p.analytics.operation_rows(scope, (FINDS, VERIFIES, RESOLVES))
        per_day: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"found": defaultdict(int), "verifier": defaultdict(int),
                     "verified": 0, "cost": 0}
        )  # fmt: skip
        for day, provider, operation, outcome, cost, _ms, detail, *_ in rows:
            d = per_day[day]
            d["cost"] += cost
            if outcome in (CallOutcome.CACHE_HIT, CallOutcome.BLOCKED_BY_CAP):
                continue
            if operation == FINDS:
                if outcome is CallOutcome.HIT:
                    d["found"][provider] += 1
            else:
                verdict = str((detail or {}).get("got", "")).split(" ")[0] or (
                    "error" if outcome is CallOutcome.ERROR else "unknown"
                )
                d["verifier"][verdict] += 1
                d["verified"] += verdict == "valid"
        series: list[dict[str, Any]] = []
        for day in sorted(per_day):
            d = per_day[day]
            checks = sum(d["verifier"].values())
            found = sum(d["found"].values())
            catch_all = sum(n for v, n in d["verifier"].items() if v.startswith("catch"))
            series.append({
                "day": day,
                "found_by": dict(d["found"]),
                "directory_hit_share": round(d["found"].get(DIRECTORY, 0) / found, 3)
                if found else None,
                "verifier_outcomes": dict(d["verifier"]),
                "catch_all_share": round(catch_all / checks, 3) if checks else None,
                "verified": d["verified"],
                "cost_micro_usd": d["cost"],
                "cost_per_verified_micro_usd": (
                    d["cost"] // d["verified"] if d["verified"] else None
                ),
            })  # fmt: skip
        found_by: dict[str, int] = defaultdict(int)
        outcomes: dict[str, int] = defaultdict(int)
        for s in series:
            for k, n in s["found_by"].items():
                found_by[k] += n
            for k, n in s["verifier_outcomes"].items():
                outcomes[k] += n
        verified = sum(s["verified"] for s in series)
        cost = sum(s["cost_micro_usd"] for s in series)
        return self._meta(scope, days) | {
            "series": series,
            "found_by": dict(sorted(found_by.items(), key=lambda kv: -kv[1])),
            "verifier_outcomes": dict(sorted(outcomes.items(), key=lambda kv: -kv[1])),
            "verified": verified,
            "cost_micro_usd": cost,
            "cost_per_verified_micro_usd": cost // verified if verified else None,
        }

    # ------------------------------------------------------------------ discovery sources

    def sources(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            rows = p.analytics.discovery_rows(scope)
        cells: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
        totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        verdicts: dict[str, int] = defaultdict(int)
        for day, sources, lead, passed, verdict in rows:
            verdicts[verdict.value] += 1
            for source in sources:
                for bag in (cells[(day, source)], totals[source]):
                    bag[0] += 1
                    bag[1] += lead
                    bag[2] += passed

        def row(named: int, leads: int, passed: int) -> dict[str, Any]:
            return {"named": named, "leads": leads, "passed_gate": passed,
                    "rate": round(passed / named, 3) if named else 0.0}  # fmt: skip

        named = len(rows)
        judged = named - verdicts.get(CandidateVerdict.UNSCREENED.value, 0)
        return self._meta(scope, days) | {
            "series": [{"day": d, "source": s} | row(*v) for (d, s), v in sorted(cells.items())],
            "totals": [
                {"source": s} | row(*v)
                for s, v in sorted(totals.items(), key=lambda kv: (-kv[1][2], -kv[1][0]))
            ],
            "funnel": [
                {"step": "Named", "count": named},
                {"step": "Screened", "count": judged},
                {"step": "Became leads", "count": sum(1 for r in rows if r[2])},
                {"step": "Passed the fit gate", "count": sum(1 for r in rows if r[3])},
            ],
            "verdicts": dict(sorted(verdicts.items(), key=lambda kv: -kv[1])),
        }

    # ------------------------------------------------------------------ AI models

    def models(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            rows = p.analytics.operation_rows(scope, ("complete",))

        def fresh() -> dict[str, Any]:
            return {"calls": 0, "errors": 0, "blocked": 0, "cache_hits": 0, "tokens_in": 0,
                    "tokens_out": 0, "cost_micro_usd": 0, "lat": []}  # fmt: skip

        def named(col_model: str | None, detail: dict[str, Any] | None) -> str | None:
            """The model a row names: its column, else the start of "model: prompt" (pre-0062)."""
            asked = str((detail or {}).get("asked", ""))
            return col_model or (asked.split(":")[0].strip() or None if ":" in asked else None)

        # A provider is never a model: a row that names none (its detail erased by a forget, say)
        # goes to the one model its provider used in the period, else "<provider> (model not
        # recorded)".
        used: dict[str, set[str]] = {}
        for _d, provider, _o, _out, _c, _ms, detail, col_model, *_ in rows:
            if (m := named(col_model, detail)) is not None:
                used.setdefault(provider, set()).add(m)
        provider_of: dict[str, str] = {}

        cells: dict[tuple[str, str], dict[str, Any]] = {}
        for day, provider, _op, outcome, cost, ms, detail, col_model, col_in, col_out in rows:
            model = named(col_model, detail)
            if model is None:
                only = used.get(provider, set())
                model = next(iter(only)) if len(only) == 1 else f"{provider} (model not recorded)"
            provider_of.setdefault(model, provider)
            c = cells.setdefault((day, model), fresh())
            if outcome is CallOutcome.CACHE_HIT:
                c["cache_hits"] += 1
                continue
            if outcome is CallOutcome.BLOCKED_BY_CAP:
                c["blocked"] += 1
                continue
            c["calls"] += 1
            c["errors"] += outcome is CallOutcome.ERROR
            c["cost_micro_usd"] += cost
            if ms is not None:
                c["lat"].append(ms)
            if col_in is not None or col_out is not None:
                c["tokens_in"] += col_in or 0
                c["tokens_out"] += col_out or 0
            else:  # a row from before 0062: the words of "N tokens in, M out"
                words = str((detail or {}).get("got", "")).split(" ")
                if len(words) >= 5 and words[0].isdigit() and words[3].isdigit():
                    c["tokens_in"] += int(words[0])
                    c["tokens_out"] += int(words[3])

        def cell(c: dict[str, Any]) -> dict[str, Any]:
            return {k: v for k, v in c.items() if k != "lat"} | {
                "p50_ms": percentile(c["lat"], 0.5),
                "p95_ms": percentile(c["lat"], 0.95),
            }

        by_model: dict[str, dict[str, Any]] = {}
        for (_day, model), c in cells.items():
            t = by_model.setdefault(model, fresh())
            for k in c:
                t[k] = t[k] + c[k]
        return self._meta(scope, days) | {
            "series": [
                {"day": d, "model": m, "provider": provider_of[m]} | cell(c)
                for (d, m), c in sorted(cells.items())
            ],
            "totals": [
                {"model": m, "provider": provider_of[m]} | cell(c)
                for m, c in sorted(by_model.items(), key=lambda kv: -kv[1]["cost_micro_usd"])
            ],
        }

    # ------------------------------------------------------------------ keys

    @staticmethod
    def _trend(scope: Scope, days: dict[str, tuple[int, int]]) -> dict[str, Any]:
        """A key's day-by-day status, and since when it refuses or works again. A day is
        ``refusing`` when the key was refused and answered nothing, ``working`` when it answered,
        ``idle`` when it was not asked. Only the trend is kept, never counts."""
        status: list[dict[str, str]] = []
        day = scope.since
        while day < scope.until:
            key = f"{day:%Y-%m-%d}"
            answered, refused = days.get(key, (0, 0))
            word = "working" if answered else "refusing" if refused else "idle"
            status.append({"day": key, "status": word})
            day += timedelta(days=1)
        seen = [s for s in status if s["status"] != "idle"]
        refusing_since = working_since = None
        if seen and seen[-1]["status"] == "refusing":
            n = len(seen) - 1
            while n > 0 and seen[n - 1]["status"] == "refusing":
                n -= 1
            refusing_since = seen[n]["day"]
        elif seen and any(s["status"] == "refusing" for s in seen):
            n = len(seen) - 1
            while n > 0 and seen[n - 1]["status"] == "working":
                n -= 1
            working_since = seen[n]["day"]
        return {
            "daily_status": status,
            "refusing_since": refusing_since,
            "working_since": working_since,
        }

    # ------------------------------------------------------------------ costs

    def costs(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        """What the platform paid, per lead and per workspace, against what leads were charged.
        The credit's list value is a rate, not money anyone has paid yet."""
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            cells, charges, names = p.analytics.costs(scope)
            rate = p.settings.get()[0].credit_value_micro_usd
        rows: dict[str, dict[str, Any]] = {}

        def row(ws: str) -> dict[str, Any]:
            return rows.setdefault(ws, {
                "workspace_id": ws, "name": names.get(ws, ""), "researched": 0, "reached": 0,
                "credits_milli": 0, "model_micro_usd": 0, "vendor_micro_usd": 0,
            })  # fmt: skip

        providers: dict[str, dict[str, Any]] = {}
        outside = unpriced_calls = unpriced_tokens = 0
        for c in cells:
            r = row(c.workspace_id)
            is_model = is_model_provider(c.provider)
            r["model_micro_usd" if is_model else "vendor_micro_usd"] += c.cost_micro_usd
            if not c.in_lead:
                outside += c.cost_micro_usd
            if is_model:
                unpriced_calls += c.unpriced_calls
                unpriced_tokens += c.unpriced_tokens
            t = providers.setdefault(c.provider, {
                "provider": c.provider, "is_model": is_model, "paid_calls": 0, "cache_hits": 0,
                "cost_micro_usd": 0, "unpriced_calls": 0,
            })  # fmt: skip
            t["paid_calls"] += c.paid_calls
            t["cache_hits"] += c.cache_hits
            t["cost_micro_usd"] += c.cost_micro_usd
            t["unpriced_calls"] += c.unpriced_calls if is_model else 0
        for g in charges:
            r = row(g.workspace_id)
            r["researched" if g.part is LeadChargePart.RESEARCHED else "reached"] += g.leads
            r["credits_milli"] += g.credits_milli
        for r in rows.values():
            r["total_micro_usd"] = r["model_micro_usd"] + r["vendor_micro_usd"]
            r["per_lead_micro_usd"] = (
                r["total_micro_usd"] // r["researched"] if r["researched"] else None
            )
        fields = ("researched", "reached", "credits_milli", "model_micro_usd", "vendor_micro_usd")
        total = {k: sum(r[k] for r in rows.values()) for k in fields}
        cost = total["model_micro_usd"] + total["vendor_micro_usd"]
        per_researched = cost // total["researched"] if total["researched"] else None
        return self._meta(scope, days) | {
            "model_micro_usd": total["model_micro_usd"],
            "vendor_micro_usd": total["vendor_micro_usd"],
            "total_micro_usd": cost,
            "leads_researched": total["researched"],
            "leads_reached": total["reached"],
            "credits_milli": total["credits_milli"],
            "per_researched_micro_usd": per_researched,
            "per_reached_micro_usd": cost // total["reached"] if total["reached"] else None,
            "outside_leads_micro_usd": outside,
            "unpriced_model_calls": unpriced_calls,
            "unpriced_model_tokens": unpriced_tokens,
            "credit_value_micro_usd": rate,
            "list_value_micro_usd": total["credits_milli"] * rate // 1000,
            "workspaces": sorted(rows.values(), key=lambda r: -r["total_micro_usd"]),
            "providers": sorted(providers.values(), key=lambda t: -t["cost_micro_usd"]),
        }  # fmt: skip

    def keys(
        self, days: int, workspace_id: str | None, kind: WorkspaceKind | None
    ) -> dict[str, Any]:
        scope = self.scope(days, workspace_id, kind)
        with self._platform() as p:
            buckets = [b for b in p.analytics.call_buckets(scope) if b.key_slot is not None]
            last = p.analytics.last_used(scope)
            trend = p.analytics.key_days(scope)
        totals = {
            (b.provider, b.key_slot): b for b in _merge(buckets, lambda b: (b.provider, b.key_slot))
        }
        daily = _merge(buckets, lambda b: (b.day, b.provider, b.key_slot))
        out: list[dict[str, Any]] = []
        for status in self._vendors.statuses():
            for key in status.keys:  # the masked key only: a raw key never reaches here
                total = totals.get((status.code, key.slot))
                out.append({
                    "vendor": status.code, "vendor_name": status.name, "slot": key.slot,
                    "key": key.key, "state": key.state, "balance": key.balance,
                    "paused": status.paused,
                    "last_used": last.get((status.code, key.slot)),
                    "series": [
                        {"day": b.day} | _cell(b)
                        for b in daily
                        if (b.provider, b.key_slot) == (status.code, key.slot)
                    ],
                    "total": _cell(total or CallBucket("", status.code, "", key.slot)),
                    **self._trend(scope, trend.get((status.code, key.slot), {})),
                })  # fmt: skip
        return self._meta(scope, days) | {"keys": out}
