from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from outbound.api.deps import Services, record_activity, require, services
from outbound.api.errors import ApiError
from outbound.api.routers.proof import edit_of, page_out
from outbound.api.schemas import (
    ApproveIn,
    ApprovePassingIn,
    ApprovePassingOut,
    CheckIn,
    CheckOut,
    CompanyOut,
    ContactOut,
    EmailOut,
    HistoryOut,
    MessageOut,
    ProofPageEditIn,
    ProofWarningOut,
    RejectIn,
    ReviewDetailOut,
    ReviewItemOut,
    ReviseIn,
    RevisionOut,
    SkipOut,
    SkippedOut,
)
from outbound.db.types import utcnow
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory, ProofPageState
from outbound.domain.job_roles import best_role
from outbound.domain.permissions import Permission as P
from outbound.domain.vendor_words import plain_report
from outbound.logging import get_logger
from outbound.services.review import QueueItem

router = APIRouter(prefix="/api/review", tags=["review"])
log = get_logger(__name__)


_PAGE_REASONS = {"no_https", "nothing_to_show", "not_supported", "failed_check"}


def _page_reason(item: QueueItem) -> str | None:
    """Why this note has no page (None when it has one, or is a seller's): the reason the writer
    left it off, or ``removed`` when the person withdrew a page the note once had."""
    if item.proof_page is not None:
        return "removed" if item.proof_page.state.value == "withdrawn" else None
    said = (item.message.snippets or {}).get("proof_page_reason")
    return said if said in _PAGE_REASONS else None


def _reason(item: QueueItem) -> str | None:
    """One line on why this company is worth a look: the first must-have research found met,
    with its evidence, else the fit reason. For a job seeker's slim list only."""
    research = item.company.research or {}
    qualification = research.get("qualification")
    rows = qualification.get("criteria") if isinstance(qualification, dict) else None
    for c in rows or []:
        if (
            isinstance(c, dict)
            and c.get("kind") == "must_have"
            and c.get("verdict") == "met"
            and c.get("evidence")
        ):
            text = f"{c.get('criterion', '')}: {c['evidence']}".strip(": ")
            return text if len(text) <= 200 else text[:197].rstrip() + "..."
    return (item.company.fit_reason or "").strip() or None


def _item(item: QueueItem, *, slim: bool = False, reason: bool = False) -> ReviewItemOut:
    contact = ContactOut.model_validate(
        {**item.contact.__dict__, "emails": [EmailOut.model_validate(item.address)]}
    )
    company = CompanyOut.model_validate(item.company)
    if slim:  # the lead's whole research record is most of an item's size
        company = company.model_copy(update={"research": None, "research_answers": None})
    message = MessageOut.model_validate(item.message)
    message.lint_report = plain_report(message.lint_report)
    return ReviewItemOut(
        message=message,
        company=company,
        contact=contact,
        flagged=item.flagged,
        skips=[SkipOut.model_validate(s) for s in item.skips],
        proof_page=page_out(item.proof_page, item.proof_address),
        proof_page_reason=_page_reason(item),
        reason=_reason(item) if reason else None,
        best_role=best_role(
            item.company.research,
            f"{item.message.subject}\n{item.message.final_body or item.message.generated_body}",
        ),
    )


@router.get("", response_model=list[ReviewItemOut], dependencies=[Depends(require(P.REVIEW_READ))])
def queue(
    svc: Annotated[Services, Depends(services)],
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    best: bool = False,
    slim: bool = False,
) -> list[ReviewItemOut]:
    """The emails waiting for review. ``best`` puts the best-fitting lead's first instead of the
    oldest; ``limit`` keeps only the first few; ``slim`` leaves out each lead's research record
    (for a page that only shows who and what, such as Today)."""
    items = svc.review.queue(limit, best_first=best)
    why = slim and svc.seeker.job_seeker()  # the reason line is a job seeker's only
    return [_item(i, slim=slim, reason=why) for i in items]


@router.post(
    "/approve-passing",
    response_model=ApprovePassingOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def approve_passing(
    body: ApprovePassingIn, svc: Annotated[Services, Depends(services)]
) -> ApprovePassingOut:
    """Approve those of the named notes that pass every check (job-seeker workspaces only). A
    flagged note, one relying on a skipped check and one with a page not yet looked at are left,
    each with the reason. Approving saves a draft in the mailbox; nothing is sent."""
    if not svc.seeker.job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")
    approved, skipped = svc.review.approve_passing(body.ids)
    for _ in approved:
        record_activity(
            svc, act.DRAFT_APPROVED, ActivityCategory.REVIEW,
            edited=False, step=1, has_proof_page=False, batch=True,
        )  # fmt: skip
    return ApprovePassingOut(
        approved=approved, skipped=[SkippedOut(id=i, why=w) for i, w in skipped]
    )


@router.get(
    "/{message_id}", response_model=ReviewDetailOut, dependencies=[Depends(require(P.REVIEW_READ))]
)
def show(message_id: str, svc: Annotated[Services, Depends(services)]) -> ReviewDetailOut:
    detail = svc.review.show(message_id)
    return ReviewDetailOut(
        item=_item(detail.item),
        notes=detail.notes,
        history=[HistoryOut.model_validate(h) for h in detail.history],
    )


@router.post(
    "/{message_id}/approve",
    response_model=MessageOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def approve(
    message_id: str, body: ApproveIn, svc: Annotated[Services, Depends(services)]
) -> MessageOut:
    started = utcnow()
    message = svc.review.approve(
        message_id,
        edited_body=body.edited_body,
        expected_version=body.row_version,
        acknowledge_skips=body.acknowledge_skips,
        acknowledge_flag=body.acknowledge_flag,
    )
    published = _published_since(svc, message.company_id, started)
    record_activity(
        svc, act.DRAFT_APPROVED, ActivityCategory.REVIEW,
        edited=body.edited_body is not None, step=message.step, has_proof_page=published,
    )  # fmt: skip
    if published:
        record_activity(svc, act.PROOF_PAGE_PUBLISHED, ActivityCategory.REVIEW)
    return MessageOut.model_validate(message)


@router.post(
    "/{message_id}/rewrite",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def rewrite(message_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    """Throw this email away and have the next run write a new one to the same person.

    The email is cancelled and the lead goes straight back to the copy step (same person and
    address, nothing searched again), which writes it again under the current profile rules.
    """
    return CompanyOut.model_validate(svc.review.rewrite(message_id))


@router.post(
    "/{message_id}/revise",
    response_model=RevisionOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def revise(
    message_id: str, body: ReviseIn, svc: Annotated[Services, Depends(services)]
) -> RevisionOut:
    """Rewrite the email as the operator asks. Nothing is saved until they approve it."""
    revision = svc.review.revise(message_id, body.instructions, current=body.current_body)
    record_activity(svc, act.DRAFT_REVISED, ActivityCategory.REVIEW)
    report = revision.report.to_json()
    return RevisionOut(body=revision.body, lint_report=plain_report(report) or report)


@router.post(
    "/{message_id}/check",
    response_model=CheckOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def check(message_id: str, body: CheckIn, svc: Annotated[Services, Depends(services)]) -> CheckOut:
    """Re-run the checks on a person's edited text. Nothing is saved or refused here."""
    reasons = svc.review.check_text(message_id, body.body)
    return CheckOut(passes=not reasons, reasons=reasons)


@router.post(
    "/{message_id}/reject",
    response_model=MessageOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def reject(
    message_id: str, body: RejectIn, svc: Annotated[Services, Depends(services)]
) -> MessageOut:
    message = svc.review.reject(message_id, body.reason)
    record_activity(svc, act.DRAFT_REJECTED, ActivityCategory.REVIEW, step=message.step)
    return MessageOut.model_validate(message)


@router.put(
    "/{message_id}/page",
    response_model=ReviewItemOut,
    dependencies=[Depends(require(P.REVIEW_WRITE))],
)
def edit_page(
    message_id: str, body: ProofPageEditIn, svc: Annotated[Services, Depends(services)]
) -> ReviewItemOut:
    """Edit the proof page beside a note that waits for review (the same edit as
    ``PUT /api/companies/{id}/proof-page``). 409 once the note is decided; ``proof_page.warnings``
    names statements about the person that the profile does not give."""
    item, warnings = svc.review.edit_page(
        message_id, edit_of(body), restore=body.restore, expected_version=body.row_version
    )
    record_activity(svc, act.PROOF_PAGE_EDITED, ActivityCategory.REVIEW, restore=body.restore)
    out = _item(item)
    if out.proof_page is not None:
        out.proof_page.warnings = [ProofWarningOut(field=w.field, text=w.text) for w in warnings]
    return out


def _published_since(svc: Services, company_id: str, since: datetime) -> bool:
    """Whether approving just published the lead's proof page (for the activity log only)."""
    try:
        page, _ = svc.review.proof_page(company_id)
    except Exception:  # the approval is done; this read only feeds the activity log
        log.warning("proof_page_check_failed", company_id=company_id, exc_info=True)
        return False
    return (
        page is not None
        and page.state is ProofPageState.PUBLISHED
        and page.published_at is not None
        and page.published_at >= since
    )
