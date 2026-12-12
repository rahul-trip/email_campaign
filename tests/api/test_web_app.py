"""Which built web app ``outbound serve`` hands out (web4), and that every client-side path loads
the app's page. The built app is a stand-in ``index.html``; nothing is built."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outbound.api.app import ROOT, WEB_DIST, create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.providers.adapters.transactional_email import LogEmail

PAGE = "<!doctype html><title>the app</title>"

# Every path web4's own routers answer (web4/src/main.tsx, web4/src/app/Public.tsx):
# a workspace's pages, sign-in and the emailed links, the staff console and the public pages.
CLIENT_PATHS = [
    "/",
    "/w/acme",
    "/w/acme/",
    "/w/acme/review",
    "/w/acme/leads/0193a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b",
    "/w/acme/settings?tab=team",
    "/w/acme/runs/0193a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b",
    "/sign-in",
    "/sign-in?next=%2Fw%2Facme%2Freview",
    "/sign-in-link?token=abc123",
    "/forgot-password",
    "/reset-password?token=abc123",
    "/invite/abc123",
    "/remove-my-data",
    "/remove-my-data?token=abc123",
    "/admin",
    "/admin/workspaces",
    "/connect?request=abc123",
    "/oauth/callback?code=x&state=y",
    "/help/chat-apps",
    "/workspaces",
    "/workspaces/new",
    "/workspaces/join",
    "/welcome/job",
    "/welcome/customer",
]


def test_web4_is_the_one_web_app() -> None:
    assert WEB_DIST == ROOT / "web4" / "dist"
    assert "web_app" not in Settings.model_fields  # nothing chooses another


@pytest.mark.parametrize("stale", ["web2", "web3", "web5"])
def test_a_web_app_setting_left_behind_does_not_stop_the_app(
    stale: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # WEB_APP in Doppler or in a .env file from before web3 was retired.
    env_file = tmp_path / ".env"
    env_file.write_text(f"WEB_APP={stale}\n")
    monkeypatch.setenv("WEB_APP", stale)
    Settings(_env_file=env_file)


@pytest.fixture
def client(tmp_path: Path, engine: Engine, platform_engine: Engine) -> TestClient:
    """The app serving a stand-in build, with the MCP server and its sign-in pages on (an https
    address), so their routes are in line before the page route as in production."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(PAGE)
    (tmp_path / "assets" / "index-abc.js").write_text("// js")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "manifest.webmanifest").write_text("{}")
    (tmp_path / "sw.js").write_text("// sw")
    settings = Settings(_env_file=None, app_base_url="https://app.example.com")
    container = container_for(settings, engine, platform_engine)
    app = create_app(ServicesFactory(container), web_dist=tmp_path, email=LogEmail())
    return TestClient(app)


@pytest.mark.parametrize("path", CLIENT_PATHS)
def test_every_client_side_path_loads_the_app(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.text == PAGE
    assert response.headers["cache-control"] == "no-cache"  # always the current build


def test_the_built_files_are_served_as_themselves(client: TestClient) -> None:
    asset = client.get("/assets/index-abc.js")
    assert asset.status_code == 200 and asset.text == "// js"
    assert "immutable" in asset.headers["cache-control"]
    assert client.get("/favicon.svg").text == "<svg/>"


def test_server_paths_are_not_the_app(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/no-such-thing").status_code == 404
    proof = client.get("/p/acme/no-such-token")  # the public proof page, rendered by the server
    assert proof.status_code == 404 and PAGE not in proof.text


def test_the_manifest_and_service_worker_are_always_revalidated(client: TestClient) -> None:
    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    assert manifest.headers["cache-control"] == "no-cache"
    worker = client.get("/sw.js")
    assert worker.text == "// sw" and worker.headers["cache-control"] == "no-cache"
    assert client.get("/w/acme").headers["cache-control"] == "no-cache"
    assert client.get("/api/no-such-thing").status_code == 404
    assert client.get("/..%2f..%2fetc/passwd").text == PAGE  # never a file outside the build
