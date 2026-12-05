# Proposal: where Outbound should run

Date: 2026-12-04. Status: proposal for the owner to approve. Nothing was changed. The only checks made were read-only, on the VM and the database: the VM's zone from its metadata server, `docker ps` and `docker stats`, the database size, and ten `SELECT 1` statements.

## 0. Facts measured today

| Fact | Value | Source |
|---|---|---|
| VM zone | **`us-central1-f`** (Council Bluffs, Iowa), `e2-standard-2`, 2 vCPU, 8 GB | VM metadata server; ipinfo for 136.71.142.213 |
| Database | Supabase free tier, **us-east-1** (N. Virginia), session pooler | memory `deployed-vm.md` |
| VM to database round trip | **31.9 ms** (average of 10 × `SELECT 1` on one open connection) | measured today |
| Database size | **77 MB** (largest tables: `events` about 13.9k rows, `runs` about 13.3k, `provider_calls` about 9.5k) | `pg_database_size`, `pg_stat_user_tables` |
| What else is on the VM | **forecast_meta**, 9 containers: caddy (owns ports 80 and 443), dashboard, api, Postgres plus its backup, quantra daemon, Dagster, code, MLflow. Together they use about 1.7 GB. Outbound uses about 375 MB (api 185 MB, worker 172 MB, tunnel 18 MB) | `docker stats` |
| Cached static file from India | about 70 ms (Cloudflare Chennai) | owner |
| One API call from India | about 470 ms | owner |
| API calls a page makes after the bundle | about 2, one after the other | owner |

forecast_meta is a separate application on the same machine. This proposal does **not** move it. Outbound would go to a VM of its own, as R-45 already proposed. The Iowa VM stays where it is for forecast_meta. Taking Outbound off it frees about 375 MB and the CPU of its builds.

## 1. Where the 470 ms goes

A request from India goes from the browser to the Cloudflare edge in Chennai. Cloudflare's network carries it to the colo that holds the tunnel connection (near Iowa), then through `cloudflared` to the API on the VM. The API then makes several database round trips to us-east-1, one after the other.

| Hop | Estimate | How it was estimated |
|---|---|---|
| Browser to Chennai edge, request and response (last mile, TLS already open) | **about 70 ms** | The owner's cached static file takes about 70 ms. This part stays the same wherever the server is |
| Chennai edge to the tunnel colo near Iowa and back (Cloudflare backbone, then the tunnel's HTTP/2 to the VM) | **about 220–250 ms** | R-45 measured `GET /api/auth/me` with no cookie (no database work) at 290–370 ms from India, so about 220–300 ms is spent between the edge and the VM. Google gives 255–276 ms from asia-south1 to the US west coast ([GCP performance dashboard use cases](https://docs.cloud.google.com/network-intelligence-center/docs/performance-dashboard/concepts/use-cases-performance-across-geographies)) |
| Server: about 5 database round trips × 32 ms, plus about 10 ms of Python | **about 150–180 ms** | R-45: each unit of work is a `pool_pre_ping` check, then `BEGIN`, `set_config`, the query and `COMMIT`. A tenant GET now runs about two units of work (the sign-in and workspace check are folded into one, plus the route's own). `pool_pre_ping=True` is still set in `outbound/db/session.py::make_engine` |
| **Total** | **about 450–500 ms** | Agrees with the 470 ms measured |

What this means:

- For a user in India, about **half the time is the ocean** between India and the US.
- About **a third is the database being 32 ms away** from the VM, paid about five times per request.
- The last-mile 70 ms is a floor that no server move removes.
- For a user in the UK or the EU, the ocean costs less (London to Iowa is about 100 ms). The database's share is the same 150–180 ms, so their calls take about **285–290 ms** today.

## 2. Options

Model used below. One API call costs:

> last mile + 2 × (edge to origin, one way) + (database round trips × database RTT) + about 10 ms of compute.

Assumptions:

- About 5 database round trips per request.
- About 1.5 ms between a GCP VM and the AWS-hosted Supabase in the same metro: Frankfurt with Frankfurt, Mumbai with Mumbai, Ashburn with N. Virginia.
- Last mile: India 70 ms, UK/EU 15 ms.
- Edge-to-origin round trips come from public city-pair data:
  - Mumbai to London about 125 ms and Mumbai to Frankfurt about 126–148 ms ([calpaterson.com/latency](https://calpaterson.com/latency.html), using WonderNetwork data; [economize eu-central-1 to ap-south-1](https://www.economize.cloud/resources/aws/latency/eu-central-1-vs-ap-south-1/)).
  - The US to Europe about 90–110 ms ([gcping example output](https://pkg.go.dev/github.com/GoogleCloudPlatform/gcping), [geekflare](https://geekflare.com/cloud/google-cloud-latency/)).
  - Also see [WonderNetwork pings](https://wondernetwork.com/pings).

These are estimates to within about ±20%. The runbook measures before and after.

| Option | India (one call / page of 2) | UK | EU (e.g. Paris, Amsterdam) | Extra cost a month |
|---|---|---|---|---|
| Today: Iowa VM, us-east-1 DB | 480 / 960 ms | 285 / 570 | 290 / 580 | 0 |
| (a) Mumbai VM + Supabase ap-south-1 | **115 / 230** | 160 / 320 | 170 / 340 | about +$35 |
| (b) Mumbai VM, DB stays in us-east-1 | **about 1,090 / 2,180** | 1,130 | 1,140 | about +$35 |
| (c1) Stay in Iowa, cut database round trips in code (5 to about 2–3) | 400 / 800 | 210 / 420 | 215 / 430 | 0 (engineering time) |
| (c2) VM to `us-east4` (Ashburn), next to the current DB | 300 / 600 | 110 / 220 | 125 / 250 | about +$35 |
| (d) Frankfurt VM + Supabase eu-central-1 | 230 / 460 | **50 / 100** | **45 / 90** | about +$38 |
| (d′) London VM + Supabase eu-west-2 | 215 / 430 | **35 / 70** | 50 / 100 | about +$38 |

### (a) Mumbai: `asia-south1` and Supabase `ap-south-1`

- **For:**
  - The best result for India and for the owner: about 4× faster.
  - Worst case for anyone is about 170 ms.
  - GCP's e2-medium is about $29.38 a month there ([gcloud-compute.com e2-medium](https://gcloud-compute.com/e2-medium.html)).
- **Against:**
  - The paying sellers are in the UK and EU, and they get only about 1.8× faster.
  - Personal data about UK/EU prospects and EU job seekers would sit in India, which has no EU adequacy decision. That means relying on Supabase's SCCs, and it is a harder answer to give an EU seller's DPO.
  - Supabase has had capacity freezes in ap-south-1, when new projects could not be created or restored ([status incident](https://status.supabase.com/incidents/5hq69pvqdzmm)). Check the [status page](https://status.supabase.com) on the day.
  - India to Europe routes go through Red Sea cables, and mean latency rose about 30% when they were cut in Sept 2025 ([calpaterson.com](https://calpaterson.com/latency.html)). That hits UK/EU users of a Mumbai server.
- **Risk:** low technically, since it uses the same procedure as the move on 2026-11-17.

### (b) Mumbai VM, database still in us-east-1: rejected

The database round trip becomes about 190–200 ms, from Mumbai to N. Virginia. At 5 round trips that is about 1 s of server time per call. This is **2–4× worse than today for everyone**: India about 1.1 s per call and 2.2 s per page. The worker also slows: each unit of work goes from about 160 ms to about 1 s. This is the R-45 mistake again (the Singapore database with a US VM cost 213 ms per statement).

### (c) Stay in the US and cut round trips

- **c1, in code:**
  - Drop `pool_pre_ping`, which saves one round trip per checkout. It is safe only after measuring the pooler's idle timeout; `pool_recycle=300` already exists.
  - Put each request's read in one unit of work.
  - Saving: about 60–90 ms per call. Cost: $0. Risk: stale-connection errors if the idle timeout is wrong.
  - India stays around 400 ms, because the ocean dominates.
- **c2, move the VM to `us-east4`** next to the current database:
  - Server time drops to about 20 ms.
  - UK/EU about 110–125 ms per call, India about 300 ms.
  - Easiest move: no database migration, only a VM and the tunnel.
  - India is still the slowest of all options except (b).
- **Edge caching of GETs:**
  - Not worth it for tenant data. Every `/api/*` response is `no-store` (`outbound/api/app.py`, `secure_headers`) and depends on the session cookie and `X-Workspace-Id`. Caching at Cloudflare would need a cache key per user and workspace, and one mistake leaks a workspace's data to another tenant.
  - The only safe candidates are public and already cached: hashed `/assets` (cached for a year), and the public proof page assets (`outbound/api/proof_html.py`).
- **Keep-alive and connection reuse:**
  - Already in place. The browser keeps HTTP/2 and TLS open to the nearby edge.
  - `cloudflared` keeps long-lived HTTP/2 connections to Cloudflare, so the origin has no per-request handshake.
  - The API keeps a pool of database connections.
  - Nothing to gain here.
- **Fewer requests per page:**
  - Make a page's 2 calls run in parallel, or add a bootstrap call that returns the session and the page's data together.
  - This saves one full round trip per page: about 480 ms today from India, about 230 ms after (d).
  - It helps in every region and is a good follow-up whatever is chosen, but it is a web3 change and outside this move.

### (d) Europe as the compromise: Frankfurt (`europe-west3` and Supabase `eu-central-1`)

- **For:**
  - UK and EU users get about **6× faster calls** (about 45–50 ms).
  - India gets **2× faster** (480 to about 230 ms per call).
  - It is the minimum for the paying segment.
  - Data about EU and UK people stays in the EU. Supabase itself advises Frankfurt, Ireland or Paris for EU residency ([Supabase regions](https://supabase.com/docs/guides/platform/regions)).
  - The worker's vendors are spread out (US model hosts, French Icypeas, Microsoft and Google mailboxes). Each call from Europe changes by about ±90 ms, which is noise next to model calls that take seconds.
- **Against:**
  - India is about 115 ms per call worse than with (a).
  - e2-medium is about $31.51 a month ([gcloud-compute.com](https://gcloud-compute.com/e2-medium.html)).
  - eu-central-1 had a capacity freeze on project creation in 2024 ([status incident](https://status.supabase.com/incidents/sgv32x4cpgd8)).
- **London (d′)** is about 15 ms better for India and the UK and about 5–10 ms worse for continental EU. It is the same price. The UK has EU adequacy until 27 Dec 2031 ([Freeths](https://www.freeths.co.uk/insights-events/legal-articles/2026/european-commission-renews-uk-adequacy-decisions-until-27-december-2031/), [The Register](https://www.theregister.com/2025/12/22/eu_uk_data_adequacy/)). However, Supabase points EU-residency customers to EU regions, not London. Pick London only if most sellers are British.

### (e) Several regions: out of scope

Several regions would need one of two things:

- **Read replicas or a database per region.** Supabase read replicas are paid-only, and the engine writes on almost every request: sessions, `events`, `row_version` checks.
- **Workspaces pinned to regions.** That breaks the platform role's reads across workspaces, the single worker scheduler (ADR 0037), the directory shared between workspaces (6g) and the admin console.

The API also has to be one process, because MCP sessions live in its memory (ADR 0039). One region near the users brings each call under about 250 ms for everyone. Several regions would save at most about 150 ms for one group of users, and would cost a second VM, a paid database and a consistency design.

## 3. Platform specifics

### Supabase

- **Region moves:** Supabase cannot change a project's region. A move means:
  1. a new project;
  2. create the logins for `outbound_app` and `outbound_platform` (migration 0009 creates the roles without logins);
  3. `outbound db upgrade` (schema only, **no `seed`**, or seed rows clash with the restore);
  4. `pg_dump --data-only --schema=public --exclude-table=alembic_version` from the old project into the new one with `psql`.

  This is the procedure used on 2026-11-17 (R-45). `pg_dump`/`psql` come from a `postgres:17` container on the VM; first check that its major version is at least the new project's `select version()`.
- **Downtime for our size:** 77 MB. The run on 2026-11-17 needed about 3 minutes with `api` and `worker` stopped. COPY streams the data, so even across the Atlantic (about 100 ms RTT) the dump and restore take about 2–5 minutes. With a pre-built image and checks, the user-visible downtime is about **15–20 minutes**. Book a **45-minute window**.
- **Pooler clients:**
  - On the free plan's Nano compute: **200 pooler clients, a default pool size of 15, and 60 direct connections** ([Compute and Disk](https://supabase.com/docs/guides/platform/compute-add-ons), [pooling and limits](https://supabase.com/docs/guides/database/connecting-to-postgres/pooling-and-limits)).
  - In session mode the effective limit falls back to the pool size of 15 per user and database ([discussion 22305](https://github.com/orgs/supabase/discussions/22305)). `outbound_app` (api 5 + worker 8) and `outbound_platform` each get their own 15.
  - The same as today. Change nothing, and count `pg_stat_activity` after the move (deployment.md §1.2).
- **Free plan limits** (same in every region, from [Supabase pricing](https://supabase.com/pricing) and [project pausing](https://supabase.com/docs/guides/platform/free-project-pausing)):
  - **500 MB per project.** We use 77 MB.
  - **2 active free projects per organisation.** Paused projects do not count.
  - **Paused after 1 week of inactivity.** The live worker keeps the new project active.
  - **No backups** (R-07), so the runbook takes its own dump.
- **Before creating the project:** the account already holds the us-east-1 project (live) and the old Singapore one. If Singapore is still *active* rather than paused, the free plan has no room for a third. Pause it first. It has been the rollback only for the November move, and the owner must agree.
- **The old us-east-1 project** becomes the rollback. It will pause by itself after a week without traffic, and can be restored from the dashboard. Do not delete it for at least 2 weeks.

### GCP VM

- **New VM:**
  - `e2-medium` (2 vCPU shared, 4 GB), Ubuntu, a 30 GB balanced disk and a static external IPv4 for the deploy workflow's SSH.
  - 2 GB (`e2-small`) is too small to build the image on the VM, because `uv sync` and the web build run side by side.
- **Cost:** about $31.51 a month in europe-west3 or europe-west2 (about $29.38 in asia-south1) + about $3.65 for the IPv4 + about $3 for the disk, so about **+$38 a month**. E2 gets no sustained-use discount. A 1-year commitment cuts the VM part by about 37%. The Iowa VM's cost is unchanged, since forecast_meta still needs it.
- **Deploy workflow:**
  - The deploy workflow takes the host as an input (`-f host=<new IP> -f username=<user>`).
  - **Add** the new host's keys to the GitHub `production` secret `SSH_KNOWN_HOSTS`.
  - Put the public half of `DEPLOY_SSH_KEY` (`gcp_key2.pub`) on the new VM (deployment.md §1.1).
  - `DOPPLER_TOKEN`, `DOPPLER_MIGRATE_TOKEN` and `CLOUDFLARE_TUNNEL_TOKEN` are reused unchanged.
- **Cloudflare Tunnel:**
  - Nothing to change in Cloudflare. The same token on the new VM makes it a connector of the same tunnel, and `reachout.thehumanfriend.com` keeps its CNAME.
  - **Trap: two connectors on one tunnel are replicas, and Cloudflare can send traffic to both** ([deploy replicas](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/deploy-replicas/), [tunnel availability](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/)). The old `outbound-tunnel-1` must be **stopped before** the new VM's deploy starts its tunnel, or some users reach the old stack on the old database.
- **Doppler:**
  - In `outbound/prd`, change `POSTGRES_URL` (`outbound_app`) and `POSTGRES_PLATFORM_URL` (`outbound_platform`) to the new project's session-pooler URLs (`aws-0-<new region>.pooler.supabase.com:5432`, user `<role>.<new ref>`, `?sslmode=require`).
  - In `outbound/prd_migrate`, change `POSTGRES_URL` (the owner).
  - Keep the old values written down for the rollback.
  - `APP_BASE_URL` does not change, so the OAuth issuer, invitation links and MCP URLs stay valid.

## 4. Recommendation

**Move Outbound to Frankfurt: a new `europe-west3` VM and a new Supabase `eu-central-1` project, on the free tier. Leave forecast_meta on the Iowa VM.**

Why (d) rather than (a):

- The sellers who pay are in the UK and EU, and so are some job seekers. Frankfurt gives them about 6× faster calls and an "EU-hosted" answer for their data-protection questions.
- India still gets a 2× gain: a page goes from about 960 ms to about 460 ms.
- If the owner weights the India experience above everything, choose (a) Mumbai. The runbook is the same with `asia-south1` and `ap-south-1`, and the estimates are in §2.

| User in | Today, per call | After (Frankfurt), per call | Page with 2 calls, today and after |
|---|---|---|---|
| India | about 470–480 ms | **about 230 ms** | about 960 to about 460 ms |
| UK | about 285 ms | **about 50 ms** | about 570 to about 100 ms |
| EU | about 290 ms | **about 45 ms** | about 580 to about 90 ms |

- **Cost:** about +$38 a month (new VM, IP and disk). Supabase stays $0. The Iowa VM is unchanged.
- **Follow-ups that are not part of this move:**
  1. Run a page's 2 API calls in parallel, or fold them into one. This saves one round trip per page in every region and about 230 ms for India after the move.
  2. Backups (R-07): the free tier still has none.
  3. Update R-45, `deployment.md`, `platform-supabase.md` and the `deployed-vm` memory with the new host and region.

## 5. Migration runbook

Roles: **O** = owner (approves and changes Supabase, Doppler, GCP and GitHub secrets). **A** = whoever runs the commands.

### Before the window (no downtime, any day)

1. **O:** Approve this proposal and choose the region: Frankfurt, or Mumbai with (a).
2. **O:** Check [status.supabase.com](https://status.supabase.com) for capacity notices in the region. In the second Supabase account, make sure the old Singapore project `cajvxjdmyofmpjqojfvr` is paused, so a free slot exists.
3. **O:** Create the Supabase project in **eu-central-1**:
   - Store a strong database password (in the root `.env`, as was done with `POSTGRES_URL2`).
   - Turn the **Data API off**.
   - In the SQL editor: `CREATE ROLE outbound_app LOGIN NOBYPASSRLS PASSWORD '…'; CREATE ROLE outbound_platform LOGIN NOBYPASSRLS PASSWORD '…';` with no `VALID UNTIL` (deployment.md §1.2a). If 0009 then complains that a role exists, the alternative is to let 0009 create the roles and `ALTER ROLE … LOGIN PASSWORD` afterwards, as on 2026-11-17.
4. **O:** Create the GCP VM:
   - `europe-west3` (any zone), `e2-medium`, Ubuntu LTS, a 30 GB balanced disk, a static IPv4, firewall tcp:22 only (the tunnel needs no inbound ports).
   - Install Docker and create the deploy user (deployment.md §1.1).
   - Add `gcp_key2.pub`.
   - **Append** `ssh-keyscan <new IP>` to the `SSH_KNOWN_HOSTS` secret.
5. **A:** Measure the target. On the new VM, run `docker run --rm postgres:17 psql "<new owner URL>" -c '\timing' -c 'select 1' -c 'select 1'`. Expect under 3 ms per statement. If it is over 10 ms, stop and recheck the region.
6. **A:** Create the schema on the new project from the **old** VM, using the live image (no seed): `docker run --rm -e DATABASE_BACKEND=postgres -e POSTGRES_URL='<new owner URL>' outbound:<current sha> outbound db upgrade`. Then check `db current` = the live revision.
7. **A (optional, saves about 10 minutes of downtime):** Warm the Docker build cache on the new VM. Copy `/opt/outbound/releases/<current sha>` from the old VM and run `RELEASE=<sha> docker compose -p outbound -f deploy/compose.yml build api`. Do **not** `up` it.
8. **O:** Tell users the window (30–45 minutes). Pick a time when no run is in progress (R-05). For India and the EU together, about 08:00–09:00 UTC works.

### In the window

9. **A:** Check that no one else is deploying (`gh run list --workflow deploy.yml`) and that no run is `running`.
10. **A, on the old VM:** Stop the stack in this order, and keep the containers:
    ```
    docker stop outbound-worker-1 outbound-api-1 outbound-tunnel-1
    ```
    The site now shows Cloudflare's tunnel error. **Downtime starts.**
11. **A, backup:** Dump the old database to a file on the old VM: `pg_dump --format=custom` of the owner URL into `/opt/outbound/backups/pre-move-<date>.dump`, mode 600. This file is the backup the free tier does not give us. It holds personal data, so delete it after the 2-week rollback period.
12. **A, copy:**
    ```
    pg_dump --data-only --schema=public --exclude-table=public.alembic_version '<old owner URL>' | psql -v ON_ERROR_STOP=1 '<new owner URL>'
    ```
    Run it in the `postgres:17` container on the old VM. It takes about 2–5 minutes.
13. **A, verify the data:** Compare `select count(*)` for every table in `public` between old and new, by script over `pg_stat_user_tables` names with exact counts. Every count must match. Then run the self-check against the new URLs: `isolation_problems` prints `ok` for both roles (deployment.md §1.2a).
14. **O, Doppler:**
    - Set `prd.POSTGRES_URL` and `prd.POSTGRES_PLATFORM_URL` to the new pooler URLs.
    - Set `prd_migrate.POSTGRES_URL` to the new owner URL.
    - Save the old three values.
15. **A, deploy:**
    ```
    gh workflow run deploy.yml -f host=<new IP> -f username=<user> -f ref=<current sha> -f run_checks=false
    gh run watch
    ```
    Deploy the **same sha** that is live, so the move changes only one thing. `migrate` runs `db upgrade` (no-op) and `seed` (idempotent), then `api`, `worker` and the tunnel start. **Downtime ends** when the health gate passes.
16. **A, check** (release-and-rollback.md, "Checking a release"):
    - `migrate` exited 0.
    - The worker logged `service_started`.
    - `db current` shows the expected revision.
    - Sign in and see real leads in `quantra-energy-2`.
    - The Runs page shows nothing stuck.
    - `pg_stat_activity` shows clients under 15 per role.
    - Cloudflare Zero Trust lists **one** connector for the tunnel (the new one).
17. **A, measure:** From India, the UK and the EU (a phone, or a VPN exit), run `curl -w '%{time_starttransfer}\n'` against `/api/health` and against one signed-in GET. Record before and after in R-45. Expected per call: about 230 ms from India, about 50 ms from the UK and EU.

### Go or no-go (the first hour)

18. If 15–17 fail and cannot be fixed within 30 minutes, **roll back**. Each new write lands only in the new database, so after the first hour a rollback loses real work. Then roll forward instead.

### Rollback

1. On the new VM, stop `outbound-tunnel-1`, `outbound-api-1` and `outbound-worker-1`.
2. In Doppler, restore the three old URLs.
3. On the old VM, run `docker start outbound-api-1 outbound-worker-1 outbound-tunnel-1`. Doppler is read again at start, so they get the old URLs. Run `curl http://127.0.0.1:8010/api/health`.
4. The old us-east-1 database is as it was at step 10. Anything written on the new project in between is lost unless it is copied back by hand, which is why the decision window is short.

### After

- Keep the old stack's containers stopped (not removed), the old us-east-1 project, and the dump for **2 weeks**. Then, with the owner's yes:
  - remove the `outbound-*` containers and `/opt/outbound` from the Iowa VM (forecast_meta is untouched);
  - delete the us-east-1 and Singapore projects;
  - delete the dump.
- Update `docs/technical/operations/deployment.md` (region, new host), `platform-supabase.md`, R-45 (closed, with the measurements), PROGRESS-6, and the `deployed-vm` memory (new host, user, zone, project ref and deploy command).

## Sources

- Supabase:
  - [Compute and Disk (pooler limits per size)](https://supabase.com/docs/guides/platform/compute-add-ons)
  - [Pooling and limits](https://supabase.com/docs/guides/database/connecting-to-postgres/pooling-and-limits)
  - [Supavisor FAQ](https://supabase.com/docs/guides/troubleshooting/supavisor-faq-YyP5tI)
  - [Max clients discussion 22305](https://github.com/orgs/supabase/discussions/22305)
  - [Pricing](https://supabase.com/pricing)
  - [Free project pausing](https://supabase.com/docs/guides/platform/free-project-pausing)
  - [Billing FAQ](https://supabase.com/docs/guides/platform/billing-faq)
  - [Regions](https://supabase.com/docs/guides/platform/regions)
  - [Capacity incident, ap-south-1](https://status.supabase.com/incidents/5hq69pvqdzmm)
  - [Capacity incident, us-east-1 and eu-central-1](https://status.supabase.com/incidents/sgv32x4cpgd8)
- GCP:
  - [e2-medium prices by region](https://gcloud-compute.com/e2-medium.html)
  - [e2-standard-2 prices](https://www.economize.cloud/resources/gcp/pricing/compute-engine/e2-standard-2/)
  - [Performance across geographies](https://docs.cloud.google.com/network-intelligence-center/docs/performance-dashboard/concepts/use-cases-performance-across-geographies)
  - [gcping](https://pkg.go.dev/github.com/GoogleCloudPlatform/gcping)
- Latency:
  - [calpaterson.com/latency](https://calpaterson.com/latency.html)
  - [WonderNetwork pings](https://wondernetwork.com/pings)
  - [economize eu-central-1 to ap-south-1](https://www.economize.cloud/resources/aws/latency/eu-central-1-vs-ap-south-1/)
  - [geekflare GCP latency](https://geekflare.com/cloud/google-cloud-latency/)
- Cloudflare:
  - [Deploy cloudflared replicas](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/deploy-replicas/)
  - [Tunnel availability](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/)
  - [Highly available tunnels (blog)](https://blog.cloudflare.com/highly-available-and-highly-scalable-cloudflare-tunnels)
- UK adequacy:
  - [Freeths](https://www.freeths.co.uk/insights-events/legal-articles/2026/european-commission-renews-uk-adequacy-decisions-until-27-december-2031/)
  - [The Register](https://www.theregister.com/2025/12/22/eu_uk_data_adequacy/)
- Repository: R-45 in `docs/technical/tech-debt-and-risks.md`, ADR 0017, `docs/technical/operations/deployment.md`, `release-and-rollback.md`, `outbound/db/session.py::make_engine`, `outbound/api/app.py` (`secure_headers`).
