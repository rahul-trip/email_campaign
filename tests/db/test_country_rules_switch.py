"""The staff's switch for country rules: off for everyone by default (ADR 0044)."""

from __future__ import annotations

import pytest

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import CountryPolicy
from outbound.domain.enums import CompanySource, CountryRulesOverride, PolicyRule, PolicyStage
from outbound.domain.platform_settings import PlatformSettings, from_json, to_json
from outbound.domain.policies import CountryRules, PolicyOutcome, country_rules_state
from outbound.services.setup import SetupService
from outbound.stages.policy import country_rules, policy_decision_for

ON, OFF = CountryRulesOverride.ON, CountryRulesOverride.OFF


@pytest.mark.parametrize(
    ("platform_on", "override", "workspace_on", "expected"),
    [
        (False, None, True, CountryRules.OFF_BY_PLATFORM),
        (False, None, False, CountryRules.OFF_BY_PLATFORM),
        (True, None, True, CountryRules.ON),
        (True, None, False, CountryRules.OFF_BY_WORKSPACE),
        (True, OFF, True, CountryRules.OFF_BY_PLATFORM),
        (False, ON, True, CountryRules.ON),
        (False, ON, False, CountryRules.OFF_BY_WORKSPACE),
    ],
)
def test_the_staffs_choice_comes_first(
    platform_on: bool,
    override: CountryRulesOverride | None,
    workspace_on: bool,
    expected: CountryRules,
) -> None:
    found = country_rules_state(
        platform_on=platform_on, override=override, workspace_on=workspace_on
    )
    assert found is expected


def test_the_rules_are_off_unless_staff_switch_them_on() -> None:
    assert PlatformSettings().country_rules_enabled is False
    assert from_json({}).country_rules_enabled is False  # settings saved before the switch
    assert from_json(to_json(PlatformSettings(country_rules_enabled=True))).country_rules_enabled


def choose(
    platform: PlatformUnitOfWorkFactory, ws: str, choice: CountryRulesOverride | None
) -> None:
    with platform() as p:
        p.workspaces.set_country_rules(ws, choice)
        p.commit()


def test_a_blocked_country_goes_ahead_while_the_platform_has_rules_off(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    with factory(ws) as uow:
        uow.policies.add_if_missing(
            CountryPolicy(country_code="DE", rule=PolicyRule.BLOCK, footer_template="Impressum")
        )
        blocked = uow.companies.create(
            domain="a.de", source=CompanySource.MANUAL, country_code="DE"
        )
        unknown = uow.companies.create(domain="b.com", source=CompanySource.MANUAL)
        uow.commit()
        assert policy_decision_for(uow, blocked).outcome is PolicyOutcome.BLOCK
    assert "rules" in {i.key for i in SetupService(factory, ws).report().items}

    choose(platform, ws, None)  # the platform setting: off
    with factory(ws) as uow:
        assert country_rules(uow) is CountryRules.OFF_BY_PLATFORM
        decision = policy_decision_for(uow, blocked, stage=PolicyStage.DELIVER.value)
        assert decision.outcome is PolicyOutcome.ALLOW and decision.skipped
        assert decision.footer_template == "Impressum"  # the footer still travels
        assert policy_decision_for(uow, unknown).outcome is PolicyOutcome.ALLOW
    assert "rules" not in {i.key for i in SetupService(factory, ws).report().items}

    with platform() as p:
        settings, version = p.settings.get()
        assert settings == PlatformSettings()
        p.settings.save(PlatformSettings(country_rules_enabled=True), expected_version=version)
        p.commit()
    with factory(ws) as uow:
        assert policy_decision_for(uow, blocked).outcome is PolicyOutcome.BLOCK
