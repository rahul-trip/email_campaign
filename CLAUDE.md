# CLAUDE.md

Instructions for anyone (human or AI agent) changing code in this repository.

## What this is

This repository is an outbound B2B email engine. It takes target companies, either from the operator or from search, and runs each through the same pipeline:

1. research the company;
2. find and verify a decision-maker's email through a pay-as-you-go waterfall;
3. write a short personalised email;
4. once a human approves it, place it as a draft in the mailbox.

Later phases add follow-ups, reply handling and automatic sending. Phase 6 turns it into a multi-tenant SaaS, starting with an invite-only alpha (`docs/phases/phase-6-saas-ready.md`).

## Source of truth — read these before changing code

| Document | Use it for |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | What and why: scope, decisions, lifecycles and product rules, compliance policy, providers and cost targets |
| [docs/technical/](docs/technical/README.md) | How: architecture (arc42, C4), HLD and per-module LLDs, ADRs, data, API, integrations, security and privacy, operations and runbooks, and the [tech debt and risks register](docs/technical/tech-debt-and-risks.md) |
| [docs/technical/data/schema.md](docs/technical/data/schema.md) | The data model: every table, column, constraint and relationship |
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | How the operator uses the app. Update it when a screen, command, status or message changes |
| [docs/technical/operations/deployment.md](docs/technical/operations/deployment.md) | Running it on the VM: Docker image, compose stack, deploy workflow, Doppler, Supabase |
| [docs/design.md](docs/design.md) | Design system & tokens (synced with Stitch project `Design System Generator`) |
| [docs/phases/](docs/phases/README.md) | What to build now: one document per phase, with tasks, files and a gate |

- Work on the current phase only; the phase status table in `docs/phases/README.md` says which one that is.
- A PR that changes behaviour updates `docs/PLAN.md`.
- A PR that changes data adds an Alembic migration and updates `docs/technical/data/schema.md`.
- A PR also updates the technical pages its change touches, as listed in the doc-update matrix in [docs/technical/README.md](docs/technical/README.md#keeping-the-pages-true) and the pull request template: the module's LLD, the configuration or API reference, a runbook for a new way to fail, an ADR for an architecturally significant decision, and the register for a defect found or fixed. Cite code as `path::Symbol`, never by line number.
- `docs/SCHEMA.md` and `docs/DEPLOY.md` are pointers kept for old links; do not add to them.
- The team reviews in the Claude Doc ["Outbound Engine: End-to-End Plan"](https://claude.ai/code/artifact/4cea76e3-1e09-442e-a719-22299ed78ece). The repo files are what you build from.
- `docs/archive/` contains superseded specs and history. Do not build from it.

## Current state (2026-11-19)

- **Phase 0:** code complete. Most vendor keys are now in the root `.env`; the gate waits on the 30 known contacts and the bake-off run (see `docs/phases/phase-0-fix-and-bakeoff.md`).
- **Phase 1:** code complete and verified on SQLite and on PostgreSQL 16.2. Its CI workflow has not run yet. See `docs/phases/phase-1-schema-and-persistence.md`.
- **Phase 2 (engine on the CLI):** code complete and verified with fake vendors on SQLite and PostgreSQL 16.2 (1,163 tests). The gate (8 of 10 first emails sent unedited, a zero-cost rerun) waits on live keys and a real run. See `docs/phases/phase-2-engine-on-cli.md`, "Closing the phase".
- **Phase 3b (hardening) is next:** `docs/phases/phase-3b-hardening.md` lists the gaps found after Phase 3 and the order to fix them.
  - **Do first, E8:** Supabase's Data API probably exposes the production tables. Turn it off and revoke the `anon` and `authenticated` grants (`docs/technical/operations/deployment.md` §1.2). **Status: closed** — migration 0009 revokes those grants and `outbound/db/isolation.py` refuses to start if they ever come back; see [the threat model](docs/technical/security/threat-model.md).
  - Its §8 lists what must be finished before 6a.
- **Phase 6a–6d, 4a and 6g are code complete and merged to `main`** (no longer separate branches — `phase-6/tenancy-foundation`, `.../identity-and-access`, `.../onboarding-and-mailboxes` and `.../plans-limits-admin` are kept locally but their commits are all in `main`'s history). Together they are the SaaS alpha:
  - **6a tenancy foundation:** row-level security, with `outbound_app` and `outbound_platform` roles; tenant-bound foreign keys; workspace slug and status; services per request; one worker for every workspace, with a 15-minute tick. On Postgres the tests run as the production roles. Before deploying, set up the roles (`docs/technical/operations/deployment.md` §1.2a; see also [tenancy and isolation](docs/technical/lld/tenancy-and-isolation.md)).
  - **6b identity and access:** people sign in with an email and password into revocable sessions (`outbound/services/identity.py`); accounts come only by invitation, or from `outbound users create`; every route declares one permission (`require(...)` in `outbound/api/deps.py`), and every request names its workspace in `X-Workspace-Id`; roles are workspace admin and member, plus platform admin and the alpha-only superadmin, who reads any workspace read-only; invitation and reset emails go through the `TransactionalEmail` port (SMTP relay, or the log in development); in `web3/` (and the old `web2/`), a workspace's pages live under `/w/{slug}` (`src/main.tsx` builds the router with that base path; pages outside a workspace are in `src/app/Public.tsx`). The old operator password (`OPERATOR_PASSWORD_HASH`) is gone; to move an existing install, run `scripts/migrate_first_tenant.py`.
  - **6c onboarding and mailboxes:** each workspace connects its own mailboxes in Settings (Microsoft 365 and Google through OAuth, any IMAP account with an app password); passwords and tokens are encrypted (`outbound/db/crypto.py`, `SECRETS_KEYS`); `outbound/stages/mailboxes.py` opens a workspace's mailboxes for delivery, Sent sync, inbox sync and draft deletion; the `IMAP_*` and `EMAIL_*` settings are gone; new workspaces start blank (`outbound/services/workspaces.py`), with a guided setup at `/onboarding` driven by `GET /api/setup`; the intake webhook is per workspace (`/api/intake/webhook/{workspace_id}`, secret made in Settings → Integrations).
  - **6d plans, limits and admin console:** leads that wait and resume, the console at `/admin`, vendor keys in the database (`outbound vendors import-env`), notices, and vendor caps.
  - **AI credits (2026-11-18, branch `phase-6/ai-credits`, migration 0029, [ADR 0034](docs/technical/adr/0034-one-ai-credit-balance-metered-per-call.md)):** replaces 6d's per-step credits. One balance of AI credits per workspace; plans Free/Starter/Pro (100/2,000/10,000 a month) edited by superadmins (`Permission.ADMIN_PLANS`) with the credit rate (`credit_value_micro_usd`, default a cent); platform admins grant credits and set each model's charge per million tokens (`platform_settings.llm_charges`). `Meter.record` stamps `provider_calls.credits_milli` on every call (`outbound/domain/credits.py`); calls before 0029 stay at 0. Customers see AI credits only (API fields `*credits_milli`, thousandths); the console also shows staff `cost_micro_usd`. `usage_events` is now an activity count, not a limit.
  - **AI models (2026-11-18, decision 39):** Vendors → AI models: staff add models (provider type, model, base URL, own key as vendor key `model:<code>`, temperature, max tokens, reasoning effort, credit charges) and choose the default and writer models (`platform_settings.models`, `default_model`, `writer_model`; applied in `services/vendors.py::_model_update`). No default: the LLM_* settings apply.
  - **4a opt-outs and hard bounces:** a rules-only classifier reads every connected mailbox's inbox and auto-suppresses an opt-out or invalidates a hard-bounced address.
  - **6g verified lead directory:** a cross-workspace directory of verified addresses is the free first link of the email waterfall, with contributor attribution structurally absent, a report/review flow, and a public "remove my data" page.
  - Plus small follow-ups from testing (merged 2026-10-27): LinkedIn lookup per person, **Find email again** (migration 0016), unlimited readable research, a downloadable sender-profile JSON, timestamps and email history on Review and the lead pages, and staff browsing/editing of directory entries.
  - 6h owners and join requests (migration 0017) is merged as PR #40.
  - **Discovery and qualification** (2026-11-06, merged to `main`; migrations 0018 and 0019, [ADR 0031](docs/technical/adr/0031-multi-source-discovery-screened-before-intake.md)):
    - **Brief:** each campaign has an editable ideal-customer brief (`campaigns.icp_brief`, `outbound/domain/brief.py`), drafted by a model from the campaign and the sender profile (`outbound/services/brief.py`); Campaigns page card *Who we look for*.
    - **Sources:** discovery asks the `LeadSource`s that suit the brief (`outbound/domain/discovery.py::plan_sources`): the Y Combinator directory (public yc-oss mirror, startups), Companies House advanced search (UK briefs with SIC codes), Exa (company search and lookalikes, `EXA_API_KEY`), and list pages found by Tavily and read by a model. Each source's 90-day record (named, leads, passed the fit gate) orders the sources and sizes their share; Reports shows it as *Where good leads come from* (`GET /api/reports/sources`).
    - **Screening before intake** (`outbound/services/discovery.py::Discoverer`): mentions are merged by website (else name), screened against the brief in batches, ranked, and only fits become leads (the discovery credit is charged only then). Every company is kept in `discovery_candidates` with its verdict; the run page lists them and **Make a lead** promotes one (`outbound/services/candidates.py`).
    - **Qualification** (`outbound/domain/qualification.py`, research `fit` node): with a brief, each must-have, signal and rule-out is judged met/not met/unknown with evidence and source; the score is code (must-haves up to 80 by weight, 60 with none; signals up to 20; a met rule-out gives 0), set against the default minimum of 60. A discovered lead whose own site meets a rule-out stops after the site read (`after_site`); a lead the operator chose is always researched in full. The lead page shows the breakdown.
    - Exa and Companies House advanced search are not live-checked (risk R-30); People Data Labs was not built.
  - **Operator experience (2026-11-16, branch `phase-6/operator-experience`, migrations 0021–0023):** a lead's vendor calls say what they asked (`provider_calls.detail`); the lead page's cards collapse and its timeline is **Activity**; "Find email again" for catch-all holds on Needs attention (one lead or all); one active campaign per workspace (`uq_campaigns_one_active`; paused campaign's leads are not due; a workspace without a ready active campaign sees a "Create your campaign" gate); hot (fit above 75) and cold leads with the workspace setting `auto_approve_cold` (default off; `services/autoapprove.py`, [ADR 0033](docs/technical/adr/0033-cold-drafts-may-be-approved-without-a-person.md)); discovery about four times a day, stopped while Review holds 50 drafts (`AutoDiscovery.state`); the bell reports what runs and leads did (`services/activity_notices.py`).
  - **Worker for 10–15 workspaces (2026-11-19, branch `phase-6/worker-scale`, [ADR 0037](docs/technical/adr/0037-one-worker-process-leads-in-parallel.md)):** the worker takes `WORKER_THREADS` (6) workspaces at once, works `WORKER_LEAD_CONCURRENCY` (4) leads of a stage side by side and carries each lead through every stage before the next (`Runner(lead_concurrency, lead_flow)`; tests and the CLI keep one at a time), looks for due leads every two minutes, reports `worker_status` each minute (admin Overview, Worker card), and staff may pick a research model. Check the database connection budget before raising a pool (deployment.md).
  - **Web and CI follow-ups (2026-11-19, PRs #82–#91):**
    - **Web app:** *Needs a decision* is now **Failed leads** (hot leads flagged *Worth checking*) and *Hot leads* is **LinkedIn ready** (`web3/src/pages/LinkedIn.tsx`, everyone at a company together, collapsible sections, names are links), beside **Emails ready**; company logos (`LeadIcon`); **Find more people** by role (`outbound/services/people.py`, `web3/src/ui/FindPeople.tsx`); a stopped lead with a LinkedIn message counts as success (`has_linkedin`, [ADR 0036](docs/technical/adr/0036-outcomes-are-not-failures.md)); Today asks `GET /api/review` for the ten best slim emails, and the queue is read in six queries.
    - **Tools and CI:** `scripts/lead_timings.py` reports where a lead's time goes. CI shards Python tests by measured seconds per file (`conftest.py`, `tests/shard_weights.json`) and runs browser tests in four shards, using the runner's own Chrome (`PLAYWRIGHT_CHANNEL=chrome`), with no browser download and no apt ([CI/CD](docs/technical/quality/ci-cd.md)).
  - **MCP server (2026-12-01, branch `phase-6/mcp-server`, migration 0032, [ADR 0038](docs/technical/adr/0038-mcp-server-for-workspace-admins.md), [0039](docs/technical/adr/0039-mcp-sessions-so-apps-refetch-tools.md) sessions, [0040](docs/technical/adr/0040-chat-apps-may-edit-profile-and-campaigns.md) edits, decision 44):** chat apps read a person's workspaces at `/mcp` (`outbound/api/mcp/`, SDK `mcp` 2.x, Streamable HTTP with sessions so apps refetch tools after a deploy; 2026-07-28 apps need none). **Workspace admins only:** a bearer token names a person, and each call opens only a workspace they are an admin of (`access.py::Access.call`). Read tools call the web app's route functions; each tool's permission is in `tools_read.PERMISSIONS`. Actions (`tools_write.py`): add targets, retry a lead, mark a LinkedIn message sent (branch `phase-6/mcp-actions`), and edit the sender profile, edit a campaign and its brief, create a campaign (`check_only` shows the changes; branch `phase-6/mcp-edit-profile-campaign`); and save a person's own plan for a lead (`set_lead_plan`, `lead_plans`, migration 0039, [ADR 0041](docs/technical/adr/0041-a-persons-plan-for-each-lead.md); a note the engine never reads, also on the lead page); anything else gets `web_app_only` (why, plus a link). OAuth 2.1 for Claude.ai and ChatGPT (branch `phase-6/mcp-oauth`, migration 0033): the SDK serves `/register`, `/authorize`, `/token`, `/revoke` over `api/mcp/oauth.py::Provider` and `services/oauth.py::OAuthService`; consent page `/connect` (`web3/src/app/Public.tsx::ConnectApp`); on only with an https `APP_BASE_URL`; client secrets sealed with `SECRETS_KEYS` (migration 0035); scopes `outbound` and `outbound:read` (an app asking only to read gets only that). Read-only tokens and apps (`api_tokens.read_only`, migration 0034; refused in `Access.open`) and a cap on waiting sign-ins (branch `phase-6/mcp-limits-and-readonly`). Personal tokens in Settings → Integrations (`api_tokens`, `IdentityService.create_api_token`). Public tool names start with `outbound_` (`access.py::tool`, `TITLES`); answers are concise unless `response_format="detailed"`; Client ID Metadata Documents are accepted (`providers/client_metadata.py`, migration 0036). Starters: seven MCP prompts (`outbound/api/mcp/prompts.py`). Setup: `web3/src/ui/ConnectGuide.tsx` (per-app steps, install links, live check), Today suggestion, `/help/chat-apps`. MCP Apps: eleven tools also render as a card (with `outbound_triage_hot_leads`, one next action per hot lead), `outbound/api/mcp/app.html` (`ui://outbound/app.html`, `tool(app=True)`; browser test `web3/e2e/mcp-app.spec.ts` with a stand-in host). Every list answers `{items, total, showing, offset, limit, next_offset, truncated, note}`, ten rows by default (`tools_read.PAGE`); concise answers are worded as the web app words them, never with engine errors, and suggest what to ask next (`follow_ups`, added to every tool's answer by `access.py::suggest`; `outbound/api/mcp/present.py`, `tests/api/test_mcp_presentation.py`); `outbound_get_briefing` answers "what needs me?" in one call; `get_lead`/`get_lead_activity` take a company name or website (`find_lead`); guide topic `fields`; `scripts/mcp_agent_eval.py` runs the LLM against the fake-vendor server (by hand); `tests/api/test_mcp.py::ROUTE_TOOLS` maps every web app read route to a tool; the model-facing guide is `outbound/api/mcp/guide.py` (`get_guide`); after changing a tool or the guide run `uv run python -m scripts.mcp_docs` (generated `docs/technical/api/mcp-reference.md`, staleness test). Tests that call `/mcp` need `with TestClient(app)` (the lifespan runs the SDK's session manager). Live check after a deploy is open (PROGRESS-6).
  - **Engine start/stop (2026-12-01, migration 0037, decision 45):** `workspaces.engine_stop` (`workspace` or `platform`); `services/engine.py::EngineService` (admins, `POST /api/engine/stop|start`), `AdminService.set_engine` (staff); stopped, the worker runs `Tick.upkeep()` (mailbox jobs only) and no discovery; runs started by hand still run.
  - **Staff switch for country rules (2026-12-02, migration 0041, [ADR 0044](docs/technical/adr/0044-staff-switch-for-country-rules-off-by-default.md), decision 47):** country rules are **off for every workspace** unless staff switch them on (`platform_settings.country_rules_enabled`, or `workspaces.country_rules` for one); the one check is `stages/policy.py::country_rules`. Off by the platform: no banner, nothing to acknowledge, no setup item. The tests' and the e2e server's workspace have them on.
  - **Fit scores and theme (2026-12-03, migration 0043, [ADR 0046](docs/technical/adr/0046-open-must-haves-do-not-cap-the-score.md), decision 50):** hot is above 75; an unmet or unknown must-have costs its weighted share and no longer caps the score; web3 is dark by default (`web3/src/lib/theme.ts`).
  - `docs/phases/PROGRESS-6.md` lists exactly what is done and what gates remain open (mostly live-key/live-mailbox checks and a deploy rehearsal) — keep it updated.
  - After the alpha: 6e billing, 6f launch readiness, and the rest of Phase 4 and Phase 5.
- **Phase 3 (API and web app):** code complete. FastAPI (`outbound/api/`), a worker (`outbound/worker.py`), and the React app in `web3/` (served by `outbound serve` from `web3/dist`; `WEB_APP=web2` would serve the old one). Browser test: `cd web3 && npm run build && npx playwright test`. See `docs/phases/phase-3-api-and-web-app.md`, "How to run it".
- **New code** lives in `outbound/`, with scripts in `scripts/` and tests in `tests/`:
  - `domain/`: enums, state machines, policies, entities, ranking, copy linter, footer, edit distance, the campaign brief, discovery source planning, qualification scoring. No I/O.
  - `db/`: models, the frozen migration, repositories (including reports) and the unit of work.
  - `providers/`: ports, a shared HTTP client, adapters (finders, verifiers, resolvers, Tavily, LLM, Companies House, IMAP, the YC directory, Exa), the registry, and `pricing.py`.
  - `metering/`: the meter (`metered.py`, `budget.py`): cache, budget guard, call, ledger row. Sits between `db`/`providers` and `stages`.
  - `stages/`: research (LangGraph), gate, contacts, email (waterfall, catch-all poller), copy (LangGraph), deliver, Sent sync.
  - `runner/`: the status runner, guards and the tick. `pipeline.py` assembles everything with metered providers.
  - `services/`: intake, discovery, candidates, brief drafting, review, reports, forget, seed, legacy import. `prompts/`: every model instruction.
  - `api/`: FastAPI app, auth, routers, schemas. `cli/`: `db`, `seed`, `targets`, `run`, `tick`, `retry`, `status`, `review`, `report`, `serve`, `worker`, `auth`, `import-legacy-xlsx`.
  - `web3/`: **the web app** (2026-11-17 redesign, Stitch project `538951827606035367`). Same API, data and paths as web2. Tokens with a warm dark theme in `web3/src/styles.css`; components in `web3/src/ui/` (`core`, `sections` — every section folds, the first open — `overlay`, `viz`, `lead`, and `compat.tsx`, web2's component API in web3's look); shell, ⌘K palette and campaign gate in `web3/src/app/`. `web3/FEATURE_MAP.md` gives every feature its home; `npm --prefix web3 run check:parity` fails if web3 stops calling a route web2 called. Develop with `cd web3 && npm run dev` (port 5175, proxies `/api` to `:8000`; `API_TARGET=http://127.0.0.1:8765` for the fake-vendor server, sign in as `operator@e2e.example` / `e2e-password-1234567`).
  - `web2/`: the old app, kept in the repo but no longer used, built or tested in CI. Do not change it; build in web3. It was a modernized React app implementing Google Stitch design system tokens (`docs/design.md`) and complete screen suite (Dashboard Variant 2, Review, Attention, Leads, LeadDetail, LeadJourney, Targets, Runs, Reports, Campaigns, Mailboxes, Compliance, Settings). Verify with `npm --prefix web2 run build`. Develop with `cd web2 && npm run dev` (port 5174, proxies `/api` to `:8000`; set `API_TARGET=http://127.0.0.1:8765` to use the fake-vendor server from `uv run python -m scripts.e2e_server`, and sign in as `operator@e2e.example` / `e2e-password-1234567`). Shared components live in `web2/src/components/ui.tsx`; status words and colours in `web2/src/lib/status.ts`.
- **Deployment:** `Dockerfile` (one image), `deploy/compose.yml` (`migrate`, `api`, `worker`; project `outbound`), `deploy/remote-deploy.sh` (build on the VM, health check, rollback), `deploy/local-test.sh` (the same deploy rehearsed locally, with a local Postgres and https proxy) and `.github/workflows/deploy.yml` (manual: host, username, ref). Secrets come from Doppler via `doppler run`; the database is Supabase Postgres (session pooler), reached as the least-privilege `outbound_app` role (never the table owner). See `docs/technical/operations/deployment.md` and `docs/technical/operations/release-and-rollback.md` before relying on a rollback.
- **`agent/`** is the legacy pipeline. Do not touch it. Its reusable parts are ported into `outbound/`, and it is deleted (with the `legacy` dependency group) after the first live run.
- **Environment:** `uv sync` builds `.venv` on Python 3.12 with the dev tools and the `legacy` dependency group. `.venv` is not tracked in git.
- **Secrets:** the root `.env` holds real vendor keys and must never be committed. `outbound/config.py` reads it through pydantic-settings (`agent/.env` is still read as a fallback but no longer exists). `test_keys.py` in the root is the operator's own key smoke test; it is untracked and excluded from linting.
- **LLM model:** DeepSeek served by DeepInfra, which replaced OpenRouter (`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL` set to DeepInfra's OpenAI-compatible endpoint).
  - It is managed in Doppler (`outbound/dev` config) and mirrored in the root `.env`.
  - Its prices must be set in `LLM_PRICES` (3b B5).
  - From 6d, vendor keys and model settings live in the database and are managed in the admin console.
- **Provider chain** in `outbound/config.py` is **provisional** until the bake-off picks one. A vendor review on 2026-11-20 (`docs/PLAN.md` §12) proposes a chain with no subscriptions: Icypeas, Anymail Finder, MillionVerifier and BounceBan. The MillionVerifier and BounceBan adapters are built from docs and not checked live; BounceBan needs its written approval before customer use.
- **Two facts from reading the vendors' docs:**
  - OrbiSearch is used only to verify. It has had a finder API since 2026, but it charges for every search, found or not.
  - Scrubby's public docs are partial, so its adapter must be confirmed with a live key.

## Architecture rules (binding)

1. **Layers:** `domain` → `db` / `providers` → `metering` → `stages` → `runner` → `services` → `pipeline` → `cli` / `api` / `worker`. Imports only point down this list. `outbound/domain` has no I/O and imports nothing from the other layers. `uv run lint-imports` checks this (CI too), and ruff bans importing `outbound.db.models` outside `outbound/db`: repositories return entities, not ORM rows.
2. **Vendor JSON never gets past an adapter.** Adapters map responses into the Pydantic models defined in `outbound/providers/ports.py`.
3. **Every paid call goes through the meter** (`outbound/metering/metered.py`: cache, then budget guard, then call, then a `provider_calls` row committed in its own transaction). Stages receive `Metered*` wrappers from `outbound/pipeline.py`; never call a vendor directly from a stage.
4. **Status changes only through the state machines** in `outbound/domain/state_machines.py`. Every transition writes an `events` row in the same transaction.
5. **No database transaction stays open across a network call.** A stage reads what it needs, does the network work, and returns a `StageResult`; the runner makes one short write that checks `row_version`.
6. **Every query on a tenant table is scoped by `workspace_id`.** No exceptions, including in scripts.
   - From 6a, Postgres row-level security enforces it as well: the app connects as `outbound_app`, never as the table owner.
   - Platform tables are reached only through their own repositories. They are users, sessions, plans and settings, vendor keys, the lead directory and the audit log.
   - Reads across workspaces go through `PlatformUnitOfWork` (`outbound/db/platform.py`), which stages, the runner, metering and tenant services may not import.
7. **Operator input wins.** The engine never overwrites a field listed in `manual_fields`; it records its own value as an event instead.
8. **Safety gates are server-side.** Suppression, country policy and safe-to-send are checked again right before every draft or send.
9. **LangGraph only inside Stage 2 (Research) and Stage 6 (Copy)**, as stateless subgraphs with no checkpointer. The outer flow is the plain Python runner, which routes on company status.
10. **The schema only changes through Alembic,** and the same PR updates `docs/technical/data/schema.md`. `CHECK` value lists must equal the matching enums in `outbound/domain/enums.py`.
11. **Every API route declares its permission** with `require(Permission.X)` from Phase 6b on (`outbound/domain/permissions.py`). A test fails any tenant route that does not.

## Code standards

- Python 3.12, managed with `uv`. Type every public function. `ruff` handles both lint and format; `mypy` runs strict on `outbound/domain`.
- Design patterns are described in `docs/technical/architecture/architecture.md` and its ADRs: ports and adapters, chain of responsibility for the waterfall, the `Metered` decorator, repository plus unit of work, state machine, policy objects, and constructor injection wired in `outbound/bootstrap.py`.
- Value conventions:
  - IDs are UUIDv7 strings.
  - Times are UTC.
  - Money is integer micro-USD.
  - Closed value sets are `StrEnum`s in code and `TEXT` columns with a `CHECK` constraint in SQL.
- Logging is structlog, configured once in `outbound/logging.py` (JSON on stderr, readable on a terminal; library logs from uvicorn, SQLAlchemy and httpx come out in the same shape). Log an *event name* plus the values that explain it (`log.info("run_finished", status=..., duration_ms=..., cost_micro_usd=...)`), never a sentence with the values glued in and never a bare "failed". Context (`request_id`, `run_id`, `workspace_id`, `company_id`, `stage`) is bound once and rides on every line. Levels: DEBUG for noise and cache hits, INFO for things that happened, WARNING for things that need attention (4xx, retries, a draft that could not be deleted), ERROR for bugs, always with `log.exception` inside an `except`. The redaction processor strips secrets, email text and email addresses, but do not rely on it: do not pass them in. Never log a person's name or address; log their ids.
- Errors use typed exceptions (`ProviderError`, `BudgetExceeded`, `IllegalTransition`, `ConcurrencyConflict`). Retry with tenacity only on network errors, 429 (honouring `Retry-After`, capped at a minute), 5xx, and a 202 "still processing" from a verifier; never on other 4xx. All of this is in the shared `HttpClient`, so adapters do not retry. Every HTTP call has a timeout.
- **Do not over-engineer.** The following are out unless a phase document explicitly calls for them:
  - Celery, Redis, or any queue (the companies table is the queue);
  - an event bus or CQRS;
  - microservices or a plugin framework;
  - generic base-repository hierarchies;
  - speculative abstractions.

## Testing

- No test calls the network. Use fakes for ports and recorded responses for adapters.
- Database tests run on SQLite by default, and on Postgres when `TEST_DATABASE_URL` is set (CI does this).
- Each phase document lists the tests that must exist before its gate is checked.
- Commands (from the repo root):
  - `uv sync` to build the environment.
  - `uv run pytest` runs the new suite and the legacy `agent/` suite together.
  - `uv run ruff check . && uv run ruff format --check .`
  - `uv run mypy` (checks `outbound`, `tests` and `scripts`).
  - `uv run lint-imports` checks the layer contracts.
  - Security: ruff's `S` rules run with the lint. `gitleaks` runs as a pre-commit hook (`uv run pre-commit install`) and in CI over the whole history; CI also runs `pip-audit` and `npm audit`, and Dependabot proposes updates weekly. `.gitleaks.toml` holds the one allowlisted placeholder file. Never add a `# nosec`/`noqa: S` without a reason in the comment.
  - `uv run outbound db upgrade` builds the database; `uv run outbound seed` adds the defaults.
  - `uv run --with pgserver python -m scripts.pg_tests tests -q` runs the suite on a throwaway Postgres, with no Docker.
  - Web: `cd web3 && npm run typecheck && npm run build`; `npm run gen:api` after any API change (CI fails on a stale client); `npm run check:parity`; `npx playwright test` runs the browser tests and the tour check against `scripts/e2e_server.py` (real app and worker, fake vendors), which serves `web3/dist`.
- Adapter tests use fixtures built from vendor documentation, not live recordings; see `tests/providers/fixtures/README.md`.
- Shared fakes live in `tests/stages/fakes.py` (vendors one by one) and `tests/stages/world.py` (a whole fake outside world for end-to-end and browser tests).
- Tests clear provider environment variables automatically, so an exported key never changes a result.

## Working conventions

- One branch per task, named `phase-N/<task>`. Keep PRs small.
- Never commit `.env` files, `data/private/`, `*.db`, or the bake-off contact list.
- **The product tour is part of the UI.** A PR that adds or changes an important screen or flow in `web3/` considers `web3/src/tour/steps.ts` (keep the tour short: one step per screen that matters; mark the element with `data-tour="name"`) and the "Guided tour" part of `docs/USER_MANUAL.md`. `web3/e2e/tour.spec.ts` fails when a step points at a missing element.
- Close a phase by filling in its **Gate record** and updating the status table in `docs/phases/README.md`.
