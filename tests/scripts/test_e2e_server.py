"""The browser-test server runs each workspace's work on that workspace's own pipeline, with the
same fake world, and answers a job seeker's prompts and GitHub without a network."""

from __future__ import annotations

import json
from typing import Any

import pytest

from outbound import pipeline as pipelines
from outbound.config import Settings
from outbound.domain.enums import CompanySource, RunStatus, WorkspaceKind
from outbound.services.runs import RunRequest, RunService
from outbound.services.workspaces import create_workspace
from outbound.worker import Job, Task
from scripts.e2e_server import build
from tests.stages.fakes import FakeLlm
from tests.stages.world import World

# The first words of each job-seeker system prompt (outbound/prompts/seeker.py, prompts/setup.py)
# and the role the fake model gives it.
SEEKER_PROMPTS = {
    "You write the brief that says which employers a person should write to about a job.": (
        "seeker_brief"
    ),
    "You plan web searches that find employers a person should write to about a job.": (
        "seeker_discovery"
    ),
    "You decide which companies could employ a person, from what is known about each one.": (
        "seeker_screen"
    ),
    "You read a company's own web pages and report what an engineer needs before writing": (
        "seeker_site"
    ),
    "You do two things for an engineer about one company, in one reply.": "seeker_news_signals",
    "You judge how well a company suits a person looking for a job, from 0": "seeker_fit",
    "You check one company against each criterion of the brief that says which employers suit a "
    "person": "seeker_qualify",
    "You write the first note from one engineer to the person who hires engineers": (
        "seeker_actor"
    ),
    "You check a note from an engineer to the person who hires engineers, before it is sent.": (
        "seeker_critic"
    ),
    "You revise a note from an engineer to the person who hires engineers, exactly as": (
        "seeker_revise"
    ),
    "You write two LinkedIn texts from one engineer to each of one or more named people": (
        "seeker_linkedin"
    ),
    "You read what a person gives about themselves (a résumé, their website": "seeker_profile",
    "You suggest which employers a person should write to about a job, and whom": (
        "seeker_campaign_draft"
    ),
    # The corporate track's own openings (outbound/prompts/seeker_corporate.py).
    "You read a company's own web pages and report what a corporate professional needs": (
        "seeker_site"
    ),
    "You do two things for a corporate professional about one company": "seeker_news_signals",
    "You write the first note from a corporate professional to the person": "seeker_actor",
    "You check a note from a corporate professional to the person": "seeker_critic",
    "You revise a note from a corporate professional to the person": "seeker_revise",
    "You write two LinkedIn texts from one corporate professional to each": "seeker_linkedin",
}


@pytest.mark.parametrize(("opening", "role"), SEEKER_PROMPTS.items())
def test_the_fake_model_answers_each_job_seeker_prompt_in_its_own_words(
    opening: str, role: str
) -> None:
    llm = FakeLlm()
    user = "1. Initech (initech.example)\n   Description: builds software\n"
    reply = json.loads(llm.complete(opening + " more words", user, json_mode=True).text)
    assert llm.calls == [role]
    assert isinstance(reply, dict) and reply
    assert "Acme" not in json.dumps(reply) or role in {"seeker_site"}  # a site is any company's


def test_the_sellers_prompts_still_get_the_sellers_replies() -> None:
    llm = FakeLlm()
    for opening, role in {
        "You read a company's own web pages and report": "site",
        "You write two LinkedIn texts from one person": "linkedin",
        "You check one company against each criterion": "qualify",
        "You write the first email from one person": "actor",
    }.items():
        llm.complete(opening, "x")
        assert llm.calls[-1] == role


def test_a_job_seekers_screening_names_every_numbered_employer() -> None:
    llm = FakeLlm()
    user = "1. Initech (initech.example)\n   Description: x\n2. Hooli\n   Description: y\n"
    prompt = next(o for o, r in SEEKER_PROMPTS.items() if r == "seeker_screen")
    reply: Any = json.loads(llm.complete(prompt, user).text)
    assert [c["n"] for c in reply["companies"]] == [1, 2]
    assert all(c["role"] == "buyer" for c in reply["companies"])


def test_the_job_seekers_note_passes_the_copy_linter() -> None:
    from outbound.domain.copy_lint import LintRules, count_words, lint
    from tests.stages.fakes import SEEKER_DRAFT

    # A seeker's note is 80 to 110 words, inside the seeker's own limits.
    assert 80 <= count_words(SEEKER_DRAFT["body"]) <= 110
    rules = LintRules.with_length(50, 125, WorkspaceKind.JOB_SEEKER)
    report = lint(body=SEEKER_DRAFT["body"], subject=SEEKER_DRAFT["subject"], step=0, rules=rules)
    assert not report.issues, report.issues


def test_github_is_a_fake_with_one_known_user() -> None:
    hub = World().github
    assert hub.profile("octocat") is not None and hub.profile("OctoCat") is not None
    assert hub.profile("nobody-at-all") is None


def test_a_workspace_made_during_a_test_runs_on_its_own_pipeline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run on the default workspace's pipeline, its research wrote rows for a workspace that
    was not theirs: a foreign-key error, and the run failed."""
    monkeypatch.setattr(pipelines, "code_host", pipelines.code_host)  # build() swaps it: undo
    app, worker = build()
    container = app.state.container
    assert pipelines.code_host(Settings(_env_file=None)).profile("octocat") is not None
    for kind in (WorkspaceKind.SELLER, WorkspaceKind.JOB_SEEKER):
        workspace = create_workspace(
            container.uow, container.platform, f"Made in a test {kind.value}", kind=kind
        )
        with container.uow(workspace.id) as uow:
            uow.companies.create(domain="acme.example", source=CompanySource.MANUAL)
            uow.commit()
        run_id = RunService(container.uow, workspace.id).queue(RunRequest()).id
        assert worker.execute(Job(workspace.id, Task.RUN))
        with container.uow(workspace.id) as uow:
            run = uow.runs.get(run_id)
        assert run.status is RunStatus.SUCCEEDED, run.counts
