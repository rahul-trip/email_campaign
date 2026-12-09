"""The admin notice board, the draft model setting and the "reply cut off" events."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.platform_issues import IssueKind, ReplyIssue
from outbound.providers.errors import ProviderError
from outbound.providers.llm_json import ask_object, set_issue_sink
from outbound.providers.ports import LlmResult
from tests.api.conftest import Api, add_user, sign_in
from tests.api.test_admin import audited
from tests.api.test_models import (  # noqa: F401
    DEEPSEEK,
    service,
    staff,
    stand_in_provider,
)

SECRET = "TOP-SECRET-PROMPT jane@example.com"


class Cutter:
    """A model that is cut off once, then answers."""

    name, model, max_tokens = "fake", "tiny-1", 123

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, system: str, user: str, **_: object):  # type: ignore[no-untyped-def]
        self.calls += 1
        if self.calls == 1:
            raise ProviderError("fake", "the model's reply was cut off at the token limit")
        return LlmResult(
            text='{"a": 1}', provider="fake", input_tokens=1, output_tokens=1, model=self.model
        )


def record(services: Services, issue: ReplyIssue) -> None:
    with services.container.platform() as p:
        p.issues.record(issue, __import__("datetime").datetime.now(__import__("datetime").UTC))
        p.commit()


def test_a_cut_off_reply_is_reported_with_names_and_numbers_only() -> None:
    seen: list[ReplyIssue] = []
    set_issue_sink(seen.append)
    try:
        assert ask_object(Cutter(), SECRET, SECRET) == {"a": 1}
    finally:
        set_issue_sink(None)
    [issue] = seen
    assert (issue.kind, issue.model, issue.max_tokens) == (IssueKind.REPLY_CUT_OFF, "tiny-1", 123)
    assert "ask_object" in issue.step or "test_notice_board" in issue.step
    assert "SECRET" not in repr(issue) and "@" not in repr(issue)


def test_the_board_groups_counts_and_is_dismissed_by_staff(
    staff: Api,  # noqa: F811
    app_and_services: tuple[FastAPI, Services],
) -> None:
    _, services = app_and_services
    assert staff.get("/api/admin/notice-board").json() == []
    issue = ReplyIssue(IssueKind.REPLY_CUT_OFF, "tiny-1", "setup_draft.profile", 123, None)
    for _ in range(3):
        record(services, issue)
    [row] = staff.get("/api/admin/notice-board").json()
    assert row["count"] == 3 and row["model"] == "tiny-1"
    assert "Max tokens" in row["advice"] and "cut off" in row["title"]
    assert staff.post(f"/api/admin/notice-board/{row['id']}/dismiss").status_code == 204
    assert staff.get("/api/admin/notice-board").json() == []
    assert len(audited(services, "platform_issue_dismissed")) == 1
    record(services, issue)  # it came back: shown again, counted afresh
    [again] = staff.get("/api/admin/notice-board").json()
    assert again["count"] == 1


def test_only_staff_see_or_dismiss_the_board(app_and_services: tuple[FastAPI, Services]) -> None:
    app, _ = app_and_services
    add_user(app, "plain@member.example")
    plain = sign_in(app, "plain@member.example")
    assert plain.get("/api/admin/notice-board").status_code in (401, 403)
    assert plain.post("/api/admin/notice-board/x/dismiss").status_code in (401, 403)


def test_a_draft_model_is_chosen_checked_audited_and_applied(
    staff: Api,  # noqa: F811
    app_and_services: tuple[FastAPI, Services],
) -> None:
    _, services = app_and_services
    staff.put("/api/admin/models/big", json=DEEPSEEK)
    small = {**DEEPSEEK, "label": "Small", "model": "deepseek-ai/small", "api_key": None}
    staff.put("/api/admin/models/small", json=small)
    url = "/api/admin/models/default"
    assert staff.put(url, json={"draft_model": "small"}).status_code == 422  # no default
    assert staff.put(url, json={"default_model": "big", "draft_model": "nope"}).status_code == 422
    out = staff.put(url, json={"default_model": "big", "draft_model": "small"}).json()
    assert out["draft_model"] == "small"
    live, _ = service(services).effective_settings()
    assert live.llm_draft_model == "deepseek-ai/small"
    assert "small" in str(audited(services, "models_chosen")[0])
    assert staff.delete("/api/admin/models/small").status_code == 422  # in use
    unset = staff.put(url, json={"default_model": "big"}).json()
    assert unset["draft_model"] == ""
    live, _ = service(services).effective_settings()
    assert live.llm_draft_model == ""


def test_the_faster_slots_are_chosen_checked_audited_and_carry_their_entry_settings(
    staff: Api,  # noqa: F811
    app_and_services: tuple[FastAPI, Services],
) -> None:
    from outbound.pipeline import slot_or_none

    _, services = app_and_services
    staff.put("/api/admin/models/big", json=DEEPSEEK)
    small = {
        **DEEPSEEK, "label": "Small", "model": "deepseek-ai/small", "api_key": None,
        "temperature": 0.1, "max_tokens": 900, "reasoning_effort": "low",
    }  # fmt: skip
    staff.put("/api/admin/models/small", json=small)
    url = "/api/admin/models/default"
    slots = {"screening_model": "small", "planning_model": "small", "brief_model": "small"}
    assert staff.put(url, json=slots).status_code == 422  # no default
    assert staff.put(url, json={"default_model": "big", "brief_model": "nope"}).status_code == 422
    out = staff.put(url, json={"default_model": "big", "draft_model": "small", **slots}).json()
    assert [out[k] for k in slots] == ["small"] * 3
    live, _ = service(services).effective_settings()
    assert live.llm_screening_model == "deepseek-ai/small"
    for name in ("screening", "planning", "brief", "draft"):
        llm = slot_or_none(live, name)
        assert llm is not None and llm.model == "deepseek-ai/small"
        assert llm.slot == name and llm.max_tokens == 900  # type: ignore[attr-defined]
        assert llm._reasoning_effort == "low" and llm._temperature == 0.1  # type: ignore[attr-defined]
    assert "screening" in str(audited(services, "models_chosen")[0])
    assert staff.delete("/api/admin/models/small").status_code == 422  # in use
    out = staff.put(url, json={"default_model": "big"}).json()
    assert out["screening_model"] == "" and out["brief_model"] == ""
    live, _ = service(services).effective_settings()
    assert slot_or_none(live, "screening") is None and live.llm_slots == {}


def test_a_cut_off_report_names_the_slot() -> None:
    seen: list[ReplyIssue] = []
    set_issue_sink(seen.append)
    cutter = Cutter()
    cutter.slot = "screening"  # type: ignore[attr-defined]
    try:
        ask_object(cutter, "s", "u")
    finally:
        set_issue_sink(None)
    assert seen[0].step.endswith("[screening model]")
