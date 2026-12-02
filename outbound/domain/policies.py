"""Business rules as plain functions over plain data, so they test without a database.

Three rules live here: the country policy (can we contact this lead at all?), the safe-to-send
check (may this exact message go out right now?), and the fit gate. They are applied at the
gate stage and again just before every draft or send.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from outbound.domain.entities import CountryPolicy
from outbound.domain.enums import (
    WORKABLE_CONTACT_STATUSES,
    CompanySource,
    ContactStatus,
    EmailStatus,
    HoldReason,
    LegalEntityType,
    PolicyRule,
    PolicyStage,
    Provenance,
)

UNKNOWN_COUNTRY = "ZZ"

# Leads the operator chose by hand skip the fit gate (their score is still recorded).
OPERATOR_CHOSEN = frozenset({CompanySource.MANUAL, CompanySource.IMPORT, CompanySource.REFERRAL})


class PolicyOutcome(StrEnum):
    ALLOW = "allow"
    HOLD = "hold"  # wait for a person: consent, a reviewed rule, a confirmed legal entity
    BLOCK = "block"  # never contact


@dataclass(frozen=True)
class PolicyDecision:
    outcome: PolicyOutcome
    reasons: tuple[str, ...]
    hold_reason: HoldReason | None = None
    rule: PolicyRule | None = None
    footer_template: str | None = None
    policy_version: int | None = None
    # Where the rule came from (``EffectivePolicy.source``) and the versions it was made from:
    # the workspace's row, the platform baseline and the platform's rule for this workspace.
    source: str = "workspace"
    versions: tuple[tuple[str, int | None], ...] = ()
    # A block that comes from the platform: consent does not lift it, and it holds a lead
    # instead of ending it (the workspace cannot change it; the platform may).
    hard_block: bool = False
    # True when the operator skipped the country rule (for this lead from a stage onward, or
    # for the whole workspace): the outcome is ALLOW and ``reasons`` says who skipped it.
    skipped: bool = False

    def to_json(self) -> dict[str, Any]:
        """The shape stored in ``companies.policy_decision`` for later audit."""
        return {
            "outcome": self.outcome.value,
            "rule": self.rule.value if self.rule else None,
            "hold_reason": self.hold_reason.value if self.hold_reason else None,
            "policy_version": self.policy_version,
            "source": self.source,
            "versions": dict(self.versions),
            "reasons": list(self.reasons),
            "skipped": self.skipped,
        }


def policy_skipped_at(stage: str | None, skip_from: PolicyStage | None) -> bool:
    """Whether a lead whose policy is skipped from ``skip_from`` onward skips it at ``stage``.

    ``stage`` is None for checks that are not a stage (releasing a hold): they skip it whenever
    any skip is set, since the lead would otherwise be held again where the skip applies.
    """
    if skip_from is None:
        return False
    if stage is None:
        return True
    order = list(PolicyStage)
    return stage in order and order.index(PolicyStage(stage)) >= order.index(skip_from)


STRICTNESS = {
    PolicyRule.ALLOW: 0,
    PolicyRule.ALLOW_WITH_FOOTER: 1,
    PolicyRule.CONSENT_REQUIRED: 2,
    PolicyRule.BLOCK: 3,
}
SOURCE_WORKSPACE = "workspace"
SOURCE_PLATFORM = "platform"
SOURCE_PLATFORM_FOR_WORKSPACE = "platform_for_workspace"


@dataclass(frozen=True)
class EffectivePolicy:
    """The rule that applies to a country in a workspace: its own row and the platform's
    (baseline for everyone, plus staff's rule for this workspace), the strictest of each."""

    policy: CountryPolicy
    source: str  # who made it as strict as it is: SOURCE_*
    hard_block: bool  # the platform blocks the country: consent does not lift it
    versions: tuple[tuple[str, int | None], ...]  # workspace, platform, override
    problems: tuple[str, ...] = ()  # why this rule cannot work, in words (empty intersection)

    @property
    def platform_made(self) -> bool:
        return self.source != SOURCE_WORKSPACE


def _merge(country_code: str, parts: list[CountryPolicy]) -> CountryPolicy | None:
    """The strictest rule of ``parts`` (None when there are none): the strictest ``rule``, a
    corporate-subscriber requirement if any part has one, the allowed provenance both allow."""
    if not parts:
        return None
    rule = max((p.rule for p in parts), key=STRICTNESS.__getitem__)
    allowed: tuple[Provenance, ...] | None = None
    for part in parts:
        if part.allowed_provenance is None:
            continue
        allowed = (
            part.allowed_provenance
            if allowed is None
            else tuple(p for p in allowed if p in part.allowed_provenance)
        )
    return CountryPolicy(
        country_code=country_code,
        rule=rule,
        requires_corporate_subscriber=any(p.requires_corporate_subscriber for p in parts),
        allowed_provenance=allowed,
    )


def platform_floor(
    country_code: str, baseline: CountryPolicy | None, override: CountryPolicy | None
) -> CountryPolicy | None:
    """What the platform alone requires of a country (None: nothing). A workspace can add to it
    but never go below it."""
    return _merge(country_code.upper(), [p for p in (baseline, override) if p is not None])


def locked_fields(floor: CountryPolicy | None) -> tuple[str, ...]:
    """The fields of a workspace's own rule that the platform's floor stops it loosening."""
    if floor is None:
        return ()
    fields = []
    if floor.rule is not PolicyRule.ALLOW:
        fields.append("rule")
    if floor.requires_corporate_subscriber:
        fields.append("requires_corporate_subscriber")
    if floor.allowed_provenance is not None:
        fields.append("allowed_provenance")
    return tuple(fields)


def _same_rule(a: CountryPolicy | None, b: CountryPolicy | None) -> bool:
    if a is None or b is None:
        return a is b
    return (a.rule, a.requires_corporate_subscriber, a.allowed_provenance) == (
        b.rule,
        b.requires_corporate_subscriber,
        b.allowed_provenance,
    )


def empty_provenance_problem(country_code: str, policy: CountryPolicy) -> str | None:
    """A rule that allows no address source at all: every lead would be held for consent."""
    if policy.allowed_provenance is not None and not policy.allowed_provenance:
        return (
            f"{country_code.upper()} allows no address source, so every lead there would wait "
            "for consent: allow at least one source, or block the country."
        )
    return None


def effective_policy(
    country_code: str,
    own: CountryPolicy | None,
    baseline: CountryPolicy | None,
    override: CountryPolicy | None,
) -> EffectivePolicy | None:
    """The rule that applies, or None when nobody made one for this country.

    Stricter only: a workspace may add rules but never loosens the platform's. The footer is
    the workspace's own when it has one, else the platform's for this workspace, else the
    baseline's. The version is the workspace row's (or, with none, the platform's), and the
    three versions are recorded apart so an audit sees which part changed.
    """
    cc = country_code.upper()
    platform = [p for p in (baseline, override) if p is not None]
    parts = ([own] if own is not None else []) + platform
    merged = _merge(cc, parts)
    if merged is None:
        return None
    footer = next(
        (p.footer_template for p in (own, override, baseline) if p and p.footer_template), None
    )
    strictest = max(parts, key=lambda p: STRICTNESS[p.rule])
    reviewer = next(
        (p.reviewed_by for p in (own, baseline, override) if p and p.rule is strictest.rule), None
    )
    own_only = _merge(cc, [own] if own is not None else [])
    with_baseline = _merge(
        cc, ([own] if own is not None else []) + ([baseline] if baseline else [])
    )
    if _same_rule(own_only, merged) and own is not None:
        source = SOURCE_WORKSPACE
    elif override is not None and not _same_rule(with_baseline, merged):
        source = SOURCE_PLATFORM_FOR_WORKSPACE
    else:
        source = SOURCE_PLATFORM
    hard = merged.rule is PolicyRule.BLOCK and any(p.rule is PolicyRule.BLOCK for p in platform)
    version = own.version if own is not None else (override or baseline or own).version  # type: ignore[union-attr]
    policy = CountryPolicy(
        country_code=cc,
        rule=merged.rule,
        version=version,
        requires_corporate_subscriber=merged.requires_corporate_subscriber,
        allowed_provenance=merged.allowed_provenance,
        footer_template=footer,
        reviewed_by=reviewer,
    )
    problem = empty_provenance_problem(cc, policy)
    return EffectivePolicy(
        policy=policy,
        source=source,
        hard_block=hard,
        versions=(
            ("workspace", own.version if own else None),
            ("platform", baseline.version if baseline else None),
            ("override", override.version if override else None),
        ),
        problems=(problem,) if problem else (),
    )


def skipped_decision(reason: str, policy: CountryPolicy | None) -> PolicyDecision:
    """ALLOW because the operator skipped the rule. The country's footer still travels with it."""
    return PolicyDecision(
        PolicyOutcome.ALLOW,
        (reason,),
        rule=policy.rule if policy else None,
        footer_template=policy.footer_template if policy else None,
        policy_version=policy.version if policy else None,
        skipped=True,
    )


def decide_country_policy(
    *,
    country_code: str | None,
    legal_entity_type: LegalEntityType,
    policy: CountryPolicy | None,
    email_provenance: Provenance | None = None,
    has_active_consent: bool = False,
    effective: EffectivePolicy | None = None,
) -> PolicyDecision:
    """Can this lead be contacted? ``email_provenance`` is None before an email exists.

    A recorded consent overrides every hold and block, because that is what consent is for,
    but an unknown country is still held: without a country there is no footer to attach, and
    a block that comes from the platform (``effective.hard_block``) is not lifted by consent.
    ``policy`` is the rule to apply; ``effective`` (when given) says where it came from.
    """
    if not country_code or country_code.upper() == UNKNOWN_COUNTRY:
        return PolicyDecision(
            PolicyOutcome.HOLD, ("country unknown",), hold_reason=HoldReason.COUNTRY_UNKNOWN
        )
    if policy is None:
        return PolicyDecision(
            PolicyOutcome.HOLD,
            (f"no policy row for {country_code.upper()}: add and review one",),
            hold_reason=HoldReason.NEEDS_OPERATOR,
        )

    def verdict(
        outcome: PolicyOutcome, *reasons: str, hold: HoldReason | None = None
    ) -> PolicyDecision:
        return PolicyDecision(
            outcome,
            reasons,
            hold_reason=hold,
            rule=policy.rule,
            footer_template=policy.footer_template,
            policy_version=policy.version,
            source=effective.source if effective else SOURCE_WORKSPACE,
            versions=effective.versions if effective else (),
            hard_block=hard,
        )

    hard = bool(effective and effective.hard_block)
    consented = ("allowed by a recorded consent",) if has_active_consent else ()

    if policy.rule is PolicyRule.BLOCK:
        if hard:
            return verdict(
                PolicyOutcome.BLOCK,
                f"{policy.country_code} does not allow cold email: set by Outbound; it is lifted"
                " when Outbound changes it",
            )
        if has_active_consent:
            return verdict(PolicyOutcome.ALLOW, *consented)
        return verdict(PolicyOutcome.BLOCK, f"{policy.country_code} does not allow cold email")

    if policy.requires_corporate_subscriber and (
        legal_entity_type is not LegalEntityType.CORPORATE_SUBSCRIBER
    ):
        if has_active_consent:
            return verdict(PolicyOutcome.ALLOW, *consented)
        if legal_entity_type is LegalEntityType.UNKNOWN:
            return verdict(
                PolicyOutcome.HOLD,
                "legal entity not confirmed as an incorporated company",
                hold=HoldReason.ENTITY_UNKNOWN,
            )
        return verdict(
            PolicyOutcome.HOLD,
            "sole traders and ordinary partnerships need consent",
            hold=HoldReason.CONSENT_REQUIRED,
        )

    if (
        email_provenance is not None
        and policy.allowed_provenance is not None
        and email_provenance not in policy.allowed_provenance
    ):
        if has_active_consent:
            return verdict(PolicyOutcome.ALLOW, *consented)
        return verdict(
            PolicyOutcome.HOLD,
            f"an address from {email_provenance.value} is not allowed here",
            hold=HoldReason.CONSENT_REQUIRED,
        )

    if policy.rule is PolicyRule.CONSENT_REQUIRED and not has_active_consent:
        return verdict(
            PolicyOutcome.HOLD, "prior consent is required", hold=HoldReason.CONSENT_REQUIRED
        )
    return verdict(PolicyOutcome.ALLOW, *consented)


def is_safe_email_status(status: EmailStatus, *, safe_to_send_only: bool = True) -> bool:
    """``valid`` and ``catch_all_resolved`` are safe. An unresolved catch-all is safe only if the
    workspace has turned the safeguard off."""
    if status in (EmailStatus.VALID, EmailStatus.CATCH_ALL_RESOLVED):
        return True
    return status is EmailStatus.CATCH_ALL_UNVERIFIED and not safe_to_send_only


def is_sendable(
    status: EmailStatus, *, verification_skipped: bool = False, safe_to_send_only: bool = True
) -> bool:
    """Whether an address may be written to: proven safe, or the operator skipped the check.

    A skip covers any verifier answer, even ``invalid``: the operator knows the address (and
    approving the email asks them to confirm that they skipped it).
    """
    return verification_skipped or is_safe_email_status(status, safe_to_send_only=safe_to_send_only)


@dataclass(frozen=True)
class SendVerdict:
    ok: bool
    reasons: tuple[str, ...]


def check_send(
    *,
    email_status: EmailStatus,
    contact_status: ContactStatus,
    email_suppressed: bool,
    domain_suppressed: bool,
    policy_decision: PolicyDecision,
    safe_to_send_only: bool = True,
    verification_skipped: bool = False,
) -> SendVerdict:
    """All four conditions of the safe-to-send rule; every failing reason is reported."""
    reasons: list[str] = []
    if not is_sendable(
        email_status,
        verification_skipped=verification_skipped,
        safe_to_send_only=safe_to_send_only,
    ):
        reasons.append(f"email status is {email_status.value}")
    if email_suppressed:
        reasons.append("email address is suppressed")
    if domain_suppressed:
        reasons.append("domain is suppressed")
    if policy_decision.outcome is not PolicyOutcome.ALLOW:
        reasons.append(f"country policy: {policy_decision.outcome.value}")
    if contact_status not in WORKABLE_CONTACT_STATUSES:
        reasons.append(f"contact is {contact_status.value}")
    return SendVerdict(ok=not reasons, reasons=tuple(reasons))


def passes_fit_gate(*, source: CompanySource, fit_score: int | None, min_fit_score: int) -> bool:
    if source in OPERATOR_CHOSEN:
        return True
    return fit_score is not None and fit_score >= min_fit_score
