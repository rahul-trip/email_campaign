---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-05 (e98e6ed)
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
        C4["Web types, build, client,<br/>route parity"]
        C5["Web browser tests and tour<br/>(4 shards; PR: 1)"]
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

Pull requests run lean and `main` runs everything. Before this change every pull request ran about 18 jobs, and most of them ran the full suite, because a migration or a shared module makes the selector say FULL. That cost roughly 55 runner-minutes for each push. GitHub bills each job by the minute, rounded up, so the many short shard jobs cost more than their wall time suggests. A lean pull request runs 6 or 7 jobs, which comes to about 20–25 minutes when the selection is FULL and less when it is not. These figures are estimates from typical job times, not measurements; compare them with the repository's Actions usage after a week. Nothing ships without a full run, because `main` gets one on every push, the nightly schedule runs one, and the deploy workflow calls CI with `full`.

| Job | Pull request (lean) | Push to `main`, nightly, manual, deploy, or a pull request labelled `full-tests` |
|---|---|---|
| **select** | `affected_tests.py --lean` | `affected_tests.py --full` (a manual run with `full` unticked selects from the diff, not lean) |
| **checks**, **web3**, **web4** | Always | Always |
| **tests-sqlite** | The affected tests on at most **2** shards (`LEAN_PY_SHARDS`). When the selector says FULL, the whole suite still runs on those 2 shards, on SQLite only | The whole suite on **4** shards |
| **tests-postgres** | Only when the pull request changes `outbound/db/**` (models and migrations are in there) or `tests/db/test_rls*.py`. It is then **one** job running `tests/db` and `tests/api` (`LEAN_PG_PATHS`, `LEAN_PG_TARGETS`) | The selection's `tests/` files on **4** shards |
| **web3-browser** | The affected specs in **one** job. When the selector says FULL, the smoke set runs instead: `onboarding`, `seeker-onboarding`, `tour` and `seeker-tour` (`LEAN_E2E_SMOKE`) | Every spec on **4** shards |
| **image** | Only when `Dockerfile`, `.dockerignore`, `deploy/**`, `.python-version`, `pyproject.toml`, `uv.lock` or `web3/package*.json` changes (`LEAN_IMAGE_PATHS`) | Always |
| **security** | gitleaks over the pull request's commits. pip-audit and npm audit run only when `pyproject.toml`, `uv.lock`, `web3/package*.json` or `web4/package*.json` changes (`LEAN_AUDIT_PATHS`; web4's do not build the image, which does not contain it) | gitleaks over the pushed commits on `main`, and over the whole history nightly and on a manual or deploy run; both audits always |

A newer push to the same pull request cancels the run that is still going (`concurrency`, `cancel-in-progress` on pull requests only, never on `main` or a deploy). Every job has a `timeout-minutes`. The trade-off is that a lean pull request can pass and then fail on `main`: a Postgres-only behaviour outside `outbound/db`, or a browser spec outside the smoke set. In both cases the full run on `main` or the nightly run catches it, and `full-tests` buys the full matrix on a risky pull request.

### Choosing the tests

**Only the tests a change can affect (pull requests).** A first job, **select**, runs `scripts/affected_tests.py` on the pull request's diff against `main` and decides what the test jobs run:

- **Python:** a test file runs when it changed, imports a changed module at any depth (the import graph from `grimp`, the library import-linter uses), names a changed module's dotted path (monkeypatch targets), or reads a changed data file. `outbound/api/**` also runs the permission walk, the OpenAPI and MCP route-map tests; `outbound/prompts/**` also runs the seller golden and prompt-fence tests.
- **Browser:** a changed `web3/src` file maps through the TypeScript import graph to its pages, and pages to the specs that visit their routes (`PAGE_ROUTES`), plus the smoke specs `tour.spec.ts` and `layout.spec.ts`. Shared `ui/`, `app/`, `api/`, `styles.css`, the router, the API's shape (`web3/openapi.json`) or the fake-vendor server run every spec; other backend code runs `loop.spec.ts` as a safety net (`BACKEND_SMOKE`).
- **web4** (the redesign) selects no Python test and no browser spec (it has no browser tests yet); its API contract (`web4/openapi.json`, `web4/src/api/`) runs the same API tests as web3's. Its own job, **web4**, always runs.
- **Everything** runs when a global file changes (`conftest.py`, `tests/stages/world.py`, `fakes.py`, `outbound/db/models.py`, migrations, `pyproject.toml`, `uv.lock`, `outbound/config.py`, `outbound/bootstrap.py`, CI files, `scripts/pg_tests.py`, shard weights), when a data file nothing names changes, when the diff has more than 150 files, or when the graph cannot be built. Lint, types, import layers, the web build, parity, the image and the security scan always run.
- **Full runs** also happen on a push to `main`, every night at 03:00 UTC, on a manual run (`full` ticked, the default), when the deploy workflow calls CI, and on a pull request labelled `full-tests`.
- Shard counts follow the selection: at most four on a full run, and on a lean pull request at most two for Python and one for the browser. A shard with nothing to run is skipped. **CI result** (`ci-result`) is the one job to require. It fails if any job failed or was cancelled, and it counts a skipped job as passed (on a lean pull request, Postgres and the image are skipped on purpose).
- Locally: `uv run python -m scripts.affected_tests` prints the pytest command for your branch (`--run` runs it, `--e2e` adds the Playwright command, `--base` picks the comparison branch, `--full` selects everything, `--lean` gives a pull request's plan). A new page under `web3/src/pages` must be added to `PAGE_ROUTES`, or a test fails. `web3/e2e/shard.mjs` takes `E2E_SPECS` (comma-separated spec files) to limit its shards.


| Job | Steps | Fails when |
|---|---|---|
| **Python lint, types and import layers** (`checks`) | `uv sync --frozen`; `ruff check .`; `ruff format --check .`; `mypy`; `lint-imports`; `python -m scripts.theme --check` (every colour is written only in `theme/theme.toml` and the generated files are current) | Lint, format, type or layer violations; a lockfile out of date |
| **Python tests on SQLite** (4 shards; a lean pull request: at most 2) | `uv run pytest` (`tests/` and `agent/`) with `TEST_SHARD=n/4`: `conftest.py` gives whole test files to a shard, the slowest first to the shard with the least work so far, so the shards finish together. A file's seconds come from `tests/shard_weights.json` (measured with `pytest --durations=0`; refresh it when the suite changes a lot), and a file not listed counts as 0.02 s a test. Plain `pytest` runs everything | Any test fails |
| **Python tests on Postgres 16** (4 shards; a lean pull request: 1, only for `outbound/db`) | A `postgres:16` service per shard, `TEST_SHARD=n/4` (the same split); `TEST_DATABASE_URL=postgresql+psycopg://…`; `uv run pytest $pg_targets` (the selection's `tests/` files, `tests` on a full run, `tests/db tests/api` on a lean pull request) | Any test fails on Postgres |
| **Web types, build, client, parity** and **Web browser tests and tour** (**web3**, **web3-browser**) | Node 22; `npm ci`; `gen:api` then `git diff --exit-code`; build; route parity with web2; `check:tokens`; `npm run lint:hooks` (eslint with `react-hooks/rules-of-hooks` as an error, `web3/eslint.config.js`; exhaustive-deps is off). The browser tests are a separate job, **web3-browser**, in four shards (`web3/e2e/shard.mjs n 4` gives whole spec files to a shard, slowest first to the least loaded, by the seconds in `web3/e2e/shard-weights.json`; a file not listed counts as 8 s, and an empty shard fails), each on its own runner with its own `scripts/e2e_server.py` and database, using the runner's own Google Chrome (`PLAYWRIGHT_CHANNEL=chrome`, so no browser download and no apt, whose mirror once held a shard for over three minutes), so the slowest shard sets the time (about two minutes, down from about four). | Type or build errors; a stale API client; any browser test, including every tour step pointing at a real element. If the tests grow, refresh the weights, then raise the shard count in `ci.yml` (the matrix and the number given to `shard.mjs`) |
| **Web4 types, design tokens, build and API client** (**web4**) | Node 22; `npm ci` in `web4/`; `npm run gen:api` then `git diff --exit-code openapi.json src/api/schema.ts`; `npx tsc --noEmit`; `node scripts/check-tokens.mjs`; `npm run build`. It runs on every change, as web3's does, because any API change can make its client stale. No browser tests yet. Its colours are also checked by `scripts.theme --check` (it scans `web4/src` and writes `web4/src/theme.generated.css`) | Type or build errors; a stale API client; a raw colour or font size, or a palette that breaks the contrast rules |
| **Docker image builds and starts** (`image`; a lean pull request: only for the image's files) | `docker build --pull -t outbound:ci .`; `docker run --entrypoint outbound outbound:ci --help` | The image does not build, or the CLI does not start in it |
| **Security scan** (`security`) | `gitleaks-action` (the pull request's or push's commits; the whole history nightly and on a manual or deploy run); `uv export --frozen` then `uvx pip-audit`; `npm audit --audit-level=high` for `web3` and `web4` (the audits do not stop a deploy for now: R-34) | A secret in the scanned commits; a known vulnerability (high or above for npm) |

**Parallel tests.** CI runs pytest with `-n auto --dist loadfile` (pytest-xdist); locally it is opt-in: `uv run pytest -n 4 --dist loadfile` (about 80 s instead of 200 s), and `uv run --with pgserver python -m scripts.pg_tests tests -q -n 4 --dist loadfile` on Postgres. Each worker has its own database; on Postgres the two roles are made once under an advisory lock. A parametrized test must have the same ids each time it is collected: never random bytes. `uv run pytest --lf` reruns only what failed. A newer push to a pull request cancels the older run.

**Token permissions.** Workflows get `contents: read`. Only the security job also has `pull-requests: read`, because gitleaks lists a pull request's commits; the deploy workflow's `checks` job has the same two, because a called workflow may not have more than its caller. Nothing may write.

Playwright has two projects: `main` (the existing specs, port 8766) and `seeker` (`seeker-*.spec.ts`, port 8767), each with its own fake-vendor server and database. The second has an https `E2E_BASE_URL`, because a job seeker's notes link a page only then.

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
