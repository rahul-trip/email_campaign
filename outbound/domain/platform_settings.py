"""The platform's own settings (Phase 6d): the plan catalog and the switches only platform
admins touch. Kept as one JSON document; reading is tolerant (unknown keys are ignored, missing
ones take their defaults) so a newer or older version of the code can share a database."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from outbound.domain.credits import DEFAULT_CREDIT_VALUE_MICRO_USD
from outbound.domain.entitlements import DEFAULT_PLANS, FREE, UNLIMITED, Plan
from outbound.domain.vendors import LLM_FIELDS

DEFAULTS_BY_CODE = {p.code: p for p in DEFAULT_PLANS}

# The kinds of model endpoint the engine can call (``providers/adapters/llm.py::PRESETS``).
LLM_PROVIDERS = ("openai_compatible", "openai", "anthropic", "gemini", "ollama", "github_copilot")
REASONING_EFFORTS = ("", "low", "medium", "high")


@dataclass(frozen=True)
class LlmModel:
    """A model staff added in the console: everything needed to call it, and what its calls cost
    us in dollars (ADR 0065). Its API key is stored apart, encrypted, as the vendor key
    ``model:<code>``."""

    code: str  # short and fixed, e.g. "deepseek-v3"
    label: str
    provider: str  # one of LLM_PROVIDERS
    model: str  # the provider's own model name
    base_url: str = ""  # required for openai_compatible; else the provider's own address
    temperature: float | None = 0.7  # None: the model takes none, so none is sent
    max_tokens: int = 4_000
    reasoning_effort: str = ""  # one of REASONING_EFFORTS; "" sends none
    input_micro_usd: int = 0  # what a million input tokens cost us, in micro-USD
    output_micro_usd: int = 0  # what a million output tokens cost us, in micro-USD

    @property
    def key_name(self) -> str:
        return f"model:{self.code}"


@dataclass(frozen=True)
class PlatformSettings:
    plans: dict[str, Plan] = field(default_factory=lambda: dict(DEFAULTS_BY_CODE))
    default_plan: str = FREE.code
    # How much vendor and model cost one AI credit stands for (``domain.credits``). Superadmins
    # only; changing it applies to calls made from then on.
    credit_value_micro_usd: int = DEFAULT_CREDIT_VALUE_MICRO_USD
    kill_runs: bool = False  # nothing runs for anyone
    kill_drafts: bool = False  # nothing is saved to a mailbox for anyone
    superadmin_enabled: bool = True  # alpha only
    # Country rules for every workspace without a choice of its own (``workspaces.country_rules``).
    # Off by default: no lead is held or blocked by its country (ADR 0044).
    country_rules_enabled: bool = False
    announcement: str = ""  # shown in every workspace
    paused_vendors: frozenset[str] = frozenset()  # their keys are ignored until resumed
    # Finders paused because their account ran out of credit (a subset of ``paused_vendors``):
    # the worker resumes them by itself once the vendor's balance shows credit again.
    paused_for_credit: frozenset[str] = frozenset()
    llm: dict[str, Any] = field(default_factory=dict)  # overrides of the LLM_* settings
    vendor_caps: dict[str, int] = field(default_factory=dict)  # AI credits a month, per vendor
    # Legacy (ADR 0045): a charge per model in AI credits. Nothing bills from it and nothing new
    # reads it; what a model costs is ``LlmModel.input_micro_usd``/``output_micro_usd``.
    llm_charges: dict[str, tuple[float, float]] = field(default_factory=dict)
    # Models staff added; the default is used for every model call, the writer (if set) for
    # writing emails. Empty: the LLM_* settings (and ``llm``) apply, as before.
    models: dict[str, LlmModel] = field(default_factory=dict)
    default_model: str = ""
    writer_model: str = ""
    draft_model: str = ""  # drafts the setup profile; "": the default model
    extract_model: str = ""  # reads sites, news and people in research; "": the default model
    # Smaller, faster models for simple, high-volume steps; "": the default model. Each applies
    # its own entry's temperature, max tokens and reasoning effort (like ``draft_model``).
    screening_model: str = ""  # judges candidate companies against the brief
    planning_model: str = ""  # writes discovery's search queries
    brief_model: str = ""  # drafts a campaign's brief
    # When a key was last added or replaced, or a vendor cap changed (ISO time): leads that wait
    # on a vendor's limit and failed before then are tried again at once.
    vendors_released_at: str = ""

    def charge(self, model_name: str) -> tuple[float, float] | None:
        """Legacy: a model's charge in AI credits. Only ``llm_charges`` is read; it is no longer
        set from the model catalog (ADR 0065)."""
        return self.llm_charges.get(model_name)

    def llm_prices(self) -> dict[str, tuple[int, int]]:
        """What each catalog model costs us: provider model name -> (micro-USD per million input
        tokens, per million output tokens). Models without a price are left out."""
        return {
            m.model: (m.input_micro_usd, m.output_micro_usd)
            for m in self.models.values()
            if m.input_micro_usd or m.output_micro_usd
        }

    def plan(self, code: str) -> Plan:
        """The plan with this code; the default plan if it was removed from the catalog."""
        if code == UNLIMITED.code:
            return UNLIMITED
        return self.plans.get(code) or self.plans.get(self.default_plan) or FREE


def plan_to_json(plan: Plan) -> dict[str, Any]:
    return {
        "code": plan.code,
        "name": plan.name,
        "monthly_credits": plan.monthly_credits,
        "seats": plan.seats,
        "mailboxes": plan.mailboxes,
        "active_campaigns": plan.active_campaigns,
        "max_leads_per_run": plan.max_leads_per_run,
        "max_prospect_budget_credits": plan.max_prospect_budget_credits,
        "features": sorted(plan.features),
        "access_days": plan.access_days,
    }


def _credits(micro_usd: Any) -> int | None:
    """A dollar figure saved before credits (micro-USD) at the default rate, rounded up."""
    if micro_usd is None:
        return None
    return -(-int(micro_usd) // DEFAULT_CREDIT_VALUE_MICRO_USD)


def plan_from_json(data: dict[str, Any]) -> Plan:
    code = str(data["code"])
    base = DEFAULTS_BY_CODE.get(code, FREE)

    def number(key: str, default: int | None) -> int | None:
        return int(data[key]) if data.get(key) is not None else (None if key in data else default)

    budget = (
        number("max_prospect_budget_credits", base.max_prospect_budget_credits)
        if "max_prospect_budget_credits" in data or "max_prospect_budget_micro_usd" not in data
        else _credits(data["max_prospect_budget_micro_usd"])  # saved before credits
    )
    return Plan(
        code=code,
        name=str(data.get("name") or code),
        monthly_credits=number("monthly_credits", base.monthly_credits),
        seats=number("seats", base.seats),
        mailboxes=number("mailboxes", base.mailboxes),
        active_campaigns=number("active_campaigns", base.active_campaigns),
        max_leads_per_run=number("max_leads_per_run", base.max_leads_per_run),
        max_prospect_budget_credits=budget,
        features=frozenset(str(f) for f in data.get("features", base.features)),
        access_days=number("access_days", base.access_days),
    )


def to_json(settings: PlatformSettings) -> dict[str, Any]:
    return {
        "plans": [plan_to_json(p) for p in settings.plans.values()],
        "default_plan": settings.default_plan,
        "credit_value_micro_usd": settings.credit_value_micro_usd,
        "kill_runs": settings.kill_runs,
        "kill_drafts": settings.kill_drafts,
        "superadmin_enabled": settings.superadmin_enabled,
        "country_rules_enabled": settings.country_rules_enabled,
        "announcement": settings.announcement,
        "paused_vendors": sorted(settings.paused_vendors),
        "paused_for_credit": sorted(settings.paused_for_credit),
        "llm": settings.llm,
        "vendor_caps_credits": settings.vendor_caps,
        "llm_charges": {model: list(rate) for model, rate in settings.llm_charges.items()},
        "models": [asdict(m) for m in settings.models.values()],
        "default_model": settings.default_model,
        "writer_model": settings.writer_model,
        "extract_model": settings.extract_model,
        "draft_model": settings.draft_model,
        "screening_model": settings.screening_model,
        "planning_model": settings.planning_model,
        "brief_model": settings.brief_model,
        "vendors_released_at": settings.vendors_released_at,
    }


def from_json(data: dict[str, Any]) -> PlatformSettings:
    defaults = PlatformSettings()
    plans = {p.code: p for p in (plan_from_json(d) for d in data.get("plans", []) if "code" in d)}
    if "vendor_caps_credits" in data:
        caps = {str(k): int(v) for k, v in (data.get("vendor_caps_credits") or {}).items()}
    else:  # saved before credits, in micro-USD
        caps = {str(k): _credits(v) or 0 for k, v in (data.get("vendor_caps") or {}).items()}
    value = data.get("credit_value_micro_usd")
    return PlatformSettings(
        plans=plans or defaults.plans,
        default_plan=str(data.get("default_plan") or defaults.default_plan),
        credit_value_micro_usd=int(value) if value else defaults.credit_value_micro_usd,
        kill_runs=bool(data.get("kill_runs", False)),
        kill_drafts=bool(data.get("kill_drafts", False)),
        superadmin_enabled=bool(data.get("superadmin_enabled", True)),
        country_rules_enabled=bool(data.get("country_rules_enabled", False)),
        announcement=str(data.get("announcement") or ""),
        paused_vendors=frozenset(str(v) for v in data.get("paused_vendors", [])),
        paused_for_credit=frozenset(str(v) for v in data.get("paused_for_credit", [])),
        llm={str(k): v for k, v in (data.get("llm") or {}).items() if k in LLM_FIELDS},
        vendor_caps=caps,
        llm_charges={
            str(model): (float(rate[0]), float(rate[1]))
            for model, rate in (data.get("llm_charges") or {}).items()
            if isinstance(rate, list | tuple) and len(rate) == 2
        },
        models={
            m.code: m
            for m in (
                _model(d, int(value) if value else defaults.credit_value_micro_usd)
                for d in data.get("models") or []
            )
            if m
        },
        default_model=str(data.get("default_model") or ""),
        writer_model=str(data.get("writer_model") or ""),
        extract_model=str(data.get("extract_model") or ""),
        draft_model=str(data.get("draft_model") or ""),
        screening_model=str(data.get("screening_model") or ""),
        planning_model=str(data.get("planning_model") or ""),
        brief_model=str(data.get("brief_model") or ""),
        vendors_released_at=str(data.get("vendors_released_at") or ""),
    )


def _model(
    data: Any, credit_value_micro_usd: int = DEFAULT_CREDIT_VALUE_MICRO_USD
) -> LlmModel | None:
    """A saved model, or None if it cannot be read (an older or newer shape). A model saved
    before ADR 0065 priced its calls in credits per million tokens: that is read as dollars at
    the credit rate the settings carried (``input_credits x credit_value_micro_usd``)."""
    if not isinstance(data, dict) or not data.get("code") or not data.get("model"):
        return None
    known = set(LlmModel.__dataclass_fields__)
    fields = {k: v for k, v in data.items() if k in known}
    for new, old in (("input_micro_usd", "input_credits"), ("output_micro_usd", "output_credits")):
        if new not in fields and data.get(old):
            try:
                fields[new] = round(float(data[old]) * credit_value_micro_usd)
            except (TypeError, ValueError):
                return None
    try:
        return LlmModel(**fields)
    except TypeError:
        return None
