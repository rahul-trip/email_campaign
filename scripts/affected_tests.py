"""Test impact analysis: pick the tests a change can affect; the full suite still runs nightly.

A pull request changes a few files; most of the 230 test files cannot notice. This script reads the
files that changed against the merge base with ``origin/main`` and prints which Python test files
could be affected, and whether the web4 browser check could. It is conservative: when it cannot
tell, it says "full".

Local use (no make, no extra tools)::

    uv run python -m scripts.affected_tests                  # what would run, as commands
    uv run python -m scripts.affected_tests --run            # run the selected Python tests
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

Full suite (and the browser check) when anything global changed: ``conftest.py`` at the top, the
shared fakes and fake world, the models, migrations, ``pyproject.toml``, ``uv.lock``, settings,
the wiring, CI itself, the shard tools, a data file nothing reads by name, a diff over 150 files,
or a graph that cannot be built. ``--full`` forces it.

Browser check (``web4/scripts/browser-pass.mjs``, every web4 page against the real server with fake
vendors): it runs when web4's own app changes, or anything the server it drives is made of
(``outbound/``, ``scripts/e2e_server.py``, the fakes, dependencies, CI), and for any file this
script does not know. Docs and tests do not run it. A server file the browser sees maps to the
specs of its screens (``BROWSER_TAGS``) and never runs the crawl; the crawl runs only when page
code, the crawl, the fake server or the workflow changed, or on a full run. web4's types, tokens,
build and API client are a CI job that always runs.

``web2/`` and ``web3/`` are retired: kept in the repository, never built or tested, so a change
there selects nothing.

CI (``.github/workflows/ci.yml``) runs this with ``--github-output`` to size its test jobs. On a
pull request it adds ``--lean`` (decision 76): Python on at most three shards, Postgres (two shards)
only for ``outbound/db``, and the Docker image and dependency audits only when their files change.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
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
MAX_SHARDS = 4
UNKNOWN_FILE_SECONDS = 3.0

RETIRED = ("web2/", "web3/")  # kept, never built or tested: a change there selects nothing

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
    ("web4/src/api/", API_TESTS),
    ("web4/openapi.json", API_TESTS),
)

# Files whose changes are usually local to a few named symbols. When the diff against the base
# touches only named settings, classes, functions or enum members (no imports, validators,
# ``model_config`` or other module-level code), only the tests that name those symbols run.
NARROW = (
    "outbound/config.py",
    "outbound/api/schemas.py",
    "outbound/domain/enums.py",
    "outbound/domain/platform_settings.py",
    "tests/stages/fakes.py",
    "tests/stages/world.py",
    "tests/api/conftest.py",
)
NARROW_MAX_SYMBOLS = 15
_ENV_NAMES = ("outbound/config.py",)  # settings: also match the environment variable


def _named(node: ast.stmt) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
        if isinstance(target, ast.Name):
            return target.id
    return None


def _special(node: ast.stmt, name: str) -> bool:
    """A class member whose change reaches every field: ``model_config`` or a validator."""
    if name == "model_config":
        return True
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return any("validator" in ast.dump(d) for d in node.decorator_list)
    return False


def _parts(source: str) -> dict[str, str]:
    """Every comparable piece as ``{key: ast dump}``: named top-level symbols, named class members
    (``Class.member``), each class's header, and keys starting ``!`` for what cannot be narrowed
    (imports and other module-level code, ``model_config``, validators)."""
    parts: dict[str, str] = {}
    other: list[str] = []
    for node in ast.parse(source).body:
        name = _named(node)
        if name is None:
            other.append(ast.dump(node))
            continue
        if not isinstance(node, ast.ClassDef):
            parts[name] = ast.dump(node)
            continue
        header = [ast.dump(n) for n in (*node.bases, *node.keywords, *node.decorator_list)]
        for member in node.body:
            member_name = _named(member)
            if member_name is None:
                header.append(ast.dump(member))
                continue
            key = f"{name}.{member_name}"
            parts[f"!{key}" if _special(member, member_name) else key] = ast.dump(member)
        parts[name] = "\n".join(header)
    parts["!module code"] = "\n".join(other)
    return parts


def changed_symbols(old: str, new: str) -> tuple[set[str] | None, str]:
    """The names a change touches, or None and why the change cannot be narrowed."""
    try:
        before, after = _parts(old), _parts(new)
    except (SyntaxError, ValueError) as error:
        return None, f"cannot parse ({error.__class__.__name__})"
    keys = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    special = sorted(k[1:] for k in keys if k.startswith("!"))
    if special:
        return None, f"{', '.join(special)} changed"
    names = {k.rsplit(".", 1)[-1] if k.startswith("Settings.") else k for k in keys}
    if len(names) > NARROW_MAX_SYMBOLS:
        return None, f"{len(names)} symbols changed (over {NARROW_MAX_SYMBOLS})"
    return names, ""


def _narrow(path: str, repo: Repo) -> tuple[set[str] | None, str]:
    """Test files that can notice this change to a NARROW file, or None and why not."""
    old = repo.old_text_of(path) if repo.old_text_of else None
    if old is None or not repo.exists(path):
        return None, "new, deleted or no base version"
    names, why = changed_symbols(old, repo.text_of(path))
    if names is None:
        return None, why
    if not names:
        return set(), "nothing named changed"
    # ``Class.member`` is matched by its class; a setting by its name and its environment variable.
    words = {n.split(".")[0] for n in names}
    words |= {n.upper() for n in words} if path in _ENV_NAMES else set()
    pattern = re.compile(r"\b(" + "|".join(sorted(map(re.escape, words))) + r")\b")
    found = {t for t in repo.tests if t != path and pattern.search(repo.text_of(t))}
    module, graph = module_of(path), repo.graph
    if module and graph is not None and module in graph.modules:
        for user in graph.importers(module):  # modules that use a changed name, then their tests
            user_path = path_of(user, repo.exists)
            if not user_path or not pattern.search(repo.text_of(user_path)):
                continue
            for hit in {user, *graph.importers(user)}:
                hit_path = path_of(hit, repo.exists)
                if hit_path and is_test_file(hit_path):
                    found.add(hit_path)
    return found, f"{', '.join(sorted(names))} changed"


# --- rules: the browser check ------------------------------------------------------------------

# What the browser check cannot notice. Anything else runs it, so an unknown file is never skipped.
BROWSER_IGNORED = tuple(
    re.compile(p)
    for p in (
        r"^docs/",
        r"^web4/(design-refs|audit)/",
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
        r"^tests/(?!stages/(world|fakes)\.py$)",
        r"^scripts/(?!(e2e_server|__init__)\.py$)",
        r"^conftest\.py$",
        r"^theme/",  # its outputs (web4, outbound/) are what change what a page shows
        r".*\.xlsx$",
    )
)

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


# A change to one of these web4 files runs only the Playwright specs with these tags (and no
# browser-pass crawl). A path not listed here, or shared code, runs the whole browser check. To map
# a new page, tag its specs (``test("...", { tag: ["@area"] }, ...)``) and add a line here.
_PAGES = r"^web4/src/pages/"
BROWSER_TAGS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = tuple(
    (re.compile(p), tags)
    for p, tags in (
        (_PAGES + r"(Review\.tsx|review/)", ("@review",)),
        (_PAGES + r"records/(Journey\.tsx|calls\.ts|Stepper\.tsx)$", ("@journey", "@records")),
        (_PAGES + r"(Records|Record|Targets|Jobs)\.tsx$", ("@records",)),
        (_PAGES + r"(records|jobs)/", ("@records",)),
        (_PAGES + r"(NeedsYou\.tsx|needsyou/)", ("@holds", "@credits")),
        (_PAGES + r"(Today\.tsx|today/)", ("@today",)),
        (_PAGES + r"(Searches\.tsx|Search\.tsx|Brief\.tsx|finding/)", ("@engine", "@records")),
        (_PAGES + r"(Onboarding\.tsx|onboarding/)", ("@onboarding",)),
        (_PAGES + r"(ProofEditor\.tsx|proof/)", ("@proof",)),
        (_PAGES + r"(Compliance\.tsx|compliance/)", ("@compliance",)),
        (_PAGES + r"(public|getstarted)/", ("@public",)),
        (_PAGES + r"settings/Plan\.tsx$", ("@credits",)),
        (_PAGES + r"settings/(?!Plan\.tsx$)", ("@roles",)),
        (r"^web4/src/admin/", ("@admin",)),
        (r"^web4/(pwa/|public/(offline\.html|manifest\.webmanifest)|src/lib/pwa\.ts)", ("@pwa",)),
        # Server files the browser sees, mapped to the specs of the screens they feed (no crawl). A
        # server file not listed here (app wiring, auth, schemas, shared services) runs everything.
        (r"^outbound/api/mcp/", ("@mcp",)),
        (r"^outbound/api/routers/(admin|analytics)\.py$", ("@admin",)),
        (r"^outbound/services/(admin|analytics|staff_alerts)\.py$", ("@admin",)),
        (r"^outbound/api/(proof_html\.py|routers/proof\.py)$", ("@proof",)),
        (r"^outbound/api/routers/team\.py$", ("@roles",)),
        (r"^outbound/api/routers/usage\.py$", ("@credits",)),
    )
)
# The browser-pass crawl (a screenshot of every page) runs only when what a page shows could have
# changed: the app, the crawl, the fake server and its fakes, the workflow. A server-only change
# that maps to tags above never runs it; main and the nightly run do (``--full``).
CRAWL_PATHS = tuple(
    re.compile(p)
    for p in (
        r"^web4/src/",
        r"^web4/scripts/",
        r"^web4/(index\.html|vite\.config\.[a-z]+|package(-lock)?\.json)$",
        r"^scripts/e2e_server\.py$",
        r"^tests/stages/(world|fakes)\.py$",
        r"^\.github/workflows/",
        r"^outbound/api/mcp/app\.html$",
    )
)
SPEC_SHARDS = 3  # the whole Playwright suite on this many runners (``--shard``)
# A changed spec runs itself (helpers.ts is shared, so it runs everything).
BROWSER_SPEC = re.compile(r"^web4/e2e/([A-Za-z0-9_.-]+)\.spec\.ts$")
_TAG = re.compile(r"^@[a-z0-9-]+$")


# --- selection --------------------------------------------------------------------------------


@dataclass
class Selection:
    full: bool = False
    reason: str = ""
    files: list[str] = field(default_factory=list)  # test files, or spec names for the browser
    tags: list[str] = field(default_factory=list)  # browser only: Playwright tags (targeted run)
    crawl: bool = False  # browser only: the browser-pass crawl runs too

    @staticmethod
    def everything(reason: str, crawl: bool = True) -> Selection:
        return Selection(full=True, reason=reason, crawl=crawl)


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
    # A file's version at the merge base (None: new, or unknown); read only for NARROW files.
    old_text_of: Callable[[str], str | None] | None = None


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


def _live(changed: Sequence[str]) -> list[str]:
    return [p for p in changed if not p.startswith(RETIRED)]


def select_python(changed: Sequence[str], repo: Repo) -> Selection:
    changed = _live(changed)
    if len(changed) > HUGE_DIFF:
        return Selection.everything(f"{len(changed)} files changed (over {HUGE_DIFF})")
    narrowed: set[str] = set()
    notes: list[str] = []
    for path in [p for p in changed if p in NARROW]:
        tests, why = _narrow(path, repo)
        if tests is None:
            if _matches(path, PY_FULL):
                return Selection.everything(f"{path}: {why}, so it can change every test")
            continue  # not narrowed: the ordinary rules below handle it
        narrowed |= tests
        notes.append(f"{path}: {why}")
        changed = [p for p in changed if p != path]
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
    selected |= narrowed
    selected &= set(repo.tests)
    reason = f"{len(selected)} of {len(repo.tests)} test files"
    return Selection(reason="; ".join([reason, *notes]), files=sorted(selected))


# --- browser check ----------------------------------------------------------------------------


def select_browser(changed: Sequence[str]) -> Selection:
    """Whether the web4 browser check runs: ``full`` is yes, and ``reason`` says why."""
    changed = _live(changed)
    if len(changed) > HUGE_DIFF:
        return Selection.everything(f"{len(changed)} files changed (over {HUGE_DIFF})")
    relevant = [p for p in changed if not _matches(p, BROWSER_IGNORED)]
    if not relevant:
        return Selection(reason="nothing it can notice changed")
    crawl = any(_matches(p, CRAWL_PATHS) for p in relevant)
    tags: set[str] = set()
    specs: set[str] = set()
    for path in relevant:
        spec = BROWSER_SPEC.match(path)
        if spec:
            specs.add(path.removeprefix("web4/"))
            continue
        found = [t for pattern, ts in BROWSER_TAGS if pattern.search(path) for t in ts]
        if not found:
            return Selection.everything(f"{path} can change what the browser check sees", crawl)
        tags.update(found)
    return Selection(
        full=True,
        reason="only pages with tagged specs changed",
        files=sorted(specs),
        tags=sorted(tags),
        crawl=crawl,
    )


def browser_grep(browser: Selection) -> str:
    """The ``--grep`` for a targeted browser run (empty: none), checked to safe characters."""
    return "|".join(t for t in browser.tags if _TAG.match(t))


def browser_pass(browser: Selection) -> bool:
    """Whether the browser-pass crawl runs: page code changed, or a full run was requested."""
    return browser.full and browser.crawl


def spec_shards(browser: Selection) -> int:
    """Runners for the Playwright specs: the whole suite is split; a targeted run is one job."""
    if not browser.full:
        return 0
    return 1 if (browser.tags or browser.files) else SPEC_SHARDS


# --- shards -----------------------------------------------------------------------------------


def shard_count(files: Sequence[str], weights: dict[str, float], seconds: float) -> int:
    if not files:
        return 0
    total = sum(weights.get(f, UNKNOWN_FILE_SECONDS) for f in files)
    return max(1, min(MAX_SHARDS, len(files), math.ceil(total / seconds)))


@dataclass
class Plan:
    python: Selection
    browser: Selection  # ``full``: run the web4 browser check
    py_shards: int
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


def make_plan(python: Selection, browser: Selection, py_weights: dict[str, float]) -> Plan:
    py_shards = (
        MAX_SHARDS if python.full else shard_count(python.files, py_weights, PY_SHARD_SECONDS)
    )
    pg_targets = _pg_targets(python)
    return Plan(
        python=python,
        browser=browser,
        py_shards=py_shards,
        pg_targets=pg_targets,
        pg_shards=py_shards if pg_targets else 0,
    )


# --- lean pull requests (decision 76) ---------------------------------------------------------
#
# A pull request or push to main runs fewer, smaller jobs; the full matrix runs nightly, before a
# deploy and on a pull request labelled `full-tests`, so what a lean run skips is still caught
# before anything ships.

LEAN_PY_SHARDS = 3  # Python on SQLite: at most three runners, even for the whole suite
LEAN_PG_SHARDS = 2  # Postgres on a pull request: two runners
# Postgres runs on a pull request only when the database layer or row-level security changes.
LEAN_PG_PATHS = tuple(re.compile(p) for p in (r"^outbound/db/", r"^tests/db/test_rls[^/]*\.py$"))
LEAN_PG_TARGETS = ("tests/db", "tests/api")
# The dependencies the Docker image installs.
IMAGE_DEPENDENCIES = (
    r"^pyproject\.toml$",
    r"^uv\.lock$",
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


def lean(plan: Plan, changed: Sequence[str]) -> Plan:
    """The pull-request plan: the same selection on fewer runners, and only the jobs it needs."""
    changed = _live(changed)
    postgres = any(_matches(p, LEAN_PG_PATHS) for p in changed)
    return Plan(
        python=plan.python,
        browser=plan.browser,
        py_shards=min(plan.py_shards, LEAN_PY_SHARDS),
        pg_targets=list(LEAN_PG_TARGETS) if postgres else [],
        pg_shards=LEAN_PG_SHARDS if postgres else 0,
        image=any(_matches(p, LEAN_IMAGE_PATHS) for p in changed),
        audit=any(_matches(p, LEAN_AUDIT_PATHS) for p in changed),
    )


def plan_json(plan: Plan) -> dict[str, object]:
    return {
        "python": {
            "full": plan.python.full,
            "reason": plan.python.reason,
            "files": [] if plan.python.full else plan.python.files,
            "shards": list(range(1, plan.py_shards + 1)),
            "shard_total": plan.py_shards,
        },
        "browser": {
            "run": plan.browser.full,
            "reason": plan.browser.reason,
            "grep": browser_grep(plan.browser),
            "files": plan.browser.files,
            "pass": browser_pass(plan.browser),
            "spec_shards": spec_shards(plan.browser),
        },
    }


_SAFE = re.compile(r"^[A-Za-z0-9_./-]+$")


def github_output(plan: Plan) -> str:
    """``key=value`` lines for ``$GITHUB_OUTPUT``. File names are checked, never shell-escaped."""
    py_files = [] if plan.python.full else [f for f in plan.python.files if _SAFE.match(f)]
    shards = list(range(1, plan.py_shards + 1))
    lines = {
        "py_full": str(plan.python.full).lower(),
        "py_files": " ".join(py_files),
        "py_shards": json.dumps(shards),
        "py_total": str(len(shards)),
        "py_reason": plan.python.reason,
        "browser": str(plan.browser.full).lower(),
        "browser_reason": plan.browser.reason,
        "browser_grep": browser_grep(plan.browser),
        "browser_files": " ".join(f for f in plan.browser.files if _SAFE.match(f)),
        "browser_pass": str(browser_pass(plan.browser)).lower(),
        "spec_shards": json.dumps(list(range(1, spec_shards(plan.browser) + 1))),
        "spec_total": str(spec_shards(plan.browser)),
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


def _old_text(base: str) -> Callable[[str], str | None]:
    """A file's text at the merge base with ``base`` (None: not there, or git cannot tell)."""

    def read(path: str) -> str | None:
        try:
            merge_base = _git("merge-base", base, "HEAD").strip()
            return _git("show", f"{merge_base}:{path}")
        except subprocess.CalledProcessError:
            return None

    return read


def build_repo(base: str = "origin/main") -> Repo:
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
        old_text_of=_old_text(base),
    )


def compute(
    changed: Sequence[str],
    *,
    full: bool = False,
    lean_run: bool = False,
    base: str = "origin/main",
) -> Plan:
    if full:
        python = Selection.everything("full run requested")
        browser = Selection.everything("full run requested")
    else:
        python = select_python(changed, build_repo(base))
        browser = select_browser(changed)
    plan = make_plan(python, browser, _load_weights(ROOT / "tests" / "shard_weights.json"))
    return lean(plan, changed) if lean_run else plan


# --- command line -----------------------------------------------------------------------------


def pytest_command(plan: Plan) -> list[str] | None:
    if plan.python.full:
        return ["uv", "run", "pytest", "-n", "auto", "--dist", "loadfile"]
    if not plan.python.files:
        return None
    return ["uv", "run", "pytest", "-n", "auto", "--dist", "loadfile", *plan.python.files]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument(
        "--base", default="origin/main", help="branch to compare with (default origin/main)"
    )
    parser.add_argument("--files", nargs="*", help="use this list of changed files instead of git")
    parser.add_argument("--full", action="store_true", help="select everything")
    parser.add_argument("--run", action="store_true", help="run the selected tests")
    parser.add_argument("--json", action="store_true", help="print the selection as JSON")
    parser.add_argument("--github-output", help="append key=value lines for CI to this file")
    parser.add_argument(
        "--lean",
        action="store_true",
        help="a pull request's plan: fewer shards, and Postgres, the image and the audits only"
        " when their files change",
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
    plan = compute(changed, full=args.full, lean_run=args.lean and not args.full, base=args.base)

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
        print(f"web4 browser check: {'yes' if plan.browser.full else 'no'} - {plan.browser.reason}")
    if args.run:
        sys.stdout.flush()  # our lines first, then the tests' own
        command = pytest_command(plan)
        if command:
            return subprocess.run(command, cwd=ROOT).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
