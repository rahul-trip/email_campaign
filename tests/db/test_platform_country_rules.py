"""Platform control of the country rules (ADR 0044): the baseline, a rule for one workspace,
making the rules mandatory, and what that does to the gate, skips, settings and leads."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.db.errors import ConcurrencyConflict, NotFound
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanyStatus, HoldReason, PolicyRule, PolicyStage, Provenance
from outbound.domain.errors import InvalidInput
from outbound.domain.policies import PolicyDecision
from outbound.services.country_rules import CountryRulesAdmin
from outbound.services.leads import LeadError, LeadService
from outbound.services.settings import SettingsError, SettingsService
from outbound.stages.policy import policy_decision_for, rules_in_force
from tests.db.test_gate_and_contacts import company, researched, run_gate, seed_policies

C = CompanyStatus
R = PolicyRule


@pytest.fixture
def admin(platform: PlatformUnitOfWorkFactory, factory: UnitOfWorkFactory) -> CountryRulesAdmin:
    return CountryRulesAdmin(platform, factory)


def decision(factory: UnitOfWorkFactory, ws: str, cid: str) -> PolicyDecision:
    with factory(ws) as uow:
        return policy_decision_for(uow, uow.companies.get(cid))


def audits(platform: PlatformUnitOfWorkFactory, action: str) -> list[dict[str, Any]]:
    with platform() as p:
        return p.audit.recent(action=action)


def test_a_baseline_block_is_the_rule_where_the_workspace_allows(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    seed_policies(factory, ws)
    cid = researched(factory, ws, domain="acme.fr", country="FR")
    assert decision(factory, ws, cid).outcome.value != "block"
    admin.save_baseline("fr", R.BLOCK, by="staff-1")
    d = decision(factory, ws, cid)
    assert d.outcome.value == "block" and d.hard_block and d.source == "platform"
    assert d.to_json()["versions"]["platform"] == 1


def test_a_platform_block_holds_at_the_gate_where_a_workspace_block_disqualifies(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    seed_policies(factory, ws)
    admin.save_baseline("GB", R.BLOCK, by="staff-1")
    held = researched(factory, ws, domain="a.co.uk", country="GB")
    own = researched(factory, ws, domain="acme.de", country="DE")  # the workspace's own block
    run_gate(factory, ws)
    after = company(factory, ws, held)
    assert (after.status, after.hold_reason) == (C.HELD, HoldReason.NEEDS_OPERATOR)
    assert company(factory, ws, own).status is C.DISQUALIFIED


def test_loosening_the_baseline_lets_staff_release_the_held_leads(
    factory: UnitOfWorkFactory,
    ws: str,
    admin: CountryRulesAdmin,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    seed_policies(factory, ws)
    admin.save_baseline("GB", R.BLOCK, by="staff-1")
    cid = researched(factory, ws)
    run_gate(factory, ws)
    assert company(factory, ws, cid).status is C.HELD
    assert admin.release_holds(ws, by="staff-1") == 0  # still blocked
    admin.save_baseline("GB", R.ALLOW, by="staff-1")
    assert admin.release_holds(ws, by="staff-1") == 1
    assert company(factory, ws, cid).status is C.RESEARCHED
    assert audits(platform, "country_rules_released")[0]["data"]["leads"] == 1


def test_a_rule_for_one_workspace_touches_only_that_workspace(
    factory: UnitOfWorkFactory, ws: str, other_ws: str, admin: CountryRulesAdmin
) -> None:
    for w in (ws, other_ws):
        seed_policies(factory, w)
    a = researched(factory, ws, domain="a.co.uk")
    b = researched(factory, other_ws, domain="b.co.uk")
    admin.save_for_workspace(ws, "GB", R.CONSENT_REQUIRED, by="staff-1")
    assert decision(factory, ws, a).source == "platform_for_workspace"
    assert decision(factory, other_ws, b).outcome.value == "allow"
    admin.delete_for_workspace(ws, "GB", by="staff-1")
    assert decision(factory, ws, a).outcome.value == "allow"
    with pytest.raises(NotFound):
        admin.delete_for_workspace(ws, "GB", by="staff-1")


def test_forcing_ignores_the_switch_and_a_skip_and_refuses_both(
    factory: UnitOfWorkFactory,
    ws: str,
    admin: CountryRulesAdmin,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    seed_policies(factory, ws)
    SettingsService(factory, ws).update_workspace_settings({"country_policy_enabled": False})
    cid = researched(factory, ws, domain="acme.de", country="DE")
    assert decision(factory, ws, cid).skipped  # switched off: allowed
    admin.set_workspace_forced(ws, True, by="staff-1")
    assert decision(factory, ws, cid).outcome.value == "block"  # the switch no longer counts
    with pytest.raises(LeadError, match="cannot be skipped"):
        LeadService(factory, ws).skip_policy(cid, PolicyStage.GATE, "a reason")
    with pytest.raises(SettingsError, match="cannot be switched off"):
        SettingsService(factory, ws).update_workspace_settings({"country_policy_enabled": False})
    assert audits(platform, "country_rules_forced")[0]["data"]["forced"] is True
    admin.set_workspace_forced(ws, None, by="staff-1")
    assert decision(factory, ws, cid).skipped


def test_forcing_for_everyone_is_the_platform_flag(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    seed_policies(factory, ws)
    cid = researched(factory, ws, domain="acme.de", country="DE")
    SettingsService(factory, ws).update_workspace_settings({"country_policy_enabled": False})
    view = admin.baseline()
    forced, _ = admin.set_platform_forced(True, version=view.version, by="staff-1")
    assert forced and decision(factory, ws, cid).outcome.value == "block"
    with pytest.raises(ConcurrencyConflict):  # a stale version is refused
        admin.set_platform_forced(False, version=view.version, by="staff-1")
    assert SettingsService(factory, ws).rules_forced()


def test_a_preview_can_assume_the_rules_are_mandatory(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:
        assert rules_in_force(uow).forced is False
        assert rules_in_force(uow, assume_forced=True).forced is True


def test_the_impact_counts_what_the_rules_would_stop(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    seed_policies(factory, ws)
    researched(factory, ws, domain="a.co.uk")
    researched(factory, ws, domain="b.co.uk")
    researched(factory, ws, domain="c.de", country="DE")
    admin.save_baseline("GB", R.BLOCK, by="staff-1")
    impact = admin.impact(ws)
    by = {c.country_code: c for c in impact.countries}
    assert (by["GB"].leads, by["GB"].would_hold) == (2, 2)
    assert by["DE"].would_hold == 1  # the workspace's own block counts too
    assert impact.would_hold == 3
    assert [i.workspace_id for i in admin.impact_all()] == [ws]


def test_a_rule_is_checked_when_saved(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    for bad in ("ZZ", "GBR", "1A", ""):
        with pytest.raises(InvalidInput):
            admin.save_baseline(bad, R.BLOCK, by="s")
    with pytest.raises(InvalidInput, match="no address source"):
        admin.save_baseline("GB", R.ALLOW, by="s", allowed_provenance=[])
    admin.save_baseline("GB", R.ALLOW, by="s", allowed_provenance=[Provenance.REFERRAL])
    with pytest.raises(InvalidInput, match="no address source"):
        admin.save_for_workspace(
            ws, "GB", R.ALLOW, by="s", allowed_provenance=[Provenance.OPERATOR_GIVEN]
        )
    with pytest.raises(NotFound):
        admin.save_for_workspace("missing", "GB", R.BLOCK, by="s")


def test_a_workspace_save_that_would_leave_no_source_is_refused(
    factory: UnitOfWorkFactory, ws: str, admin: CountryRulesAdmin
) -> None:
    seed_policies(factory, ws)
    admin.save_baseline("GB", R.ALLOW, by="s", allowed_provenance=[Provenance.REFERRAL])
    with pytest.raises(SettingsError):
        SettingsService(factory, ws).save_policy(
            "GB", R.ALLOW, allowed_provenance=[Provenance.OPERATOR_GIVEN]
        )


def test_every_change_is_audited_and_versions_move_only_on_a_real_change(
    admin: CountryRulesAdmin, platform: PlatformUnitOfWorkFactory
) -> None:
    first = admin.save_baseline("GB", R.CONSENT_REQUIRED, by="staff-1")
    same = admin.save_baseline("GB", R.CONSENT_REQUIRED, by="staff-1")
    changed = admin.save_baseline("GB", R.BLOCK, by="staff-1")
    assert (first.version, same.version, changed.version) == (1, 1, 2)
    admin.delete_baseline("GB", by="staff-1")
    rows = audits(platform, "country_rule_changed")
    assert len(rows) == 4 and rows[0]["data"]["removed"] is True
    assert admin.baseline().rules == []
