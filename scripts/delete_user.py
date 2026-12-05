"""Delete one person and everything they own: the platform owner's tool.

A workspace the person is the only member of is deleted now, with all its data
(``AdminService.schedule_deletion(now_=True)``, the same purge the worker runs). From a workspace
they share with others only their membership goes, and the workspace stays. Then the account is
deleted (``IdentityService.delete_account``): their mailboxes are disconnected, their sessions,
tokens, connected chat apps, join requests and the open invitations to their address go with it,
and the audit log keeps only the id.

If they are the only admin of a shared workspace, nothing is done unless ``--include-shared`` is
given, which deletes that whole workspace too (its other members keep their accounts). Platform
staff are never deleted here; they are removed by hand.

Nothing changes without ``--yes``: by default it prints the plan. With ``--yes`` it asks for the
email address again before deleting. Running it again on a deleted person says "not found".

    uv run python -m scripts.delete_user someone@example.com --by staff@example.com
    uv run python -m scripts.delete_user someone@example.com --by staff@example.com --yes
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from outbound.domain.enums import MembershipRole, WorkspaceStatus
from outbound.services.admin import AdminService, CustomerRow
from outbound.services.identity import AccountHoldings, IdentityError, IdentityService

NOTE = "deleted with its member's account (scripts/delete_user)"

# What happens to each workspace.
DELETE, LEAVE, REFUSE, GONE = "delete", "leave", "refuse", "gone"


@dataclass(frozen=True)
class Tools:
    admin: AdminService
    identity: IdentityService


@dataclass(frozen=True)
class Place:
    """One workspace the person belongs to, and what this run does with it."""

    workspace_id: str
    slug: str
    kind: str
    status: str
    role: MembershipRole
    members: int
    companies: int
    action: str

    def line(self) -> str:
        members = f"{self.members} member{'' if self.members == 1 else 's'}"
        what = {
            DELETE: "deleted now, with all its data",
            LEAVE: "only their membership goes; the workspace stays",
            REFUSE: "REFUSED: they are its only admin and others are in it",
            GONE: "already deleted; nothing to do",
        }[self.action]
        if self.action == DELETE and self.members > 1:
            what += f" (shared: {self.members - 1} other member(s) lose it)"
        return (
            f"  {self.slug}  {self.kind}  {self.status}  {self.role.value}  {members}  "
            f"{self.companies} companies  -> {what}"
        )


def build_tools() -> Tools:
    """The services as the API builds them (the mailbox disconnect included)."""
    from outbound.api.app import create_app_from_container
    from outbound.bootstrap import build_container
    from outbound.config import Settings

    app = create_app_from_container(build_container(Settings()))
    return Tools(app.state.admin, app.state.identity)


def plan(
    holdings: AccountHoldings, customers: dict[str, CustomerRow], *, include_shared: bool
) -> list[Place]:
    places = []
    for membership, members, admins in holdings.memberships:
        row = customers.get(membership.workspace_id)
        if row is None:  # a membership in a workspace that no longer exists
            continue
        workspace = row.workspace
        if workspace.status is WorkspaceStatus.DELETED:
            action = GONE
        elif members <= 1:
            action = DELETE
        elif membership.role is MembershipRole.ADMIN and admins <= 1:
            action = DELETE if include_shared else REFUSE
        else:
            action = LEAVE
        place = Place(
            workspace.id, workspace.slug, workspace.kind.value, workspace.status.value,
            membership.role, members, row.leads, action,
        )  # fmt: skip
        places.append(place)
    return places


def describe(holdings: AccountHoldings, places: list[Place], out: Callable[[str], None]) -> None:
    user = holdings.user
    out(f"Delete {user.email} (user {user.id}, created {user.created_at:%Y-%m-%d})")
    out("")
    out(f"Workspaces ({len(places)}):" if places else "Workspaces: none")
    for place in places:
        out(place.line())
    out("")
    out("Also deleted with the account:")
    out(f"  sessions: {holdings.sessions}")
    out(f"  personal MCP tokens: {holdings.personal_tokens}")
    out(f"  chat apps connected (OAuth): {holdings.chat_apps}")
    out(f"  open invitations to this address: {holdings.invitations}")
    out(f"  pending join requests: {holdings.join_requests}")
    out("")


def find_staff(admin: AdminService, email: str) -> str | None:
    address = email.strip().lower()
    for row in admin.users(address):
        if row.user.email == address and row.user.platform_role is not None:
            return row.user.id
    return None


def run(
    argv: Sequence[str] | None = None,
    *,
    tools: Tools | None = None,
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("email", help="the person to delete")
    parser.add_argument("--by", required=True, help="your own platform staff account's email")
    parser.add_argument("--yes", action="store_true", help="delete (otherwise: only the plan)")
    parser.add_argument(
        "--include-shared",
        action="store_true",
        help="also delete a shared workspace whose only admin they are",
    )
    args = parser.parse_args(argv)
    email = args.email.strip().lower()
    tools = tools or build_tools()

    staff_id = find_staff(tools.admin, args.by)
    if staff_id is None:
        out("--by must be an existing platform staff account.")
        return 2
    holdings = tools.identity.account_holdings(email)
    if holdings is None:
        out(f"Not found: there is no account for {email}. Nothing to do.")
        return 0
    if holdings.user.platform_role is not None:
        out(
            f"Refused: {email} is platform staff ({holdings.user.platform_role.value}). "
            "Staff are removed by hand."
        )
        return 2

    customers = {row.workspace.id: row for row in tools.admin.customers()}
    places = plan(holdings, customers, include_shared=args.include_shared)
    describe(holdings, places, out)
    if any(p.action == REFUSE for p in places):
        out(
            "Refused: they are the only admin of a shared workspace. Make someone else its "
            "admin first, or pass --include-shared to delete that whole workspace too."
        )
        return 2
    if not args.yes:
        out("Dry run: nothing changed. Run again with --yes to delete.")
        return 0

    try:
        typed = ask(f"Type {email} again to confirm: ")
    except EOFError:
        typed = ""
    if typed.strip().lower() != email:
        out("Aborted: that is not the same address. Nothing changed.")
        return 1

    deleted = 0
    for place in places:
        if place.action == DELETE:
            tools.admin.schedule_deletion(place.workspace_id, by=staff_id, note=NOTE, now_=True)
            deleted += 1
            out(f"Deleted workspace {place.slug}.")
    try:
        done = tools.identity.delete_account(holdings.user.id, by=staff_id)
    except IdentityError as error:
        out(f"The account was not deleted: {error.detail}")
        return 1
    left = sum(1 for p in places if p.action == LEAVE)
    out(
        f"Done. Workspaces deleted: {deleted}; memberships removed from shared workspaces: "
        f"{left}; mailboxes disconnected: {done.mailboxes}; sessions: {holdings.sessions}; "
        f"personal tokens: {holdings.personal_tokens}; chat apps: {holdings.chat_apps}; "
        f"invitations: {holdings.invitations}; join requests: {holdings.join_requests}. "
        "The account is deleted."
    )
    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
