"""Emptying a workspace's leads removes a lead taken all the way to a draft, with its people,
addresses, messages, runs and events, and keeps the profile, campaign and suppressions."""

from __future__ import annotations

from sqlalchemy import Engine

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import SuppressionKind, SuppressionReason
from tests.db.test_forget import occurrences
from tests.db.test_privacy import ADDRESS, drafted_lead
from tests.stages.world import World


def test_a_drafted_lead_and_everything_found_for_it_goes(
    owner_engine: Engine, engine: Engine, factory: UnitOfWorkFactory, ws: str
) -> None:
    drafted_lead(engine, factory, ws, World())
    with factory(ws) as uow:
        uow.suppressions.add(SuppressionKind.DOMAIN, "optedout.com", SuppressionReason.MANUAL)
        uow.commit()
    assert "contact_emails.email" in occurrences(owner_engine, ADDRESS)

    with factory(ws) as uow:
        counts = uow.erasure.purge_leads()
        uow.commit()

    assert counts["companies"] == 1 and counts["contacts"] >= 1 and counts["messages"] >= 1
    assert counts["runs"] >= 1 and counts["events"] >= 1
    # No workspace table still holds the address; the shared lead directory (no workspace link,
    # kept on purpose) may.
    left = {t for t in occurrences(owner_engine, ADDRESS) if not t.startswith("directory_")}
    assert left == set()
    with factory(ws) as uow:
        assert uow.companies.search(archived=None)[1] == 0
        assert uow.workspace().sender_profile  # type: ignore[union-attr]
        assert uow.campaigns.by_name("default") is not None
        assert uow.suppressions.is_domain_suppressed("optedout.com")
