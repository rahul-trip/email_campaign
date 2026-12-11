"""Vendor keys and model settings, managed in the admin console (Phase 6d.4).

``effective_settings`` lays what the database holds over the environment's ``Settings``, so the
adapters are built exactly as before; a change reaches the worker the next time a run is
assembled, without a restart. In development and tests, where nothing is in the database, the
environment values stand."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

import httpx
from pydantic import SecretStr

from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWork, PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain.credits import as_credits, milli
from outbound.domain.errors import InvalidInput
from outbound.domain.platform_settings import (
    LLM_PROVIDERS,
    REASONING_EFFORTS,
    LlmModel,
    PlatformSettings,
)
from outbound.domain.vendors import (
    BY_CODE,
    FREE_SERVICES,
    LLM_FIELDS,
    MAX_KEYS_PER_ADD,
    VENDORS,
    mask,
)
from outbound.logging import get_logger
from outbound.providers.adapters.llm import PRESETS, OpenAiCompatibleLlm
from outbound.providers.balances import HAS_BALANCE, Balance, check
from outbound.providers.errors import ProviderError
from outbound.providers.keycheck import KeyCheck, can_test, check_key
from outbound.providers.keypool import clear_aside
from outbound.providers.registry import build_llm

log = get_logger(__name__)

Stamp = tuple[int, tuple[tuple[str, int], ...]]
BALANCE_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class AddedKeys:
    added: int
    already_there: int  # live already, or given twice: not added again


@dataclass(frozen=True)
class KeyView:
    """One live key of a vendor, as the console may show it."""

    slot: int
    key: str  # masked
    version: int
    set_at: datetime
    set_by: str | None
    state: str = "unknown"  # ok, empty, refused or unknown (no balance call, or it failed)
    balance: str = ""  # what the vendor says this key's account has left


@dataclass(frozen=True)
class KeyBalance:
    """One live key's balance. ``slot`` 0 is the environment's key, in use only while the
    vendor has none in the database."""

    slot: int
    found: Balance | None

    @property
    def state(self) -> str:
        if self.found is None:
            return "unknown"
        return "refused" if self.found.refused else "empty" if self.found.empty else "ok"


@dataclass(frozen=True)
class VendorStatus:
    code: str
    name: str
    role: str
    key: str  # masked
    source: str  # database, environment or none
    version: int
    set_at: datetime | None
    set_by: str | None
    paused: bool
    credits_milli: int  # AI credits used this calendar month, in thousandths
    cost_micro_usd: int  # what those calls cost the platform this month
    cap_credits: int | None  # AI credits a month
    key_refusals: int  # calls the vendor refused our key for in the last day
    can_test: bool
    keys: list[KeyView]  # every live key in the database, in slot order
    # What the vendor says the account has left (None: no balance call, or it failed).
    balance: float | None = None
    balance_unit: str = ""
    balance_note: str = ""
    paused_for_credit: bool = False  # paused by itself because the account ran out
    note: str = ""  # what to know before adding a key


def _key_state(checks: list[KeyBalance], slot: int) -> tuple[str, str]:
    """``(state, balance text)`` of the key in ``slot``; unknown when not checked yet."""
    for c in checks:
        if c.slot == slot:
            if c.found is None:
                return "unknown", ""
            if c.found.refused:
                return "refused", "refused by the vendor"
            return c.state, "out of credit" if c.found.empty else c.found.label()
    return "unknown", ""


_last_stamp: Stamp | None = None  # the vendor settings this process last loaded


class VendorService:
    def __init__(
        self,
        platform: PlatformUnitOfWorkFactory,
        base: Settings,
        *,
        now: Callable[[], datetime] = utcnow,
        balance_of: Callable[[str, str], Balance | None] = check,
    ) -> None:
        self._balance_of = balance_of
        # The provider a model save is checked against; tests and the e2e server stand one in.
        self.llm_client: httpx.Client | None = None
        self._checks: dict[str, list[KeyBalance]] = {}
        self._balances_at: datetime | None = None
        self._balance_lock = threading.Lock()
        self._platform = platform
        self._base = base
        self._now = now

    # ------------------------------------------------------------------ what is live

    def stamp(self) -> Stamp:
        with self._platform() as p:
            _, version = p.settings.get()
            return version, p.vendor_keys.stamp()

    def effective_settings(self) -> tuple[Settings, Stamp]:
        with self._platform() as p:
            platform_settings, version = p.settings.get()
            keys = p.vendor_keys.current()
            slot_numbers = {c: [k.slot for k in ks] for c, ks in p.vendor_keys.summaries().items()}
            stamp: Stamp = (version, p.vendor_keys.stamp())
        global _last_stamp
        if stamp != _last_stamp:  # keys or caps changed (in any process): every key is tried again
            clear_aside()
            _last_stamp = stamp
        update: dict[str, Any] = dict(platform_settings.llm)
        pools: dict[str, list[SecretStr]] = {}
        for vendor in VENDORS:
            if vendor.code in platform_settings.paused_vendors:
                update[vendor.setting] = SecretStr("")
            elif vendor.code in keys:
                update[vendor.setting] = SecretStr(keys[vendor.code][0])
                if len(keys[vendor.code]) > 1:
                    pools[vendor.code] = [SecretStr(k) for k in keys[vendor.code]]
        update |= _model_update(platform_settings, keys, pools)
        # What each catalog model costs us, over the environment's LLM_PRICES (ADR 0065); it
        # reaches every MeteredLlm through the providers built from these settings.
        update["llm_prices"] = {**self._base.llm_prices, **platform_settings.llm_prices()}
        update["vendor_key_pools"] = pools
        update["vendor_key_slots"] = {c: n for c, n in slot_numbers.items() if c in keys}
        update["finder_chain"] = [
            f for f in self._base.finder_chain if f not in platform_settings.paused_vendors
        ]
        return self._base.model_copy(update=update), stamp

    # ------------------------------------------------------------------ the console

    def _env_key(self, code: str) -> str:
        return str(getattr(self._base, BY_CODE[code].setting).get_secret_value())

    def _ask(self, job: tuple[str, int, str]) -> Balance | None:
        # With balance checks off nothing is asked: every key is "unknown".
        return self._balance_of(job[0], job[2]) if self._base.vendor_balance_checks else None

    def _refresh(self, codes: set[str]) -> None:
        """Ask every live key of each vendor for its balance: one call per key."""
        with self._platform() as p:
            stored = p.vendor_keys.current()
            slots = {c: [k.slot for k in ks] for c, ks in p.vendor_keys.summaries().items()}
        # A paused vendor's keys are still read: that is how we see it has credit again.
        jobs: list[tuple[str, int, str]] = []
        for code in sorted(codes):
            if stored.get(code):
                jobs += [(code, n, k) for n, k in zip(slots[code], stored[code], strict=True)]
            elif env := self._env_key(code):
                jobs.append((code, 0, env))
        found: dict[str, list[KeyBalance]] = {code: [] for code in codes}
        if jobs:
            with ThreadPoolExecutor(max_workers=min(len(jobs), 8)) as pool:
                answers = list(pool.map(self._ask, jobs))
            for (code, slot, _), answer in zip(jobs, answers, strict=True):
                check_ = KeyBalance(slot, answer)
                found[code].append(check_)
                log.info("vendor_key_balance", vendor=code, slot=slot, state=check_.state)
        self._checks = {**self._checks, **found}

    def key_checks(self, *, refresh: bool = False) -> dict[str, list[KeyBalance]]:
        """Each vendor's keys with what each says is left. The calls are free; the answers are
        kept for ten minutes, so opening the console does not ask every time."""
        with self._balance_lock:
            if not self._base.vendor_balance_checks:
                return {}
            fresh = self._balances_at is not None and self._now() - self._balances_at < BALANCE_TTL
            if refresh or not fresh:
                self._refresh(set(HAS_BALANCE))
                self._balances_at = self._now()
            return dict(self._checks)

    def balances(self, *, refresh: bool = False) -> dict[str, Balance | None]:
        """What each vendor with a balance call says is left in all its working keys together
        (``None``: nothing readable)."""
        out: dict[str, Balance | None] = {}
        for code, checks in self.key_checks(refresh=refresh).items():
            seen = [c.found for c in checks if c.found is not None and not c.found.refused]
            ok = [b for b in seen if not b.empty]
            if ok:
                out[code] = Balance(sum(b.remaining for b in ok), ok[0].unit, ok[0].note)
            else:
                out[code] = seen[0] if seen else None
        return out

    def _key_changed(self, vendor: str) -> None:
        """A key was added or replaced: forget what we knew, and let a vendor that was paused
        for lack of credit back in at once if the new key has some."""
        self._balances_at = None
        clear_aside(vendor)  # the pool tries every key again
        self._release_waits()
        with self._platform() as p:
            current, _ = p.settings.get()
        if vendor in current.paused_for_credit and vendor in HAS_BALANCE:
            self.handle_credit(only={vendor})

    def _release_waits(self) -> None:
        """Leads that wait on a vendor's limit are tried again at once (the worker reads this)."""
        with self._platform() as p:
            current, version = p.settings.get()
            p.settings.save(
                replace(current, vendors_released_at=self._now().isoformat()),
                expected_version=version,
            )
            p.commit()

    def handle_credit(self, *, only: set[str] | None = None) -> tuple[list[str], list[str]]:
        """Pause finders whose accounts ran out of credit, and resume the ones that have credit
        again. Returns (paused, resumed). Run from the worker.

        A vendor may have several keys. It is out of credit only when every live key is empty
        or refused; when no key's balance can be read, when the vendor refused a call for lack
        of credit in the last hour and no key shows credit. It is resumed as soon as any key
        shows credit. Only finders: pausing the verifier would stop every lead. A vendor staff
        paused by hand is never resumed here.
        """
        with self._balance_lock:
            self._refresh(set(only) if only is not None else set(HAS_BALANCE))
            self._balances_at = self._now()
            checks = dict(self._checks)
        balances = self.balances()
        with self._platform() as p:
            current, _ = p.settings.get()
            refused = p.figures.key_failures(self._now() - timedelta(hours=1), "BudgetExceeded")
        paused: list[str] = []
        for vendor in VENDORS:
            if vendor.role != "finder" or vendor.code in current.paused_vendors:
                continue
            if only is not None and vendor.code not in only:
                continue
            keys = checks.get(vendor.code, [])
            if not keys:
                continue  # no key at all
            states = {k.state for k in keys}
            if "ok" in states:
                empty = False
            elif "unknown" in states:
                empty = refused.get(vendor.code, 0) > 0
            else:
                empty = True  # every key is empty or refused
            if empty:
                paused.append(vendor.code)
        resumed = [
            code
            for code in sorted(current.paused_for_credit)
            if (only is None or code in only) and any(k.state == "ok" for k in checks.get(code, []))
        ]
        if not paused and not resumed:
            return [], []
        with self._platform() as p:
            current, version = p.settings.get()
            p.settings.save(
                replace(
                    current,
                    paused_vendors=(current.paused_vendors | set(paused)) - set(resumed),
                    paused_for_credit=(current.paused_for_credit | set(paused)) - set(resumed),
                ),
                expected_version=version,
            )
            for action, codes in (("paused_for_credit", paused), ("resumed_with_credit", resumed)):
                for code in codes:
                    seen = balances.get(code)
                    p.audit.record(
                        f"vendor_{action}", actor_user_id=None, target_type="vendor",
                        target_id=code,
                        data={
                            "balance": seen.label() if seen and not seen.refused else None,
                            "keys": {str(k.slot): k.state for k in checks.get(code, [])},
                        },
                    )  # fmt: skip
            p.commit()
        log.warning("vendors_credit_handled", paused=paused, resumed=resumed)
        return paused, resumed

    def statuses(self) -> list[VendorStatus]:
        balances = self.balances()
        checks = self.key_checks()
        with self._platform() as p:
            settings, _ = p.settings.get()
            stored = p.vendor_keys.summaries()
            spent = self._spend(p)
            cost = self._spend(p, dollars=True)
            refused = self._refusals(p)
        out: list[VendorStatus] = []
        for vendor in VENDORS:
            live = stored.get(vendor.code, [])
            found = live[0] if live else None
            env = getattr(self._base, vendor.setting).get_secret_value()
            if found:
                key, source, version = mask(found.last4), "database", found.version
            elif env:
                key, source, version = mask(env[-4:]), "environment", 0
            else:
                key, source, version = mask(""), "none", 0
            seen = balances.get(vendor.code)
            out.append(
                VendorStatus(
                    vendor.code, vendor.name, vendor.role, key, source, version,
                    found.set_at if found else None, found.set_by if found else None,
                    vendor.code in settings.paused_vendors,
                    spent.get(vendor.code, 0), cost.get(vendor.code, 0),
                    settings.vendor_caps.get(vendor.code),
                    refused.get(vendor.code, 0), can_test(vendor.code),
                    [
                        KeyView(k.slot, mask(k.last4), k.version, k.set_at, k.set_by,
                                *_key_state(checks.get(vendor.code, []), k.slot))
                        for k in live
                    ],
                    seen.remaining if seen else None,
                    seen.unit if seen else "",
                    seen.note if seen else "",
                    vendor.code in settings.paused_for_credit,
                    note=vendor.note,
                )
            )  # fmt: skip
        return out

    def free_services(self) -> list[tuple[str, int, int]]:
        """``(name, calls, failed calls)`` in the last day for each free service (no key to
        manage, no charge): so staff can see that GitHub or the job boards are failing."""
        with self._platform() as p:
            found = p.figures.free_service_calls(self._now() - timedelta(days=1))
        return [(name, *found.get(name, (0, 0))) for name in FREE_SERVICES]

    def set_cap(self, vendor: str, cap_credits: int | None, *, by: str | None) -> None:
        """A monthly cap for a vendor in AI credits; ``None`` removes it. See ``enforce_caps``."""
        _known(vendor)
        if cap_credits is not None and cap_credits < 0:
            raise InvalidInput("a cap cannot be negative")
        with self._platform() as p:
            current, version = p.settings.get()
            caps = {k: v for k, v in current.vendor_caps.items() if k != vendor}
            if cap_credits is not None:
                caps[vendor] = cap_credits
            p.settings.save(replace(current, vendor_caps=caps), expected_version=version)
            p.audit.record(
                "vendor_cap_set", actor_user_id=by, target_type="vendor", target_id=vendor,
                data={"cap_credits": cap_credits},
            )  # fmt: skip
            p.commit()
        if cap_credits is None or cap_credits > 0:
            self._release_waits()

    def enforce_caps(self) -> list[str]:
        """Pause every vendor whose calls used its monthly cap of AI credits. Returns the ones
        paused now; a person resumes them (after raising the cap, or next month). Run from the
        worker."""
        paused: list[str] = []
        with self._platform() as p:
            current, version = p.settings.get()
            spent = self._spend(p)
            over = [
                code
                for code, cap in current.vendor_caps.items()
                if spent.get(code, 0) >= milli(cap) and code not in current.paused_vendors
            ]
            if not over:
                return []
            p.settings.save(
                replace(current, paused_vendors=current.paused_vendors | frozenset(over)),
                expected_version=version,
            )
            for code in over:
                p.audit.record(
                    "vendor_paused_by_cap", actor_user_id=None, target_type="vendor",
                    target_id=code, data={"credits": as_credits(spent.get(code, 0))},
                )  # fmt: skip
                paused.append(code)
            p.commit()
        log.warning("vendors_paused_by_cap", vendors=paused)
        return paused

    def _refusals(self, p: PlatformUnitOfWork) -> dict[str, int]:
        """Calls refused for a bad key in the last day, per vendor (the model's ledger name is
        its provider preset, so it is whatever no other vendor claims)."""
        found = p.figures.key_failures(self._now() - timedelta(days=1))
        out = {code: n for code, n in found.items() if code in BY_CODE}
        out["llm"] = sum(
            n for name, n in found.items() if name not in BY_CODE and name not in FREE_SERVICES
        )
        return out

    def test_key(
        self,
        vendor: str,
        *,
        by: str | None,
        slot: int = 1,
        client: httpx.Client | None = None,
    ) -> KeyCheck:
        """One small real call with the slot's key as stored (even if the vendor is paused).
        Slot 1 with nothing stored tests the environment's key."""
        _known(vendor)
        with self._platform() as p:
            platform_settings, _ = p.settings.get()
            stored = next(
                (
                    p.vendor_keys.reveal(vendor, slot)
                    for k in p.vendor_keys.summaries().get(vendor, [])
                    if k.slot == slot
                ),
                None,
            )
        if stored is None and slot != 1:
            raise InvalidInput(f"{vendor} has no key in slot {slot}")
        update: dict[str, Any] = dict(platform_settings.llm)
        if stored is not None:
            update[BY_CODE[vendor].setting] = SecretStr(stored)
        result = check_key(vendor, self._base.model_copy(update=update), client)
        with self._platform() as p:
            p.audit.record(
                "vendor_key_tested", actor_user_id=by, target_type="vendor", target_id=vendor,
                data={"ok": result.ok, "slot": slot},
            )  # fmt: skip
            p.commit()
        clear_aside(vendor)  # a tested key is tried again, here
        if result.ok:
            self._release_waits()  # and by the worker, with the leads that waited on a vendor
        return result

    def _spend(self, p: PlatformUnitOfWork, *, dollars: bool = False) -> dict[str, int]:
        """This month's AI credits (thousandths) per vendor, or with ``dollars`` what the calls
        cost the platform (micro-USD). The language model's ledger name is its provider preset,
        so it is whatever no other vendor claims."""
        now = self._now()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        sums = p.figures.cost_by_provider if dollars else p.figures.spend_by_provider
        ledger = sums(start, start + timedelta(days=32))
        spent = {code: total for code, total in ledger.items() if code in BY_CODE}
        spent["llm"] = sum(
            t for name, t in ledger.items() if name not in BY_CODE and name not in FREE_SERVICES
        )
        return spent

    def llm_settings(self) -> dict[str, Any]:
        """The LLM settings as they are now: the environment's, with the database's on top."""
        with self._platform() as p:
            overrides, _ = p.settings.get()
        return {name: getattr(self._base, name) for name in LLM_FIELDS} | overrides.llm

    def replace_key(self, vendor: str, key: str, *, by: str | None, slot: int = 1) -> int:
        """Set the key in ``slot`` (1 or more); a vendor with several keys uses one at a time
        for each call."""
        _known(vendor)
        key = key.strip()
        if len(key) < 8:
            raise InvalidInput("that does not look like an API key")
        with self._platform() as p:
            version = p.vendor_keys.put(vendor, key, by=by, slot=slot)
            p.audit.record(
                "vendor_key_replaced", actor_user_id=by, target_type="vendor", target_id=vendor,
                data={"version": version, "slot": slot},
            )  # fmt: skip
            p.commit()
        log.info("vendor_key_replaced", vendor=vendor, version=version, slot=slot)
        self._key_changed(vendor)
        return version

    def add_keys(self, vendor: str, keys: list[str], *, by: str | None) -> AddedKeys:
        """Add every key, each in a new slot; there is no limit on how many a vendor has. Blank
        lines are ignored, and a key given twice or already live is added once."""
        _known(vendor)
        wanted = list(dict.fromkeys(k.strip() for k in keys if k.strip()))
        if not wanted:
            raise InvalidInput("paste at least one key")
        if len(wanted) > MAX_KEYS_PER_ADD:
            raise InvalidInput(f"add at most {MAX_KEYS_PER_ADD} keys at a time")
        short = [n for n, k in enumerate(wanted, start=1) if len(k) < 8]
        if short:
            raise InvalidInput(f"key {short[0]} does not look like an API key")
        with self._platform() as p:
            slots = p.vendor_keys.add(vendor, wanted, by=by)
            if slots:
                p.audit.record(
                    "vendor_keys_added", actor_user_id=by, target_type="vendor",
                    target_id=vendor, data={"slots": slots},
                )  # fmt: skip
            p.commit()
        log.info("vendor_keys_added", vendor=vendor, added=len(slots))
        if slots:
            self._key_changed(vendor)
        return AddedKeys(added=len(slots), already_there=len(wanted) - len(slots))

    def remove_key(self, vendor: str, slot: int, *, by: str | None) -> None:
        """Stop using the slot's key. It is retired, so it can be rolled back for 30 days."""
        _known(vendor)
        with self._platform() as p:
            p.vendor_keys.remove(vendor, slot)
            p.audit.record(
                "vendor_key_removed", actor_user_id=by, target_type="vendor", target_id=vendor,
                data={"slot": slot},
            )  # fmt: skip
            p.commit()
        log.info("vendor_key_removed", vendor=vendor, slot=slot)

    def restore_retired(self, *, by: str | None = None) -> dict[str, list[int]]:
        """Every old key still stored (replaced or removed) live again in a slot of its own, so
        nothing a person added is lost; one equal to a live key is skipped. Language model keys
        are not touched: a model has one key. Returns the slots filled, by vendor."""
        with self._platform() as p:
            restored = p.vendor_keys.restore_retired({v.code for v in VENDORS})
            for vendor, slots in restored.items():
                p.audit.record(
                    "vendor_keys_restored", actor_user_id=by, target_type="vendor",
                    target_id=vendor, data={"slots": slots},
                )  # fmt: skip
            p.commit()
        for vendor, slots in restored.items():
            log.info("vendor_keys_restored", vendor=vendor, slots=slots)
            self._key_changed(vendor)
        return restored

    def reveal(self, vendor: str, *, by: str | None, slot: int = 1) -> str:
        """The key in full. Written to the audit log every time."""
        _known(vendor)
        with self._platform() as p:
            key = p.vendor_keys.reveal(vendor, slot)
            p.audit.record(
                "vendor_key_revealed", actor_user_id=by, target_type="vendor", target_id=vendor,
                data={"slot": slot},
            )  # fmt: skip
            p.commit()
        return key

    def pause(self, vendor: str, paused: bool, *, by: str | None) -> None:
        _known(vendor)
        with self._platform() as p:
            current, version = p.settings.get()
            names = set(current.paused_vendors)
            names.add(vendor) if paused else names.discard(vendor)
            # A person's choice replaces the automatic one either way.
            p.settings.save(
                replace(
                    current,
                    paused_vendors=frozenset(names),
                    paused_for_credit=current.paused_for_credit - {vendor},
                ),
                expected_version=version,
            )
            p.audit.record(
                "vendor_paused" if paused else "vendor_resumed", actor_user_id=by,
                target_type="vendor", target_id=vendor,
            )  # fmt: skip
            p.commit()

    def update_llm(self, changes: dict[str, Any], *, by: str | None) -> None:
        unknown = set(changes) - set(LLM_FIELDS)
        if unknown:
            raise InvalidInput(f"cannot change {sorted(unknown)}")
        for name, value in changes.items():
            kind = LLM_FIELDS[name]
            if not isinstance(value, kind) and not (kind is float and isinstance(value, int)):
                raise InvalidInput(f"{name} must be a {kind.__name__}")
        with self._platform() as p:
            current, version = p.settings.get()
            p.settings.save(
                replace(current, llm={**current.llm, **changes}), expected_version=version
            )
            p.audit.record(
                "llm_settings_changed", actor_user_id=by, target_type="vendor", target_id="llm",
                data=changes,
            )  # fmt: skip
            p.commit()

    def llm_charges(self) -> dict[str, tuple[float, float]]:
        """What each model's calls use, in AI credits per million input and output tokens."""
        with self._platform() as p:
            current, _ = p.settings.get()
        return dict(current.llm_charges)

    def set_llm_charges(self, charges: dict[str, tuple[float, float]], *, by: str | None) -> None:
        """Legacy (ADR 0045): replace the charges in AI credits. Nothing bills from them; what
        a model costs us is its catalog price in dollars (ADR 0065)."""
        clean: dict[str, tuple[float, float]] = {}
        for model, (per_in, per_out) in charges.items():
            name = model.strip()
            if not name:
                raise InvalidInput("each charge needs a model name")
            if per_in < 0 or per_out < 0:
                raise InvalidInput("a charge cannot be negative")
            clean[name] = (float(per_in), float(per_out))
        with self._platform() as p:
            current, version = p.settings.get()
            p.settings.save(replace(current, llm_charges=clean), expected_version=version)
            p.audit.record(
                "llm_charges_changed", actor_user_id=by, target_type="vendor", target_id="llm",
                data={model: list(rate) for model, rate in clean.items()},
            )  # fmt: skip
            p.commit()

    # ------------------------------------------------------------------ models

    def models(self) -> tuple[PlatformSettings, dict[str, str]]:
        """The settings (catalog, default, writer) and each model's key, masked."""
        with self._platform() as p:
            current, _ = p.settings.get()
            stored = p.vendor_keys.summaries()
        keys = {
            code: mask(stored[m.key_name][0].last4) if stored.get(m.key_name) else ""
            for code, m in current.models.items()
        }
        return current, keys

    def save_model(
        self, model: LlmModel, *, api_key: str | None, by: str | None, key_from: str | None = None
    ) -> None:
        """Add a model or change one. ``api_key`` None keeps the stored key; "" removes it.
        ``key_from`` makes a copy: a new model that uses that model's stored key, read here so it
        never goes to the browser."""
        _check_model(model)
        copied = self._copied_key(model, key_from) if key_from and api_key is None else None
        if copied:
            api_key = copied
        self._probe(model, api_key)
        with self._platform() as p:
            current, version = p.settings.get()
            has_key = bool(p.vendor_keys.summaries().get(model.key_name))
            if api_key:  # a model with no key of its own uses the Language model vendor's key
                if len(api_key.strip()) < 8:
                    raise InvalidInput("that does not look like an API key")
                p.vendor_keys.put(model.key_name, api_key.strip(), by=by)
                has_key = True
            elif api_key == "" and has_key:
                p.vendor_keys.remove(model.key_name, 1)
                has_key = False
            models = {**current.models, model.code: model}
            p.settings.save(replace(current, models=models), expected_version=version)
            p.audit.record(
                "model_saved", actor_user_id=by, target_type="model", target_id=model.code,
                data={"provider": model.provider, "model": model.model,
                      "base_url": model.base_url, "key_changed": api_key is not None,
                      "key_copied_from": key_from if copied else None},
            )  # fmt: skip
            p.commit()

    def _copied_key(self, model: LlmModel, source: str) -> str | None:
        """The stored key of model ``source``, for a copy of it; None when it has none of its own
        (the copy then uses the shared key too, as the original does)."""
        with self._platform() as p:
            current, _ = p.settings.get()
            keys = p.vendor_keys.current()
        original = current.models.get(source)
        if original is None:
            raise InvalidInput(f"there is no model {source!r} to copy")
        if model.code in current.models:
            raise InvalidInput(f"a model with the code {model.code!r} already exists")
        if (original.provider, original.base_url) != (model.provider, model.base_url):
            raise InvalidInput(
                "a copy uses the original's key only with the same provider and base URL; "
                "type its own key instead"
            )
        found = keys.get(original.key_name)
        return found[0] if found else None

    def _probe(self, model: LlmModel, api_key: str | None) -> None:
        """One tiny real call with the settings about to be saved: a provider that refuses one of
        them (a 400 naming it) refuses the save. Any other failure (no key, a 401, the network)
        does not block it: Test says what is wrong with the key or connection."""
        with self._platform() as p:
            current, _ = p.settings.get()
            keys = dict(p.vendor_keys.current())
        if api_key:
            keys[model.key_name] = [api_key.strip()]
        elif api_key == "":
            keys.pop(model.key_name, None)
        trial = replace(
            current, models={**current.models, model.code: model},
            default_model=model.code, writer_model="", extract_model="", draft_model="",
            screening_model="", planning_model="", brief_model="",
        )  # fmt: skip
        update: dict[str, Any] = {**current.llm, **_model_update(trial, keys, {})}
        if "llm" in keys and "llm_api_key" not in update:
            update["llm_api_key"] = SecretStr(keys["llm"][0])
        try:
            llm = build_llm(self._base.model_copy(update=update), self.llm_client)
            if isinstance(llm, OpenAiCompatibleLlm):
                llm.drop_refused_temperature = False
            llm.complete("Reply with the single word OK.", "ping")
        except ProviderError as error:
            if error.status_code == 400:
                raise InvalidInput(refused_setting(error.body)) from None
            log.info("model_probe_inconclusive", model=model.code, status=error.status_code)

    def remove_model(self, code: str, *, by: str | None) -> None:
        with self._platform() as p:
            current, version = p.settings.get()
            if code not in current.models:
                raise InvalidInput(f"there is no model {code!r}")
            if code in (
                current.default_model,
                current.writer_model,
                current.extract_model,
                current.draft_model,
                current.screening_model,
                current.planning_model,
                current.brief_model,
            ):
                raise InvalidInput(
                    "choose another default (writer, extraction) model before removing it"
                )
            if p.vendor_keys.summaries().get(f"model:{code}"):
                p.vendor_keys.remove(f"model:{code}", 1)
            models = {k: v for k, v in current.models.items() if k != code}
            p.settings.save(replace(current, models=models), expected_version=version)
            p.audit.record(
                "model_removed", actor_user_id=by, target_type="model", target_id=code
            )  # fmt: skip
            p.commit()

    def choose_models(
        self,
        default: str,
        writer: str,
        extractor: str = "",
        drafter: str = "",
        *,
        screening: str = "",
        planning: str = "",
        brief: str = "",
        by: str | None,
    ) -> None:
        """The model every call uses, the one that writes emails and the one that reads sites,
        news and people in research ("": the default). An empty default goes back to the LLM_*
        settings."""
        with self._platform() as p:
            current, version = p.settings.get()
            slots = (
                ("writer", writer), ("extraction", extractor), ("draft", drafter),
                ("screening", screening), ("planning", planning), ("brief", brief),
            )  # fmt: skip
            for code in (default, *(c for _, c in slots)):
                if code and code not in current.models:
                    raise InvalidInput(f"there is no model {code!r}")
            if any(c for _, c in slots) and not default:
                raise InvalidInput("choose a default model before any other model")
            chosen = current.models.get(default)
            if chosen is not None:
                self._check_key(chosen, current, p.vendor_keys.summaries())
            for role, code in slots:
                if code and default:
                    one, two = current.models[default], current.models[code]
                    if (one.provider, one.base_url) != (two.provider, two.base_url):
                        raise InvalidInput(
                            f"the {role} model must use the same provider and address "
                            "as the default"
                        )
            p.settings.save(
                replace(
                    current,
                    default_model=default,
                    writer_model=writer,
                    extract_model=extractor,
                    draft_model=drafter,
                    screening_model=screening,
                    planning_model=planning,
                    brief_model=brief,
                ),
                expected_version=version,
            )
            p.audit.record(
                "models_chosen", actor_user_id=by, target_type="model", target_id=default or None,
                data={
                    "default": default, "writer": writer,
                    "extraction": extractor, "draft": drafter,
                    "screening": screening, "planning": planning, "brief": brief,
                },
            )  # fmt: skip
            p.commit()

    def test_model(
        self, code: str, *, by: str | None, client: httpx.Client | None = None
    ) -> KeyCheck:
        """One tiny real call to the model, with its own settings and key."""
        with self._platform() as p:
            current, _ = p.settings.get()
            if code not in current.models:
                raise InvalidInput(f"there is no model {code!r}")
            keys = p.vendor_keys.current()
            self._check_key(current.models[code], current, p.vendor_keys.summaries())
        trial = replace(
            current,
            default_model=code,
            writer_model="",
            extract_model="",
            draft_model="",
            screening_model="",
            planning_model="",
            brief_model="",
        )
        update: dict[str, Any] = {**current.llm, **_model_update(trial, keys, {})}
        if "llm" in keys and "llm_api_key" not in update:
            update["llm_api_key"] = SecretStr(keys["llm"][0])
        result = check_key("llm", self._base.model_copy(update=update), client)
        with self._platform() as p:
            p.audit.record(
                "model_tested", actor_user_id=by, target_type="model", target_id=code,
                data={"ok": result.ok},
            )  # fmt: skip
            p.commit()
        return result

    def _check_key(
        self, model: LlmModel, current: PlatformSettings, stored: dict[str, Any]
    ) -> None:
        """A model without its own key may only borrow a key meant for its provider: the shared
        Language model key belongs to the environment's provider (sending it to another one is a
        401), and the provider's own variable (ANTHROPIC_API_KEY, for example) also counts."""
        if not PRESETS[model.provider].needs_key or stored.get(model.key_name):
            return
        own = _PROVIDER_KEY.get(model.provider)
        if own and getattr(self._base, own).get_secret_value():
            return
        shared = str(current.llm.get("llm_provider") or self._base.llm_provider)
        if model.provider == shared and self._fallback_key():
            return
        raise InvalidInput(
            f"{model.label} has no API key of its own, and the shared key is for {shared}: "
            "edit the model and add its key"
        )

    def _fallback_key(self) -> bool:
        """Whether a model without its own key can use the Language model vendor's key."""
        with self._platform() as p:
            stored = p.vendor_keys.summaries()
        return bool(stored.get("llm")) or bool(self._base.llm_api_key.get_secret_value())

    def import_env(self, *, by: str | None = None) -> list[str]:
        """Copy the environment's keys into the database, once. A vendor that already has a key
        there is left alone. Returns the vendors copied."""
        copied: list[str] = []
        with self._platform() as p:
            stored = p.vendor_keys.summaries()
            for vendor in VENDORS:
                key = getattr(self._base, vendor.setting).get_secret_value()
                if key and vendor.code not in stored:
                    p.vendor_keys.put(vendor.code, key, by=by)
                    copied.append(vendor.code)
            if copied:
                p.audit.record("vendor_keys_imported", actor_user_id=by, data={"vendors": copied})
            p.commit()
        return copied


class LiveProviders[T]:
    """The vendor adapters, rebuilt whenever a key or a model setting changed. ``get`` is cheap
    when nothing did: it compares a version stamp."""

    def __init__(self, service: VendorService, build: Callable[[Settings], T]) -> None:
        self._service = service
        self._build = build
        self._lock = threading.Lock()
        self._stamp: Stamp | None = None
        self._providers: T | None = None

    def get(self) -> T:
        stamp = self._service.stamp()
        with self._lock:
            providers = self._providers
            if stamp != self._stamp or providers is None:
                settings, stamp = self._service.effective_settings()
                providers = self._providers = self._build(settings)
                self._stamp = stamp
                log.info("vendors_reloaded")
            return providers


def _known(vendor: str) -> None:
    if vendor not in BY_CODE:
        raise InvalidInput(f"unknown vendor {vendor!r}")


# Where each provider's own key lives in the settings (``providers/registry.py::_llm``).
_PROVIDER_KEY = {
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "gemini": "gemini_api_key",
    "github_copilot": "copilot_api_key",
}


def _model_update(
    settings: PlatformSettings, keys: dict[str, list[str]], pools: dict[str, list[SecretStr]]
) -> dict[str, Any]:
    """The LLM_* settings the chosen default (and writer) model stands for. Empty when no model
    is chosen. A model with its own key replaces the Language model vendor's key and pool."""
    chosen = settings.models.get(settings.default_model)
    if chosen is None:
        return {}
    writer = settings.models.get(settings.writer_model)
    extractor = settings.models.get(settings.extract_model)
    drafter = settings.models.get(settings.draft_model)
    slots = {
        name: found
        for name, code in (
            ("screening", settings.screening_model),
            ("planning", settings.planning_model),
            ("brief", settings.brief_model),
        )
        if (found := settings.models.get(code)) is not None
    }
    update: dict[str, Any] = {
        "llm_provider": chosen.provider,
        "llm_model": chosen.model,
        "llm_base_url": chosen.base_url,
        "llm_temperature": chosen.temperature,
        "llm_max_tokens": chosen.max_tokens,
        "llm_reasoning_effort": chosen.reasoning_effort,
        "llm_copy_model": writer.model if writer else "",
        "llm_extract_model": extractor.model if extractor else "",
        "llm_draft_model": drafter.model if drafter else "",
        "llm_screening_model": slots["screening"].model if "screening" in slots else "",
        "llm_planning_model": slots["planning"].model if "planning" in slots else "",
        "llm_brief_model": slots["brief"].model if "brief" in slots else "",
        # What each of these slots' own entries say; the writer and extraction slots keep the
        # default's settings, as they always have.
        "llm_slots": {
            name: {
                "model": m.model,
                "temperature": m.temperature,
                "max_tokens": m.max_tokens,
                "reasoning_effort": m.reasoning_effort,
            }
            for name, m in (("draft", drafter), *slots.items())
            if m is not None
        },
    }
    own = keys.get(chosen.key_name)
    if own and "llm" not in settings.paused_vendors:
        key = SecretStr(own[0])
        update["llm_api_key"] = key
        if chosen.provider in _PROVIDER_KEY:
            update[_PROVIDER_KEY[chosen.provider]] = key
        pools.pop("llm", None)
    return update


# What a provider names in a refusal, and what the staff member should change.
_REFUSED = (
    ("temperature", "This model does not take a temperature: leave Temperature empty."),
    ("reasoning", "This model does not take a reasoning effort: set Reasoning effort to None."),
    ("max_tokens", "This model does not take that many tokens: lower Max tokens."),
    ("max_completion_tokens", "This model does not take that many tokens: lower Max tokens."),
)


def refused_setting(body: str) -> str:
    """The plain message for a provider's 400, naming our field when the refusal names one."""
    lowered = body.lower()
    for name, message in _REFUSED:
        if name in lowered:
            return message
    try:
        said = json.loads(body)
        error = said.get("error", said) if isinstance(said, dict) else said
        text = error.get("message") if isinstance(error, dict) else None
    except ValueError:
        text = None
    short = " ".join(str(text or body).split())[:200] or "no reason given"
    return f"The provider refused these settings: {short}"


def _check_model(model: LlmModel) -> None:
    code = model.code.strip()
    if not code or not code.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise InvalidInput("a model code is letters, digits, '.', '-' and '_'")
    if code == "default":
        raise InvalidInput("'default' cannot be a model code")
    if model.provider not in LLM_PROVIDERS:
        raise InvalidInput(f"the provider must be one of {', '.join(LLM_PROVIDERS)}")
    if not model.model.strip():
        raise InvalidInput("say the provider's name for the model")
    if model.provider == "openai_compatible" and not model.base_url.strip():
        raise InvalidInput("an OpenAI-compatible model needs its base URL")
    if model.base_url and not model.base_url.startswith(("https://", "http://")):
        raise InvalidInput("the base URL must start with https:// (or http:// for a local one)")
    if model.reasoning_effort not in REASONING_EFFORTS:
        raise InvalidInput("reasoning effort is low, medium, high or none")
    if model.temperature is not None and not 0 <= model.temperature <= 2:
        raise InvalidInput("temperature is between 0 and 2")
    if not 16 <= model.max_tokens <= 200_000:
        raise InvalidInput("max tokens is between 16 and 200,000")
    if model.input_micro_usd < 0 or model.output_micro_usd < 0:
        raise InvalidInput("a price cannot be negative")
