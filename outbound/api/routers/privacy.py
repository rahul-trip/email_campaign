from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from outbound.api.deps import Services, record_activity, record_audit, require, services
from outbound.api.schemas import DeleteLeadIn, DeleteLeadOut, ForgetIn, PrivacyOut
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory
from outbound.domain.permissions import Permission as P
from outbound.services.privacy import PrivacyResult

router = APIRouter(prefix="/api", tags=["privacy"])


def _out(result: PrivacyResult) -> PrivacyOut:
    return PrivacyOut(
        found=result.found,
        messages_cancelled=result.messages_cancelled,
        drafts_deleted=result.drafts_deleted,
        drafts_left=list(result.drafts_left),
    )


@router.post(
    "/privacy/forget", response_model=PrivacyOut, dependencies=[Depends(require(P.PRIVACY_FORGET))]
)
def forget(body: ForgetIn, svc: Annotated[Services, Depends(services)]) -> PrivacyOut:
    """Erase a person: suppress the address for good and remove what identifies them."""
    result = svc.privacy.forget(body.email)
    record_activity(
        svc, act.DATA_FORGOTTEN, ActivityCategory.ACCOUNT,
        found=result.found, messages_cancelled=result.messages_cancelled,
        drafts_deleted=result.drafts_deleted,
    )  # fmt: skip
    record_audit(
        svc, "data_forgotten", found=result.found, messages_cancelled=result.messages_cancelled,
        drafts_deleted=result.drafts_deleted,
    )  # fmt: skip
    return _out(result)


@router.post(
    "/companies/{company_id}/delete",
    response_model=DeleteLeadOut,
    dependencies=[Depends(require(P.LEADS_DELETE))],
)
def delete_lead(
    company_id: str, body: DeleteLeadIn, svc: Annotated[Services, Depends(services)]
) -> DeleteLeadOut:
    """Permanently delete a lead. The body must repeat the lead's domain to confirm."""
    result = svc.privacy.delete_lead(
        company_id,
        confirm_domain=body.confirm_domain,
        also_suppress_domain=body.also_suppress_domain,
    )
    record_activity(svc, act.LEAD_DELETED, ActivityCategory.ACCOUNT, count=result.contacts_removed)
    record_audit(
        svc,
        "lead_deleted",
        target_type="company",
        target_id=company_id,
        contacts_removed=result.contacts_removed,
        messages_removed=result.messages_removed,
        suppressed=result.domain_suppressed,
    )
    return DeleteLeadOut(
        domain=result.domain,
        contacts_removed=result.contacts_removed,
        messages_removed=result.messages_removed,
        drafts_deleted=result.drafts_deleted,
        drafts_left=list(result.drafts_left),
        domain_suppressed=result.domain_suppressed,
    )


@router.post(
    "/contacts/{contact_id}/suppress",
    response_model=PrivacyOut,
    dependencies=[Depends(require(P.SUPPRESSIONS_WRITE))],
)
def suppress_contact(contact_id: str, svc: Annotated[Services, Depends(services)]) -> PrivacyOut:
    """Never contact this person again; their unsent emails are cancelled."""
    result = svc.privacy.suppress_contact(contact_id)
    record_activity(svc, act.CONTACT_SUPPRESSED, ActivityCategory.ACCOUNT)
    record_audit(svc, "contact_suppressed", target_type="contact", target_id=contact_id)
    return _out(result)


@router.post(
    "/companies/{company_id}/suppress",
    response_model=PrivacyOut,
    dependencies=[Depends(require(P.SUPPRESSIONS_WRITE))],
)
def suppress_company(company_id: str, svc: Annotated[Services, Depends(services)]) -> PrivacyOut:
    """Never contact anyone at this company's domain again."""
    result = svc.privacy.suppress_company(company_id)
    record_activity(svc, act.COMPANY_SUPPRESSED, ActivityCategory.ACCOUNT)
    record_audit(svc, "company_suppressed", target_type="company", target_id=company_id)
    return _out(result)
