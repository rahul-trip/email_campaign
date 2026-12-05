"""scripts/delete_user: the owner deletes one person and everything they own (invented people)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.domain.enums import CompanySource, MembershipRole, PlatformRole, WorkspaceStatus
from outbound.services.identity import IdentityService
from scripts.delete_user import Tools, run
from tests.api.conftest import ADMIN, add_user
from tests.db.conftest import make_workspace

STAFF = "ops@platform.example"
PERSON = "pat.quill@solo.example"
OTHER = "robin.vale@solo.example"


@pytest.fixture
def app(app_and_services: tuple[FastAPI, Services]) -> FastAPI:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return app


@pytest.fixture
def solo(app: FastAPI, platform: PlatformUnitOfWorkFactory, services: Services) -> str:
    """A workspace with PERSON as its only member, and one company in it."""
    workspace_id = make_workspace(platform, "solo")
    add_user(app, PERSON, workspace_id)
    add_company(services, workspace_id)
    return workspace_id


@pytest.fixture
def services(app_and_services: tuple[FastAPI, Services]) -> Services:
    return app_and_services[1]


def add_company(services: Services, workspace_id: str) -> None:
    with services.container.uow(workspace_id) as uow:
        uow.companies.create(domain=f"{workspace_id[-6:]}.example", source=CompanySource.MANUAL)
        uow.commit()


def companies(services: Services, workspace_id: str) -> int:
    with services.container.uow(workspace_id) as uow:
        return int(uow.companies.by_domain(f"{workspace_id[-6:]}.example") is not None)


def status(platform: PlatformUnitOfWorkFactory, workspace_id: str) -> WorkspaceStatus:
    with platform() as p:
        found = p.workspaces.get(workspace_id)
        assert found is not None
        return found.status


def identity(app: FastAPI) -> IdentityService:
    service: IdentityService = app.state.identity
    return service


def call(
    app: FastAPI, *args: str, typed: str = PERSON, by: str = STAFF
) -> tuple[int, str, list[str]]:
    lines: list[str] = []
    asked: list[str] = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return typed

    code = run(
        [*args, "--by", by],
        tools=Tools(app.state.admin, app.state.identity),
        ask=ask,
        out=lines.append,
    )
    return code, "\n".join(lines), asked


def test_a_dry_run_shows_the_plan_and_changes_nothing(
    app: FastAPI, solo: str, services: Services, platform: PlatformUnitOfWorkFactory
) -> None:
    code, text, asked = call(app, PERSON)
    assert code == 0 and asked == []
    assert "deleted now, with all its data" in text and "Dry run: nothing changed" in text
    assert "1 companies" in text
    assert identity(app).account_holdings(PERSON) is not None
    assert status(platform, solo) is WorkspaceStatus.ACTIVE and companies(services, solo) == 1


def test_yes_and_the_address_again_delete_the_workspace_and_the_account(
    app: FastAPI, solo: str, services: Services, platform: PlatformUnitOfWorkFactory
) -> None:
    code, text, asked = call(app, PERSON.upper(), "--yes", typed=f" {PERSON.upper()} ")
    assert code == 0, text
    assert len(asked) == 1 and "Workspaces deleted: 1" in text
    assert status(platform, solo) is WorkspaceStatus.DELETED
    assert companies(services, solo) == 0
    assert identity(app).account_holdings(PERSON) is None
    again, text, _ = call(app, PERSON, "--yes")
    assert again == 0 and "Not found" in text


def test_a_wrong_confirmation_aborts(
    app: FastAPI, solo: str, services: Services, platform: PlatformUnitOfWorkFactory
) -> None:
    code, text, _ = call(app, PERSON, "--yes", typed="someone.else@solo.example")
    assert code == 1 and "Aborted" in text
    assert identity(app).account_holdings(PERSON) is not None
    assert status(platform, solo) is WorkspaceStatus.ACTIVE and companies(services, solo) == 1


def test_a_shared_workspace_keeps_its_other_members_and_data(
    app: FastAPI, ws: str, services: Services, platform: PlatformUnitOfWorkFactory
) -> None:
    add_user(app, PERSON, ws, MembershipRole.MEMBER)
    add_company(services, ws)
    code, text, _ = call(app, PERSON, "--yes")
    assert code == 0, text
    assert "only their membership goes" in text and "Workspaces deleted: 0" in text
    assert status(platform, ws) is WorkspaceStatus.ACTIVE and companies(services, ws) == 1
    assert [u.email for _, u in identity(app).team(ws).members] == [ADMIN]
    assert identity(app).account_holdings(PERSON) is None


def test_the_only_admin_of_a_shared_workspace_needs_include_shared(
    app: FastAPI, platform: PlatformUnitOfWorkFactory, services: Services
) -> None:
    shared = make_workspace(platform, "shared")
    add_user(app, PERSON, shared, MembershipRole.ADMIN)
    add_user(app, OTHER, shared, MembershipRole.MEMBER)
    add_company(services, shared)

    code, text, _ = call(app, PERSON, "--yes")
    assert code == 2 and "REFUSED" in text and "--include-shared" in text
    assert identity(app).account_holdings(PERSON) is not None
    assert status(platform, shared) is WorkspaceStatus.ACTIVE and companies(services, shared) == 1

    code, text, _ = call(app, PERSON, "--yes", "--include-shared")
    assert code == 0, text
    assert "1 other member(s) lose it" in text
    assert status(platform, shared) is WorkspaceStatus.DELETED
    assert companies(services, shared) == 0
    assert identity(app).account_holdings(PERSON) is None
    assert identity(app).account_holdings(OTHER) is not None  # their account stays


def test_staff_are_refused(app: FastAPI) -> None:
    add_user(app, PERSON, platform_role=PlatformRole.ADMIN)
    code, text, _ = call(app, PERSON, "--yes")
    assert code == 2 and "platform staff" in text
    assert identity(app).account_holdings(PERSON) is not None


def test_by_must_be_staff(app: FastAPI, solo: str) -> None:
    code, text, _ = call(app, PERSON, "--yes", by=ADMIN)
    assert code == 2 and "--by" in text
    assert identity(app).account_holdings(PERSON) is not None


def test_an_unknown_person_is_not_found(app: FastAPI) -> None:
    code, text, _ = call(app, "nobody@solo.example", "--yes")
    assert code == 0 and "Not found" in text


def test_open_invitations_to_the_address_go_with_it(app: FastAPI, solo: str, other_ws: str) -> None:
    staff_id = identity(app).account_holdings(STAFF)
    assert staff_id is not None
    identity(app).invite(other_ws, PERSON, MembershipRole.MEMBER, by=staff_id.user.id)
    code, text, _ = call(app, PERSON)
    assert code == 0 and "open invitations to this address: 1" in text
    code, text, _ = call(app, PERSON, "--yes")
    assert code == 0, text
    assert identity(app).team(other_ws).invitations == []
