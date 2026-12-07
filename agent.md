# Agent Reference & Tooling

## Purpose
This document gives instructions and context for AI coding assistants working on the Outbound email campaign codebase. The source of truth is `CLAUDE.md` and the docs it names. This file is a quick map.

<!-- [hydrogen] Updated web app section from retired web2 to web4 and current conventions -->
## Web app (`web4`, [hydrogen])
- React + Vite + TanStack Router, served by `outbound serve` from `web4/dist` (`web2/` and `web3/` are retired and never built, tested, or served). Design tokens are generated from `theme/theme.toml` into `web4/src/theme.generated.css` via `uv run python -m scripts.theme`.
- One dual-mode app for both workspace kinds (`seller` = Customer Search, `job_seeker` = Job Search) via `web4/src/mode/dictionary.ts` and `ModeContext.tsx`.
- Routes under `/w/{slug}` are built in `web4/src/router.tsx` and `web4/src/main.tsx`. Public pages (sign-in, email sign-in link, invitations, workspace chooser, proof pages `/p/{slug}/{token}`) are in `web4/src/app/Public.tsx` and `web4/src/pages/public/`.
- Key workspace pages in `web4/src/pages/`:
  - `Today.tsx`: daily landing, review highlights, Needs you card, LinkedIn ready, chat-app setup, and engine wait/schedule notes.
  - `Review.tsx` + `review/`: approve/edit/rewrite/reject drafts (`A` shortcut in `review/Panel.tsx`), pre-flight checks, full proof-page preview gate (`ProofPane.tsx`), and word diff.
  - `NeedsYou.tsx` + `needsyou/`: held/failed/stopped leads, release, resume-at, skip country rule, find email again.
  - `Records.tsx`, `Record.tsx`, `records/`: filterable list (`query.ts`, `Table.tsx`), detail page with `Research.tsx`, `Score.tsx`, `People.tsx`, `CountryRule.tsx`, `Journey.tsx` (stage-by-stage journey + email waterfall in `calls.ts`), `Details.tsx`, `Plan.tsx`, `Danger.tsx`, and `JobExtras.tsx`.
  - `ProofEditor.tsx` + `proof/`: editable proof-of-work page (`/leads/$companyId/page`).
  - `Searches.tsx`, `Search.tsx`, `Brief.tsx`, `Targets.tsx`, `finding/`: discovery runs, candidate review, ICP brief editor, and manual/CSV target intake.
  - `LinkedIn.tsx`, `Triage.tsx`, `Jobs.tsx`, `Reports.tsx`, `Compliance.tsx`, `Onboarding.tsx`.
  - `Settings.tsx` + `settings/`: `SetupCheck.tsx`, `Profile.tsx` (+ `profile/`), `Mailboxes.tsx`, `Limits.tsx`, `Plan.tsx`, `Team.tsx`, `ChatApps.tsx`, `Webhook.tsx`, `Account.tsx`.
- The platform admin console is `web4/src/admin/` (`/admin`): `Overview.tsx`, `Customers.tsx`, `Customer.tsx`, `Users.tsx`, `Plans.tsx`, `Models.tsx`, `Vendors.tsx`, `Directory.tsx`, `Audit.tsx`, `Settings.tsx`.
- The header (`web4/src/app/Shell.tsx`) includes workspace `Switcher.tsx`, top-bar `Add` link, `Bell.tsx` notifications, `AccountMenu.tsx`, `⌘K` `Palette.tsx`, `Banner.tsx`, and the guided tour (`web4/src/tour/Tour.tsx`, `steps.ts`). Every new key screen needs a `data-tour` step if applicable and a matching update in `docs/USER_MANUAL.md`.

## Key architecture rules
- Layers: `domain` -> `db`/`providers` -> `metering` -> `stages` -> `runner` -> `services` -> `pipeline` -> `cli`/`api`/`worker`. `uv run lint-imports` checks this.
- Every API route declares its permission with `require(Permission.X)`. The route-walk test fails otherwise. Routes outside any workspace (`/api/me/*`) are listed as open in `tests/api/test_permissions.py`.
- Platform tables (`users`, `memberships`, `auth_tokens`, `join_requests`, `notifications`, ...) have no row-level security and are reached only through `outbound/db/identity.py`.
- Every paid vendor call goes through the meter in `outbound/metering/`.
- The schema changes only through Alembic, and `docs/technical/data/schema.md` is updated in the same PR. The latest migration is `0019` (`discovery_candidates`); `0018` added `campaigns.icp_brief`. Both are on the unmerged `phase-6/discovery-*` branches; `main` ends at `0017`.

## Discovery and qualification (branches `phase-6/discovery-*`)
- Flow: campaign brief (`outbound/domain/brief.py`) → `plan_sources` (`outbound/domain/discovery.py`) → `LeadSource`s (`yc_directory`, `companies_house`, `exa`) and list pages (`ArticleSource`) → `merge` (by website, else name) → `screen` (model, batches) → `rank_score` → intake of the fits → `discovery_candidates` row for every company. All in `outbound/services/discovery.py::Discoverer`.
- Sources are ordered and sized by their 90-day record (`CandidateRepository.source_yield`, `share`).
- Research's `fit` node qualifies against the brief criterion by criterion; scoring is `outbound/domain/qualification.py::qualify`. The site worker reports rule-outs (`SiteFacts.ruled_out`) and `after_site` routes a discovered lead it rules out straight to `fit`.
- Test fakes: `FakeLlm` roles `brief`, `discovery`, `extract`, `screen`, `qualify`; `screen_all(score, Name=score)`; `FakeDirectory` as `World.directory`.

<!-- [hydrogen] Updated working conventions for web4 checks -->
## Working conventions ([hydrogen])
- One branch per task, named `phase-N/<task>`.
- Never commit `.env` files or private data.
- Run `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports && uv run python -m scripts.theme --check && uv run pytest` before a PR. For web changes also `cd web4 && npm run typecheck && npm run check:tokens && npm run build && npm run test:e2e`.
