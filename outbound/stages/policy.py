"""The country-policy decision for a company as it stands now.

Used by the gate to decide, and by the runner's guard to re-check before every later stage,
so a policy edited after a lead was qualified still applies to it.
"""

from __future__ import annotations

from dataclasses import dataclass

from outbound.db.uow import UnitOfWork
from outbound.domain.entities import Company, Contact
from outbound.domain.enums import WORKABLE_CONTACT_STATUSES, Provenance
from outbound.domain.policies import (
    EffectivePolicy,
    PolicyDecision,
    decide_country_policy,
    effective_policy,
    policy_skipped_at,
    skipped_decision,
)

FORCED_PLATFORM = "Outbound requires country rules for every customer."
FORCED_WORKSPACE = "Outbound requires country rules for this workspace."


@dataclass(frozen=True)
class RulesInForce:
    """Whether the country rules apply to this workspace, and whether the workspace may turn
    them off or skip them for a lead. Staff can make them mandatory for everyone or for one
    customer: then the workspace's own switch and per-lead skips are ignored."""

    on: bool
    forced: bool
    why: str | None = None  # in words, when forced


def rules_in_force(uow: UnitOfWork, *, assume_forced: bool = False) -> RulesInForce:
    """Read the platform flag, this workspace's flag and its own switch, in this transaction.
    ``assume_forced`` answers as if the rules were mandatory (staff's preview of forcing them)."""
    platform, _ = uow.platform_settings.get()
    workspace = uow.workspace()
    if platform.force_country_rules or assume_forced:
        return RulesInForce(True, True, FORCED_PLATFORM)
    if workspace is not None and workspace.country_rules_forced:
        return RulesInForce(True, True, FORCED_WORKSPACE)
    settings = workspace.settings if workspace else {}
    return RulesInForce(bool(settings.get("country_policy_enabled", True)), False)


def effective_policy_for(uow: UnitOfWork, country_code: str | None) -> EffectivePolicy | None:
    """The rule in force for a country here: the workspace's own, the platform baseline and
    the platform's rule for this workspace, the strictest of each (``effective_policy``)."""
    if not country_code:
        return None
    return effective_policy(
        country_code,
        uow.policies.get(country_code),
        uow.platform_country_rules.get(country_code),
        uow.country_override.get(country_code),
    )


def _primary_provenance(uow: UnitOfWork, contacts: list[Contact]) -> Provenance | None:
    for contact in contacts:
        for address in uow.emails.for_contact(contact.id):
            if address.is_primary:
                return address.provenance
    return None


def policy_decision_for(
    uow: UnitOfWork,
    company: Company,
    *,
    stage: str | None = None,
    email_provenance: Provenance | None = None,
    recipient_id: str | None = None,
    assume_forced: bool = False,
) -> PolicyDecision:
    """The decision for ``company`` now.

    Before a recipient is known (the gate, the runner's guard) a consent from anyone at the
    company counts, so the lead is not held while the right person is still being found. Once
    the email, copy or deliver step names the recipient, only *their* consent counts: someone
    else's consent never allows writing to this person.

    ``stage`` is the stage asking. When the workspace has country rules switched off, or the
    operator skipped the rule for this lead from that stage or an earlier one, the answer is
    ALLOW with ``skipped`` set (and the country's footer, if it has one), unless the platform
    made the rules mandatory (``rules_in_force``): then neither the switch nor a skip counts.
    """
    effective = effective_policy_for(uow, company.country_code)
    policy = effective.policy if effective else None
    force = rules_in_force(uow, assume_forced=assume_forced)
    # The operator's switches come first. Suppression is not part of this decision: it is
    # checked separately everywhere and always wins.
    if not force.on:
        return skipped_decision("country rules are switched off for this workspace", policy)
    if not force.forced and policy_skipped_at(stage, company.policy_skip_from):
        stage_from = company.policy_skip_from.value if company.policy_skip_from else ""
        return skipped_decision(f"country rule skipped by the operator from {stage_from}", policy)
    contacts = [
        c for c in uow.contacts.for_company(company.id) if c.status in WORKABLE_CONTACT_STATUSES
    ]
    if recipient_id is not None:
        contacts = [c for c in contacts if c.id == recipient_id]
    consented = any(uow.consents.has_active(c.id) for c in contacts)
    if email_provenance is None:  # not told which address: use the one the company will send to
        email_provenance = _primary_provenance(uow, contacts)
    return decide_country_policy(
        country_code=company.country_code,
        legal_entity_type=company.legal_entity_type,
        policy=policy,
        email_provenance=email_provenance,
        has_active_consent=consented,
        effective=effective,
    )
