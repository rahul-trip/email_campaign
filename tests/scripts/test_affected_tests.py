"""Test selection (scripts/affected_tests.py): which tests a change can affect, and when to run all.

The import graph and the diff are fakes here; the last test also checks the named tests against the
real checkout, so a renamed test cannot be silently skipped.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import affected_tests as at
from scripts.affected_tests import Repo, Selection, select_browser, select_python


class FakeGraph:
    """Direct imports as {module: [modules it imports]}; the rest is derived."""

    def __init__(self, edges: dict[str, list[str]]) -> None:
        self.edges = edges
        names = set(edges) | {t for targets in edges.values() for t in targets}
        self._modules = names

    @property
    def modules(self) -> set[str]:
        return self._modules

    def imports(self, module: str) -> set[str]:
        seen: set[str] = set()
        queue = [module]
        while queue:
            for target in self.edges.get(queue.pop(), []):
                if target not in seen:
                    seen.add(target)
                    queue.append(target)
        return seen

    def importers(self, module: str) -> set[str]:
        return {m for m in self._modules if module in self.imports(m)}


EDGES = {
    "outbound.services.review": ["outbound.domain.ranking", "outbound.domain.enums"],
    "outbound.api.routers.review": ["outbound.services.review"],
    "outbound.stages.copy": ["outbound.domain.enums", "outbound.prompts.copy"],
    "outbound.prompts.copy": [],
    "outbound.domain.ranking": [],
    "outbound.domain.enums": [],
    "outbound.providers.adapters.hiring_boards": [],
    "tests.domain.test_ranking": ["outbound.domain.ranking"],
    "tests.domain.test_enums": ["outbound.domain.enums"],
    "tests.services.test_review": ["outbound.services.review"],
    "tests.api.test_review_api": ["outbound.api.routers.review"],
    "tests.api.test_permissions": [],
    "tests.api.test_auth_and_errors": [],
    "tests.api.test_mcp_docs": [],
    "tests.api.test_mcp": [],
    "tests.stages.test_seller_prompt_golden": ["outbound.prompts.copy"],
    "tests.stages.test_prompt_fences": [],
    "tests.providers.test_hiring_boards": ["outbound.providers.adapters.hiring_boards"],
    "tests.helpers": ["outbound.domain.ranking"],
    "tests.domain.test_uses_helper": ["tests.helpers"],
    "tests.stages.test_patches_by_string": [],
    "scripts.theme": [],
}
PYTHON_TEXTS = {
    "tests/stages/test_patches_by_string.py": 'monkeypatch.setattr("outbound.stages.copy.send", x)',
    "outbound/providers/adapters/hiring_boards.py": 'Path(__file__) / "hiring_boards.json"',
    "scripts/theme.py": 'WEB_CSS = "web4/src/theme.generated.css"',
}


def py_path(module: str) -> str:
    return module.replace(".", "/") + ".py"


def make_repo(graph: FakeGraph | None = None, missing: set[str] | None = None) -> Repo:
    graph = FakeGraph(EDGES) if graph is None else graph
    files = [py_path(m) for m in sorted(graph.modules)] + ["conftest.py"]
    gone = missing or set()
    return Repo(
        tests=[f for f in files if at.is_test_file(f)],
        exists=lambda p: p in files and p not in gone,
        text_of=lambda p: PYTHON_TEXTS.get(p, ""),
        python_files=[f for f in files if f.split("/")[0] in at.PACKAGES],
        graph=graph,
    )


def selected_tests(*changed: str, repo: Repo | None = None) -> list[str]:
    result = select_python(list(changed), repo or make_repo())
    assert not result.full, result.reason
    return result.files


def test_a_changed_domain_module_selects_the_tests_that_import_it_at_any_depth() -> None:
    assert selected_tests("outbound/domain/ranking.py") == [
        "tests/api/test_review_api.py",
        "tests/domain/test_ranking.py",
        "tests/domain/test_uses_helper.py",
        "tests/services/test_review.py",
    ]


def test_a_changed_test_file_selects_itself_and_nothing_else() -> None:
    assert selected_tests("tests/domain/test_enums.py") == ["tests/domain/test_enums.py"]


def test_a_changed_test_helper_selects_the_tests_that_use_it() -> None:
    assert selected_tests("tests/helpers.py") == ["tests/domain/test_uses_helper.py"]


def test_a_test_that_names_the_module_as_a_string_is_selected() -> None:
    assert "tests/stages/test_patches_by_string.py" in selected_tests("outbound/stages/copy.py")


@pytest.mark.parametrize(
    "path",
    [
        "conftest.py",
        "tests/conftest.py",
        "tests/stages/world.py",
        "tests/stages/fakes.py",
        "outbound/db/models.py",
        "outbound/db/migrations/versions/0044_x.py",
        "alembic.ini",
        "pyproject.toml",
        "uv.lock",
        "outbound/config.py",
        "outbound/bootstrap.py",
        ".github/workflows/ci.yml",
        "scripts/pg_tests.py",
        "tests/shard_weights.json",
    ],
)
def test_anything_global_runs_the_full_suite(path: str) -> None:
    assert select_python([path, "docs/PLAN.md"], make_repo()).full


def test_a_deeper_conftest_selects_the_tests_below_it() -> None:
    graph = FakeGraph(EDGES)
    repo = make_repo(graph)
    assert selected_tests("tests/api/conftest.py", repo=repo) == [
        "tests/api/test_auth_and_errors.py",
        "tests/api/test_mcp.py",
        "tests/api/test_mcp_docs.py",
        "tests/api/test_permissions.py",
        "tests/api/test_review_api.py",
    ]


def test_a_huge_diff_runs_the_full_suite() -> None:
    changed = [f"docs/page{n}.md" for n in range(at.HUGE_DIFF + 1)]
    assert select_python(changed, make_repo()).full
    assert select_browser(changed).full


def test_a_graph_that_cannot_be_built_runs_the_full_suite() -> None:
    repo = make_repo()
    repo.graph = None
    assert select_python(["outbound/domain/ranking.py"], repo).full


def test_docs_only_selects_nothing() -> None:
    result = select_python(["docs/PLAN.md", "CLAUDE.md", "docs/technical/README.md"], make_repo())
    assert not result.full and result.files == []


def test_the_generated_mcp_reference_selects_its_staleness_test() -> None:
    assert selected_tests("docs/technical/api/mcp-reference.md") == ["tests/api/test_mcp_docs.py"]


def test_web_only_selects_no_python_tests() -> None:
    assert selected_tests("web4/src/pages/Review.tsx", "web4/package.json", "web4/memory.md") == []


@pytest.mark.parametrize(
    "path",
    [
        "web3/src/pages/Review.tsx",
        "web3/src/api/schema.ts",
        "web3/src/theme.generated.css",
        "web3/openapi.json",
        "web3/package-lock.json",
        "web2/src/main.tsx",
    ],
)
def test_the_retired_web_apps_select_nothing(path: str) -> None:
    assert selected_tests(path) == []
    assert not select_browser([path]).full
    plan = at.lean(_full_plan(), [path])
    assert plan.pg_shards == 0 and not plan.image and not plan.audit


def test_many_retired_files_do_not_make_a_huge_diff() -> None:
    changed = [f"web3/src/p{n}.tsx" for n in range(at.HUGE_DIFF + 1)]
    assert selected_tests(*changed) == []
    assert not select_browser(changed).full


def test_a_changed_api_contract_selects_the_api_walk_and_staleness_tests() -> None:
    expected = [
        "tests/api/test_auth_and_errors.py",
        "tests/api/test_mcp.py",
        "tests/api/test_mcp_docs.py",
        "tests/api/test_permissions.py",
    ]
    assert selected_tests("web4/openapi.json") == expected
    assert selected_tests("web4/src/api/schema.ts") == expected
    assert set(expected) <= set(selected_tests("outbound/api/routers/review.py"))


def test_a_prompt_change_selects_the_golden_tests() -> None:
    selected = selected_tests("outbound/prompts/copy.py")
    assert "tests/stages/test_seller_prompt_golden.py" in selected
    assert "tests/stages/test_prompt_fences.py" in selected


def test_a_data_file_selects_the_tests_that_load_it_through_its_reader() -> None:
    assert selected_tests("outbound/providers/data/hiring_boards.json") == [
        "tests/providers/test_hiring_boards.py"
    ]


def test_a_web_file_read_by_a_script_selects_the_script_tests() -> None:
    graph = FakeGraph({**EDGES, "tests.scripts.test_theme": ["scripts.theme"]})
    repo = make_repo(graph)
    assert selected_tests("web4/src/theme.generated.css", repo=repo) == [
        "tests/scripts/test_theme.py"
    ]


def test_a_data_file_nothing_reads_runs_the_full_suite() -> None:
    assert select_python(["outbound/providers/data/unknown.json"], make_repo()).full


def test_a_fixture_nobody_names_selects_the_tests_beside_it() -> None:
    graph = FakeGraph({**EDGES, "tests.providers.test_other": []})
    repo = make_repo(graph)
    assert selected_tests("tests/providers/fixtures/x/y.json", repo=repo) == [
        "tests/providers/test_hiring_boards.py",
        "tests/providers/test_other.py",
    ]


def test_a_deleted_module_selects_the_tests_of_its_package() -> None:
    repo = make_repo(missing={"outbound/domain/gone.py"})
    repo.python_files.append("outbound/domain/gone.py")
    selected = selected_tests("outbound/domain/gone.py", repo=repo)
    assert "tests/domain/test_ranking.py" not in selected  # nothing imported the package


# --- the browser check ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "web4/src/main.tsx",
        "web4/src/ui/core.tsx",
        "web4/public/favicon.svg",
        "web4/index.html",
        "web4/package-lock.json",
        "web4/openapi.json",
        "web4/vite.config.ts",
        "web4/scripts/browser-pass.mjs",
        "web4/scripts/seed-e2e.sh",
        "outbound/api/routers/review.py",
        "outbound/services/review.py",
        "outbound/db/models.py",
        "scripts/e2e_server.py",
        "tests/stages/world.py",
        "tests/stages/fakes.py",
        "pyproject.toml",
        "uv.lock",
        ".github/workflows/ci.yml",
        "somewhere/unknown.bin",
    ],
)
def test_the_app_the_server_or_an_unknown_file_runs_the_browser_check(path: str) -> None:
    assert select_browser([path, "docs/PLAN.md"]).full


@pytest.mark.parametrize(
    "path",
    [
        "docs/PLAN.md",
        "CLAUDE.md",
        "web4/memory.md",
        "web4/README.md",
        "web4/design-refs/part2/70.png",
        "web4/audit/areas-06-10.md",
        "tests/domain/test_ranking.py",
        "scripts/lead_timings.py",
        "theme/theme.toml",
        "Dockerfile",
        "deploy/compose.yml",
    ],
)
def test_what_a_browser_cannot_notice_does_not_run_the_check(path: str) -> None:
    assert not select_browser([path]).full


# --- shards and output ------------------------------------------------------------------------


def test_shards_are_sized_by_weight_and_never_empty() -> None:
    weights = {"a": 100.0, "b": 100.0, "c": 100.0}
    assert at.shard_count([], weights, 60) == 0
    assert at.shard_count(["a"], weights, 60) == 1  # one file cannot fill two shards
    assert at.shard_count(["a", "b", "c"], weights, 60) == 3
    assert at.shard_count(["a", "b", "c", "d", "e"], {}, 60) == 1
    many = [f"f{n}" for n in range(40)]
    assert at.shard_count(many, dict.fromkeys(many, 100.0), 60) == at.MAX_SHARDS


def test_the_github_output_is_plain_key_value_lines_and_drops_odd_file_names() -> None:
    plan = at.make_plan(
        Selection(reason="2 of 5", files=["tests/a/test_x.py", "tests/a/test y; rm -rf.py"]),
        Selection.everything("ci changed"),
        {},
    )
    lines = dict(line.split("=", 1) for line in at.github_output(plan).splitlines())
    assert lines["py_files"] == "tests/a/test_x.py"
    assert lines["py_full"] == "false" and lines["py_shards"] == "[1]"
    assert lines["browser"] == "true" and lines["browser_reason"] == "ci changed"
    # Not lean: Postgres follows the Python selection (tests/ only); the image and audits run.
    assert lines["pg_targets"] == "tests/a/test_x.py" and lines["pg_total"] == "1"
    assert lines["image"] == "true" and lines["audit"] == "true"


# --- lean pull requests -----------------------------------------------------------------------


def _full_plan() -> at.Plan:
    return at.make_plan(Selection.everything("x"), Selection.everything("x"), {})


def test_a_full_run_has_the_whole_matrix() -> None:
    plan = _full_plan()
    assert plan.py_shards == plan.pg_shards == at.MAX_SHARDS
    assert plan.pg_targets == ["tests"] and plan.browser.full and plan.image and plan.audit


def test_a_lean_full_selection_runs_sqlite_on_three_shards_and_the_browser_check() -> None:
    plan = at.lean(_full_plan(), ["outbound/config.py"])
    assert plan.python.full and plan.py_shards == at.LEAN_PY_SHARDS
    assert plan.browser.full
    assert plan.pg_shards == 0 and plan.pg_targets == []
    assert not plan.image and not plan.audit
    lines = dict(line.split("=", 1) for line in at.github_output(plan).splitlines())
    assert lines["browser"] == "true"
    assert lines["pg_total"] == "0" and lines["pg_shards"] == "[]" and lines["image"] == "false"


def test_nothing_selected_runs_no_jobs() -> None:
    plan = at.lean(at.make_plan(Selection(), Selection(), {}), [])
    assert plan.py_shards == plan.pg_shards == 0 and not plan.browser.full


@pytest.mark.parametrize(
    "path",
    ["outbound/db/migrations/versions/0050_x.py", "outbound/db/repos.py", "tests/db/test_rls.py"],
)
def test_a_lean_run_adds_one_postgres_job_for_the_database_layer(path: str) -> None:
    plan = at.lean(_full_plan(), [path])
    assert plan.pg_shards == at.LEAN_PG_SHARDS and plan.pg_targets == ["tests/db", "tests/api"]


@pytest.mark.parametrize(
    ("path", "image", "audit"),
    [
        ("Dockerfile", True, False),
        ("deploy/compose.yml", True, False),
        ("uv.lock", True, True),
        ("web4/package-lock.json", True, True),
        ("outbound/domain/brief.py", False, False),
        ("tests/db/test_other.py", False, False),
    ],
)
def test_a_lean_run_builds_the_image_and_audits_only_when_their_files_change(
    path: str, image: bool, audit: bool
) -> None:
    plan = at.lean(_full_plan(), [path])
    assert (plan.image, plan.audit) == (image, audit)
    assert plan.pg_shards == 0


def test_the_commands_name_the_selected_files() -> None:
    plan = at.make_plan(Selection(files=["tests/a/test_x.py"]), Selection(), {})
    assert at.pytest_command(plan) == [
        "uv",
        "run",
        "pytest",
        "-n",
        "auto",
        "--dist",
        "loadfile",
        "tests/a/test_x.py",
    ]
    assert at.pytest_command(at.make_plan(Selection(), Selection(), {})) is None
    assert at.pytest_command(_full_plan()) is not None


# --- the rule tables against the real checkout ----------------------------------------------

ROOT = Path(__file__).resolve().parents[2]


def test_the_named_tests_exist() -> None:
    named = [*at.API_TESTS, *at.PROMPT_TESTS, *(t for ts in at.READERS.values() for t in ts)]
    assert [t for t in named if not (ROOT / t).exists()] == []


# --- targeted browser runs --------------------------------------------------------------------


def test_a_review_page_change_runs_only_review_specs_and_no_pass() -> None:
    browser = select_browser(["web4/src/pages/review/Panel.tsx"])
    assert browser.full and browser.tags == ["@review"]
    assert at.browser_grep(browser) == "@review" and at.browser_pass(browser)  # page code: crawl
    out = at.github_output(at.make_plan(Selection(), browser, {}))
    lines = dict(line.split("=", 1) for line in out.splitlines())
    assert lines["browser_grep"] == "@review" and lines["browser_pass"] == "true"
    assert lines["spec_total"] == "1"


def test_a_spec_change_runs_that_spec_file() -> None:
    browser = select_browser(["web4/e2e/journey.spec.ts"])
    assert browser.files == ["e2e/journey.spec.ts"] and not browser.tags
    assert not at.browser_pass(browser)
    assert at.plan_json(at.make_plan(Selection(), browser, {}))["browser"] == {
        "run": True,
        "reason": browser.reason,
        "grep": "",
        "files": ["e2e/journey.spec.ts"],
        "pass": False,
        "spec_shards": 1,
    }


@pytest.mark.parametrize(
    "changed",
    [
        ["web4/src/app/Shell.tsx"],
        ["web4/e2e/helpers.ts"],
        ["web4/src/pages/review/Panel.tsx", "web4/src/ui/Button.tsx"],
    ],
)
def test_shared_or_mixed_changes_run_the_whole_browser_check(changed: list[str]) -> None:
    browser = select_browser(changed)
    assert browser.full and not browser.tags and not browser.files
    assert at.browser_pass(browser) == any(c.startswith("web4/src") for c in changed)
    assert at.browser_grep(browser) == ""


def test_a_full_run_ignores_the_tag_map() -> None:
    plan = at.compute(["web4/src/pages/Review.tsx"], full=True)
    assert plan.browser.full and at.browser_pass(plan.browser) and not plan.browser.tags


def test_a_push_to_main_is_selected_against_the_previous_commit() -> None:
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "github.event.before" in ci
    assert "github.event_name != 'pull_request'" not in ci


# --- narrow "global" files: only the tests that name a changed symbol -------------------------

OLD_CONFIG = """from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env"}
    llm_temperature: float = 0.2
    llm_model: str = "x"

    @field_validator("llm_model")
    def _check(cls, v):
        return v
"""
OLD_SCHEMAS = "class LeadOut:\n    id: str\n\n\nclass CampaignOut:\n    id: str\n"
NARROW_EDGES = {
    **EDGES,
    "outbound.config": [],
    "outbound.api.schemas": [],
    "outbound.services.llm": ["outbound.config"],
    "outbound.services.other": ["outbound.config"],
    "tests.services.test_llm": ["outbound.services.llm"],
    "tests.services.test_other": ["outbound.services.other"],
    "tests.test_env": [],
    "tests.api.test_leads": ["outbound.api.schemas"],
    "tests.api.test_campaigns": ["outbound.api.schemas"],
}


def narrow_repo(new: dict[str, str], old: dict[str, str]) -> Repo:
    texts = {
        "outbound/services/llm.py": "settings.llm_temperature",
        "outbound/services/other.py": "settings.llm_model",
        "tests/test_env.py": 'monkeypatch.setenv("LLM_TEMPERATURE", "1")',
        "tests/api/test_leads.py": "LeadOut(id='1')",
        "tests/api/test_campaigns.py": "CampaignOut(id='1')",
        **new,
    }
    graph = FakeGraph(NARROW_EDGES)
    files = [py_path(m) for m in sorted(graph.modules)]
    return Repo(
        tests=[f for f in files if at.is_test_file(f)],
        exists=lambda p: p in files,
        text_of=lambda p: texts.get(p, ""),
        python_files=files,
        graph=graph,
        old_text_of=old.get,
    )


def test_a_config_field_change_selects_only_its_users() -> None:
    config = "outbound/config.py"
    new = OLD_CONFIG.replace("0.2", "0.3")
    result = select_python([config], narrow_repo({config: new}, {config: OLD_CONFIG}))
    assert not result.full
    assert result.files == ["tests/services/test_llm.py", "tests/test_env.py"]
    assert "outbound/config.py: llm_temperature changed" in result.reason


@pytest.mark.parametrize(
    "new",
    [
        OLD_CONFIG.replace("return v", "return v.strip()"),  # a validator
        OLD_CONFIG.replace('".env"', '".env.local"'),  # model_config
        "import os\n" + OLD_CONFIG,  # imports
        OLD_CONFIG + "\nprint(Settings())\n",  # module-level code
        OLD_CONFIG + "\ndef (:\n",  # cannot parse
    ],
)
def test_a_config_change_that_reaches_every_field_runs_the_full_suite(new: str) -> None:
    config = "outbound/config.py"
    assert select_python([config], narrow_repo({config: new}, {config: OLD_CONFIG})).full


def test_a_config_file_with_no_base_version_runs_the_full_suite() -> None:
    assert select_python(["outbound/config.py"], narrow_repo({}, {})).full


def test_a_schemas_class_change_selects_its_users() -> None:
    schemas = "outbound/api/schemas.py"
    new = OLD_SCHEMAS.replace("    id: str\n\n", "    id: str\n    name: str\n\n", 1)
    result = select_python([schemas], narrow_repo({schemas: new}, {schemas: OLD_SCHEMAS}))
    assert not result.full
    assert "tests/api/test_leads.py" in result.files
    assert "tests/api/test_campaigns.py" not in result.files


def test_the_admin_router_runs_only_admin_specs_and_no_crawl() -> None:
    browser = select_browser(["outbound/api/routers/admin.py", "docs/PLAN.md"])
    assert browser.full and browser.tags == ["@admin"] and not browser.files
    assert not at.browser_pass(browser) and at.spec_shards(browser) == 1


def test_a_web4_page_change_runs_the_crawl() -> None:
    assert at.browser_pass(select_browser(["web4/src/pages/Today.tsx"]))
    assert at.browser_pass(select_browser(["web4/scripts/browser-pass.mjs"]))
    assert at.browser_pass(select_browser(["scripts/e2e_server.py"]))


@pytest.mark.parametrize("path", ["outbound/api/app.py", "outbound/api/deps.py", "pyproject.toml"])
def test_a_global_server_file_runs_every_spec_but_not_the_crawl(path: str) -> None:
    browser = select_browser([path])
    assert browser.full and not browser.tags and not browser.files
    assert not at.browser_pass(browser)
    assert at.spec_shards(browser) == at.SPEC_SHARDS


def test_a_full_run_crawls_and_splits_the_specs() -> None:
    plan = at.compute([], full=True)
    assert at.browser_pass(plan.browser) and at.spec_shards(plan.browser) == at.SPEC_SHARDS


def test_a_lean_run_uses_three_sqlite_and_two_postgres_shards() -> None:
    plan = at.lean(_full_plan(), ["outbound/db/models.py"])
    assert plan.py_shards == 3 == at.LEAN_PY_SHARDS and plan.pg_shards == at.LEAN_PG_SHARDS == 2
