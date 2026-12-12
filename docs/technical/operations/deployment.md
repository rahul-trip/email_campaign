---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6d
---

# Deploying Outbound to a VM

> Moved here from `docs/DEPLOY.md` on 2026-10-27 (content carried over verbatim except the notes marked below); the old path keeps a pointer because `Dockerfile`, `deploy/compose.yml`, `deploy/local-test.sh` and `.github/workflows/deploy.yml` cite it. Related pages: [release and rollback](release-and-rollback.md) (the rollback defect below), [environments](environments.md), [configuration reference](configuration-reference.md), [runbooks](runbooks/README.md), [production readiness](production-readiness.md).

Outbound runs on a Linux VM (a GCP Compute Engine instance that also hosts another application) as three Docker containers in their own compose project. A GitHub Actions workflow deploys any commit given only the VM's address and an SSH user.

```
GitHub Actions ─ "deploy" workflow (host, username, ref)
   │  ssh, git archive of the commit
   ▼
VM  /opt/outbound/
      releases/<sha>/          the code of each deployed commit (the last few are kept)
      current -> releases/<sha>
      doppler.env              DOPPLER_TOKEN only, mode 600
      settings.env             optional, non-secret: OUTBOUND_PORT
    docker compose -p outbound  (never touches the other app's containers)
      migrate   one-shot: outbound db upgrade && outbound seed
      api       outbound serve  → 127.0.0.1:8010  ← the VM's existing nginx/Caddy adds https
      worker    outbound worker
    Supabase Postgres (session pooler, TLS)  ← POSTGRES_URL, from Doppler
```

- **Secrets live in Doppler.** Every container starts as `doppler run -- outbound …`. The VM holds only a read-only Doppler service token. Doppler also keeps an encrypted copy of the last secrets on the `outbound_doppler` volume, so a restart works while Doppler is unreachable.
- **The database is Supabase Postgres.** The VM reaches it over the internet, encrypted; nothing database-related runs on the VM.
- **The VM and the database share a region.** <a id="the-vm-and-the-database-share-a-region"></a>A request runs several SQL statements one after another, so each pays the distance between them. Choose the Supabase region to match the VM's zone (and both near the users); a transatlantic gap adds hundreds of milliseconds to every screen ([R-45](../tech-debt-and-risks.md)).
- **The image is built on the VM** from the `Dockerfile`. There is no registry. Docker caches the dependency layers, so after the first build a code change rebuilds much faster.
- **The image contains one web app, web4** (`web4/dist`), and there is no setting to choose another: web3 and web2 stay in the repository but are not built or served ([ADR 0051](../adr/0051-web4-one-app-for-both-kinds-of-workspace.md)). A `WEB_APP` left in Doppler does nothing (a value other than `web4` logs `web_app_setting_ignored`); delete it when convenient. Going back to web3 is a code change, or a rollback to a release from before it was retired. If `web4/dist` has no `index.html` the API starts, logs `web_app_not_built` and answers 404 for every page. Locally, `cd web4 && npm ci && npm run build`, then `uv run outbound serve`.
- **HTTPS is the job of the proxy already on the VM.** The app publishes its port on `127.0.0.1` only and sets `COOKIE_SECURE=true`. It refuses logins over plain http, so it is never reachable without the proxy.

## 1. One-time setup

### 1.1 The VM

As a user with sudo on the VM:

```bash
# Docker Engine and the compose plugin (skip if the other app already uses Docker)
curl -fsSL https://get.docker.com | sh

# A deploy user that may run docker and owns the app folder
sudo useradd --create-home --shell /bin/bash deploy
sudo usermod -aG docker deploy
sudo install -d -o deploy -g deploy /opt/outbound
sudo -u deploy install -d -m 700 /home/deploy/.ssh
# paste the public half of the deploy key (see 1.4):
sudo -u deploy tee -a /home/deploy/.ssh/authorized_keys < deploy_key.pub
```

The VM also needs `curl`. It needs outbound access to `packages.doppler.com` and `api.doppler.com`, to the vendors' APIs, and to the IMAP server on port 993. A user in the `docker` group is effectively root on the VM, so keep the key in GitHub secrets only.

If port 8010 is taken by the other app, choose another. Either put `OUTBOUND_PORT=8020` in `/opt/outbound/settings.env` or pass `port` when running the workflow.

### 1.2 The database (Supabase Postgres)

The data lives in a Supabase project, reached through its **session pooler**. From the dashboard, **Connect → Session pooler** gives a URL like this:

```
postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

- **Use the session pooler on port 5432**, not the direct connection, which is IPv6-only and so out of reach of most GCP VMs. Do not use the transaction pooler on port 6543 either: it breaks the prepared statements psycopg uses.
- Replace `[YOUR-PASSWORD]` with the database password (**Project Settings → Database**). URL-encode it if it contains `@`, `:`, `/`, `#` or `?`.
- Add `?sslmode=require` at the end, so the connection is always encrypted.
- Store the result in Doppler as `POSTGRES_URL`. `postgresql://` is fine: the app switches it to the psycopg 3 driver by itself. The compose file sets `DATABASE_BACKEND=postgres`, so production always uses it.
- Small Supabase plans allow about 15 pooler clients in all. Each process (api, worker, a one-off CLI command) keeps `DATABASE_POOL_SIZE` connections (default 5). Lower it in Doppler if Supabase reports `max clients reached`.
- **Connection budget (ADR 0037).** The worker works on up to `WORKER_THREADS` (6) workspaces and `WORKER_LEAD_CONCURRENCY` (4) leads at once, so its pool is `WORKER_DATABASE_POOL_SIZE` (8) while the api keeps `DATABASE_POOL_SIZE` (5). A pool is an upper bound: connections open when needed and idle ones are recycled after five minutes, and transactions last milliseconds, so a waiting request queues for up to `DATABASE_POOL_TIMEOUT` (30 s) rather than fails. Before a deploy that raises either pool, add up api + worker + the `migrate` step (up to 5, only while it runs) + any one-off command, and keep the sum under the pooler's client limit (the dashboard shows it; about 15 on the small plans). On a small plan lower the api to 3 (`DATABASE_POOL_SIZE=3`). After the deploy, count the clients: `SELECT usename, count(*) FROM pg_stat_activity WHERE datname = 'postgres' GROUP BY 1;`.

The first deploy creates the tables (`db upgrade`) and the default workspace, campaign and country rules (`seed`). Both are safe to run again, and every deploy runs them. The tables go in the `public` schema, so use a Supabase project of its own, or at least one where nothing else owns tables with the same names.

**Turn off the Data API. This step is required.** Supabase serves the `public` schema through its Data API (PostgREST), and by default grants tables there to the `anon` and `authenticated` roles. Until Phase 6a adds row-level security, anyone holding the project's anon or publishable key could read and write the tables through it. Outbound never uses the Data API.
1. In the dashboard, open **Security Advisor** and check for "RLS disabled in public".
2. Turn the **Data API** off, or remove `public` from its exposed schemas.
3. In the SQL editor, run:

   ```sql
   REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
   REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
   REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;
   ```

From Phase 6a, CI runs a catalog test that fails if those roles hold any grant, and the app connects as a least-privilege role instead of `postgres` (see [phases/phase-6a-tenancy-foundation.md](phases/phase-6a-tenancy-foundation.md)).

### 1.2a Database roles (Phase 6a)

Row-level security keeps each workspace's rows apart, but only for a connection that is subject to it. The owner of the tables (`postgres` on Supabase), a superuser and a BYPASSRLS role all see every workspace. So the app uses three connections:

| Setting | Role | Used by | May |
|---|---|---|---|
| `POSTGRES_MIGRATE_URL` | the owner (`postgres`) | `outbound db upgrade` and `outbound seed` (the `migrate` container) | create and change tables |
| `POSTGRES_URL` | `outbound_app` | `api`, `worker` | read and write one workspace's rows at a time |
| `POSTGRES_PLATFORM_URL` | `outbound_platform` | the worker's scheduler | read every workspace; write only `workspaces` |

Migration 0009 creates the two roles (without a login) and gives them their grants and policies. You give them a login and password, once, by hand.

**Set it up, in this order.** `serve` and `worker` refuse to start in production if they find they are connected as the owner, a superuser or a BYPASSRLS role, so the roles must be ready before the release that brings Phase 6a.

1. **Create the logins** in the Supabase SQL editor, with long random passwords of your own:

   ```sql
   CREATE ROLE outbound_app LOGIN NOBYPASSRLS PASSWORD '...';
   CREATE ROLE outbound_platform LOGIN NOBYPASSRLS PASSWORD '...';
   ```

   Give them no `VALID UNTIL`. An expired role fails at the pooler with `EAUTHQUERY`.
2. **Build their session-pooler URLs** from the one you already have. The user name is `<role>.<project-ref>`:

   ```
   postgresql://outbound_app.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   ```

3. **In Doppler `outbound/prd`:**
   - `POSTGRES_URL` becomes the `outbound_app` URL;
   - add `POSTGRES_PLATFORM_URL` (the `outbound_platform` URL);
   - add `POSTGRES_MIGRATE_URL` (the owner's URL, the old `POSTGRES_URL`).
4. **Better: keep the owner's password out of the app's environment.**
   - Create a second Doppler config (for example `prd_migrate`) whose only secret is `POSTGRES_URL` set to the owner's URL. Leave `POSTGRES_MIGRATE_URL` out of `prd`.
   - Make a read-only service token for that config and save it as the GitHub secret `DOPPLER_MIGRATE_TOKEN`.
   - The deploy workflow then writes `doppler-migrate.env` on the VM, and only the `migrate` container uses it.
5. **Deploy.** `migrate` runs 0009 as the owner, then `api` and `worker` start as `outbound_app` and pass the self-check.

**Before the first production run:** rehearse the migrations on a copy of the production database. Restore a Supabase backup into a scratch project, run `outbound db upgrade`, then check the self-check:

```
uv run python -c "from outbound.bootstrap import build_container; from outbound.db.isolation import isolation_problems; print(isolation_problems(build_container().engine) or 'ok')"
```

**The worker serves every workspace.** `outbound worker` no longer takes `--workspace`. It runs queued runs for all active workspaces, up to `--threads` (4) at a time, and every `--tick-minutes` (15) it retries failed leads, collects catch-all answers, reads the Sent folder and runs any leads that are due. No cron job is needed.

To try the app against Supabase from your laptop first, see [section 5.1](#51-the-app-against-either-database).

Migrations are additive. A rollback to an older commit does not undo them, and the older code runs on the newer schema.

The image installs three system packages for the job search report's PDF (ADR 0066): `libpango-1.0-0`, `libpangoft2-1.0-0` and `fonts-dejavu-core`. They are in the `Dockerfile`'s first `apt-get install` and add a few MB. A VM running the app outside the image needs them too; on a Mac, `brew install pango`.

### 1.3 Doppler

1. Create a project `outbound` with a `prd` config.
2. Add every key from [`.env.example`](../.env.example) that you use, plus:
   - `POSTGRES_URL`, the Supabase URL from 1.2;
   - `APP_BASE_URL`, the app's public address (invitation and reset links start with it);
   - `SECRETS_KEYS`, which encrypts the vendor API keys (6d) as well as the mailbox passwords and tokens customers connect: `{"1": "<output of uv run outbound secrets new-key>"}`. Keep a copy outside Doppler; without it every mailbox must be connected again and every vendor key entered again. Once `SECRETS_KEYS` is set, run `outbound vendors import-env` once to copy the vendor keys from the environment into the database; after that the admin console manages them. To rotate, add `"2"`, deploy, run `outbound secrets rotate` in the `api` container, then remove `"1"`;
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` and `EMAIL_FROM` for invitations and password resets. In production the API refuses to start without `SMTP_HOST`. The sending domain needs SPF, DKIM and DMARC.
   From a filled-in local `.env`: `doppler secrets upload --project outbound --config prd .env`. Then remove keys that are only for your laptop.
3. Do **not** put `DATABASE_BACKEND`, `ENVIRONMENT`, `LOG_FORMAT`, `API_HOST`, `API_PORT`, `COOKIE_SECURE` or `FORWARDED_ALLOW_IPS` there. `deploy/compose.yml` sets them. `doppler run` (used without `--preserve-env`) lets an injected secret **replace** a variable already in the environment, so a key added to Doppler would silently override compose rather than lose to it, contrary to the sentence above ([R-11](../tech-debt-and-risks.md#r-11--p2--configuration-doppler-overrides-compose-not-the-other-way-round)).
4. Create a **service token** for `outbound/prd` with read access. That is the `DOPPLER_TOKEN` secret below. Never use a personal token (`dp.pt.…`) for the VM: it can read and change every project you can.

### 1.4 GitHub

1. Make an SSH key just for deploying: `ssh-keygen -t ed25519 -N '' -f deploy_key`.
2. Repository **Settings → Environments → New environment** `production`. Add *Required reviewers* if deploys need an approval. Add these secrets:

| Secret | Value |
|---|---|
| `DEPLOY_SSH_KEY` | contents of `deploy_key` (the private half) |
| `DOPPLER_TOKEN` | the Doppler service token from 1.3 |
| `SSH_KNOWN_HOSTS` | optional but recommended: `ssh-keyscan <vm-host>` output. Without it, the first key seen is trusted. |

### 1.5 The proxy

Add a site for Outbound to the proxy that already runs on the VM. Copy [`deploy/nginx.conf.example`](../deploy/nginx.conf.example) or [`deploy/Caddyfile.example`](../deploy/Caddyfile.example), replace the domain, point the domain's DNS at the VM, and reload the proxy. The proxy must send `X-Forwarded-For`: the login throttle and the logs read the client's address from it.

The proxy must pass every path to the app, not only `/api`: the MCP server answers at `/mcp`, its OAuth endpoints at `/register`, `/authorize`, `/token` and `/revoke`, the metadata under `/.well-known/`, and the consent page at `/connect` ([ADR 0038](../adr/0038-mcp-server-for-workspace-admins.md)). Both examples already do. MCP uses `GET`, `POST` and `DELETE` on `/mcp` and the `Mcp-Session-Id` header, which the proxy must pass through untouched; the API must run as a single process, since MCP sessions live in its memory (a deploy ends them, and chat apps reconnect by themselves). `APP_BASE_URL` must be the public `https://` address: chat apps are told to connect to `{APP_BASE_URL}/mcp`, it is the OAuth issuer, and with a plain http address OAuth stays off (personal tokens still work; the log says `mcp_oauth_off`).

The installable app (decision 120) depends on three headers the app sets itself, which the proxy must pass through and never override: `Cache-Control: no-cache` on `/sw.js`, `/manifest.webmanifest` and every page (`index.html`), the manifest's `application/manifest+json` type, and `Clear-Site-Data: "cache"` on the sign-out answer. A proxy or CDN that caches `/sw.js` or a page would keep devices on an old version.

**No proxy, or the ports are taken (a Cloudflare Tunnel).** When another application owns ports 80 and 443 on the VM and must stay untouched, publish Outbound through a Cloudflare Tunnel instead. The `cloudflared` container is part of this stack and makes only an outbound connection, so no port, certificate or proxy file is involved, and the stack moves to a new VM unchanged.
1. In Cloudflare → Zero Trust → Networks → Tunnels, create a tunnel (type *Cloudflared*) and copy its token.
2. Add a public hostname to it: your domain, service `http://api:8000`. Delete any existing A record for that name first; the tunnel creates its own CNAME.
3. Save the token as the GitHub `production` secret `CLOUDFLARE_TUNNEL_TOKEN`. The deploy writes it to `$APP_DIR/tunnel.env`, and `remote-deploy.sh` then starts the `tunnel` service. Remove the secret to turn it off.

## 2. Deploying

The checks run on the exact `ref` being deployed. They also run every Monday on `main`, so a new dependency advisory (pip-audit) shows up before deploy day instead of blocking it. After the api is healthy the deploy also checks that the worker container is still running, and rolls back if not.

**Actions → deploy → Run workflow**, then fill in:

| Input | Example | Notes |
|---|---|---|
| host | `34.89.10.20` or `vm.example.com` | |
| username | `deploy` | must be in the `docker` group |
| ref | `main` | branch, tag or commit |
| port | blank | blank keeps `settings.env`, else 8010 |
| app_dir | `/opt/outbound` | |
| run_checks | ✓ | runs the whole CI suite first |

The workflow then:

1. runs CI;
2. uploads the commit to `releases/<sha>`;
3. writes `doppler.env`;
4. runs [`deploy/remote-deploy.sh`](../deploy/remote-deploy.sh) on the VM. The script builds the image, points `current` at the new release, starts `migrate` and then `api` and `worker`, and waits up to a minute for `/api/health`.

**The same commit twice is skipped.** If `current` already points at this commit, `/api/health` answers and the worker runs, the script says so and stops without a restart. The secret files are still rewritten, but the running containers keep their old values, so after changing a secret in Doppler run the workflow with **force** (`-f force=true`) to restart on the same commit.

If anything fails, the script prints the last logs, switches back to the previous release and restarts it, and the workflow fails. **If the failed release ran a migration, that restart itself fails**, because the previous release's `migrate` runs its own `db upgrade` against a database already at the newer revision and refuses it; `api` and `worker` wait for `migrate` to succeed, so the site stays down until a forward fix is deployed ([R-01](../tech-debt-and-risks.md#r-01--p0--operations-a-rollback-after-a-migration-leaves-the-app-down), reproduced 2026-10-21, still present in `deploy/remote-deploy.sh::rollback` as of this commit). See [release and rollback](release-and-rollback.md#rolling-back) for the manual workaround. A deploy restarts the app for a few seconds. **Deploy when no run is in progress.**

**Rolling back:** run the workflow again with the older commit or tag as `ref`. Its image is usually still on the VM, so it starts quickly. The same R-01 caveat applies if a migration ran since that commit.

## 3. Day to day on the VM

```bash
cd /opt/outbound/current
export RELEASE=$(basename "$(readlink /opt/outbound/current)")
alias oc='docker compose -p outbound -f deploy/compose.yml'

oc ps                                   # what is running
oc logs -f worker                       # follow the worker (JSON lines)
oc logs --since 1h api | grep '"level": "error"'
oc restart worker
oc run --rm --no-deps api outbound status        # any CLI command, with the real secrets
oc run --rm --no-deps api outbound report cost --days 7
```

Moving the data from a laptop's SQLite file is not automatic. Start on the empty Supabase database (the first deploy sets it up), then re-add targets. If the legacy workbook is needed, copy it to the VM and run `oc run --rm --no-deps -v "$PWD/book.xlsx:/tmp/book.xlsx:ro" api outbound import-legacy-xlsx /tmp/book.xlsx`.

## 4. When something is wrong

| Symptom | Cause and fix |
|---|---|
| `doppler.env is missing` | The workflow writes it; check the `DOPPLER_TOKEN` secret. |
| `Doppler Error: … token` in the logs | The token is wrong or revoked. Make a new service token and update the secret. |
| `migrate` exits with `password authentication failed` | The password in `POSTGRES_URL` is wrong, still `[YOUR-PASSWORD]`, or not URL-encoded (1.2). |
| `migrate` exits with `Network is unreachable` | `POSTGRES_URL` is the direct connection (IPv6). Use the session pooler URL (1.2). |
| `max clients reached` in the logs | Too many connections for the Supabase plan. Lower `DATABASE_POOL_SIZE` in Doppler. |
| The worker restarts every few seconds, logging `not configured: …` | A vendor key named in the message is missing in Doppler. |
| The login page loads but signing in fails with a cookie error | The site is not on https, or the proxy does not forward to the app. |
| Every login is throttled together | The proxy does not send `X-Forwarded-For`. |
| `port is already allocated` | Another app uses `OUTBOUND_PORT`. Choose another (1.1) and update the proxy. |
| `Refusing to start: connected as postgres, …` (`tenant_isolation_unsafe` in the logs) | `POSTGRES_URL` still points at the owner. Set it to the `outbound_app` URL (section 1.2a). |
| `Refusing to start: row-level security is off on …` | The migrations have not run, or ran as the wrong role. Run `migrate` (it runs on every deploy) and check `POSTGRES_MIGRATE_URL`. |
| `Refusing to start: the anon role can read or write tables` | Supabase's Data API roles still hold grants. Run the `REVOKE` statements in section 1.2. |
| `migrate` fails with `permission denied for schema public` | `migrate` connected as `outbound_app`. Its `POSTGRES_URL` (or `POSTGRES_MIGRATE_URL`) must be the owner. |

The compose file's `env_file` treats `$` as a variable. That does not matter for `doppler.env`, which holds only the token, but an Argon2 hash pasted into an env file for a local test must be in single quotes.

## 5. Testing locally first

Two levels, the quick one first.

### 5.1 The app against either database

No Docker: the app runs as in development, and one line in `.env` picks the database.

```bash
DATABASE_BACKEND=sqlite        # or postgres
SQLITE_PATH=outbound.db
POSTGRES_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

```bash
uv run outbound db upgrade && uv run outbound seed   # once per database
uv run outbound serve                                  # http://127.0.0.1:8000
uv run outbound worker                                 # in a second terminal
```

An explicit `DATABASE_URL`, or `--database-url`, overrides the switch. While switched to `postgres` you are working on the production data, so prefer a second Supabase project for testing. Switching back to `sqlite` leaves both databases as they were.

### 5.2 Rehearse the whole deploy in Docker

[`deploy/local-test.sh`](../deploy/local-test.sh) runs the VM's own deploy script on your machine. It uses the same image, the same `doppler run` start-up, the same health check and the same rollback. Two things are different:

| On the VM | In the rehearsal ([`deploy/compose.local.yml`](../deploy/compose.local.yml)) |
|---|---|
| Supabase | a local Postgres 16 container (`db`), kept between runs |
| the VM's nginx or Caddy | Caddy with its own certificate on <https://localhost:8443> (`proxy`) |
| Doppler config `prd` | Doppler config `dev`: the same keys, with `POSTGRES_URL=postgresql://outbound_app:outbound@db:5432/outbound`, `POSTGRES_PLATFORM_URL=postgresql://outbound_platform:outbound@db:5432/outbound` and `POSTGRES_MIGRATE_URL=postgresql://outbound:outbound@db:5432/outbound` (the local database creates both logins on first start; after upgrading an older rehearsal, run `deploy/local-test.sh reset` once) |
| `/opt/outbound` | `.deploy-local/` in the repo (git-ignored) |

**Once:**

1. Docker Desktop is running.
2. In Doppler, `outbound/dev` holds the same keys as `prd`, with `POSTGRES_URL` as in the table. Without `SMTP_HOST`, invitation and reset links are printed in the `api` container's log.
3. Create a read-only service token for `outbound/dev` and save it:
   ```bash
   mkdir -p .deploy-local && (umask 077 && echo 'DOPPLER_TOKEN=dp.st.dev...' > .deploy-local/doppler.env)
   ```

**Each time:**

```bash
deploy/local-test.sh up       # copies the working tree (uncommitted changes too, never .env) as a new release
deploy/local-test.sh logs     # follow migrate, api, worker, db and proxy
deploy/local-test.sh down     # stop; the local database is kept
deploy/local-test.sh reset    # stop and delete the local database
```

Open <https://localhost:8443>, accept the certificate warning once, and sign in with the operator password. A good run prints `==> healthy on 127.0.0.1:8010` and `==> deployed local-… (previous: …)`. Check that:

- `docker compose -p outbound ps -a` shows `migrate` exited with code 0, and `api` healthy, `worker`, `db` and `proxy` up;
- the worker logs `service_started` with `role` `worker`, not `not configured: …`;
- signing in at <https://localhost:8443> works, and the `api` logs show `login_succeeded`. Port 8010 is published on the loopback only, as on the VM, where nothing outside can reach it.

The first `up` builds everything (a few minutes); after that a redeploy takes about 20 seconds. To see a rollback, deploy once, break the `migrate` command in the newest `.deploy-local/releases/<release>/deploy/compose.yml`, and run that release's `deploy/remote-deploy.sh` with `OUTBOUND_HOME=$PWD/.deploy-local OUTBOUND_COMPOSE_EXTRA=deploy/compose.local.yml`. The script reports the failure, goes back to the previous release and checks that it is healthy.

**Careful:** the `dev` config holds the real vendor, LLM and mailbox keys. A run started in the rehearsal makes real paid calls and saves real drafts. Remove keys from `dev`, or do not start runs, if you only want to check the deploy itself.

