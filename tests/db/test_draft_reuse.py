"""A lead run again keeps its draft when nothing that shapes the note changed."""

from __future__ import annotations

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanyStatus, MessageState
from tests.db.test_copy_stage import FINE, lead, run_copy_stage, set_profile
from tests.stages.fakes import GOOD_DRAFT, ScriptedLlm

C = CompanyStatus


def _again(factory: UnitOfWorkFactory, ws: str, cid: str, *, rewrite: bool = False) -> None:
    """What Research again or Rewrite does: the open draft is withdrawn, the lead goes back."""
    with factory(ws) as uow:
        company = uow.companies.get(cid)
        [message] = [m for m in uow.messages.for_company(cid) if m.state is MessageState.GENERATED]
        uow.messages.transition(
            message.id, MessageState.CANCELLED, expected_version=message.row_version
        )
        if rewrite:
            uow.messages.mark_rewrite_asked(message.id)
        uow.companies.transition(
            cid, C.EMAIL_READY, expected_version=company.row_version, reason="again"
        )
        uow.commit()


def _bodies(factory: UnitOfWorkFactory, ws: str, cid: str) -> list[str]:
    with factory(ws) as uow:
        return [m.generated_body for m in uow.messages.for_company(cid)]


def test_unchanged_inputs_keep_the_draft_and_make_no_model_call(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    set_profile(factory, ws)
    cid = lead(factory, ws)
    run_copy_stage(factory, ws, ScriptedLlm([GOOD_DRAFT], [FINE]))
    _again(factory, ws, cid)
    llm = ScriptedLlm([], [])
    run_copy_stage(factory, ws, llm)
    with factory(ws) as uow:
        states = sorted(m.state.value for m in uow.messages.for_company(cid))
    assert states == ["cancelled", "generated"]
    assert len(set(_bodies(factory, ws, cid))) == 1  # the same words


def test_a_changed_profile_writes_again(factory: UnitOfWorkFactory, ws: str) -> None:
    set_profile(factory, ws)
    cid = lead(factory, ws)
    run_copy_stage(factory, ws, ScriptedLlm([GOOD_DRAFT], [FINE]))
    _again(factory, ws, cid)
    set_profile(factory, ws, narrative="We now forecast wind output.")
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy_stage(factory, ws, llm)
    assert llm.calls  # the writer ran


def test_an_asked_for_rewrite_always_writes_again(factory: UnitOfWorkFactory, ws: str) -> None:
    set_profile(factory, ws)
    cid = lead(factory, ws)
    run_copy_stage(factory, ws, ScriptedLlm([GOOD_DRAFT], [FINE]))
    _again(factory, ws, cid, rewrite=True)
    llm = ScriptedLlm([GOOD_DRAFT], [FINE])
    run_copy_stage(factory, ws, llm)
    assert llm.calls
