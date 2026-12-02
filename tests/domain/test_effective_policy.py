"""The rule that applies to a country when the platform has rules too (ADR 0044): the strictest
of the workspace's own row, Outbound's baseline and Outbound's rule for that workspace."""

from __future__ import annotations

from outbound.domain.entities import CountryPolicy
from outbound.domain.enums import (
    HoldReason,
    LegalEntityType,
    PolicyRule,
    Provenance,
)
from outbound.domain.policies import (
    SOURCE_PLATFORM,
    SOURCE_PLATFORM_FOR_WORKSPACE,
    SOURCE_WORKSPACE,
    PolicyOutcome,
    decide_country_policy,
    effective_policy,
    empty_provenance_problem,
    locked_fields,
    platform_floor,
)

P = Provenance
R = PolicyRule
CORPORATE = LegalEntityType.CORPORATE_SUBSCRIBER


def rule(
    rule: PolicyRule,
    *,
    version: int = 1,
    corporate: bool = False,
    provenance: tuple[Provenance, ...] | None = None,
    footer: str | None = None,
    reviewer: str | None = None,
) -> CountryPolicy:
    return CountryPolicy(
        "GB",
        rule,
        version=version,
        requires_corporate_subscriber=corporate,
        allowed_provenance=provenance,
        footer_template=footer,
        reviewed_by=reviewer,
    )


def test_the_strictest_rule_wins_whoever_set_it() -> None:
    own, baseline, override = rule(R.ALLOW), rule(R.CONSENT_REQUIRED), rule(R.BLOCK)
    merged = effective_policy("gb", own, baseline, override)
    assert merged is not None and merged.policy.rule is R.BLOCK
    assert effective_policy("GB", own, baseline, None).policy.rule is R.CONSENT_REQUIRED  # type: ignore[union-attr]
    # A workspace may add to the platform's rule, never loosen it.
    stricter = effective_policy("GB", rule(R.BLOCK), rule(R.ALLOW_WITH_FOOTER), None)
    assert stricter is not None and stricter.policy.rule is R.BLOCK
    looser = effective_policy("GB", rule(R.ALLOW), rule(R.CONSENT_REQUIRED), None)
    assert looser is not None and looser.policy.rule is R.CONSENT_REQUIRED


def test_incorporated_companies_only_is_kept_if_anyone_asks_for_it() -> None:
    merged = effective_policy("GB", rule(R.ALLOW), rule(R.ALLOW, corporate=True), None)
    assert merged is not None and merged.policy.requires_corporate_subscriber is True
    merged = effective_policy("GB", rule(R.ALLOW, corporate=True), rule(R.ALLOW), None)
    assert merged is not None and merged.policy.requires_corporate_subscriber is True


def test_allowed_address_sources_are_what_every_part_allows() -> None:
    own = rule(R.ALLOW, provenance=(P.OPERATOR_GIVEN, P.PUBLICLY_PUBLISHED))
    baseline = rule(R.ALLOW, provenance=(P.PUBLICLY_PUBLISHED, P.REFERRAL))
    merged = effective_policy("GB", own, baseline, None)
    assert merged is not None and merged.policy.allowed_provenance == (P.PUBLICLY_PUBLISHED,)
    unlimited = effective_policy("GB", rule(R.ALLOW), baseline, None)  # None = no limit
    assert unlimited is not None
    assert unlimited.policy.allowed_provenance == (P.PUBLICLY_PUBLISHED, P.REFERRAL)


def test_sources_that_leave_nothing_are_flagged() -> None:
    own = rule(R.ALLOW, provenance=(P.OPERATOR_GIVEN,))
    baseline = rule(R.ALLOW, provenance=(P.REFERRAL,))
    merged = effective_policy("GB", own, baseline, None)
    assert merged is not None and merged.policy.allowed_provenance == ()
    assert merged.problems and "GB allows no address source" in merged.problems[0]
    assert empty_provenance_problem("gb", rule(R.ALLOW, provenance=())) is not None
    assert empty_provenance_problem("gb", rule(R.ALLOW, provenance=(P.REFERRAL,))) is None


def test_a_country_only_the_platform_has_a_rule_for_still_has_one() -> None:
    merged = effective_policy("GB", None, rule(R.BLOCK, version=3), None)
    assert merged is not None and merged.source == SOURCE_PLATFORM
    assert merged.policy.version == 3  # no workspace row: the platform's version stands
    assert effective_policy("GB", None, None, None) is None


def test_the_footer_is_the_workspaces_own_then_the_platforms_for_it_then_the_baseline() -> None:
    own, override, baseline = (
        rule(R.ALLOW_WITH_FOOTER, footer="own"),
        rule(R.ALLOW_WITH_FOOTER, footer="override"),
        rule(R.ALLOW_WITH_FOOTER, footer="baseline"),
    )
    assert effective_policy("GB", own, baseline, override).policy.footer_template == "own"  # type: ignore[union-attr]
    plain = rule(R.ALLOW_WITH_FOOTER)
    assert effective_policy("GB", plain, baseline, override).policy.footer_template == "override"  # type: ignore[union-attr]
    assert effective_policy("GB", plain, baseline, None).policy.footer_template == "baseline"  # type: ignore[union-attr]


def test_the_source_says_who_made_the_rule_as_strict_as_it_is() -> None:
    own_strict = effective_policy("GB", rule(R.BLOCK), rule(R.ALLOW), None)
    assert own_strict is not None and own_strict.source == SOURCE_WORKSPACE
    platform = effective_policy("GB", rule(R.ALLOW), rule(R.CONSENT_REQUIRED), None)
    assert platform is not None and platform.source == SOURCE_PLATFORM
    for_it = effective_policy("GB", rule(R.ALLOW), rule(R.ALLOW), rule(R.BLOCK))
    assert for_it is not None and for_it.source == SOURCE_PLATFORM_FOR_WORKSPACE


def test_the_three_versions_are_kept_apart_so_an_audit_sees_what_changed() -> None:
    merged = effective_policy(
        "GB", rule(R.ALLOW, version=4), rule(R.ALLOW, version=2), rule(R.ALLOW, version=7)
    )
    assert merged is not None
    assert merged.versions == (("workspace", 4), ("platform", 2), ("override", 7))
    assert merged.policy.version == 4  # the workspace row's, as before
    only = effective_policy("GB", None, rule(R.ALLOW, version=2), None)
    assert only is not None
    assert only.versions == (("workspace", None), ("platform", 2), ("override", None))


def test_the_reviewer_is_the_one_who_made_the_strictest_rule() -> None:
    merged = effective_policy(
        "GB", rule(R.ALLOW, reviewer="us"), rule(R.BLOCK, reviewer="Outbound"), None
    )
    assert merged is not None and merged.policy.reviewed_by == "Outbound"


# ------------------------------------------------------------------ consent and a platform block


def decide(*, own: CountryPolicy | None, baseline: CountryPolicy | None, consent: bool) -> tuple:  # type: ignore[type-arg]
    effective = effective_policy("GB", own, baseline, None)
    assert effective is not None
    decision = decide_country_policy(
        country_code="GB",
        legal_entity_type=CORPORATE,
        policy=effective.policy,
        has_active_consent=consent,
        effective=effective,
    )
    return decision.outcome, decision.hard_block, decision.source


def test_consent_lifts_a_workspaces_own_block_but_not_the_platforms() -> None:
    own_block = decide(own=rule(R.BLOCK), baseline=None, consent=True)
    assert own_block == (PolicyOutcome.ALLOW, False, SOURCE_WORKSPACE)
    platform_block = decide(own=rule(R.ALLOW), baseline=rule(R.BLOCK), consent=True)
    assert platform_block == (PolicyOutcome.BLOCK, True, SOURCE_PLATFORM)
    # Both block: it is still Outbound's block that consent cannot lift.
    both = decide(own=rule(R.BLOCK), baseline=rule(R.BLOCK), consent=True)
    assert both[0] is PolicyOutcome.BLOCK and both[1] is True


def test_a_platform_block_says_it_is_outbounds_to_lift() -> None:
    effective = effective_policy("GB", None, rule(R.BLOCK), None)
    assert effective is not None
    decision = decide_country_policy(
        country_code="GB",
        legal_entity_type=CORPORATE,
        policy=effective.policy,
        effective=effective,
    )
    assert "set by Outbound" in decision.reasons[0] and decision.hard_block
    assert decision.to_json()["source"] == SOURCE_PLATFORM


def test_a_platform_consent_rule_still_holds_until_consent_is_given() -> None:
    effective = effective_policy("GB", rule(R.ALLOW), rule(R.CONSENT_REQUIRED), None)
    assert effective is not None
    held = decide_country_policy(
        country_code="GB", legal_entity_type=CORPORATE, policy=effective.policy,
        effective=effective,
    )  # fmt: skip
    assert held.outcome is PolicyOutcome.HOLD and held.hold_reason is HoldReason.CONSENT_REQUIRED
    allowed = decide_country_policy(
        country_code="GB", legal_entity_type=CORPORATE, policy=effective.policy,
        has_active_consent=True, effective=effective,
    )  # fmt: skip
    assert allowed.outcome is PolicyOutcome.ALLOW


def test_what_the_platform_requires_locks_the_workspaces_controls() -> None:
    floor = platform_floor(
        "gb", rule(R.CONSENT_REQUIRED, corporate=True, provenance=(P.REFERRAL,)), rule(R.ALLOW)
    )
    assert locked_fields(floor) == ("rule", "requires_corporate_subscriber", "allowed_provenance")
    assert locked_fields(platform_floor("GB", rule(R.ALLOW), None)) == ()
    assert locked_fields(None) == ()
