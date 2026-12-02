"""Flag the emails waiting in Review whose opening is another company's news.

The copy stage now checks this before it saves a draft (``stages/copy/graph.py::check_opening``),
but emails written earlier are already in Review. This runs the same check over each waiting
email, with the lead's own research, and flags the ones that fail: the flag shows in Review and in
chat apps, and the engine no longer approves such an email by itself. It changes nothing else:
no email text, no status, no model call and no AI credits.

    uv run python -m scripts.flag_borrowed_openers --dry-run            # every workspace
    uv run python -m scripts.flag_borrowed_openers --workspace default
"""

from __future__ import annotations

import argparse

from outbound.bootstrap import build_container
from outbound.config import Settings
from outbound.db.uow import UnitOfWork
from outbound.domain.enums import MessageState
from outbound.stages.copy.graph import check_opening, opening_of_email

ACTOR = "script:flag_borrowed_openers"
WAITING = 5_000  # emails read per workspace


def recheck(uow: UnitOfWork, *, dry_run: bool) -> tuple[int, list[tuple[str, str]]]:
    """Check every email waiting in this workspace; returns how many were checked and the
    (website, reason) of those flagged (or that would be, with ``dry_run``)."""
    waiting = uow.messages.in_state(MessageState.GENERATED, WAITING)
    companies = uow.companies.get_many({m.company_id for m in waiting})
    checked = 0
    found: list[tuple[str, str]] = []
    for message in waiting:
        company = companies.get(message.company_id)
        if company is None:
            continue
        checked += 1
        issues = check_opening(
            opening_of_email(message.generated_body),
            company_name=company.name or company.domain,
            research=company.research or {},
        )
        if not issues:
            continue
        issue = issues[0]
        if dry_run or uow.messages.add_flag(message.id, issue.rule, issue.message, actor=ACTOR):
            found.append((company.domain, issue.message))
    return checked, found


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--workspace", help="one workspace by name (default: all)")
    parser.add_argument("--dry-run", action="store_true", help="say what would be flagged")
    args = parser.parse_args()

    container = build_container(Settings())
    with container.platform() as platform:
        workspaces = [
            w for w in platform.workspaces.all() if not args.workspace or w.name == args.workspace
        ]
    for workspace in workspaces:
        with container.uow(workspace.id) as uow:
            checked, found = recheck(uow, dry_run=args.dry_run)
            if not args.dry_run:
                uow.commit()
        verb = "would flag" if args.dry_run else "flagged"
        for domain, text in found:
            print(f"  {verb} {domain}: {text}")
        print(f"{workspace.name}: {verb} {len(found)} of {checked} waiting emails")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
