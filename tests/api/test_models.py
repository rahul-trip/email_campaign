"""Models staff add in the console: everything needed to call one, its own key and charges, and
which one is the default (and which writes emails), live without a restart."""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.config import Settings
from outbound.domain.enums import PlatformRole
from outbound.domain.errors import InvalidInput
from outbound.services.vendors import VendorService
from tests.api.conftest import Api, add_user, sign_in
from tests.api.test_admin import audited

STAFF = "models@platform.example"
KEY = "placeholder-model-key-9876"
DEEPSEEK = {
    "label": "DeepSeek V3 on DeepInfra",
    "provider": "openai_compatible",
    "model": "deepseek-ai/DeepSeek-V3",
    "base_url": "https://api.deepinfra.com/v1/openai",
    "temperature": 0.5,
    "max_tokens": 6000,
    "reasoning_effort": "",
    "input_usd": 0.03,
    "output_usd": 0.11,
    "api_key": KEY,
}


def provider(refuse: str = "") -> httpx.Client:
    """A stand-in provider for the call that checks a save: it answers OK, or refuses any request
    carrying ``refuse`` with a 400 saying so."""

    def answer(request: httpx.Request) -> httpx.Response:
        if refuse and refuse in request.content.decode():
            return httpx.Response(400, json={"error": {"message": f"`{refuse}` is not valid"}})
        reply = {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 1}}  # fmt: skip
        return httpx.Response(200, json=reply)

    return httpx.Client(transport=httpx.MockTransport(answer))


@pytest.fixture(autouse=True)
def stand_in_provider(app_and_services: tuple[FastAPI, Services]) -> None:
    app_and_services[0].state.vendors.llm_client = provider()


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


def service(services: Services, base: Settings | None = None) -> VendorService:
    return VendorService(services.container.platform, base or Settings(_env_file=None))


def test_the_form_knows_every_kind_of_provider(staff: Api) -> None:
    listing = staff.get("/api/admin/vendors").json()
    providers = {p["code"]: p for p in listing["providers"]}
    assert set(providers) == {
        "openai_compatible", "openai", "anthropic", "gemini", "ollama", "github_copilot",
    }  # fmt: skip
    assert providers["openai_compatible"]["needs_base_url"] is True
    assert providers["ollama"]["needs_key"] is False
    assert providers["openai"]["default_base_url"].startswith("https://")
    assert listing["models"] == [] and listing["default_model"] == ""


def test_a_model_is_added_with_its_own_key_never_shown_and_audited(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    out = staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    assert out.status_code == 200 and KEY not in out.text
    [model] = out.json()["models"]
    assert (model["code"], model["provider"], model["key"]) == (
        "deepseek-v3",
        "openai_compatible",
        "••••9876",
    )
    assert (model["input_usd"], model["output_usd"]) == (0.03, 0.11)
    # Changing it without a key keeps the key.
    changed = staff.put(
        "/api/admin/models/deepseek-v3", json={**DEEPSEEK, "temperature": 0.2, "api_key": None}
    ).json()["models"][0]
    assert changed["temperature"] == 0.2 and changed["key"] == "••••9876"
    entries = audited(services, "model_saved")
    assert len(entries) == 2 and KEY not in str(entries)


def test_a_copy_uses_the_originals_stored_key_without_it_reaching_the_browser(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    copy = {**DEEPSEEK, "label": "DeepSeek R1", "model": "deepseek-ai/DeepSeek-R1", "api_key": None}
    out = staff.put("/api/admin/models/deepseek-r1", json={**copy, "key_from": "deepseek-v3"})
    assert out.status_code == 200 and KEY not in out.text
    models = {m["code"]: m for m in out.json()["models"]}
    assert models["deepseek-r1"]["key"] == "••••9876"
    assert models["deepseek-r1"]["model"] == "deepseek-ai/DeepSeek-R1"
    with services.container.platform() as p:
        assert p.vendor_keys.current()["model:deepseek-r1"] == [KEY]
    [entry] = [e for e in audited(services, "model_saved") if e["target_id"] == "deepseek-r1"]
    assert entry["data"]["key_copied_from"] == "deepseek-v3" and KEY not in str(entry["data"])


def test_a_copy_never_takes_a_key_to_another_host_or_over_an_existing_model(staff: Api) -> None:
    staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    staff.put("/api/admin/models/other", json={**DEEPSEEK, "label": "Other"})
    elsewhere = {**DEEPSEEK, "base_url": "https://elsewhere.example/v1", "api_key": None}
    refused = staff.put("/api/admin/models/moved", json={**elsewhere, "key_from": "deepseek-v3"})
    assert refused.status_code == 422 and "same provider and base URL" in refused.text
    clash = {**DEEPSEEK, "api_key": None, "key_from": "deepseek-v3"}
    assert staff.put("/api/admin/models/other", json=clash).status_code == 422
    missing = staff.put("/api/admin/models/x", json={**clash, "key_from": "nope"})
    assert missing.status_code == 422 and "no model 'nope'" in missing.text


def test_a_model_must_say_everything_its_provider_needs(staff: Api) -> None:
    url = "/api/admin/models/m1"
    assert staff.put(url, json={**DEEPSEEK, "base_url": ""}).status_code == 422  # compatible
    assert staff.put(url, json={**DEEPSEEK, "provider": "nonsense"}).status_code == 422
    assert staff.put(url, json={**DEEPSEEK, "base_url": "ftp://x"}).status_code == 422
    assert staff.put(url, json={**DEEPSEEK, "reasoning_effort": "max"}).status_code == 422
    keyless = staff.put(url, json={**DEEPSEEK, "api_key": None})
    assert keyless.status_code == 200  # saved; it cannot be the default without a key
    choose = {"default_model": "m1"}
    assert staff.put("/api/admin/models/default", json=choose).status_code == 422
    assert staff.put("/api/admin/models/bad code", json=DEEPSEEK).status_code == 422
    local = {**DEEPSEEK, "provider": "ollama", "base_url": "", "model": "llama3", "api_key": None}
    assert staff.put("/api/admin/models/local", json=local).status_code == 200  # needs no key


def test_the_default_model_drives_every_model_call_and_its_price_counts(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    writer = {**DEEPSEEK, "label": "R1 writer", "model": "deepseek-ai/DeepSeek-R1", "api_key": None}
    staff.put("/api/admin/models/deepseek-r1", json=writer)
    before, _ = service(services).effective_settings()
    assert before.llm_model != DEEPSEEK["model"]  # nothing chosen: the environment's settings
    chosen = staff.put(
        "/api/admin/models/default",
        json={
            "default_model": "deepseek-v3",
            "writer_model": "deepseek-r1",
            "extract_model": "deepseek-r1",
        },
    ).json()
    assert (chosen["default_model"], chosen["writer_model"], chosen["extract_model"]) == (
        "deepseek-v3",
        "deepseek-r1",
        "deepseek-r1",
    )
    live, _ = service(services).effective_settings()
    assert (live.llm_provider, live.llm_model, live.llm_base_url) == (
        "openai_compatible",
        "deepseek-ai/DeepSeek-V3",
        "https://api.deepinfra.com/v1/openai",
    )
    assert (live.llm_temperature, live.llm_max_tokens) == (0.5, 6000)
    assert live.llm_copy_model == "deepseek-ai/DeepSeek-R1"
    assert live.llm_extract_model == "deepseek-ai/DeepSeek-R1"
    assert live.llm_api_key.get_secret_value() == KEY
    with services.container.platform() as p:
        settings, _ = p.settings.get()
    assert live.llm_prices["deepseek-ai/DeepSeek-V3"] == (30_000, 110_000)  # $0.03 and $0.11
    assert settings.charge("deepseek-ai/DeepSeek-V3") is None  # no credit charge any more
    assert len(audited(services, "models_chosen")) == 1


def test_a_chosen_model_cannot_be_removed_and_unknown_or_mismatched_choices_are_refused(
    staff: Api,
) -> None:
    staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    other = {**DEEPSEEK, "provider": "openai", "base_url": "", "model": "gpt-5"}
    staff.put("/api/admin/models/gpt", json=other)
    choose = "/api/admin/models/default"
    assert staff.put(choose, json={"default_model": "ghost"}).status_code == 422
    assert staff.put(choose, json={"writer_model": "gpt"}).status_code == 422  # no default
    assert staff.put(choose, json={"extract_model": "gpt"}).status_code == 422  # no default
    mismatched = {"default_model": "deepseek-v3", "writer_model": "gpt"}
    assert staff.put(choose, json=mismatched).status_code == 422  # another provider
    mismatched = {"default_model": "deepseek-v3", "extract_model": "gpt"}
    assert staff.put(choose, json=mismatched).status_code == 422  # another provider
    staff.put(choose, json={"default_model": "deepseek-v3"})
    assert staff.delete("/api/admin/models/deepseek-v3").status_code == 422
    assert staff.delete("/api/admin/models/gpt").status_code == 200
    back = staff.put(choose, json={"default_model": ""}).json()  # back to the environment's
    assert back["default_model"] == "" and [m["code"] for m in back["models"]] == ["deepseek-v3"]


def test_testing_a_model_makes_one_tiny_call_with_its_own_settings(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    staff.put("/api/admin/models/deepseek-v3", json=DEEPSEEK)
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        reply = {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 1}}  # fmt: skip
        return httpx.Response(200, json=reply)

    client = httpx.Client(transport=httpx.MockTransport(answer))
    result = service(services).test_model("deepseek-v3", by=None, client=client)
    assert result.ok is True
    [request] = seen
    assert str(request.url).startswith("https://api.deepinfra.com/v1/openai")
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert b"deepseek-ai/DeepSeek-V3" in request.content


def test_platform_staff_without_keys_rights_and_customers_cannot_touch_models(api: Api) -> None:
    assert api.put("/api/admin/models/x", json=DEEPSEEK).status_code == 403
    assert api.put("/api/admin/models/default", json={"default_model": ""}).status_code == 403


def test_a_reasoning_model_whose_test_reply_runs_long_still_counts_as_working(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    staff.put("/api/admin/models/deepseek-v3", json={**DEEPSEEK, "max_tokens": 40000})
    bodies: list[bytes] = []

    def answer(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        reply = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 40000}}  # fmt: skip
        return httpx.Response(200, json=reply)

    client = httpx.Client(transport=httpx.MockTransport(answer))
    result = service(services).test_model("deepseek-v3", by=None, client=client)
    assert result.ok is True and "token limit" in result.message
    assert b'"max_tokens":40000' in bodies[0].replace(b" ", b"")  # the model's own limit, not 8


def test_a_model_of_another_provider_never_borrows_the_shared_key(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    """The shared key belongs to the environment's provider; an Anthropic model without its own
    key would send it to Anthropic and get a 401 on every call."""
    _, services = app_and_services
    base = Settings(_env_file=None, llm_provider="openai_compatible", llm_api_key=KEY)
    claude = {**DEEPSEEK, "provider": "anthropic", "base_url": "", "model": "claude-x"}
    staff.put("/api/admin/models/claude", json={**claude, "api_key": None})
    vendors = service(services, base)
    with pytest.raises(InvalidInput, match="no API key of its own"):
        vendors.choose_models("claude", "", by=None)
    with pytest.raises(InvalidInput, match="no API key of its own"):
        vendors.test_model("claude", by=None)
    staff.put("/api/admin/models/claude", json=claude)  # now with its own key
    vendors.choose_models("claude", "", by=None)


def test_an_anthropic_model_posts_to_v1_with_its_own_headers_even_from_a_bare_host(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    claude = {**DEEPSEEK, "provider": "anthropic", "base_url": "https://api.anthropic.com"}
    staff.put("/api/admin/models/claude", json={**claude, "model": "claude-x"})
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        reply = {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 1}}  # fmt: skip
        return httpx.Response(200, json=reply)

    client = httpx.Client(transport=httpx.MockTransport(answer))
    assert service(services).test_model("claude", by=None, client=client).ok is True
    [request] = seen
    assert str(request.url) == "https://api.anthropic.com/v1/chat/completions"
    assert request.headers["x-api-key"] == KEY
    assert request.headers["anthropic-version"]


def test_a_model_may_take_no_temperature(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    saved = staff.put("/api/admin/models/deepseek-v3", json={**DEEPSEEK, "temperature": None})
    assert saved.status_code == 200 and saved.json()["models"][0]["temperature"] is None
    staff.put(
        "/api/admin/models/default",
        json={"default_model": "deepseek-v3", "writer_model": "", "extract_model": ""},
    )
    live, _ = service(services).effective_settings()
    assert live.llm_temperature is None


def test_a_save_the_provider_refuses_names_the_field_to_change(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    app.state.vendors.llm_client = provider("temperature")
    refused = staff.put("/api/admin/models/claude", json=DEEPSEEK)
    assert refused.status_code in (400, 422)
    assert "leave Temperature empty" in refused.text
    assert staff.put("/api/admin/models/claude", json={**DEEPSEEK, "temperature": None}).is_success


def test_a_refusal_naming_no_field_of_ours_says_what_the_provider_said(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    app.state.vendors.llm_client = provider("deepseek-ai/DeepSeek-V3")
    refused = staff.put("/api/admin/models/x", json=DEEPSEEK)
    assert "The provider refused these settings: `deepseek-ai/DeepSeek-V3` is not valid" in (
        refused.text
    )


def test_a_key_or_connection_failure_does_not_block_a_save(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    app.state.vendors.llm_client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(401))
    )
    assert staff.put("/api/admin/models/x", json=DEEPSEEK).is_success
