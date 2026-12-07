"""Test selection (scripts/affected_tests.py): which tests a change can affect, and when to run all.

The import graph and the diff are fakes here; the last tests also check the rule tables against
the real checkout, so a new page or spec cannot be silently skipped.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import affected_tests as at
from scripts.affected_tests import E2eRepo, Repo, Selection, select_e2e, select_python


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
    "scripts.proof_css": [],
}
PYTHON_TEXTS = {
    "tests/stages/test_patches_by_string.py": 'monkeypatch.setattr("outbound.stages.copy.send", x)',
    "outbound/providers/adapters/hiring_boards.py": 'Path(__file__) / "hiring_boards.json"',
    "scripts/proof_css.py": 'TARGET = "web3/src/components/proof-page.css"',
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
    assert select_e2e(changed, make_e2e_repo()).full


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
    assert selected_tests("web3/src/pages/Review.tsx", "web3/e2e/loop.spec.ts") == []


def test_web4_selects_no_python_tests_but_its_contract_selects_the_api_tests() -> None:
    assert selected_tests("web4/src/pages/Review.tsx", "web4/package.json", "web4/memory.md") == []
    assert selected_tests("web4/openapi.json") == selected_tests("web3/openapi.json")
    assert selected_tests("web4/src/api/schema.ts") == selected_tests("web3/src/api/schema.ts")


def test_a_changed_api_contract_selects_the_api_walk_and_staleness_tests() -> None:
    expected = [
        "tests/api/test_auth_and_errors.py",
        "tests/api/test_mcp.py",
        "tests/api/test_mcp_docs.py",
        "tests/api/test_permissions.py",
    ]
    assert selected_tests("web3/openapi.json") == expected
    assert selected_tests("web3/src/api/schema.ts") == expected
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
    graph = FakeGraph({**EDGES, "tests.scripts.test_proof_css": ["scripts.proof_css"]})
    repo = make_repo(graph)
    assert selected_tests("web3/src/components/proof-page.css", repo=repo) == [
        "tests/scripts/test_proof_css.py"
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


# --- browser ----------------------------------------------------------------------------------

SPECS = [
    "admin.spec.ts",
    "layout.spec.ts",
    "loop.spec.ts",
    "review-mobile.spec.ts",
    "screens.spec.ts",
    "seeker-density.spec.ts",
    "seeker-tour.spec.ts",
    "today-fast.spec.ts",
    "tour.spec.ts",
]
SPEC_TEXT = {
    "admin.spec.ts": 'goto("/admin/vendors")',
    "layout.spec.ts": 'goto(`/w/default${route}`) "/review" "/runs"',
    "loop.spec.ts": 'goto("/review") goto("/runs") goto("/")',
    "review-mobile.spec.ts": 'goto("/review")',
    "screens.spec.ts": '"/review" "/reports" "/runs"',
    "seeker-density.spec.ts": 'import { x } from "./seeker-helpers"; "/review"',
    "seeker-tour.spec.ts": 'import { x } from "./seeker-helpers"',
    "today-fast.spec.ts": 'goto("/")',
    "tour.spec.ts": 'goto("/sign-in")',
    "seeker-helpers.ts": 'import { y } from "./helpers"',
    "helpers.ts": "",
}
TS = {
    "main.tsx": ["router.tsx"],
    "router.tsx": ["pages/Review.tsx", "pages/SeekerToday.tsx", "pages/Today.tsx"],
    "pages/Review.tsx": ["components/StatusBadge.tsx", "ui/core.tsx", "lib/words.ts"],
    "pages/Today.tsx": ["lib/words.ts", "ui/core.tsx"],
    "pages/SeekerToday.tsx": ["lib/seeker.ts", "ui/core.tsx"],
    "components/StatusBadge.tsx": ["lib/status.ts"],
    "components/ProofPage.tsx": ["components/proof-page.css"],
    "pages/Runs.tsx": [],
    "pages/onboarding/seeker/Profile.tsx": [],
    "lib/status.ts": [],
    "lib/words.ts": [],
    "lib/seeker.ts": [],
    "ui/core.tsx": [],
    "app/Shell.tsx": [],
    "admin/Plans.tsx": [],
    "admin/AdminApp.tsx": ["admin/Plans.tsx"],
    "tour/steps.ts": [],
    "components/proof-page.css": [],
    "pages/NewPage.tsx": [],
}


def make_e2e_repo(server: set[str] | None = None) -> E2eRepo:
    return E2eRepo(
        specs=SPECS,
        spec_text=lambda name: SPEC_TEXT.get(name, ""),
        ts=TS,
        helpers=["seeker-helpers.ts", "helpers.ts"],
        server_modules=server
        if server is not None
        else {"outbound.services.review", "scripts.e2e_server"},
    )


def specs_for(*changed: str) -> list[str]:
    result = select_e2e(list(changed), make_e2e_repo())
    assert not result.full, result.reason
    return result.files


def test_a_page_selects_the_specs_that_visit_it_and_the_screen_smoke_specs() -> None:
    assert specs_for("web3/src/pages/Review.tsx") == [
        "layout.spec.ts",
        "loop.spec.ts",
        "review-mobile.spec.ts",
        "screens.spec.ts",
        "seeker-density.spec.ts",
        "tour.spec.ts",
    ]


def test_a_component_selects_what_its_pages_select() -> None:
    assert specs_for("web3/src/components/StatusBadge.tsx") == specs_for(
        "web3/src/pages/Review.tsx"
    )
    assert specs_for("web3/src/lib/status.ts") == specs_for("web3/src/pages/Review.tsx")


def test_a_library_used_by_two_pages_selects_both_pages_specs() -> None:
    selected = specs_for("web3/src/lib/words.ts")
    assert "today-fast.spec.ts" in selected and "review-mobile.spec.ts" in selected


def test_seeker_pages_select_the_seeker_specs() -> None:
    assert specs_for("web3/src/pages/SeekerToday.tsx") == [
        "layout.spec.ts",
        "seeker-density.spec.ts",
        "seeker-tour.spec.ts",
        "tour.spec.ts",
    ]
    assert "seeker-density.spec.ts" in specs_for("web3/src/pages/onboarding/seeker/Profile.tsx")


def test_admin_pages_select_the_admin_specs() -> None:
    assert "admin.spec.ts" in specs_for("web3/src/admin/Plans.tsx")


def test_the_tour_steps_select_the_tour_specs() -> None:
    assert specs_for("web3/src/tour/steps.ts") == [
        "layout.spec.ts",
        "seeker-tour.spec.ts",
        "tour.spec.ts",
    ]


@pytest.mark.parametrize(
    "path",
    [
        "web3/src/ui/core.tsx",
        "web3/src/app/Shell.tsx",
        "web3/src/api/schema.ts",
        "web3/src/styles.css",
        "web3/src/main.tsx",
        "web3/src/pages/NewPage.tsx",  # a page the table does not list
        "web3/openapi.json",
        "web3/package.json",
        "web3/e2e/helpers.ts",
        "web3/playwright.config.ts",
        "outbound/api/schemas.py",
        "scripts/e2e_server.py",
        "tests/stages/world.py",
        "tests/stages/fakes.py",
        "outbound/db/models.py",
        "pyproject.toml",
        ".github/workflows/ci.yml",
        "somewhere/unknown.bin",
    ],
)
def test_shared_or_unknown_changes_select_every_spec(path: str) -> None:
    assert select_e2e([path], make_e2e_repo()).full


def test_a_shared_ui_file_reached_through_a_component_selects_every_spec() -> None:
    repo = make_e2e_repo()
    repo.ts = {
        **TS,
        "components/StatusBadge.tsx": ["lib/status.ts"],
        "app/Shell.tsx": ["lib/status.ts"],
    }
    assert select_e2e(["web3/src/lib/status.ts"], repo).full


def test_python_only_changes_select_at_most_the_smoke_spec() -> None:
    assert specs_for("outbound/services/review.py") == ["loop.spec.ts"]
    assert specs_for("outbound/domain/not_used_by_the_server.py") == []
    assert specs_for("tests/domain/test_ranking.py", "scripts/lead_timings.py") == []


def test_docs_only_selects_no_specs() -> None:
    assert (
        specs_for(
            "docs/PLAN.md", "CLAUDE.md", "web3/FEATURE_MAP.md", "web3/scripts/check-tokens.mjs"
        )
        == []
    )


def test_web4_selects_no_specs() -> None:
    # No browser tests for web4 yet; its own CI job checks it.
    assert specs_for("web4/src/main.tsx", "web4/package.json", "web4/openapi.json") == []


def test_a_changed_spec_selects_itself_and_a_helper_selects_its_users() -> None:
    assert specs_for("web3/e2e/loop.spec.ts") == ["loop.spec.ts"]
    assert specs_for("web3/e2e/seeker-helpers.ts") == [
        "seeker-density.spec.ts",
        "seeker-tour.spec.ts",
    ]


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
        {},
    )
    lines = dict(line.split("=", 1) for line in at.github_output(plan).splitlines())
    assert lines["py_files"] == "tests/a/test_x.py"
    assert lines["py_full"] == "false" and lines["py_shards"] == "[1]"
    assert (
        lines["e2e_full"] == "true"
        and lines["e2e_shards"] == "[1, 2, 3, 4]"
        and lines["e2e_total"] == "4"
    )
    assert lines["e2e_specs"] == ""
    # Not lean: Postgres follows the Python selection (tests/ only); the image and audits run.
    assert lines["pg_targets"] == "tests/a/test_x.py" and lines["pg_total"] == "1"
    assert lines["image"] == "true" and lines["audit"] == "true"


# --- lean pull requests -----------------------------------------------------------------------

LEAN_SPECS = ["tour.spec.ts", "seeker-tour.spec.ts", "onboarding.spec.ts", "lead.spec.ts"]


def _full_plan() -> at.Plan:
    return at.make_plan(Selection.everything("x"), Selection.everything("x"), {}, {})


def test_a_full_run_has_the_whole_matrix() -> None:
    plan = _full_plan()
    assert plan.py_shards == plan.e2e_shards == plan.pg_shards == at.MAX_SHARDS
    assert plan.pg_targets == ["tests"] and plan.image and plan.audit


def test_a_lean_full_selection_runs_sqlite_on_two_shards_and_the_browser_smoke_set() -> None:
    plan = at.lean(_full_plan(), ["outbound/config.py"], LEAN_SPECS)
    assert plan.python.full and plan.py_shards == at.LEAN_PY_SHARDS
    assert not plan.e2e.full and plan.e2e_shards == 1
    assert plan.e2e.files == ["onboarding.spec.ts", "tour.spec.ts", "seeker-tour.spec.ts"]
    assert plan.pg_shards == 0 and plan.pg_targets == []
    assert not plan.image and not plan.audit
    lines = dict(line.split("=", 1) for line in at.github_output(plan).splitlines())
    assert lines["e2e_specs"] == "onboarding.spec.ts,tour.spec.ts,seeker-tour.spec.ts"
    assert lines["pg_total"] == "0" and lines["pg_shards"] == "[]" and lines["image"] == "false"


def test_a_lean_selection_runs_the_selected_specs_in_one_job() -> None:
    many = [f"s{n}.spec.ts" for n in range(30)]
    plan = at.make_plan(
        Selection(files=["tests/a/test_x.py"]), Selection(files=many), {}, dict.fromkeys(many, 60.0)
    )
    assert plan.e2e_shards == at.MAX_SHARDS
    lean = at.lean(plan, ["outbound/domain/x.py"], many)
    assert lean.e2e.files == many and lean.e2e_shards == 1
    assert at.lean(at.make_plan(Selection(), Selection(), {}, {}), [], LEAN_SPECS).e2e_shards == 0


@pytest.mark.parametrize(
    "path",
    ["outbound/db/migrations/versions/0050_x.py", "outbound/db/repos.py", "tests/db/test_rls.py"],
)
def test_a_lean_run_adds_one_postgres_job_for_the_database_layer(path: str) -> None:
    plan = at.lean(_full_plan(), [path], LEAN_SPECS)
    assert plan.pg_shards == 1 and plan.pg_targets == ["tests/db", "tests/api"]


@pytest.mark.parametrize(
    ("path", "image", "audit"),
    [
        ("Dockerfile", True, False),
        ("deploy/compose.yml", True, False),
        ("uv.lock", True, True),
        ("web3/package-lock.json", True, True),
        ("web4/package-lock.json", True, True),
        ("outbound/domain/brief.py", False, False),
        ("tests/db/test_other.py", False, False),
    ],
)
def test_a_lean_run_builds_the_image_and_audits_only_when_their_files_change(
    path: str, image: bool, audit: bool
) -> None:
    plan = at.lean(_full_plan(), [path], LEAN_SPECS)
    assert (plan.image, plan.audit) == (image, audit)
    assert plan.pg_shards == 0


def test_the_commands_name_the_selected_files() -> None:
    plan = at.make_plan(
        Selection(files=["tests/a/test_x.py"]), Selection(files=["a.spec.ts"]), {}, {}
    )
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
    assert at.playwright_command(plan) == ["npx", "playwright", "test", "e2e/a\\.spec\\.ts$"]
    empty = at.make_plan(Selection(), Selection(), {}, {})
    assert at.pytest_command(empty) is None and at.playwright_command(empty) is None
    full = at.make_plan(Selection.everything("x"), Selection.everything("x"), {}, {})
    assert at.pytest_command(full) is not None and at.playwright_command(full) == [
        "npx",
        "playwright",
        "test",
    ]


# --- the rule tables against the real checkout ----------------------------------------------


ROOT = Path(__file__).resolve().parents[2]


def test_every_page_is_listed_in_the_route_table_or_an_area() -> None:
    src = ROOT / "web3" / "src"
    pages = [
        p.relative_to(src).as_posix()
        for folder in ("pages",)
        for p in (src / folder).rglob("*")
        if p.suffix in (".ts", ".tsx")
    ]
    unlisted = [
        p
        for p in pages
        if p not in at.PAGE_ROUTES and not any(p.startswith(prefix) for prefix, _ in at.E2E_AREAS)
    ]
    assert unlisted == [], (
        f"add these pages to PAGE_ROUTES in scripts/affected_tests.py: {unlisted}"
    )
    assert [p for p in at.PAGE_ROUTES if not (src / p).exists()] == []


def test_the_lean_smoke_specs_exist() -> None:
    for spec in at.LEAN_E2E_SMOKE:
        assert (ROOT / at.E2E_DIR / spec).is_file(), spec


def test_the_named_specs_and_tests_exist() -> None:
    specs = {p.name for p in (ROOT / "web3" / "e2e").glob("*.spec.ts")}
    assert set(at.TOUR_SPECS + at.BACKEND_SMOKE + at.WEB_SMOKE) <= specs
    named = [*at.API_TESTS, *at.PROMPT_TESTS, *(t for ts in at.READERS.values() for t in ts)]
    assert [t for t in named if not (ROOT / t).exists()] == []


def test_the_real_web_graph_places_every_page_and_the_known_helpers() -> None:
    ts = at.read_ts_graph(ROOT / "web3" / "src")
    assert "pages/Review.tsx" in ts and "pages/Review.tsx" in at._importers(ts).get(
        "ui/core.tsx", set()
    )
    assert "router.tsx" in at._importers(ts)["pages/Today.tsx"]


def test_a_route_change_that_leaves_the_api_shape_alone_selects_that_routers_specs() -> None:
    assert specs_for("outbound/api/routers/review.py") == [
        "layout.spec.ts",
        "loop.spec.ts",
        "review-mobile.spec.ts",
        "screens.spec.ts",
        "seeker-density.spec.ts",
        "tour.spec.ts",
    ]


def test_a_route_change_that_changes_the_api_shape_selects_every_spec() -> None:
    changed = ["outbound/api/routers/review.py", "web3/openapi.json"]
    assert select_e2e(changed, make_e2e_repo()).full
    assert select_e2e(["outbound/api/routers/me.py"], make_e2e_repo()).full  # name too short
    assert select_e2e(["outbound/api/deps.py"], make_e2e_repo()).full  # every request
