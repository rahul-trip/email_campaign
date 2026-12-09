"""The life of a job seeker's public proof page (ADR 0048): approving publishes it in the same
transaction, a person alone approves, every way it comes down (point 4), the state machine, and a
withdrawn page that is written again under a new token. The public address is read through
``PublicProofPages``, as the route does. Every person and company is invented."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from outbound.db.isolation import tenant_tables
from outbound.db.models import CompanyRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import Workspace
from outbound.domain.enums import (
    CandidateSourceKind,
    CompanyStatus,
    ContactStatus,
    EntityType,
    MessageState,
    ProofPageState,
    SuppressionKind,
    SuppressionReason,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.proof_page import ProofPageError
from outbound.domain.state_machines import PROOF_PAGE, IllegalTransition
from outbound.services.autoapprove import AutoApprover
from outbound.services.privacy import PrivacyService
from outbound.services.public_pages import PublicProofPages
from outbound.services.review import ReviewService
from outbound.services.workspaces import create_workspace
from tests.db.conftest import IS_POSTGRES
from tests.db.test_review_and_deliver import BODY, copy_ready
from tests.domain.test_proof_rich import PROFILE, build, rich

TOKEN = "tok-" + "a" * 28


@pytest.fixture
def seeker(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> Workspace:
    created = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)
    with factory(created.id) as uow:
        uow.own_workspace.set_sender_profile(PROFILE)
        uow.commit()
    return created


@pytest.fixture
def pages(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> PublicProofPages:
    return PublicProofPages(platform, factory)


def draft_page(
    factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com", token: str = TOKEN
) -> tuple[str, str]:
    """A company with a draft page and a note waiting for review: (company id, message id)."""
    company_id, message_id = copy_ready(factory, ws, domain=domain)
    with factory(ws) as uow:
        uow.proof_pages.save_draft(company_id, token, build(rich()).to_json(), actor="system")
        uow.commit()
    return company_id, message_id


def note_with_link(token: str = TOKEN) -> str:
    return BODY.replace("--", f"https://jobs.example/p/jo/{token}\n\n--", 1)


def live(pages: PublicProofPages, seeker: Workspace, token: str = TOKEN) -> bool:
    return pages.read(seeker.slug, token, count=False) is not None


def state_of(factory: UnitOfWorkFactory, ws: str, company_id: str) -> ProofPageState | None:
    with factory(ws) as uow:
        page = uow.proof_pages.get(company_id)
    return page.state if page else None


def event_names(factory: UnitOfWorkFactory, ws: str, company_id: str) -> list[str]:
    with factory(ws) as uow:
        return [e.type for e in uow.events.for_entities([(EntityType.COMPANY, company_id)])]


def publish(factory: UnitOfWorkFactory, ws: str, message_id: str) -> None:
    ReviewService(factory, ws).approve(message_id, edited_body=note_with_link())


# ------------------------------------------------------------------ 1. approving publishes


def test_a_draft_page_is_not_public(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, _ = draft_page(factory, seeker.id)
    assert state_of(factory, seeker.id, company_id) is ProofPageState.DRAFT
    assert not live(pages, seeker)


def test_approving_the_note_publishes_its_page_with_an_event_in_the_same_transaction(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    with factory(seeker.id) as uow:
        assert uow.messages.get(message_id).state is MessageState.APPROVED
        page = uow.proof_pages.get(company_id)
    assert page is not None and page.state is ProofPageState.PUBLISHED and page.published_at
    assert "proof_page_published" in event_names(factory, seeker.id, company_id)
    assert live(pages, seeker)


def test_a_refused_approval_publishes_nothing(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:  # the address is now on the do-not-contact list
        uow.suppressions.add(
            SuppressionKind.EMAIL, "jane@acme.com", SuppressionReason.OPT_OUT, actor="test"
        )
        uow.commit()
    with pytest.raises(Exception, match="do-not-contact"):
        publish(factory, seeker.id, message_id)
    assert state_of(factory, seeker.id, company_id) is ProofPageState.DRAFT
    assert not live(pages, seeker)


def test_a_page_that_says_a_private_term_is_not_published(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        content = uow.proof_pages.get(company_id)
        assert content is not None
        word = content.content["noticed"].split()[0]  # a word the page says
        term = {"term": word, "safe_phrase": "an internal tool"}
        uow.own_workspace.set_sender_profile({**PROFILE, "private_terms": [term]})
        uow.commit()
    with pytest.raises(ProofPageError, match="keep private"):
        publish(factory, seeker.id, message_id)
    assert state_of(factory, seeker.id, company_id) is ProofPageState.DRAFT
    assert not live(pages, seeker)
    with factory(seeker.id) as uow:
        assert uow.messages.get(message_id).state is not MessageState.APPROVED


def test_a_note_without_the_pages_address_withdraws_the_page_on_approval(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    ReviewService(factory, seeker.id).approve(message_id)  # the generated body has no link
    assert state_of(factory, seeker.id, company_id) is ProofPageState.WITHDRAWN
    assert not live(pages, seeker)


def test_auto_approval_never_publishes_a_job_seekers_page_even_when_switched_on(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        uow.session.get(CompanyRow, company_id).fit_score = 10  # type: ignore[union-attr]
        workspace = uow.workspace()
        assert workspace is not None
        uow.own_workspace.set_settings({**workspace.settings, "auto_approve_cold": True})
        uow.commit()
    counts = AutoApprover(factory, seeker.id, ReviewService(factory, seeker.id)).run()
    assert counts["approved"] == 0
    with factory(seeker.id) as uow:
        assert uow.messages.get(message_id).state is MessageState.GENERATED
    assert state_of(factory, seeker.id, company_id) is ProofPageState.DRAFT
    assert not live(pages, seeker)


# ------------------------------------------------------------------ 2. every withdrawal


def _reject(factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str) -> None:
    ReviewService(factory, ws).reject(message_id, "not a fit")


def _cancel_after_approval(
    factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str
) -> None:
    with factory(ws) as uow:
        message = uow.messages.get(message_id)
        uow.messages.transition(
            message_id, MessageState.CANCELLED, expected_version=message.row_version, actor="t"
        )
        uow.commit()


def _opt_out(factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str) -> None:
    with factory(ws) as uow:
        contact = uow.contacts.for_company(company_id)[0]
        uow.contacts.transition(contact.id, ContactStatus.OPTED_OUT, actor="t", reason="asked")
        uow.commit()


def _forget(factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str) -> None:
    PrivacyService(factory, ws).forget("jane@acme.com")


def _suppress_address(
    factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str
) -> None:
    PrivacyService(factory, ws).suppress_value("jane@acme.com")


def _suppress_domain(factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str) -> None:
    PrivacyService(factory, ws).suppress_value("acme.com")


def _suppress_company(
    factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str
) -> None:
    PrivacyService(factory, ws).suppress_company(company_id)


def _company_status_suppressed(
    factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str
) -> None:
    with factory(ws) as uow:
        company = uow.companies.get(company_id)
        uow.companies.transition(
            company_id,
            CompanyStatus.SUPPRESSED,
            expected_version=company.row_version,
            actor="t",
            reason="x",
        )
        uow.commit()


def _delete_lead(factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str) -> None:
    PrivacyService(factory, ws).delete_lead(company_id, confirm_domain="acme.com")


def _person_takes_it_down(
    factory: UnitOfWorkFactory, ws: str, company_id: str, message_id: str
) -> None:
    ReviewService(factory, ws).withdraw_page(company_id)


Cause = Callable[[UnitOfWorkFactory, str, str, str], None]

# (id, what happens, whether the note is approved first)
CAUSES: list[tuple[str, Cause, bool]] = [
    ("note_rejected", _reject, False),
    ("cancelled_after_approval", _cancel_after_approval, True),
    ("recipient_opted_out", _opt_out, True),
    ("recipient_forgotten", _forget, True),
    ("address_suppressed", _suppress_address, True),
    ("domain_suppressed", _suppress_domain, True),
    ("company_suppressed", _suppress_company, True),
    ("company_status_suppressed", _company_status_suppressed, True),
    ("lead_deleted", _delete_lead, True),
    ("person_took_it_down", _person_takes_it_down, True),
]


@pytest.mark.parametrize(("cause", "act", "approve"), CAUSES, ids=[c[0] for c in CAUSES])
def test_each_withdrawal_in_adr_0048_point_4_takes_the_address_down(
    cause: str,
    act: Cause,
    approve: bool,
    factory: UnitOfWorkFactory,
    seeker: Workspace,
    pages: PublicProofPages,
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    if approve:
        publish(factory, seeker.id, message_id)
        assert live(pages, seeker)
    else:  # a rejected note: its page was a draft, never public; still 404 and withdrawn
        assert not live(pages, seeker)
    act(factory, seeker.id, company_id, message_id)
    assert not live(pages, seeker), cause
    assert pages.read(seeker.slug, TOKEN, count=True) is None
    if cause not in ("lead_deleted",):
        assert state_of(factory, seeker.id, company_id) is ProofPageState.WITHDRAWN
        assert "proof_page_withdrawn" in event_names(factory, seeker.id, company_id)
    else:
        assert state_of(factory, seeker.id, company_id) is None  # the row went with the lead


def test_a_published_page_then_rejection_is_impossible_but_cancelled_while_waiting_keeps_the_draft(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    """A note cancelled while still waiting for review is written again, so its draft stays."""
    company_id, message_id = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        message = uow.messages.get(message_id)
        uow.messages.transition(
            message_id, MessageState.CANCELLED, expected_version=message.row_version, actor="t"
        )
        uow.commit()
    assert state_of(factory, seeker.id, company_id) is ProofPageState.DRAFT


@pytest.mark.parametrize(
    "status", [WorkspaceStatus.PAUSED, WorkspaceStatus.SUSPENDED, WorkspaceStatus.PENDING_DELETION]
)
def test_a_workspace_that_is_not_active_gives_404_and_comes_back_when_restored(
    status: WorkspaceStatus,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    seeker: Workspace,
    pages: PublicProofPages,
) -> None:
    _, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    for to in (status, WorkspaceStatus.ACTIVE):
        with platform() as directory:
            directory.workspaces.set_status(seeker.id, to)
            directory.commit()
        assert live(pages, seeker) is (to is WorkspaceStatus.ACTIVE)


def test_a_deleted_workspace_gives_404(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    seeker: Workspace,
    pages: PublicProofPages,
) -> None:
    _, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    for to in (WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED):
        with platform() as directory:
            directory.workspaces.set_status(seeker.id, to)
            directory.commit()
    assert not live(pages, seeker)


def test_withdrawing_twice_is_safe_and_the_second_changes_nothing(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    review = ReviewService(factory, seeker.id)
    review.withdraw_page(company_id)
    before = event_names(factory, seeker.id, company_id).count("proof_page_withdrawn")
    review.withdraw_page(company_id)
    assert event_names(factory, seeker.id, company_id).count("proof_page_withdrawn") == before == 1


def test_a_later_note_with_no_page_leaves_a_live_page_up(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    """A decided behaviour: the live page stands until something in point 4 happens."""
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    with factory(seeker.id) as uow:
        message = uow.messages.get(message_id)
        uow.messages.create(
            company_id=company_id,
            contact_id=message.contact_id,
            contact_email_id=message.contact_email_id,
            step=1,
            subject="a follow up",
            generated_body="A short follow up with no page.",
            lint_report={"flagged": False},
        )
        uow.commit()
    assert state_of(factory, seeker.id, company_id) is ProofPageState.PUBLISHED
    assert live(pages, seeker)


def test_saving_a_draft_never_touches_a_published_page(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.save_draft(company_id, "other-token", {}, actor="x") is None
        uow.commit()
    assert live(pages, seeker) and not live(pages, seeker, "other-token")


# ------------------------------------------------------------------ 3. the state machine

P = ProofPageState
ALLOWED = {
    (P.DRAFT, P.PUBLISHED),
    (P.DRAFT, P.WITHDRAWN),
    (P.PUBLISHED, P.WITHDRAWN),
    (P.WITHDRAWN, P.DRAFT),
}


@pytest.mark.parametrize("current", list(P))
@pytest.mark.parametrize("target", list(P))
def test_every_transition_is_allowed_or_refused_as_the_adr_says(
    current: ProofPageState, target: ProofPageState
) -> None:
    expected = (current, target) in ALLOWED
    assert PROOF_PAGE.allows(current, target) is expected
    if expected:
        PROOF_PAGE.check(current, target)
    else:
        with pytest.raises(IllegalTransition):
            PROOF_PAGE.check(current, target)


def test_the_repository_refuses_to_publish_twice_or_publish_what_is_withdrawn(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    company_id, _ = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.publish(company_id, actor="t") is True
        assert uow.proof_pages.publish(company_id, actor="t") is False  # already published
        assert uow.proof_pages.withdraw(company_id, actor="t") is True
        assert uow.proof_pages.publish(company_id, actor="t") is False  # withdrawn
        assert uow.proof_pages.withdraw(company_id, actor="t") is False  # already down
        assert uow.proof_pages.publish("no-such-company", actor="t") is False
        assert uow.proof_pages.withdraw("no-such-company", actor="t") is False
        uow.commit()


def test_a_draft_may_be_withdrawn_but_withdraw_published_leaves_a_draft_alone(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    company_id, _ = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.withdraw_published(company_id, actor="t", reason="r") is False
        assert uow.proof_pages.get(company_id).state is P.DRAFT  # type: ignore[union-attr]
        assert uow.proof_pages.withdraw(company_id, actor="t") is True
        uow.commit()


def test_a_withdrawn_page_written_again_has_a_new_token_and_the_old_address_stays_404(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    ReviewService(factory, seeker.id).withdraw_page(company_id)
    with factory(seeker.id) as uow:
        token, standing = uow.proof_pages.token_for(company_id)
        assert token != TOKEN and standing is False
        again = uow.proof_pages.save_draft(company_id, token, build(rich()).to_json(), actor="s")
        uow.commit()
    assert again is not None and again.state is P.DRAFT and again.token == token != TOKEN
    assert not live(pages, seeker, TOKEN)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.publish(company_id, actor="t")
        uow.commit()
    assert live(pages, seeker, token)
    assert not live(pages, seeker, TOKEN)  # the old address never comes back


def test_the_token_a_company_gets_depends_on_the_state_of_its_page(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    company_id, _ = draft_page(factory, seeker.id)
    with factory(seeker.id) as uow:
        assert uow.proof_pages.token_for(company_id) == (TOKEN, False)  # a draft keeps its own
        assert uow.proof_pages.publish(company_id, actor="t")
        assert uow.proof_pages.token_for(company_id) == (TOKEN, True)  # a live one too
        fresh, standing = uow.proof_pages.token_for("a-company-with-no-page")
        assert len(fresh) >= 32 and standing is False
        uow.commit()


def test_new_tokens_are_long_and_never_repeat() -> None:
    from outbound.db.repositories.proof_pages import new_token

    tokens = {new_token() for _ in range(200)}
    assert len(tokens) == 200 and all(len(t) == 32 for t in tokens)


def test_a_view_counts_only_on_a_read_that_counts_and_not_for_a_draft(
    factory: UnitOfWorkFactory, seeker: Workspace, pages: PublicProofPages
) -> None:
    company_id, message_id = draft_page(factory, seeker.id)
    assert pages.read(seeker.slug, TOKEN, count=True) is None
    publish(factory, seeker.id, message_id)

    def views() -> int:
        with factory(seeker.id) as uow:
            page = uow.proof_pages.get(company_id)
        assert page is not None
        return page.views

    assert views() == 0
    pages.read(seeker.slug, TOKEN, count=False)
    assert views() == 0
    pages.read(seeker.slug, TOKEN, count=True)
    pages.read(seeker.slug, TOKEN, count=True)
    assert views() == 2
    pages.read(seeker.slug, "wrong", count=True)
    assert views() == 2


def test_a_seller_workspace_never_serves_a_page_even_with_one_stored(
    factory: UnitOfWorkFactory,
    ws: str,
    pages: PublicProofPages,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    company_id, _ = draft_page(factory, ws)
    with factory(ws) as uow:
        assert uow.proof_pages.publish(company_id, actor="t")
        uow.commit()
    with platform() as directory:
        slug = directory.workspaces.get(ws).slug  # type: ignore[union-attr]
    assert pages.read(slug, TOKEN, count=True) is None


# ------------------------------------------------------------------ 5. row-level security

needs_postgres = pytest.mark.skipif(not IS_POSTGRES, reason="row-level security is Postgres only")


def add_source(factory: UnitOfWorkFactory, ws: str, url: str) -> None:
    with factory(ws) as uow:
        uow.candidate_sources.save(
            CandidateSourceKind.WEBSITE,
            url=url,
            filename=None,
            text="Jo builds queues.",
            facts={},
            error=None,
            actor="test",
        )
        uow.commit()


@needs_postgres
def test_both_tables_are_tenant_tables() -> None:
    tables = set(tenant_tables())
    assert {"proof_pages", "candidate_sources"} <= tables


@needs_postgres
def test_another_workspace_sees_and_changes_no_proof_page(
    factory: UnitOfWorkFactory, seeker: Workspace, platform: PlatformUnitOfWorkFactory
) -> None:
    mine = create_workspace(factory, platform, "Ann Jobs", kind=WorkspaceKind.JOB_SEEKER)
    company_id, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    with factory(mine.id) as uow:  # the other workspace, with no filter of its own at all
        assert uow.session.execute(text("SELECT count(*) FROM proof_pages")).scalar_one() == 0
        hit = uow.session.execute(text("UPDATE proof_pages SET views = 99, state = 'withdrawn'"))
        assert hit.rowcount == 0  # type: ignore[attr-defined]
        gone = uow.session.execute(text("DELETE FROM proof_pages"))
        assert gone.rowcount == 0  # type: ignore[attr-defined]
        assert uow.proof_pages.get(company_id) is None
        assert uow.proof_pages.by_token(TOKEN) is None
        assert uow.proof_pages.show(TOKEN) is None  # not even a view of someone else's page
        assert uow.proof_pages.withdraw(company_id, actor="t") is False
        uow.commit()
    with factory(seeker.id) as uow:
        page = uow.proof_pages.get(company_id)
    assert page is not None and page.state is ProofPageState.PUBLISHED and page.views == 0


@needs_postgres
def test_a_write_of_a_proof_page_or_a_source_into_another_workspace_is_refused(
    factory: UnitOfWorkFactory, seeker: Workspace, platform: PlatformUnitOfWorkFactory
) -> None:
    mine = create_workspace(factory, platform, "Ann Jobs", kind=WorkspaceKind.JOB_SEEKER)
    stamp = "now(), now()"
    with factory(mine.id) as uow, pytest.raises(DBAPIError, match="row-level security"):
        uow.session.execute(
            text(
                "INSERT INTO proof_pages (id, workspace_id, company_id, token, content, state, "
                "views, row_version, created_at, updated_at) VALUES ('p1', :other, 'c1', "
                f"'sneaky-token', '{{}}', 'published', 0, 1, {stamp})"
            ),
            {"other": seeker.id},
        )
    with factory(mine.id) as uow, pytest.raises(DBAPIError, match="row-level security"):
        uow.session.execute(
            text(
                "INSERT INTO candidate_sources (id, workspace_id, kind, url, facts, created_at, "
                "updated_at) VALUES ('s1', :other, 'website', 'https://x.example', '{}', "
                + stamp
                + ")"
            ),
            {"other": seeker.id},
        )


@needs_postgres
def test_another_workspace_sees_and_changes_no_candidate_source(
    factory: UnitOfWorkFactory, seeker: Workspace, platform: PlatformUnitOfWorkFactory
) -> None:
    mine = create_workspace(factory, platform, "Ann Jobs", kind=WorkspaceKind.JOB_SEEKER)
    add_source(factory, seeker.id, "https://jo.example")
    with factory(mine.id) as uow:
        assert uow.candidate_sources.all() == []
        assert uow.session.execute(text("SELECT count(*) FROM candidate_sources")).scalar_one() == 0
        changed = uow.session.execute(text("UPDATE candidate_sources SET text = 'hijacked'"))
        assert changed.rowcount == 0  # type: ignore[attr-defined]
        removed = uow.session.execute(text("DELETE FROM candidate_sources"))
        assert removed.rowcount == 0  # type: ignore[attr-defined]
        uow.commit()
    with factory(seeker.id) as uow:
        [source] = uow.candidate_sources.all()
    assert source.text == "Jo builds queues."


@needs_postgres
def test_the_public_reader_cannot_find_a_page_through_another_workspace(
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    seeker: Workspace,
    pages: PublicProofPages,
) -> None:
    other = create_workspace(factory, platform, "Ann Jobs", kind=WorkspaceKind.JOB_SEEKER)
    _, message_id = draft_page(factory, seeker.id)
    publish(factory, seeker.id, message_id)
    assert pages.read(other.slug, TOKEN, count=True) is None
    assert live(pages, seeker)


def test_an_edit_that_still_fails_a_check_is_checked_and_not_approved(
    factory: UnitOfWorkFactory, seeker: Workspace
) -> None:
    _, message_id = draft_page(factory, seeker.id)
    hard = (
        "Notwithstanding organisational interoperability considerations, institutional "
        "infrastructure responsibilities necessitate comprehensive multidisciplinary "
        "collaboration, notwithstanding unprecedented administrative complexities.\n\n"
        + note_with_link()
    )
    svc = ReviewService(factory, seeker.id)
    assert svc.check_text(message_id, hard)  # the check says what to change
    with pytest.raises(Exception, match="still fails a check"):
        svc.approve(message_id, edited_body=hard)
    with factory(seeker.id) as uow:
        assert uow.messages.get(message_id).state is MessageState.GENERATED
