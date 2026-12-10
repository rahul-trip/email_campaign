---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-07 (web3 retired)
applies_to: Phase 3b
---

# CI/CD

Every automated check between a change and production: the pre-commit hooks on the developer's machine, CI on GitHub, and the deploy workflow. The platform, its secrets and its trust settings are described in [GitHub Actions](../integrations/platform-github-actions.md).

## Pipeline

```mermaid
flowchart LR
    subgraph local["Developer machine"]
        PC["pre-commit:<br/>ruff --fix, ruff format, mypy,<br/>gitleaks (staged), lint-imports"]
    end
    subgraph ci["ci.yml (push to main, nightly, pull requests, called by deploy)"]
        C1["Python lint, types<br/>and import layers"]
        C2["Python tests on SQLite<br/>(4 shards; PR: at most 2)"]
        C3["Python tests on Postgres 16<br/>(4 shards; PR: 1, only for outbound/db)"]
        C4["Web4 types, tokens,<br/>build, client"]
        C5["Web4 browser check<br/>(PR: app or server changes)"]
        C6["Docker image builds and starts<br/>(PR: only for image files)"]
        C7["Security scan: gitleaks,<br/>pip-audit, npm audit (PR: deps only)"]
    end
    subgraph cd["deploy.yml (manual)"]
        D1["checks: reuses ci.yml"] --> D2["deploy to the VM over SSH"]
    end
    PC --> PR["Pull request"] --> ci --> M["main"] --> cd
```

## Pre-commit (`.pre-commit-config.yaml`)

Install once with `uv run pre-commit install`. All hooks are local and run through `uv`:

| Hook | Runs | Blocks the commit on |
|---|---|---|
| `ruff-check` | `ruff check --fix` | Lint errors it cannot fix |
| `ruff-format` | `ruff format` | — (it formats) |
| `mypy` | `mypy` | Type errors (strict on `outbound/domain`) |
| `gitleaks` | `gitleaks git --pre-commit --staged --redact` | A secret in the staged changes. Runs on every commit, including docs-only commits |
| `lint-imports` | import-linter | A broken layer contract |

## CI jobs (`.github/workflows/ci.yml`)

### What runs when (decision 76)

Pull requests and pushes to `main` run lean (a push compares with `github.event.before`, the commit `main` was at; an unknown or all-zeros one runs everything); the nightly schedule, a manual or deploy run with `full`, and the `full-tests` label run everything. Before this change every pull request ran about 18 jobs, and most of them ran the full suite, because a migration or a shared module makes the selector say FULL. That cost roughly 55 runner-minutes for each push. GitHub bills each job by the minute, rounded up, so the many short shard jobs cost more than their wall time suggests. A lean pull request runs 6 or 7 jobs, which comes to about 20–25 minutes when the selection is FULL and less when it is not. These figures are estimates from typical job times, not measurements; compare them with the repository's Actions usage after a week. Nothing ships without a full run, because the nightly schedule runs one and the deploy workflow calls CI with `full`. Global files (migrations, conftest, fakes, dependencies, settings) still select everything; a lone migration is not narrowed, since schema changes reach most tests.

| Job | Pull request or push to `main` (lean) | Nightly, manual or deploy with `full`, or a pull request labelled `full-tests` |
|---|---|---|
| **select** | `affected_tests.py --lean` | `affected_tests.py --full` (a manual run with `full` unticked selects from the diff, not lean) |
| **checks**, **web4** | Always | Always |
| **tests-sqlite** | The affected tests on at most **2** shards (`LEAN_PY_SHARDS`). When the selector says FULL, the whole suite still runs on those 2 shards, on SQLite only | The whole suite on **4** shards |
| **tests-postgres** | Only when the pull request changes `outbound/db/**` (models and migrations are in there) or `tests/db/test_rls*.py`. It is then **one** job running `tests/db` and `tests/api` (`LEAN_PG_PATHS`, `LEAN_PG_TARGETS`) | The selection's `tests/` files on **4** shards |
| **web4-crawl** (4 parts) and **web4-specs** (3 shards) | The crawl: when page code, the crawl, the fake server or the workflow changed (`browser_pass`). The specs: when anything the browser sees changed (`select_browser`) | Always |
| **image** | Only when `Dockerfile`, `.dockerignore`, `deploy/**`, `.python-version`, `pyproject.toml`, `uv.lock` or `web4/package*.json` changes (`LEAN_IMAGE_PATHS`) | Always |
| **security** | gitleaks over the pull request's commits. pip-audit and npm audit run only when `pyproject.toml`, `uv.lock` or `web4/package*.json` changes (`LEAN_AUDIT_PATHS`) | gitleaks over the pushed commits on `main`, and over the whole history nightly and on a manual or deploy run; both audits always |

A newer push to the same pull request cancels the run that is still going (`concurrency`, `cancel-in-progress` on pull requests only, never on `main` or a deploy). Every job has a `timeout-minutes`. The trade-off is that a lean pull request can pass and then fail on `main`: a Postgres-only behaviour outside `outbound/db`. In that case the nightly run catches it, and `full-tests` buys the full matrix on a risky pull request.

### Choosing the tests

**Only the tests a change can affect (pull requests).** A first job, **select**, runs `scripts/affected_tests.py` on the pull request's diff against `main` and decides what the test jobs run:

- **Python:** a test file runs when it changed, imports a changed module at any depth (the import graph from `grimp`, the library import-linter uses), names a changed module's dotted path (monkeypatch targets), or reads a changed data file. `outbound/api/**` also runs the permission walk, the OpenAPI and MCP route-map tests; `outbound/prompts/**` also runs the seller golden and prompt-fence tests.
- **Browser check:** a yes or no. It runs for a change to web4's app, `outbound/`, `scripts/e2e_server.py`, the fakes, dependencies, CI or any file the script does not know; docs, tests and other scripts do not run it.
- **web4** selects no Python test; its API contract (`web4/openapi.json`, `web4/src/api/`) runs the API tests. `web2/` and `web3/` are retired: a change there selects nothing.
- **Narrow global files** (`NARROW`: `outbound/config.py`, `outbound/api/schemas.py`, `outbound/domain/enums.py`, `outbound/domain/platform_settings.py`, `tests/stages/fakes.py`, `world.py`, `tests/api/conftest.py`): the old and new versions are compared symbol by symbol with `ast`, and only tests that name a changed setting (or its `UPPER_CASE` variable), class, function or enum, directly or through a module that uses it, run (`python: selected 97 files; outbound/config.py: llm_temperature changed`). A change to imports, other module-level code, a validator or `model_config`, over 15 symbols, a new or deleted file or a parse failure still runs everything.
- **Everything** runs when a global file changes (`conftest.py`, `tests/stages/world.py`, `fakes.py`, `outbound/db/models.py`, migrations, `pyproject.toml`, `uv.lock`, `outbound/config.py`, `outbound/bootstrap.py`, CI files, `scripts/pg_tests.py`, shard weights), when a data file nothing names changes, when the diff has more than 150 files, or when the graph cannot be built. Lint, types, import layers, the web build, the image and the security scan always run on a full run.
- **Full runs** also happen on a push to `main`, every night at 03:00 UTC, on a manual run (`full` ticked, the default), when the deploy workflow calls CI, and on a pull request labelled `full-tests`.
- **Targeted browser runs:** a server file the browser sees maps to the specs of its screens (`BROWSER_TAGS`: `routers/admin.py` and `services/admin.py` to `@admin`, `api/mcp/` to `@mcp`, the proof page to `@proof`, `routers/team.py` to `@roles`, `routers/usage.py` to `@credits`), as does a listed web4 page or a `web4/e2e/<name>.spec.ts`: the specs job runs only the Playwright tests with those tags (`--grep`, output `browser_grep`) and the changed spec files (`browser_files`), on one runner. The `browser-pass.mjs` crawl (`browser_pass`) runs only when `CRAWL_PATHS` changed (`web4/src`, `web4/scripts`, `scripts/e2e_server.py`, the fakes and world, the workflow) or on a full run, so a server-only pull request skips it; main's and the nightly's full runs keep it. Shared web4 code, `e2e/helpers.ts`, `playwright.config.ts`, a server file not mapped (app wiring, auth, shared services), `--full` or any unmapped path run every spec, split over three runners (`--shard`). To add an area, tag its specs (`test("...", { tag: ["@area"] }, ...)`) and map its paths in `BROWSER_TAGS`.
- Shard counts follow the selection: at most four on a full run, and at most three for Python on SQLite and two on Postgres on a lean pull request. A shard with nothing to run is skipped. **CI result** (`ci-result`) is the one job to require. It fails if any job failed or was cancelled, and it counts a skipped job as passed (on a lean pull request, Postgres, the image and the crawl and the specs may be skipped on purpose).
- Locally: `uv run python -m scripts.affected_tests` prints the pytest command for your branch and whether the browser check would run (`--run` runs the tests, `--base` picks the comparison branch, `--full` selects everything, `--lean` gives a pull request's plan).


| Job | Steps | Fails when |
|---|---|---|
| **Python lint, types and import layers** (`checks`) | `uv sync --frozen`; `ruff check .`; `ruff format --check .`; `mypy`; `lint-imports`; `python -m scripts.theme --check` (every colour is written only in `theme/theme.toml` and the generated files are current) | Lint, format, type or layer violations; a lockfile out of date |
| **Python tests on SQLite** (4 shards; a lean pull request: at most 3) | `uv run pytest` (`tests/` and `agent/`) with `TEST_SHARD=n/4`: `conftest.py` gives whole test files to a shard, the slowest first to the shard with the least work so far, so the shards finish together. A file's seconds come from `tests/shard_weights.json` (measured with `pytest --durations=0`; refresh it when the suite changes a lot), and a file not listed counts as 0.02 s a test. Plain `pytest` runs everything | Any test fails |
| **Python tests on Postgres 16** (4 shards; a lean pull request: 2, only for `outbound/db`) | A `postgres:16` service per shard, `TEST_SHARD=n/4` (the same split); `TEST_DATABASE_URL=postgresql+psycopg://…`; `uv run pytest $pg_targets` (the selection's `tests/` files, `tests` on a full run, `tests/db tests/api` on a lean pull request) | Any test fails on Postgres |
| **Web4 pages** (**web4-crawl**, 4 parts) | Per part (`FLOWS` of `browser-pass.mjs`: `P-light-1440` with the write flows `F-flows`, `P-light-390`, `P-dark-1440`, `P-dark-390`), on its own runner: Node 22; `npm ci` and `npm run build` in `web4/`; start `scripts/e2e_server.py` (:8765, serving `web4/dist`), wait for `/api/health`, `web4/scripts/seed-e2e.sh`, wait 30 s, `web4/scripts/browser-pass.mjs`. The runner's own Chrome (no browser download, no apt). About four minutes a part. A failure uploads the report, screenshots and server log (`web4-browser-pass-<part>`) | A page with a console error, a failed API call, sideways overflow, no heading or "not built"; a failed flow |
| **Web4 browser specs** (**web4-specs**, 3 shards on a whole run, else 1) | The same setup, then `npx playwright test --shard=i/3` (`web4/e2e/*.spec.ts`; Playwright starts its own new server); a targeted run uses `--grep` and file names instead. Traces upload as `web4-browser-specs-<n>` | A failed spec |
| **Web4 types, design tokens, build and API client** (**web4**) | Node 22; `npm ci` in `web4/`; `npm run gen:api` then `git diff --exit-code openapi.json src/api/schema.ts`; `npx tsc --noEmit`; `node scripts/check-tokens.mjs`; `npm run build`. It runs on every change, because any API change can make its client stale. Its colours are also checked by `scripts.theme --check` | Type or build errors; a stale API client; a raw colour or font size, or a palette that breaks the contrast rules |
| **Docker image builds and starts** (`image`; a lean pull request: only for the image's files) | `docker build --pull -t outbound:ci .`; `docker run --entrypoint outbound outbound:ci --help` | The image does not build, or the CLI does not start in it |
| **Security scan** (`security`) | `gitleaks-action` (the pull request's or push's commits; the whole history nightly and on a manual or deploy run); `uv export --frozen` then `uvx pip-audit`; `npm audit --audit-level=high` for `web4` (the audits do not stop a deploy for now: R-34) | A secret in the scanned commits; a known vulnerability (high or above for npm) |

**Parallel tests.** CI runs pytest with `-n auto --dist loadfile` (pytest-xdist); locally it is opt-in: `uv run pytest -n 4 --dist loadfile` (about 80 s instead of 200 s), and `uv run --with pgserver python -m scripts.pg_tests tests -q -n 4 --dist loadfile` on Postgres. Each worker has its own database; on Postgres the two roles are made once under an advisory lock. A parametrized test must have the same ids each time it is collected: never random bytes. `uv run pytest --lf` reruns only what failed. A newer push to a pull request cancels the older run.

**Token permissions.** Workflows get `contents: read`. Only the security job also has `pull-requests: read`, because gitleaks lists a pull request's commits; the deploy workflow's `checks` job has the same two, because a called workflow may not have more than its caller. Nothing may write.

**Triggers:** push to `main`, every pull request (also when a label is added or removed, so `full-tests` takes effect), a nightly schedule (03:00 UTC: the full suite, the whole-history secret scan and the advisory scan) and `workflow_call` (the deploy workflow reuses it).

**Required checks:** if branch protection is used, require the single job **CI result**; per-shard jobs may be skipped or change in number. The repository's settings, not this file, decide that; confirm it there.

## Deploy (`.github/workflows/deploy.yml`)

1. Manual (`workflow_dispatch`): host, user, ref, port, app folder, run checks.
2. Runs `ci.yml` first unless `run_checks` is off.
3. Deploys in the `production` environment, which can require reviewers: upload `git archive`, write `doppler.env`, run `deploy/remote-deploy.sh` (build, migrate, start, health check, rollback).

Details: [release and rollback](../operations/release-and-rollback.md). There is no automatic deploy on merge, and no staging environment. The local rehearsal (`deploy/local-test.sh`) stands in for staging ([environments](../operations/environments.md)).

## What CI does not check

- Documentation: no link check, Markdown lint or Mermaid render. Docs are verified by review and by each page's refresh commands ([README](../README.md#keeping-the-pages-true)).
- Coverage.
- The deploy scripts. The rollback defect R-01 shows the cost.
- Image vulnerabilities.
- The real vendors: `scripts/live_check.py` is run by hand.

## How to refresh this page

```bash
grep -n "^  [a-z0-9-]*:$\|name:\|run:" .github/workflows/ci.yml
grep -n "id:\|entry:" .pre-commit-config.yaml
grep -n "on:\|workflow_dispatch\|environment:\|uses:" .github/workflows/deploy.yml
```
