"""Creating a workspace (Phase 6c): the one place that decides what a new one starts with.

A new workspace gets the company's name and website, the default settings, the country rules
and one empty campaign. No profile text, no ideal customer, no signature: the customer writes
those during onboarding, and nothing is drafted until the profile is confirmed.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from outbound.db.platform import PlatformUnitOfWork, PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.credits import (
    WELCOME_ACTION,
    WELCOME_CREDITS,
    WELCOME_DAYS,
    WELCOME_NOTE,
)
from outbound.domain.entities import Workspace
from outbound.domain.enums import WorkspaceKind
from outbound.domain.policy_seeds import DEFAULT_COUNTRY_POLICIES
from outbound.services import defaults


def create_workspace(
    uow: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    name: str,
    *,
    website: str = "",
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    welcome_for: str | None = None,
    welcome_new_person: bool = False,
) -> Workspace:
    """A new workspace, ready for its first admin to set up. Its address (slug) comes from the
    name and is made unique. Welcome credits (decision 111) go with it, in the same transaction,
    to a person (``welcome_for``, a user id) who never had them, or to a customer's new first
    admin (``welcome_new_person``)."""
    now = utcnow()
    with platform() as directory:
        catalog, _ = directory.settings.get()
        plan = catalog.plan(catalog.default_plan)
        created = directory.workspaces.create(
            name.strip(),
            defaults.blank_sender_profile(name, website),
            defaults.default_workspace_settings(kind),
            kind=kind,
        )
        directory.plans.set_plan(
            created.id,
            plan.code,
            started_at=now,
            access_until=now + timedelta(days=plan.access_days) if plan.access_days else None,
        )
        _welcome(directory, created.id, now, welcome_for, welcome_new_person)
        directory.commit()
    add_starting_rows(uow, created.id)
    return created


def _welcome(
    directory: PlatformUnitOfWork,
    workspace_id: str,
    now: datetime,
    user_id: str | None,
    new_person: bool,
) -> None:
    if user_id is not None:
        if directory.audit.exists(WELCOME_ACTION, "user", user_id):
            return
        target = ("user", user_id)
    elif new_person:
        target = ("workspace", workspace_id)
    else:
        return
    directory.plans.add_grant(
        workspace_id,
        WELCOME_CREDITS,
        expires_at=now + timedelta(days=WELCOME_DAYS),
        note=WELCOME_NOTE,
    )
    directory.audit.record(
        WELCOME_ACTION, actor_user_id=None, workspace_id=workspace_id,
        target_type=target[0], target_id=target[1], data={"amount": WELCOME_CREDITS},
    )  # fmt: skip


def add_starting_rows(uow: UnitOfWorkFactory, workspace_id: str) -> tuple[int, bool]:
    """The country rules and the empty default campaign, each added only if missing. Returns
    how many rules and whether the campaign were added."""
    with uow(workspace_id) as session:
        rules = sum(session.policies.add_if_missing(policy) for policy in DEFAULT_COUNTRY_POLICIES)
        # Only into a workspace with no campaign: the starting one is renamed once it is drafted.
        campaign_added = not session.campaigns.all()
        if campaign_added:
            session.campaigns.create(defaults.DEFAULT_CAMPAIGN_NAME, [])
        session.commit()
    return rules, campaign_added
