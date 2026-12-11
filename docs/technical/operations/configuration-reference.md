---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6a/6b/6c
---

# Configuration reference

Every setting the engine reads. There are two kinds:

- **Environment settings:** 58 fields of `outbound/config.py::Settings`, read at process start.
- **Workspace settings:** stored in `workspaces.settings` and edited in the app.

**Removed since Phase 3b:** `OPERATOR_PASSWORD_HASH`, `SESSION_SECRET`, `SESSION_HOURS`, `WORKSPACE_NAME`, `INTAKE_WEBHOOK_SECRET`, `IMAP_HOST`, `IMAP_PORT`, `IMAP_USE_SSL`, `EMAIL_ADDRESS`, `EMAIL_PASSWORD`, `FROM_NAME`, `DRAFTS_FOLDER`, `SENT_FOLDER`, `INBOX_FOLDER`, `IMAP_TIMEOUT_SECONDS` — real accounts and revocable sessions replaced the single operator password ([identity and access](../lld/identity-and-access.md)), and per-workspace, database-backed mailboxes replaced the one IMAP mailbox in the environment ([mailboxes and OAuth](../lld/mailboxes-and-oauth.md)).

How settings load, their precedence and their validation are in [configuration and bootstrap](../lld/configuration-and-bootstrap.md). Secrets and their rotation are in [secrets management](../security/secrets-management.md).

**Where each value is set in production:**

- **D:** Doppler `outbound/prd`;
- **C:** fixed in `deploy/compose.yml` (must not be in Doppler, [R-11](../tech-debt-and-risks.md#r-11--p2--configuration-doppler-overrides-compose-not-the-other-way-round));
- **—:** usually left at the default.

Locally, everything comes from `.env` (template: `.env.example`).

**Secret** marks a `SecretStr`, which never prints. Values marked "(holds a password)" are plain strings that contain one.

## Database

Three roles, three URLs — see [tenancy and isolation](../lld/tenancy-and-isolation.md#three-connections) for why.

| Variable | Type | Default | Secret | Where | Purpose |
|---|---|---|---|---|---|
| `DATABASE_BACKEND` | `sqlite` \| `postgres` | `sqlite` | | C (`postgres`) | Which database to use when `DATABASE_URL` is empty |
| `SQLITE_PATH` | str | `outbound.db` | | — | SQLite file for the `sqlite` backend |
| `POSTGRES_URL` | str | — | (holds a password) | D | Supabase session-pooler URL, with `?sslmode=require`; connects as `outbound_app` |
| `POSTGRES_PLATFORM_URL` | str | — (falls back to `POSTGRES_URL`) | (holds a password) | D | The cross-workspace, read-mostly connection; connects as `outbound_platform`. Leaving it unset in production means the scheduler runs as `outbound_app` instead — see [R-26](../tech-debt-and-risks.md#r-26--p3--configuration-platform_database_url-silently-falls-back-to-database_url) |
| `POSTGRES_MIGRATE_URL` | str | — (falls back to `POSTGRES_URL`) | (holds a password) | D (migrate container only) | The owner connection; the only role Alembic may run as |
| `DATABASE_URL` | str | — | (holds a password) | — | Overrides the switch (tests, `--database-url`) |
| `PLATFORM_DATABASE_URL` | str | — (falls back to `DATABASE_URL`) | (holds a password) | — | Overrides `POSTGRES_PLATFORM_URL`'s resolution |
| `MIGRATE_DATABASE_URL` | str | — (falls back to `DATABASE_URL`) | (holds a password) | — | Overrides `POSTGRES_MIGRATE_URL`'s resolution |
| `DATABASE_POOL_TIMEOUT` | float | 30 | | D if needed | Seconds a request for a database connection waits when all are in use (a queue, not a failure) |
| `WORKER_DATABASE_POOL_SIZE` | int | 8 | | D if needed | Connections the worker keeps (it writes for several leads at once); count it in the pooler's client limit ([deployment](deployment.md)) |
| `WORKER_THREADS` | int | 6 | | D if needed | Workspaces the worker works on at once (`outbound worker --threads`) |
| `WORKER_LEAD_CONCURRENCY` | int | 4 | | D if needed | Leads in flight inside one stage of one workspace's run (`--lead-concurrency`); lower it if a vendor answers 429 ([ADR 0037](../adr/0037-one-worker-process-leads-in-parallel.md)) |
| `DATABASE_POOL_SIZE` | int | 5 | | D if needed | Connections per process, per engine; lower it for small Supabase plans ([R-12](../tech-debt-and-risks.md#r-12--p2--capacity-the-connection-pool-fills-the-supabase-pooler)) |

## Logging

| Variable | Type | Default | Where | Purpose |
|---|---|---|---|---|
| `LOG_LEVEL` | DEBUG … CRITICAL | `INFO` | — | Minimum level |
| `LOG_FORMAT` | `auto` \| `json` \| `console` | `auto` | C (`json`) | `auto` is console on a terminal, JSON otherwise |
| `ENVIRONMENT` | str | `development` | C (`production`) | Printed on every log line |

## Vendors

| Variable | Type | Default | Secret | Where | Needed for |
|---|---|---|---|---|---|
| `TAVILY_API_KEY` | str | — | yes | D | Research, discovery, name-only intake (the worker refuses to start without it) |
| `MOJEEK_API_KEY` | str | — | yes | D | Optional backup search for open roles; vendor key `mojeek` in the console. Business plan or higher (storage rights). [mojeek](../integrations/mojeek.md) |
| `HUNTER_API_KEY` | str | — | yes | D | `hunter` in the chain |
| `ZEROBOUNCE_API_KEY` | str | — | yes | D | `zerobounce` in the chain |
| `ANYMAILFINDER_API_KEY`, `PROSPEO_API_KEY`, `ICYPEAS_API_KEY`, `GENERECT_API_KEY` | str | — | yes | D | The pay-as-you-go finders (charged only for an address found); name them in `FINDER_CHAIN` (`anymailfinder`, `prospeo`, `icypeas`, `generect`) once the bake-off has chosen. Also manageable in the admin console |
| `MYEMAILVERIFIER_API_KEY` | str | — | yes | D | `VERIFIER=myemailverifier` (default) |
| `ORBISEARCH_API_KEY` | str | — | yes | D | `VERIFIER=orbisearch` |
| `MILLIONVERIFIER_API_KEY` | str | — | yes | D | `VERIFIER=millionverifier` |
| `BOUNCEBAN_API_KEY` | str | — | yes | D | `CATCH_ALL_RESOLVER=bounceban` |
| `ENRICHLEY_API_KEY` | str | — | yes | D | `CATCH_ALL_RESOLVER=enrichley` |
| `SCRUBBY_API_KEY` | str | — | yes | D | `CATCH_ALL_RESOLVER=scrubby` (default) |
| `VENDOR_BALANCE_CHECKS` | bool | `true` | no | D | Ask each vendor that has a free balance call what its account has left: the admin console shows it, and a finder with none is paused by the worker (and resumed when it has credit). The tests set it `false` |
| `VENDOR_KEY_POOLS` | JSON | `{}` | yes | D | Not set by hand: the admin console's extra key slots fill it (`{"tavily": ["key1", "key2"]}`); a vendor with two or more keys uses one at random per call (PLAN decision 37) |
| `SCRUBBY_BASE_URL` | str | `https://api.scrubby.io` | | D | Optional; Scrubby's documented address |
| `COMPANIES_HOUSE_API_KEY` | str | — | yes | D | Optional: UK incorporation checks, and UK companies by industry code for discovery |
| `EXA_API_KEY` | str | — | yes | D | Optional: Exa company search and lookalikes for discovery ([exa](../integrations/exa.md)) |
| `GITHUB_TOKEN` | str | — | yes | D | Optional: raises GitHub's hourly limit when job seekers add accounts ([github](../integrations/github.md)) |
| `SUPPORT_EMAIL` | str | — | | D | The address behind *Report this page* on job seekers' public pages (blank: no link), and the Reply-To and "Help" line of the platform's own emails (blank: neither is shown) |
| `COMPANY_ADDRESS` | str | — | | D | The company line in the footer of the platform's own emails: legal name and postal address, for example `Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK`; blank: "Outbound Team · thehumanfriend.com" |
| `FINDER_CHAIN` | comma list | `hunter,icypeas` | | D | Finders, in order (provisional) |
| `VERIFIER` | str | `myemailverifier` | | D | The verifier asked first; every other verifier with a key is a backup (PLAN decision 36) |
| `CATCH_ALL_RESOLVER` | str | `scrubby` | | D | The resolver asked first; the other one, if it has a key, is the backup (or takes its place when this one has none). With neither, catch-alls are held as unverified |

## Language model

| Variable | Type | Default | Secret | Where | Purpose |
|---|---|---|---|---|---|
| `LLM_PROVIDER` | str | `anthropic` | | D | `anthropic`, `openai`, `gemini`, `ollama`, `github_copilot`, `openai_compatible` ([llm](../integrations/llm.md)) |
| `LLM_MODEL` | str | `claude-sonnet-5-5` | | D | The model name sent to the provider |
| `LLM_BASE_URL` | str | — | | D if needed | Required for `openai_compatible`; overrides a preset's address |
| `LLM_TEMPERATURE` | float | 0.7 | | — | Sampling temperature |
| `LLM_MAX_TOKENS` | int | 4000 | | — | Reply limit; raise it if replies are cut off |
| `ANTHROPIC_API_KEY` | str | — | yes | D | Key for the `anthropic` preset |
| `OPENAI_API_KEY` | str | — | yes | D | Key for `openai` |
| `GEMINI_API_KEY` | str | — | yes | D | Key for `gemini` |
| `COPILOT_API_KEY` | str | — | yes | D | Key for `github_copilot` |
| `LLM_API_KEY` | str | — | yes | D | Key for `openai_compatible`, and the fallback for any preset |
| `LLM_COPY_MODEL` | str | — (falls back to `LLM_MODEL`) | | D if different | A separate, usually stronger, model for the copy stage; research can stay on a cheaper model |
| `LLM_DRAFT_MODEL` | str | — (falls back to `LLM_MODEL`) | | D if different | A smaller model for the setup profile drafts (faster and cheaper, may miss details). Same provider, key and address as `LLM_MODEL`. Staff choose it under Vendors → AI models ("Draft model") |
| `LLM_SCREENING_MODEL`, `LLM_PLANNING_MODEL`, `LLM_BRIEF_MODEL` | str | — (fall back to `LLM_MODEL`) | | D if different | Faster models for discovery screening, discovery's search queries and brief drafting. Set by the console with the model entry's own temperature, max tokens and reasoning effort (`llm_slots`); the draft model gets them too. |
| `LLM_EXTRACT_MODEL` | str | — (falls back to `LLM_MODEL`) | | D if different | A separate, usually faster and cheaper, model for research (reading a site, news, judging people, fit). Same provider, key and address as `LLM_MODEL`. Staff choose it under Vendors → AI models ("Use for research"), which sets this at run time |
| `LLM_REASONING_EFFORT` | `low` \| `medium` \| `high` \| `""` | `""` | | D if used | Sent as `reasoning.effort` to a model that accepts it (e.g. via OpenRouter); counts against `LLM_MAX_TOKENS` |

## Mailboxes and OAuth

There is no single operator mailbox any more — each workspace connects its own, in Settings → Mailboxes, stored (encrypted) in the `mailboxes`/`credentials` tables. See [mailboxes and OAuth](../lld/mailboxes-and-oauth.md). These settings configure the platform's own OAuth applications and the IMAP connection guard, not any one mailbox.

| Variable | Type | Default | Secret | Where | Purpose |
|---|---|---|---|---|---|
| `MICROSOFT_CLIENT_ID` | str | — | | D | The platform's multi-tenant Entra app id; without it, "Connect Microsoft 365" is not offered |
| `MICROSOFT_CLIENT_SECRET` | str | — | yes | D | Its client secret |
| `GOOGLE_CLIENT_ID` | str | — | | D | The platform's Google Cloud OAuth client id; without it, "Connect Google Workspace" is not offered |
| `GOOGLE_CLIENT_SECRET` | str | — | yes | D | Its client secret |
| `MAILBOX_TIMEOUT_SECONDS` | float | 30 | | — | Per mailbox network call (IMAP, Graph, Gmail API) |
| `SECRETS_KEYS` | JSON, `{"<version>": "<base64 32 bytes>"}` | — | yes | D | Encrypts every workspace's mailbox credentials and the platform's vendor keys (AES-256-GCM). The highest version always encrypts; `outbound secrets new-key` generates one. Losing it makes every stored credential permanently unreadable ([R-25](../tech-debt-and-risks.md#r-25--p2--secrets-secrets_keys-is-a-single-point-of-failure-for-every-workspaces-encrypted-credentials)) |

## Spend

| Variable | Type | Default | Where | Purpose |
|---|---|---|---|---|
| `PROVIDER_PRICES` | JSON object, `"vendor:operation"` → micro-USD | `{}` | D | Overrides the built-in prices ([integrations](../integrations/README.md#prices)) |
| `LLM_PRICES` | JSON object, model → `[input, output]` micro-USD per million tokens | `{}` | D | The platform's own dollar cost of model calls, for its books. The console's AI models (Price per million tokens, USD) override it for the same model name ([ADR 0065](../adr/0065-cost-in-dollars-price-in-credits.md)); set it only for models not in the catalog. Customers' price is per lead and unaffected |
| `MONTHLY_CAPS_MICRO_USD` | JSON object, provider → micro-USD | `{}` | D | The platform's dollar safety cap per provider and workspace. The console's caps are in AI credits across every customer (`platform_settings.vendor_caps_credits`) |

Example: `LLM_PRICES={"claude-sonnet-5-5": [3000000, 15000000]}` records $3 per million input tokens and $15 per million output tokens. Use your provider's current prices.

## Identity, web app and API

Accounts, sessions and permissions replaced the single operator password in Phase 6b — see [identity and access](../lld/identity-and-access.md).

| Variable | Type | Default | Secret | Where | Purpose |
|---|---|---|---|---|---|
| `SECRETS_KEYS` | JSON | — | yes | D | Also used here indirectly: see Mailboxes and OAuth above |
| `APP_BASE_URL` | str | `http://127.0.0.1:8000` | | C/D (the real host) | The host invitation, reset and OAuth-redirect links start with; also the MCP server's address (`{APP_BASE_URL}/mcp`), the issuer in its OAuth metadata and the consent page's address. OAuth sign-in for chat apps is on only when it is `https://` (or loopback) |
| `MCP_ENABLED` | bool | true | | D (`false` to turn it off) | Serves the MCP server at `/mcp`, so workspace admins can read their workspaces from a chat app ([ADR 0038](../adr/0038-mcp-server-for-workspace-admins.md)) |
| `SUPERADMIN_ENABLED` | bool | true | | D (`false` to disable) | Alpha-only: lets a platform superadmin read any workspace, read-only |
| `TERMS_VERSION` | str | `2026-10` | | D if changed | The Terms version a person accepts when they set a password |
| `EMAIL_FROM` | str | `Outbound <no-reply@localhost>` | | D | From-address on invitation/reset emails |
| `SMTP_HOST` | str | — (blank: log instead of send) | | D in production | The platform's own outbound mail relay for invites and resets — never a customer's mailbox |
| `SMTP_PORT` | int | 587 | | — | — |
| `SMTP_USERNAME` | str | — | | D if used | — |
| `SMTP_PASSWORD` | str | — | yes | D if used | — |
| `COOKIE_SECURE` | bool | false | | C (`true`) | `Secure` cookie flag (and the `__Host-` cookie name). `serve` refuses a non-loopback host without it |
| `API_HOST` | str | `127.0.0.1` | | C (`0.0.0.0` inside the container) | Bind address |
| `API_PORT` | int | 8000 | | C | Port inside the container (published on `127.0.0.1:$OUTBOUND_PORT`, default 8010) |
| `FORWARDED_ALLOW_IPS` | str | `127.0.0.1` | | C (`*`) | Proxies whose `X-Forwarded-For` is trusted |

**There is no `WEB_APP` setting.** It chose the web app until web3 was retired ([ADR 0051](../adr/0051-web4-one-app-for-both-kinds-of-workspace.md)). `outbound serve` hands out `web4/dist`, and every path that is not `/api/…`, `/assets/…`, `/mcp`, the MCP sign-in routes or `/p/…` loads its `index.html` (`outbound/api/app.py::create_app`, `tests/api/test_web_app.py`). A `WEB_APP` left in Doppler or `.env` is ignored (settings ignore unknown names): nothing fails, and a start with a value other than `web4` logs `web_app_setting_ignored`. Delete it. If `web4/dist` has no `index.html`, the API still runs, pages answer 404, and the start logs `web_app_not_built`.

**Deployment-only variables** (read by the deploy scripts, not by `Settings`):

| Variable | Where | Purpose |
|---|---|---|
| `DOPPLER_TOKEN` | `/opt/outbound/doppler.env` (written by the workflow) | Lets `doppler run` fetch the secrets |
| `OUTBOUND_PORT` | `/opt/outbound/settings.env`, or the workflow's `port` input | The VM loopback port (default 8010) |
| `RELEASE`, `OUTBOUND_HOME`, `OUTBOUND_COMPOSE_EXTRA`, `KEEP_RELEASES` | `deploy/remote-deploy.sh` | Release id, app folder, the rehearsal overlay, how many releases to keep |

## Workspace settings

These are stored in `workspaces.settings` and edited in the app (Settings, and Policies and privacy) or through `PUT /api/settings/workspace`. Every change writes a `settings_changed` event. They take effect for new decisions immediately, except the per-prospect ceiling, which a running worker reads only at start ([R-10](../tech-debt-and-risks.md#r-10--p1--budget-a-running-worker-does-not-see-budget-changes-b4)).

| Key | Default | Editable | Purpose |
|---|---|---|---|
| `safe_to_send_only` | true | yes | Refuse unverifiable catch-all addresses |
| `guess_verified_addresses` | true | yes | With no known email format for a company, try the commonest four and use one only if a verifier proves the mailbox exists ([ADR 0035](../adr/0035-verified-guesses-and-real-time-catch-all-answers.md)); off: finders only |
| `budget_per_prospect_credits` | 50 | yes (`null` means no ceiling; `0` means no paid calls) | The AI credits one lead may use (migration 0029 converted the old `budget_per_prospect_micro_usd`) |
| `few_shot_examples` | 5 | yes (0–20) | Operator edits shown to the writer |
| `timezone` | `UTC` | yes | For the Phase 5 send window |
| `country_policy_enabled` | true | yes | Off skips every country rule (red banner); suppression still applies |
| `footer_enabled` | true | yes | Add the legal footer to emails |
| `auto_discovery` | true | yes | The worker searches for new companies by itself for the active campaign |
| `auto_discovery_per_day` | 4 | yes (1–6) | Searches a day; the wait between two is 24 h divided by this |
| `auto_discovery_review_limit` | 50 | yes (1–500) | No automatic search while this many emails wait in Review |
| `auto_approve_cold` | false | yes | Approve the emails of cold leads (fit 75 or lower) without a person; hot and unscored leads and emails relying on a skipped check still wait. Saves drafts only; nothing is sent |
| `send_enabled` | false | **no**: refused before Phase 5 | Automatic sending |
| `breaker` | `{hard_per_100: 3, hard_per_24h: 2}` | no | Phase 5 bounce circuit breaker |
| `catch_all_resolver` | `scrubby` | no | **Unused**: the environment's `CATCH_ALL_RESOLVER` decides (Phase 3b B9) |
| `reply_webhook_url` | null | no | Phase 4 |
| `directory_share_operator_contacts` | false | the key is read; no screen yet | Whether an operator-typed contact may be contributed to the [lead directory](../lld/lead-directory.md) |

A workspace's **plan, entitlements, overrides and grants** are a separate, platform-admin-managed layer on top of these settings — not stored in `workspaces.settings` at all. See [plans, credits and admin](../lld/plans-credits-and-admin.md).

## How to refresh this page

```bash
uv run python -c "
from outbound.config import Settings
for n, f in Settings.model_fields.items(): print(n.upper(), f.annotation, f.default)" | wc -l      # 58
grep -n "environment:" -A12 deploy/compose.yml
sed -n '/def default_workspace_settings/,/}/p' outbound/services/defaults.py
grep -n "SETTING_FIELDS" -A10 outbound/services/settings.py
```
