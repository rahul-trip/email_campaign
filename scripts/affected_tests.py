"""Test impact analysis: pick the tests a change can affect; the full suite still runs nightly.

A pull request changes a few files; most of the 230 test files cannot notice. This script reads the
files that changed against the merge base with ``origin/main`` and prints which Python test files
and which browser (Playwright) specs could be affected. It is conservative: when it cannot tell, it
says "full".

Local use (no make, no extra tools)::

    uv run python -m scripts.affected_tests                  # what would run, as commands
    uv run python -m scripts.affected_tests --run            # run the selected Python tests
    uv run python -m scripts.affected_tests --e2e            # also show/run the browser specs
    uv run python -m scripts.affected_tests --base origin/dev   # compare with another branch
    uv run python -m scripts.affected_tests --files outbound/domain/brief.py docs/PLAN.md
    uv run python -m scripts.affected_tests --json           # the whole selection as JSON

Python tests: a test file is selected when it is changed, imports (at any depth) a changed module
(the import graph comes from ``grimp``, the same library import-linter uses, over ``outbound``,
``tests``, ``scripts`` and ``agent``), or mentions a changed module's dotted name as a string
(``monkeypatch.setattr("outbound.x.y")``). A changed data file is mapped to the Python files that
read it (the ones that name it), then through the import graph. ``outbound/api`` also selects the
permission walk and the OpenAPI/MCP staleness tests; ``outbound/prompts`` also selects the golden
prompt tests.

Full suite (Python and browser) when anything global changed: ``conftest.py`` at the top, the
shared fakes and fake world, the models, migrations, ``pyproject.toml``, ``uv.lock``, settings,
the wiring, CI itself, the shard tools, a data file nothing reads by name, a diff over 150 files,
or a graph that cannot be built. ``--full`` forces it.

Browser specs: a changed ``web3/src`` file selects the specs that visit its pages (a small, explicit
page-to-route table, ``PAGE_ROUTES``, plus the import graph of ``web3/src`` for components and
helpers); the shared shell, ``ui/``, ``app/``, ``api/`` and ``styles.css`` select every spec. A
change to the API (``outbound/api``, ``web3/openapi.json``) or to what the browser server runs on
(``scripts/e2e_server.py``, fakes, models, config) selects every spec; other backend code the
server imports selects one end-to-end smoke spec; docs and tests selects none. ``web4`` has no
browser tests yet and no Python test reads it, so it selects nothing here (its contract,
``web4/openapi.json``, selects the API staleness tests as web3's does); its CI job always runs.

CI (``.github/workflows/ci.yml``) runs this with ``--github-output`` to size its test jobs. On a
pull request it adds ``--lean`` (decision 76): Python on at most two shards, the browser specs in
one job (a smoke set instead of every spec), Postgres only for ``outbound/db``, and the Docker image
and dependency audits only when their files change.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("outbound", "tests", "scripts", "agent")
HUGE_DIFF = 150
PY_SHARD_SECONDS = 60.0  # a shard with less test time than this is not worth its own runner
E2E_SHARD_SECONDS = 90.0
MAX_SHARDS = 4
UNKNOWN_FILE_SECONDS = 3.0

# --- rules: Python ----------------------------------------------------------------------------

# Anything here can change every test: run the lot.
PY_FULL = tuple(
    re.compile(p)
    for p in (
        r"^conftest\.py$",
        r"^tests/conftest\.py$",
        r"^tests/stages/(world|fakes)\.py$",
        r"^outbound/db/models\.py$",
        r"^outbound/db/migrations/",
        r"^alembic",
        r"^outbound/db/alembic",
        r"^pyproject\.toml$",
        r"^uv\.lock$",
        r"^\.python-version$",
        r"^outbound/config\.py$",
        r"^outbound/bootstrap\.py$",
        r"^\.github/workflows/",
        r"^scripts/pg_tests\.py$",
        r"^tests/shard_weights\.json$",
    )
)

# Files no Python test can notice (unless a Python file names them: that is checked first).
IGNORED = tuple(
    re.compile(p)
    for p in (
        r"^docs/",
        r"^web2/",
        r"^web3/",
        r"^web4/",  # its own CI job checks it (types, tokens, build, client)
        r"^deploy/",
        r"^\.claude/",
        r"^\.codegraph/",
        r"^\.github/(?!workflows/)",
        r".*\.md$",
        r"^Dockerfile$",
        r"^\.dockerignore$",
        r"^\.gitignore$",
        r"^\.gitleaks\.toml$",
        r"^\.pre-commit-config\.yaml$",
        r"^\.env\.example$",
        r"^data/",
        r"^agent\.md$",
        r"^memory\.md$",
    )
)

# Files that name a document the tests check but never spell out.
READERS: dict[str, tuple[str, ...]] = {
    "docs/technical/api/mcp-reference.md": ("tests/api/test_mcp_docs.py",),
}

API_TESTS = (
    "tests/api/test_permissions.py",
    "tests/api/test_auth_and_errors.py",
    "tests/api/test_mcp_docs.py",
    "tests/api/test_mcp.py",
)
PROMPT_TESTS = (
    "tests/stages/test_seller_prompt_golden.py",
    "tests/stages/test_prompt_fences.py",
)
# prefix -> tests that must also run
EXTRA_TESTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("outbound/api/", API_TESTS),
    ("outbound/prompts/", PROMPT_TESTS),
    ("web3/src/api/", API_TESTS),
    ("web3/openapi.json", API_TESTS),
    ("web4/src/api/", API_TESTS),
    ("web4/openapi.json", API_TESTS),
)

# --- rules: browser ---------------------------------------------------------------------------

E2E_FULL = tuple(
    re.compile(p)
    for p in (
        r"^web3/(package\.json|package-lock\.json|vite\.config\.ts|tsconfig\.json|index\.html)$",
        r"^web3/public/",
        r"^web3/playwright\.config\.ts$",
        r"^web3/e2e/(helpers\.ts|shard\.mjs|shard-weights\.json)$",
        r"^web3/openapi\.json$",
        r"^web3/src/(api|ui|app)/",
        r"^web3/src/(styles\.css|main\.tsx|router\.tsx)$",
        r"^outbound/api/",
        r"^outbound/(bootstrap|config|worker|pipeline)\.py$",
        r"^outbound/db/(models\.py|migrations/)",
        r"^scripts/e2e_server\.py$",
        r"^tests/stages/(world|fakes)\.py$",
        r"^pyproject\.toml$",
        r"^uv\.lock$",
        r"^\.github/workflows/",
    )
)
E2E_IGNORED = tuple(
    re.compile(p)
    for p in (
        r"^docs/",
        r"^web2/",
        r"^web4/",  # no browser tests yet; the browser tests run web3
        r"^deploy/",
        r"^\.claude/",
        r"^\.codegraph/",
        r"^\.github/(?!workflows/)",
        r".*\.md$",
        r"^Dockerfile$",
        r"^\.dockerignore$",
        r"^\.gitignore$",
        r"^\.gitleaks\.toml$",
        r"^\.pre-commit-config\.yaml$",
        r"^\.env\.example$",
        r"^data/",
        r"^agent/",
        r"^tests/",
        r"^scripts/",
        r"^web3/scripts/",
        r"^web3/(FEATURE_MAP|VERIFICATION)\.md$",
        r"^\.python-version$",
        r"^conftest\.py$",
        r".*\.xlsx$",
    )
)

E2E_DIR = "web3/e2e"
SRC = "web3/src"
TOUR_SPECS = ("tour.spec.ts", "seeker-tour.spec.ts")
# One end-to-end flow through the real engine, for a backend change that is not the API.
BACKEND_SMOKE = ("loop.spec.ts",)
# Broad specs that look at every screen: they join any page change.
WEB_SMOKE = ("tour.spec.ts", "layout.spec.ts")
ROUTER_STEM_MIN = 4  # a shorter router name ("me") would match any spec
SEEKER_SPEC = re.compile(r"^seeker-.*\.spec\.ts$")

# What a page is found by: regular expressions over a spec's text (its routes). The key is a path
# under web3/src. "seeker" and "admin" mean those families of specs. A page that is not here (or in
# E2E_AREAS) makes a change to it select every spec, so a new page is never silently skipped;
# tests/scripts/test_affected_tests.py fails until it is listed.
PAGE_ROUTES: dict[str, tuple[str, ...]] = {
    "pages/Attention.tsx": (r'"/attention', r"/attention"),
    "pages/Campaigns.tsx": (r'"/campaigns', r"/campaigns"),
    "pages/Compliance.tsx": (r"/compliance",),
    "pages/LeadDetail.tsx": (r"/leads/",),
    "pages/LeadJourney.tsx": (r"journey",),
    "pages/Leads.tsx": (r"/leads",),
    "pages/LinkedIn.tsx": (r"/linkedin",),
    "pages/Jobs.tsx": (r"/jobs",),
    "pages/Mailboxes.tsx": (r"/mailboxes",),
    "pages/Onboarding.tsx": (r"/onboarding",),
    "pages/Reports.tsx": (r"/reports",),
    "pages/Review.tsx": (r"/review",),
    "pages/RunDetail.tsx": (r"/runs",),
    "pages/Runs.tsx": (r"/runs",),
    "pages/Settings.tsx": (r"/settings",),
    "pages/SettingsIntegrations.tsx": (r"/settings",),
    "pages/SettingsPlan.tsx": (r"/settings",),
    "pages/SettingsTeam.tsx": (r"/settings",),
    "pages/settingsTabs.ts": (r"/settings",),
    "pages/SenderProfileParts.tsx": (r"/settings", r"/onboarding"),
    "pages/Targets.tsx": (r"/targets",),
    "pages/Today.tsx": (r'goto\("/"\)', r"today"),
    "pages/Triage.tsx": (r"/triage",),
    "pages/SeekerGuides.tsx": ("seeker",),
    "pages/SeekerJobSearch.tsx": ("seeker",),
    "pages/SeekerToday.tsx": ("seeker",),
    "pages/onboarding/Audience.tsx": (r"/onboarding",),
    "pages/onboarding/Company.tsx": (r"/onboarding",),
    "pages/onboarding/FirstLeads.tsx": (r"/onboarding",),
    "pages/onboarding/Frame.tsx": (r"/onboarding",),
    "pages/onboarding/Sender.tsx": (r"/onboarding",),
}
# A whole directory of pages that is found the same way.
E2E_AREAS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("pages/onboarding/seeker/", ("seeker",)),
    ("admin/", ("admin",)),
    ("tour/", ("tour",)),
)
# Files whose only importers are pages (a change selects what its importers select).
SHARED_LEAF_DIRS = ("components/", "lib/")
# Reaching one of these while looking for importers is not a page: it only mounts pages.
ENTRY_POINTS = ("main.tsx", "router.tsx", "admin/AdminApp.tsx")

# --- the import graphs ------------------------------------------------------------------------


class Graph(Protocol):
    """Python modules and who imports whom, transitively."""

    @property
    def modules(self) -> set[str]: ...

    def importers(self, module: str) -> set[str]:
        """Modules that import ``module``, at any depth."""
        ...

    def imports(self, module: str) -> set[str]:
        """Modules ``module`` imports, at any depth."""
        ...


class GrimpGraph:
    def __init__(self) -> None:
        import grimp

        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        self._graph = grimp.build_graph(*PACKAGES)

    @property
    def modules(self) -> set[str]:
        return set(self._graph.modules)

    def importers(self, module: str) -> set[str]:
        return set(self._graph.find_downstream_modules(module))

    def imports(self, module: str) -> set[str]:
        return set(self._graph.find_upstream_modules(module))


def module_of(path: str) -> str | None:
    """``outbound/domain/x.py`` -> ``outbound.domain.x`` (``__init__`` is its package)."""
    if not path.endswith(".py") or path.split("/")[0] not in PACKAGES:
        return None
    parts = path[: -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def path_of(module: str, exists: Callable[[str], bool]) -> str | None:
    base = module.replace(".", "/")
    for candidate in (f"{base}.py", f"{base}/__init__.py"):
        if exists(candidate):
            return candidate
    return None


def is_test_file(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.split("/")[0] in ("tests", "agent") and (
        (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")
    )


# --- selection --------------------------------------------------------------------------------


@dataclass
class Selection:
    full: bool = False
    reason: str = ""
    files: list[str] = field(default_factory=list)  # test files, or spec names for the browser

    @staticmethod
    def everything(reason: str) -> Selection:
        return Selection(full=True, reason=reason)


@dataclass
class Repo:
    """What selection needs to know about the checkout (a fake in the unit tests)."""

    tests: list[str]  # every Python test file
    exists: Callable[[str], bool]
    text_of: Callable[[str], str]  # source of a Python file under PACKAGES or conftest
    python_files: list[
        str
    ]  # every Python file under PACKAGES (data-file readers are looked up here)
    graph: Graph | None


def _matches(path: str, patterns: Iterable[re.Pattern[str]]) -> bool:
    return any(p.search(path) for p in patterns)


def _readers(path: str, repo: Repo) -> set[str]:
    """Python files that name this data file (by path, or by file name inside our own packages)."""
    needles = {path}
    if path.split("/")[0] in PACKAGES:
        needles.add(path.rsplit("/", 1)[-1])
    found = {py for py in repo.python_files if any(n in repo.text_of(py) for n in needles)}
    found.discard(path)
    return found


def select_python(changed: Sequence[str], repo: Repo) -> Selection:
    if len(changed) > HUGE_DIFF:
        return Selection.everything(f"{len(changed)} files changed (over {HUGE_DIFF})")
    for path in changed:
        if _matches(path, PY_FULL):
            return Selection.everything(f"{path} can change every test")
    graph = repo.graph
    if graph is None:
        return Selection.everything("the import graph could not be built")

    selected: set[str] = set()
    modules: set[str] = set()
    for path in changed:
        selected.update(
            t for prefix, tests in EXTRA_TESTS if path.startswith(prefix) for t in tests
        )
        selected.update(READERS.get(path, ()))
        name = path.rsplit("/", 1)[-1]
        if name == "conftest.py":  # a deeper conftest.py shapes every test below it
            folder = path.rsplit("/", 1)[0] + "/"
            selected.update(t for t in repo.tests if t.startswith(folder))
            continue
        if path.endswith(".py"):
            module = module_of(path)
            if module is None:
                if _matches(path, IGNORED):
                    continue
                return Selection.everything(f"{path} is Python outside {', '.join(PACKAGES)}")
            if not repo.exists(path):  # deleted: whoever imported it changed too; the package may
                module = module.rsplit(".", 1)[0] if "." in module else module
            modules.add(module)
            continue
        readers = _readers(path, repo)
        if readers:
            modules.update(m for m in map(module_of, readers) if m)
            continue
        if _matches(path, IGNORED):
            continue
        if "fixtures" in path.split("/"):  # read through the folder, not by name
            folder = path.split("/fixtures/")[0] + "/"
            near = {
                p for p in repo.python_files if p.startswith(folder) and "/" not in p[len(folder) :]
            }
            modules.update(m for m in map(module_of, near) if m)
            continue
        return Selection.everything(f"{path} is a data file that no Python file names")

    known = graph.modules
    for module in modules:
        if module not in known:
            continue
        family = {module, *graph.importers(module)}
        for hit in family:
            hit_path = path_of(hit, repo.exists)
            if hit_path and is_test_file(hit_path):
                selected.add(hit_path)
    # Tests that name a changed module as a string (monkeypatch targets, importlib).
    names = [m for m in modules if m.split(".")[0] in ("outbound", "scripts", "agent")]
    if names:
        for test in repo.tests:
            source = repo.text_of(test)
            if any(n in source for n in names):
                selected.add(test)
    # A changed test file is always itself selected.
    selected.update(p for p in changed if is_test_file(p) and repo.exists(p))
    selected &= set(repo.tests)
    return Selection(
        reason=f"{len(selected)} of {len(repo.tests)} test files", files=sorted(selected)
    )


# --- browser ----------------------------------------------------------------------------------

TsGraph = dict[str, list[str]]  # file under web3/src (relative) -> files it imports (relative)

_TS_IMPORT = re.compile(r"""(?:from\s+|import\s*\(?\s*)["'](\.[^"']*)["']""")


def read_ts_graph(src: Path) -> TsGraph:
    files = {
        p.relative_to(src).as_posix(): p
        for p in src.rglob("*")
        if p.suffix in (".ts", ".tsx", ".css")
    }
    graph: TsGraph = {}
    for rel, path in files.items():
        found: list[str] = []
        base = Path(rel).parent
        for target in _TS_IMPORT.findall(path.read_text(encoding="utf-8")):
            joined = os.path.normpath((base / target).as_posix()).replace("\\", "/")
            for candidate in (
                joined,
                f"{joined}.ts",
                f"{joined}.tsx",
                f"{joined}/index.ts",
                f"{joined}/index.tsx",
            ):
                if candidate in files:
                    found.append(candidate)
                    break
        graph[rel] = found
    return graph


def _importers(ts: TsGraph) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = {}
    for file, imports in ts.items():
        for target in imports:
            reverse.setdefault(target, set()).add(file)
    return reverse


@dataclass
class E2eRepo:
    specs: list[str]  # spec file names, e.g. "loop.spec.ts"
    spec_text: Callable[[str], str]  # source of a spec or e2e helper by name
    ts: TsGraph
    helpers: list[str]  # non-spec .ts files in the e2e folder
    # Modules the browser server runs (scripts.e2e_server's imports); None if unknown.
    server_modules: set[str] | None = None


def _area_specs(area: str, repo: E2eRepo) -> set[str]:
    if area == "seeker":
        return {s for s in repo.specs if SEEKER_SPEC.match(s)}
    if area == "admin":
        return {s for s in repo.specs if "/admin" in repo.spec_text(s)}
    if area == "tour":
        return {s for s in TOUR_SPECS if s in repo.specs}
    raise ValueError(area)


def _specs_for_page(page: str, repo: E2eRepo) -> set[str] | None:
    """Specs that visit a page, or None when the page is not listed (so: every spec)."""
    if page in PAGE_ROUTES:
        found: set[str] = set()
        for key in PAGE_ROUTES[page]:
            if key == "seeker":
                found |= _area_specs("seeker", repo)
                continue
            pattern = re.compile(key, re.IGNORECASE)
            found |= {s for s in repo.specs if pattern.search(repo.spec_text(s))}
        return found
    for prefix, areas in E2E_AREAS:
        if page.startswith(prefix):
            found = set()
            for area in areas:
                found |= _area_specs(area, repo)
            return found
    return None


def _web_impact(rel: str, repo: E2eRepo) -> set[str] | None:
    """Specs a changed file under web3/src can affect; None means every spec."""
    reverse = _importers(repo.ts)
    if rel not in repo.ts:
        return None  # a file we cannot place
    pages: set[str] = set()
    seen = {rel}
    queue = [rel]
    while queue:
        current = queue.pop()
        if current == "admin/AdminApp.tsx":
            pages.add(current)  # the admin screens' own shell: the admin specs
            continue
        if current in ENTRY_POINTS:
            if current == rel:
                return None
            continue  # it only mounts pages
        if current.startswith(("pages/", "admin/", "tour/")):
            pages.add(current)
        elif not current.startswith(SHARED_LEAF_DIRS):
            return None  # ui/, app/, api/, styles.css ...: used everywhere
        for importer in reverse.get(current, ()):
            if importer not in seen:
                seen.add(importer)
                queue.append(importer)
    specs: set[str] = set()
    for page in pages:
        found = _specs_for_page(page, repo)
        if found is None:
            return None
        specs |= found
    specs |= {s for s in WEB_SMOKE if s in repo.specs}
    return specs


def _route_specs(path: str, repo: E2eRepo) -> set[str] | None:
    """A route or MCP file changed but the API's shape did not: the specs that mention it.

    The generated client (web3/openapi.json) is checked against the code in CI, so a change that
    leaves it alone changes what a route does, not what the web app may ask. Only the named
    router's screens and the smoke specs can notice. None: not such a file, or a name too short
    to search for.
    """
    if not path.endswith(".py"):
        return None
    if path.startswith("outbound/api/routers/"):
        stem = path.rsplit("/", 1)[-1][: -len(".py")]
        pattern = re.compile(stem, re.IGNORECASE)
    elif path.startswith("outbound/api/mcp/"):
        pattern = re.compile(r"mcp|/connect|/authorize", re.IGNORECASE)
        stem = "mcp"
    else:
        return None
    if len(stem) < ROUTER_STEM_MIN or stem == "__init__":
        return None
    found = {s for s in repo.specs if pattern.search(repo.spec_text(s))}
    return found | {s for s in (*BACKEND_SMOKE, *WEB_SMOKE) if s in repo.specs}


def select_e2e(changed: Sequence[str], repo: E2eRepo) -> Selection:
    if len(changed) > HUGE_DIFF:
        return Selection.everything(f"{len(changed)} files changed (over {HUGE_DIFF})")
    selected: set[str] = set()
    contract_changed = "web3/openapi.json" in changed  # CI keeps the file equal to the API's shape
    for path in changed:
        if not contract_changed and (found := _route_specs(path, repo)) is not None:
            selected |= found
            continue
        if _matches(path, E2E_FULL):
            return Selection.everything(f"{path} changes what every browser test runs on")
        if path.startswith(f"{E2E_DIR}/"):
            name = path[len(E2E_DIR) + 1 :]
            if name.endswith(".spec.ts"):
                if name in repo.specs:
                    selected.add(name)
                continue
            if name.endswith(".ts"):  # a helper: every spec that imports it, at any depth
                stem = name[: -len(".ts")]
                users = {s for s in repo.specs if f'"./{stem}"' in repo.spec_text(s)}
                for other in repo.helpers:
                    if other != name and f'"./{stem}"' in repo.spec_text(other):
                        other_stem = other[: -len(".ts")]
                        users |= {s for s in repo.specs if f'"./{other_stem}"' in repo.spec_text(s)}
                selected |= users or set(repo.specs)
                continue
            return Selection.everything(f"{path} is an unknown browser test file")
        if path.startswith(f"{SRC}/"):
            impact = _web_impact(path[len(SRC) + 1 :], repo)
            if impact is None:
                return Selection.everything(f"{path} is shared by every screen")
            selected |= impact
            continue
        if path.startswith("outbound/") and not _matches(path, E2E_IGNORED):
            if repo.server_modules is None:
                return Selection.everything("the browser server's modules are unknown")
            module = module_of(path)
            if module is None or module in repo.server_modules or path.rsplit(".", 1)[-1] != "py":
                selected |= {s for s in BACKEND_SMOKE if s in repo.specs}
            continue
        if path.startswith("web3/") and not _matches(path, E2E_IGNORED):
            return Selection.everything(f"{path} is an unknown web file")
        if _matches(path, E2E_IGNORED):
            continue
        return Selection.everything(f"{path} is not a file this script knows")
    return Selection(reason=f"{len(selected)} of {len(repo.specs)} specs", files=sorted(selected))


# --- shards -----------------------------------------------------------------------------------


def shard_count(files: Sequence[str], weights: dict[str, float], seconds: float) -> int:
    if not files:
        return 0
    total = sum(weights.get(f, UNKNOWN_FILE_SECONDS) for f in files)
    return max(1, min(MAX_SHARDS, len(files), math.ceil(total / seconds)))


@dataclass
class Plan:
    python: Selection
    e2e: Selection
    py_shards: int
    e2e_shards: int
    # Postgres: the test targets (empty: no Postgres job) and the shard count.
    pg_targets: list[str] = field(default_factory=list)
    pg_shards: int = 0
    image: bool = True  # build the Docker image
    audit: bool = True  # pip-audit and npm audit


def _pg_targets(python: Selection) -> list[str]:
    """The Python tests that also run on Postgres: the ``tests/`` part (agent/ never ran there)."""
    if python.full:
        return ["tests"]
    return [f for f in python.files if f.startswith("tests/")]


def make_plan(
    python: Selection, e2e: Selection, py_weights: dict[str, float], e2e_weights: dict[str, float]
) -> Plan:
    py_shards = (
        MAX_SHARDS if python.full else shard_count(python.files, py_weights, PY_SHARD_SECONDS)
    )
    pg_targets = _pg_targets(python)
    return Plan(
        python=python,
        e2e=e2e,
        py_shards=py_shards,
        e2e_shards=MAX_SHARDS
        if e2e.full
        else shard_count(e2e.files, e2e_weights, E2E_SHARD_SECONDS),
        pg_targets=pg_targets,
        pg_shards=py_shards if pg_targets else 0,
    )


# --- lean pull requests (decision 76) ---------------------------------------------------------
#
# A pull request runs fewer, smaller jobs; the full matrix runs on a push to main, nightly, before a
# deploy and on a pull request labelled `full-tests`, so what a lean run skips is still caught
# before anything ships.

LEAN_PY_SHARDS = 2  # Python on SQLite: at most two runners, even for the whole suite
LEAN_E2E_SMOKE = (  # one browser job; when every spec would run, these stand in for them
    "onboarding.spec.ts",
    "seeker-onboarding.spec.ts",
    "tour.spec.ts",
    "seeker-tour.spec.ts",
)
# Postgres runs on a pull request only when the database layer or row-level security changes.
LEAN_PG_PATHS = tuple(re.compile(p) for p in (r"^outbound/db/", r"^tests/db/test_rls[^/]*\.py$"))
LEAN_PG_TARGETS = ("tests/db", "tests/api")
# The dependencies the Docker image installs.
IMAGE_DEPENDENCIES = (
    r"^pyproject\.toml$",
    r"^uv\.lock$",
    r"^web3/package(-lock)?\.json$",
    r"^web4/package(-lock)?\.json$",
)
# The dependency audits run on a pull request only when the dependencies change.
LEAN_AUDIT_PATHS = tuple(re.compile(p) for p in IMAGE_DEPENDENCIES)
# The Docker image builds on a pull request only when what goes into it (beyond the code) changes.
LEAN_IMAGE_PATHS = tuple(
    re.compile(p)
    for p in (
        *IMAGE_DEPENDENCIES,
        r"^Dockerfile$",
        r"^\.dockerignore$",
        r"^deploy/",
        r"^\.python-version$",
    )
)


def lean(plan: Plan, changed: Sequence[str], specs: Sequence[str]) -> Plan:
    """The pull-request plan: the same selection on fewer runners, and only the jobs it needs."""
    e2e = plan.e2e
    if e2e.full:
        smoke = [s for s in LEAN_E2E_SMOKE if s in specs]
        e2e = Selection(reason=f"smoke set ({e2e.reason})", files=smoke)
    postgres = any(_matches(p, LEAN_PG_PATHS) for p in changed)
    return Plan(
        python=plan.python,
        e2e=e2e,
        py_shards=min(plan.py_shards, LEAN_PY_SHARDS),
        e2e_shards=1 if e2e.files else 0,
        pg_targets=list(LEAN_PG_TARGETS) if postgres else [],
        pg_shards=1 if postgres else 0,
        image=any(_matches(p, LEAN_IMAGE_PATHS) for p in changed),
        audit=any(_matches(p, LEAN_AUDIT_PATHS) for p in changed),
    )


def plan_json(plan: Plan) -> dict[str, object]:
    def part(sel: Selection, shards: int) -> dict[str, object]:
        return {
            "full": sel.full,
            "reason": sel.reason,
            "files": [] if sel.full else sel.files,
            "shards": list(range(1, shards + 1)),
            "shard_total": shards,
        }

    return {"python": part(plan.python, plan.py_shards), "e2e": part(plan.e2e, plan.e2e_shards)}


_SAFE = re.compile(r"^[A-Za-z0-9_./-]+$")


def github_output(plan: Plan) -> str:
    """``key=value`` lines for ``$GITHUB_OUTPUT``. File names are checked, never shell-escaped."""
    data = plan_json(plan)
    py = data["python"]
    e2e = data["e2e"]
    assert isinstance(py, dict) and isinstance(e2e, dict)
    py_files = [f for f in py["files"] if _SAFE.match(f)]
    specs = [f for f in e2e["files"] if _SAFE.match(f)]
    lines = {
        "py_full": str(py["full"]).lower(),
        "py_files": " ".join(py_files),
        "py_shards": json.dumps(py["shards"]),
        "py_total": str(py["shard_total"]),
        "py_reason": str(py["reason"]),
        "e2e_full": str(e2e["full"]).lower(),
        "e2e_specs": ",".join(specs),
        "e2e_shards": json.dumps(e2e["shards"]),
        "e2e_total": str(e2e["shard_total"]),
        "e2e_reason": str(e2e["reason"]),
        "pg_targets": " ".join(t for t in plan.pg_targets if _SAFE.match(t)),
        "pg_shards": json.dumps(list(range(1, plan.pg_shards + 1))),
        "pg_total": str(plan.pg_shards),
        "image": str(plan.image).lower(),
        "audit": str(plan.audit).lower(),
    }
    return "".join(f"{k}={v}\n" for k, v in lines.items())


# --- git and the real checkout ----------------------------------------------------------------


def _git(*args: str) -> str:
    # A fixed command with our own arguments.
    return subprocess.run(
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def changed_files(base: str) -> list[str]:
    """Files changed from the merge base with ``base`` to the working tree, plus untracked files."""
    merge_base = _git("merge-base", base, "HEAD").strip()
    names = _git("diff", "--name-only", "--no-renames", merge_base).splitlines()
    names += _git("ls-files", "--others", "--exclude-standard").splitlines()
    return sorted({n for n in names if n})


def _tracked(prefixes: Sequence[str]) -> list[str]:
    return [p for p in _git("ls-files", *prefixes).splitlines() if (ROOT / p).exists()]


def _load_weights(path: Path) -> dict[str, float]:
    try:
        return {k: float(v) for k, v in json.loads(path.read_text()).items()}
    except (OSError, ValueError):
        return {}


_text_cache: dict[str, str] = {}


def _text(path: str) -> str:
    if path not in _text_cache:
        try:
            _text_cache[path] = (ROOT / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            _text_cache[path] = ""
    return _text_cache[path]


def build_repo() -> Repo:
    tracked = _tracked(["*.py"])
    python_files = [p for p in tracked if p.split("/")[0] in PACKAGES]
    tests = [p for p in python_files if is_test_file(p)]
    try:
        graph: Graph | None = GrimpGraph()
    except Exception:
        graph = None
    return Repo(
        tests=tests,
        exists=lambda p: (ROOT / p).exists(),
        text_of=_text,
        python_files=python_files,
        graph=graph,
    )


def build_e2e_repo(graph: Graph | None) -> E2eRepo:
    folder = ROOT / E2E_DIR
    names = sorted(p.name for p in folder.glob("*.ts"))
    specs = [n for n in names if n.endswith(".spec.ts")]
    server: set[str] | None = None
    if graph is not None and "scripts.e2e_server" in graph.modules:
        server = graph.imports("scripts.e2e_server") | {"scripts.e2e_server"}
    return E2eRepo(
        specs=specs,
        spec_text=lambda n: (folder / n).read_text(encoding="utf-8"),
        ts=read_ts_graph(ROOT / SRC),
        helpers=[n for n in names if not n.endswith(".spec.ts")],
        server_modules=server,
    )


def compute(changed: Sequence[str], *, full: bool = False, lean_run: bool = False) -> Plan:
    repo = build_repo()
    e2e_repo = build_e2e_repo(repo.graph)
    if full:
        python = Selection.everything("full run requested")
        e2e = Selection.everything("full run requested")
    else:
        python = select_python(changed, repo)
        e2e = select_e2e(changed, e2e_repo)
    plan = make_plan(
        python,
        e2e,
        _load_weights(ROOT / "tests" / "shard_weights.json"),
        _load_weights(ROOT / E2E_DIR / "shard-weights.json"),
    )
    return lean(plan, changed, e2e_repo.specs) if lean_run else plan


# --- command line -----------------------------------------------------------------------------


def pytest_command(plan: Plan) -> list[str] | None:
    if plan.python.full:
        return ["uv", "run", "pytest", "-n", "auto", "--dist", "loadfile"]
    if not plan.python.files:
        return None
    return ["uv", "run", "pytest", "-n", "auto", "--dist", "loadfile", *plan.python.files]


def playwright_command(plan: Plan) -> list[str] | None:
    if plan.e2e.full:
        return ["npx", "playwright", "test"]
    if not plan.e2e.files:
        return None
    return [
        "npx",
        "playwright",
        "test",
        *(f"e2e/{s.replace('.', chr(92) + '.')}$" for s in plan.e2e.files),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument(
        "--base", default="origin/main", help="branch to compare with (default origin/main)"
    )
    parser.add_argument("--files", nargs="*", help="use this list of changed files instead of git")
    parser.add_argument("--full", action="store_true", help="select everything")
    parser.add_argument("--run", action="store_true", help="run the selected tests")
    parser.add_argument(
        "--e2e", action="store_true", help="also show (and with --run, run) the browser specs"
    )
    parser.add_argument("--json", action="store_true", help="print the selection as JSON")
    parser.add_argument("--github-output", help="append key=value lines for CI to this file")
    parser.add_argument(
        "--lean",
        action="store_true",
        help="a pull request's plan: fewer shards, a browser smoke set, Postgres and the image"
        " only when their files change",
    )
    args = parser.parse_args(argv)

    try:
        changed = list(args.files) if args.files is not None else changed_files(args.base)
    except subprocess.CalledProcessError as error:
        print(
            f"cannot read the diff against {args.base} ({error}); running everything",
            file=sys.stderr,
        )
        changed = []
        args.full = True
    plan = compute(changed, full=args.full, lean_run=args.lean and not args.full)

    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as out:
            out.write(github_output(plan))
    if args.json:
        print(json.dumps(plan_json(plan), indent=2))
    else:
        print(f"{len(changed)} changed files")
        print(f"python: {'FULL' if plan.python.full else 'selected'} - {plan.python.reason}")
        command = pytest_command(plan)
        print("  " + (" ".join(command) if command else "(nothing to run)"))
        print(f"browser: {'FULL' if plan.e2e.full else 'selected'} - {plan.e2e.reason}")
        e2e_command = playwright_command(plan)
        if args.e2e:
            print(
                "  (cd web3 && "
                + (" ".join(e2e_command) if e2e_command else "nothing to run")
                + ")"
            )
        else:
            print("  (add --e2e to see the command)")
    if args.run:
        sys.stdout.flush()  # our lines first, then the tests' own
        status = 0
        command = pytest_command(plan)
        if command:
            status = subprocess.run(command, cwd=ROOT).returncode
        if args.e2e and status == 0:
            e2e_command = playwright_command(plan)
            if e2e_command:
                status = subprocess.run(e2e_command, cwd=ROOT / "web3").returncode
        return status
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
