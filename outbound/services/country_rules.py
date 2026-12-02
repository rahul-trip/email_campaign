"""What platform staff do with the country rules (ADR 0044): the baseline for every workspace,
a rule for one workspace, making the rules mandatory, and what that does to leads in flight.

A workspace may only be stricter than the platform (``domain.policies.effective_policy``). Every
change is made through the platform unit of work with its audit row in the same transaction.
Reading a workspace's own rows and counting its leads goes through that workspace's own unit
of work (``outbound_app`` with its row-level-security key), so staff see counts and rules,
never a lead's content.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from outbound.db.errors import NotFound
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import CountryPolicy
from outbound.domain.enums import CompanyStatus, PolicyRule, Provenance
from outbound.domain.errors import InvalidInput
from outbound.domain.policies import (
    UNKNOWN_COUNTRY,
    PolicyOutcome,
    effective_policy,
    empty_provenance_problem,
)
from outbound.services.leads import LeadService
from outbound.services.settings import EffectiveRules, SettingsService
from outbound.stages.policy import policy_decision_for

# Leads the rules can still stop: a country matters from research on, and an approved email
# is checked once more at delivery.
IN_FLIGHT = (
    CompanyStatus.NEW,
    CompanyStatus.RESEARCHED,
    CompanyStatus.QUALIFIED,
    CompanyStatus.CONTACTS_FOUND,
    CompanyStatus.EMAIL_READY,
    CompanyStatus.COPY_READY,
    CompanyStatus.APPROVED,
)


@dataclass(frozen=True)
class BaselineView:
    rules: list[CountryPolicy]
    forced: bool
    version: int  # of the platform settings: send it back when changing the forced flag
    customers_with_own_rules: int  # workspaces staff gave a rule of their own


@dataclass(frozen=True)
class WorkspaceRulesView:
    workspace_id: str
    forced: bool | None  # staff's flag for this workspace (None: only the platform one)
    platform_forced: bool
    baseline: list[CountryPolicy]
    override: list[CountryPolicy]  # the platform's rules for this workspace
    effective: EffectiveRules  # what applies (merged), with the workspace's own rows


@dataclass(frozen=True)
class ImpactCountry:
    country_code: str
    leads: int  # in flight in that country
    would_hold: int  # that the rules would stop now
    approved: int  # of those, with an approved email waiting to be delivered
    would_cancel: int  # approved emails the rules would stop at delivery


@dataclass(frozen=True)
class Impact:
    workspace_id: str
    forced_preview: bool
    countries: list[ImpactCountry]

    @property
    def would_hold(self) -> int:
        return sum(c.would_hold for c in self.countries)

    @property
    def would_cancel(self) -> int:
        return sum(c.would_cancel for c in self.countries)


def check_rule(country_code: str, policy: CountryPolicy) -> str:
    """A platform rule's country code made plain, or an InvalidInput saying why not."""
    code = country_code.strip().upper()
    if len(code) != 2 or not code.isalpha():
        raise InvalidInput("a country is its two-letter ISO code, for example GB")
    if code == UNKNOWN_COUNTRY:
        raise InvalidInput(
            "ZZ means the country is unknown: a lead there always waits for a person, so it"
            " takes no rule from the platform"
        )
    problem = empty_provenance_problem(code, policy)
    if problem:
        raise InvalidInput(problem)
    return code


class CountryRulesAdmin:
    def __init__(
        self,
        platform: PlatformUnitOfWorkFactory,
        uow: UnitOfWorkFactory,
        *,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._platform = platform
        self._uow = uow
        self._now = now

    # ------------------------------------------------------------------ the baseline

    def baseline(self) -> BaselineView:
        with self._platform() as p:
            settings, version = p.settings.get()
            rules = p.country_rules.all()
            own = len(p.workspace_country_rules.counts())
        return BaselineView(rules, settings.force_country_rules, version, own)

    def save_baseline(
        self,
        country_code: str,
        rule: PolicyRule,
        *,
        by: str,
        requires_corporate_subscriber: bool = False,
        allowed_provenance: list[Provenance] | None = None,
        footer_template: str | None = None,
        reviewed_by: str | None = None,
    ) -> CountryPolicy:
        policy = CountryPolicy(
            country_code=country_code.strip().upper(),
            rule=rule,
            requires_corporate_subscriber=requires_corporate_subscriber,
            allowed_provenance=tuple(allowed_provenance)
            if allowed_provenance is not None
            else None,
            footer_template=footer_template or None,
        )
        code = check_rule(country_code, policy)
        with self._platform() as p:
            saved = p.country_rules.upsert(policy, reviewer=reviewed_by)
            p.audit.record(
                "country_rule_changed", actor_user_id=by, target_type="country", target_id=code,
                data={"scope": "platform", **_data(saved)},
            )  # fmt: skip
            p.commit()
        return saved

    def delete_baseline(self, country_code: str, *, by: str) -> None:
        code = country_code.strip().upper()
        with self._platform() as p:
            if not p.country_rules.delete(code):
                raise NotFound(f"no platform rule for {code}")
            p.audit.record(
                "country_rule_changed", actor_user_id=by, target_type="country", target_id=code,
                data={"scope": "platform", "country_code": code, "removed": True},
            )  # fmt: skip
            p.commit()

    def set_platform_forced(self, forced: bool, *, version: int, by: str) -> tuple[bool, int]:
        """Make the country rules mandatory for every customer (or not). Version-checked like
        the other platform settings."""
        with self._platform() as p:
            current, _ = p.settings.get()
            saved = p.settings.save(
                replace(current, force_country_rules=forced), expected_version=version
            )
            p.audit.record(
                "country_rules_forced", actor_user_id=by,
                data={"scope": "platform", "forced": forced, "was": current.force_country_rules},
            )  # fmt: skip
            p.commit()
        return forced, saved

    # ------------------------------------------------------------------ one workspace

    def workspace_rules(self, workspace_id: str) -> WorkspaceRulesView:
        with self._platform() as p:
            workspace = p.workspaces.get(workspace_id)
            if workspace is None:
                raise NotFound(f"workspace {workspace_id}")
            settings, _ = p.settings.get()
            baseline = p.country_rules.all()
            override = p.workspace_country_rules.all(workspace_id)
        effective = SettingsService(self._uow, workspace_id).effective_rules()
        return WorkspaceRulesView(
            workspace_id,
            workspace.country_rules_forced,
            settings.force_country_rules,
            baseline,
            override,
            effective,
        )

    def save_for_workspace(
        self,
        workspace_id: str,
        country_code: str,
        rule: PolicyRule,
        *,
        by: str,
        requires_corporate_subscriber: bool = False,
        allowed_provenance: list[Provenance] | None = None,
        footer_template: str | None = None,
        reviewed_by: str | None = None,
    ) -> CountryPolicy:
        policy = CountryPolicy(
            country_code=country_code.strip().upper(),
            rule=rule,
            requires_corporate_subscriber=requires_corporate_subscriber,
            allowed_provenance=tuple(allowed_provenance)
            if allowed_provenance is not None
            else None,
            footer_template=footer_template or None,
        )
        code = check_rule(country_code, policy)
        with self._platform() as p:
            if p.workspaces.get(workspace_id) is None:
                raise NotFound(f"workspace {workspace_id}")
            # The merge with the baseline must still leave an address source open.
            merged = effective_policy(code, None, p.country_rules.get(code), policy)
            if merged and merged.problems:
                raise InvalidInput(merged.problems[0])
            saved = p.workspace_country_rules.upsert(workspace_id, policy, reviewer=reviewed_by)
            p.audit.record(
                "country_rule_changed", actor_user_id=by, workspace_id=workspace_id,
                target_type="country", target_id=code,
                data={"scope": "workspace", **_data(saved)},
            )  # fmt: skip
            p.commit()
        return saved

    def delete_for_workspace(self, workspace_id: str, country_code: str, *, by: str) -> None:
        code = country_code.strip().upper()
        with self._platform() as p:
            if not p.workspace_country_rules.delete(workspace_id, code):
                raise NotFound(f"no rule of Outbound's for {code} in this workspace")
            p.audit.record(
                "country_rule_changed", actor_user_id=by, workspace_id=workspace_id,
                target_type="country", target_id=code,
                data={"scope": "workspace", "country_code": code, "removed": True},
            )  # fmt: skip
            p.commit()

    def set_workspace_forced(self, workspace_id: str, forced: bool | None, *, by: str) -> None:
        """Make the rules mandatory for one workspace (``None`` clears the flag)."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            p.workspaces.set_country_rules_forced(workspace_id, forced)
            p.audit.record(
                "country_rules_forced", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id,
                data={"scope": "workspace", "forced": forced, "was": before.country_rules_forced},
            )  # fmt: skip
            p.commit()

    def release_holds(self, workspace_id: str, *, by: str) -> int:
        """Let go the leads of a workspace that the rules no longer hold (after Outbound
        loosened a rule or lifted a block). Returns how many went on."""
        with self._platform() as p:
            if p.workspaces.get(workspace_id) is None:
                raise NotFound(f"workspace {workspace_id}")
        released = LeadService(self._uow, workspace_id, actor=f"user:{by}").release_policy_holds()
        with self._platform() as p:
            p.audit.record(
                "country_rules_released", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, data={"leads": released},
            )  # fmt: skip
            p.commit()
        return released

    # ------------------------------------------------------------------ what it does

    def impact(self, workspace_id: str, *, forced: bool = False) -> Impact:
        """What the rules as saved do to a workspace's leads in flight: how many they would
        stop, and how many approved emails they would stop at delivery. ``forced`` previews
        making them mandatory (the workspace's own switch and per-lead skips ignored). Counts
        only; nothing changes."""
        with self._platform() as p:
            if p.workspaces.get(workspace_id) is None:
                raise NotFound(f"workspace {workspace_id}")
        seen: dict[str, list[int]] = {}
        with self._uow(workspace_id) as uow:
            leads, _ = uow.companies.search(limit=10_000)
            for company in leads:
                if company.status not in IN_FLIGHT or not company.country_code:
                    continue
                tally = seen.setdefault(company.country_code, [0, 0, 0, 0])
                tally[0] += 1
                approved = company.status is CompanyStatus.APPROVED
                tally[2] += approved
                decision = policy_decision_for(uow, company, assume_forced=forced)
                if decision.outcome is not PolicyOutcome.ALLOW:
                    tally[1] += 1
                    tally[3] += approved
        countries = [ImpactCountry(code, *t) for code, t in sorted(seen.items())]
        return Impact(workspace_id, forced, countries)

    def impact_all(self, *, forced: bool = False) -> list[Impact]:
        """The same for every workspace (counts only, per customer)."""
        with self._platform() as p:
            ids = [w.id for w in p.workspaces.all()]
        return [self.impact(workspace_id, forced=forced) for workspace_id in ids]


def _data(policy: CountryPolicy) -> dict[str, object]:
    return {
        "country_code": policy.country_code,
        "rule": policy.rule.value,
        "requires_corporate_subscriber": policy.requires_corporate_subscriber,
        "allowed_provenance": [p.value for p in policy.allowed_provenance]
        if policy.allowed_provenance is not None
        else None,
        "version": policy.version,
        "reviewed_by": policy.reviewed_by,
    }
