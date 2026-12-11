"""Welcome credits (decision 111): 500 AI credits for a person's first workspace, for a month."""

from __future__ import annotations

from datetime import timedelta

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.credits import WELCOME_CREDITS
from outbound.domain.entitlements import (
    FREE,
    Grant,
    available,
    effective_entitlements,
    granted_credits,
)
from outbound.services.workspaces import create_workspace

PERSON = "0190aaaa-0000-7000-8000-000000000001"


def grants(platform: PlatformUnitOfWorkFactory, workspace_id: str) -> list[Grant]:
    with platform() as p:
        return p.plans.grants(workspace_id)


def test_a_persons_first_workspace_gets_500_credits_for_a_month(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    first = create_workspace(factory, platform, "Globex Ltd", welcome_for=PERSON)
    [grant] = grants(platform, first.id)
    assert grant.amount == WELCOME_CREDITS == 500
    assert grant.note == "Welcome credits"
    assert grant.expires_at is not None
    assert timedelta(days=29) < grant.expires_at - utcnow() <= timedelta(days=30)


def test_a_second_workspace_for_the_same_person_gets_none(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    create_workspace(factory, platform, "Globex Ltd", welcome_for=PERSON)
    second = create_workspace(factory, platform, "Initech Ltd", welcome_for=PERSON)
    assert grants(platform, second.id) == []


def test_a_workspace_made_without_a_person_gets_none(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    assert grants(platform, create_workspace(factory, platform, "Globex Ltd").id) == []


def test_the_credits_count_on_top_of_the_allowance_and_are_gone_after_a_month(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = create_workspace(factory, platform, "Globex Ltd", welcome_for=PERSON)
    found = grants(platform, ws.id)
    now = utcnow()
    assert available(effective_entitlements(FREE, [], now), found, 0, now) == (50 + 500) * 1000
    later = now + timedelta(days=31)
    assert granted_credits(found, later) == 0
    assert available(effective_entitlements(FREE, [], later), found, 0, later) == 50 * 1000


def test_the_free_plans_monthly_allowance_is_50() -> None:
    assert FREE.monthly_credits == 50
