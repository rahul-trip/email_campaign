"""The admin console's "Getting started" figures (``AdminQueries.progress``): counts for one
workspace only, read across workspaces as the platform role."""

from __future__ import annotations

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateVerdict, MessageState, RunKind
from tests.db.test_other_repos import message


def test_progress_counts_one_workspaces_runs_finds_leads_and_emails(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    with platform() as p:
        empty = p.figures.progress(ws)
    assert (empty.candidates, empty.leads, empty.in_review, empty.approved) == (0, 0, 0, 0)
    assert empty.first_run_at is None and empty.first_run_status is None

    with factory(ws) as uow:
        first, _, _ = message(uow, step=0)
        message(uow, step=1)  # a second email, still waiting in Review
        uow.messages.transition(first.id, MessageState.APPROVED, expected_version=1)
        uow.runs.queue(RunKind.PIPELINE, {})
        campaign = uow.campaigns.create("Founders", ["CEO"])
        for n in range(2):
            uow.candidates.add(
                campaign_id=campaign.id, run_id=None, name=f"Found {n}", name_key=f"found {n}",
                verdict=CandidateVerdict.REJECTED,
            )  # fmt: skip
        uow.commit()
    with factory(other_ws) as uow:  # another customer's work is never counted
        message(uow)
        uow.commit()

    with platform() as p:
        mine, theirs = p.figures.progress(ws), p.figures.progress(other_ws)
    assert (mine.candidates, mine.leads, mine.in_review, mine.approved) == (2, 1, 1, 1)
    assert mine.first_run_at is not None and mine.first_run_status == "queued"
    assert mine.last_active is not None  # the events those changes wrote
    assert (theirs.candidates, theirs.leads, theirs.in_review, theirs.approved) == (0, 1, 1, 0)
    assert theirs.first_run_at is None
