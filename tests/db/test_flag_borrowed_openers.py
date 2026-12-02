"""The recheck of emails already waiting: it flags borrowed openers and changes nothing else."""

from __future__ import annotations

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanySource, ContactSource, MessageState, Provenance
from scripts.flag_borrowed_openers import recheck
from tests.stages.test_copy_graph import BACKGROUND

ISLO = "Hi Jane,\n\nThis week Islo raised $15M from Insight Partners. Worth a chat?\n\nSam\n\n--\nf"
OWN = "Hi Jane,\n\nAcme opened a Leeds office last month. Worth a chat?\n\nSam\n\n--\nfooter"
CLEAN = {"flagged": False, "issues": []}


def waiting(factory: UnitOfWorkFactory, ws: str, domain: str, body: str) -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL, name="Acme")
        research = {
            "summary": "Solar fleet operator",
            "news": ["Leeds office"],
            "triggers": [BACKGROUND],
        }
        uow.companies.update_fields(
            company.id,
            {"research": research},
            actor="system",
            expected_version=company.row_version,
        )
        contact = uow.contacts.add(company.id, rank=1, source=ContactSource.SITE, full_name="J D")
        address = uow.emails.add(
            contact.id, f"jane@{domain}", Provenance.API_DATABASE, is_primary=True
        )
        message = uow.messages.create(
            company_id=company.id,
            contact_id=contact.id,
            contact_email_id=address.id,
            step=0,
            subject="s",
            generated_body=body,
            lint_report=dict(CLEAN),
        )
        uow.commit()
        return message.id


def test_only_a_borrowed_opener_is_flagged_and_nothing_else_changes(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    bad = waiting(factory, ws, "bad.com", ISLO)
    good = waiting(factory, ws, "good.com", OWN)
    with factory(ws) as uow:
        checked, found = recheck(uow, dry_run=True)
        assert checked == 2 and [d for d, _ in found] == ["bad.com"]
        assert uow.messages.get(bad).lint_report == CLEAN  # a dry run changes nothing
    with factory(ws) as uow:
        recheck(uow, dry_run=False)
        uow.commit()
    with factory(ws) as uow:
        flagged, clean = uow.messages.get(bad), uow.messages.get(good)
        assert flagged.lint_report is not None and flagged.lint_report["flagged"] is True
        assert flagged.lint_report["issues"][0]["rule"] == "borrowed_opener"
        assert flagged.state is MessageState.GENERATED and flagged.generated_body == ISLO
        assert clean.lint_report == CLEAN
    with factory(ws) as uow:  # running it again adds nothing
        assert recheck(uow, dry_run=False)[1] == []
