---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-11-19 (25cc02f)
applies_to: Phase 6
---

# Runner and worker

**Code:** `outbound/runner/` (`runner.py`, `guards.py`, `tick.py`), `outbound/worker.py`, `outbound/cli/serve.py::worker`, `outbound/db/repositories/audit.py::RunRepository`, `outbound/db/platform.py::SchedulerQueries` · **Layer:** runner (and the worker entry point) · **Tests:** `tests/db/test_runner.py`, `tests/db/test_pipeline_e2e.py`, `tests/db/test_robustness.py`, `tests/db/test_scheduler.py`, `tests/test_worker.py`

## Purpose

The runner is the plain-Python loop that moves leads through the stages, for one workspace, one run at a time. For each due lead it:

1. checks the guards;
2. calls the stage with no transaction open;
3. writes the stage's answer in one short transaction.

A lead that fails is recorded as failed, and the run carries on. As of Phase 6a the **worker** is no longer a single-workspace poller: it is one process that serves *every* workspace, deciding fairly which workspace gets attention next, assembling a fresh pipeline per piece of work, and recovering a run abandoned by a worker that died — replacing the earlier cron-triggered `outbound tick`. Together with the runner, it replaces a queue broker ([ADR 0002](../adr/0002-the-table-is-the-queue.md)) and now a cron schedule too ([ADR 0025](../adr/0025-tenant-bound-foreign-keys-and-multi-workspace-worker.md)).

## Responsibilities

- Select due leads per stage, in priority order.
- Apply the guards (suppression, policy, budget) the same way for every stage.
- Run the stage inside `call_scope(run, company)`.
- Write the result: field updates, child rows and the transition, all with `row_version`, or undo an outside effect.
- Turn failures into `failed` (with back-off) or a deferral.
- Honour cancellation between leads and between stages.
- Record the run's counts and cost.
- **Worker:** plan which workspace gets attention next (queued runs before ticks, least-recently-served first, never a workspace already busy), claim and execute queued runs, give every active workspace a periodic tick, and recover any run whose worker went silent.
- **Tick:** retry due failures, run the jobs, then a pipeline pass — skipping the pipeline pass entirely when nothing is waiting and the caller says so (the worker's own timer does).

**Not its job:**

- what a stage does ([stage LLDs](../README.md#low-level-design));
- the rules behind the guards ([safety model](../hld/safety-model.md));
- building the stages (`pipeline.assemble`, [configuration and bootstrap](configuration-and-bootstrap.md)).

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `outbound/runner/runner.py::Runner` | class | `run_pipeline(limit=50, only=None, run_id=None) → RunReport`; `retry_failed(limit=50) → int` |
| `outbound/runner/runner.py::Outcome` | enum | `advanced`, `held`, `failed`, `suppressed`, `deferred`, `skipped` (per lead, counted per stage) |
| `outbound/runner/runner.py::RunReport` | dataclass | `run_id`, `status`, `counts` (stage → outcome → n), `cost_micro_usd` |
| `outbound/runner/guards.py::Guards` | class | `check(uow, company, stage) → Refusal \| None` |
| `outbound/runner/guards.py::Refusal`, `RefusalKind` | — | `suppressed`, `hold`, `budget` |
| `outbound/runner/tick.py::Tick` | class | `run(limit=50, skip_idle=False) → TickReport` |
| `outbound/runner/tick.py::Job` | protocol | `name`, `run() → dict[str, int]` (`CatchAllPoller`, `SentSync`, `InboxSync`) |
| `outbound/worker.py::Worker` | class | `plan() → list[Job]`; `recover_stale() → list[str]`; `execute(job) → bool`; `run_periodic()`; `run_once() → bool`; `run_forever(poll_seconds=2.0, stop=…)` |
| `outbound/worker.py::Task`, `Job` | enum, dataclass | `Task.RUN`/`Task.TICK`; `Job(workspace_id, task)` — the unit the worker plans and executes |
| `outbound/stages/base.py::Stage`, `StageResult`, `StageContext`, `StageFailure`, `Reader` | — | The contract between the runner and a stage |

**The stage contract.** A `Stage` declares:

- `name`;
- `input_status`;
- `guard_policy`: re-check the country policy before it runs;
- `spends`: subject to the budget guard;
- `handle(ctx) → StageResult`.

A `StageResult` carries:

- `to_status`;
- `reason`;
- `hold_reason`;
- `company_updates`;
- `next_action_at`;
- `write(uow)` for child rows;
- `undo()` for an outside effect.

## How it works

### A run

`run_pipeline` either starts a new run (`RunRepository.start`, status `running`), or marks a queued one `running`. It binds `run_id` and `workspace_id` to the log context and logs `run_started`. Then, for each stage in order (optionally only some):

1. `_run_stage` lists up to `limit` due leads in the stage's input status (`CompanyRepository.due`). The list is made when the stage starts, so leads advanced by an earlier stage in the same run are included.
2. Each lead goes through `_process`.
3. After each stage, and before each lead, the run's status is re-read; if it is `cancelled`, the run stops.

With `lead_concurrency` above one, step 2 works that many leads side by side (`_run_stage`), except for a stage that says `parallel = False` (delivery). With `lead_flow` (the worker), and no `only`, the stages up to the first one-at-a-time stage are not visited one by one: `_run_flow` lists every due lead at the stage its status waits for, furthest along first, and one task carries each lead through stage after stage while each step advances it. The remaining stages (delivery) then run as passes of their own. Each step is still one `_process` call, so its transactions, events and counts are the same; a lead is counted only at the stages it reached.

At the end, `RunRepository.finish` stores the status, counts, `finished_at` and cost (the sum of the run's ledger rows), and the runner logs `run_finished`. An exception outside the per-lead handling finishes the run as `failed` and re-raises.

### One lead (`_process`)

```mermaid
sequenceDiagram
    autonumber
    participant R as Runner
    participant DB as Database
    participant G as Guards
    participant S as Stage
    R->>DB: tx: load lead (scoped)
    alt status changed since the list was made
        R-->>R: skipped
    end
    R->>G: check(uow, lead, stage)
    G-->>R: refusal? (suppressed / hold / budget)
    alt refusal
        R->>DB: tx: suppressed / held (withdraw approved email) / failed or deferred
    else go
        R->>DB: admin tx: load workspace
        R->>S: handle(context) in call_scope(run, company) — no tx
        S-->>R: StageResult
        R->>DB: tx: update_fields(expected_version) → write(uow) → transition(expected_version) → commit
    end
    Note over R: ConcurrencyConflict → undo, skipped · lead deleted → skipped · other error → undo, failed or deferred
```

An archived lead ([ADR 0049](../adr/0049-archived-leads-are-hidden-not-moved.md)) is never picked (`due`, `any_due`, `due_held`, `waiting_for_credits` leave it out), is skipped if it was archived after the list was made, and keeps its state if archived while a stage works on it: the version check refuses the write (the saved draft is undone), and no failure is recorded.

### Guards (`Guards.check`), in order

| # | Guard | Applies to | Refusal | What the runner does |
|---|---|---|---|---|
| 1 | Domain on the suppression list | every stage | `suppressed` | → `suppressed` (final) |
| 2 | Country policy not ALLOW (`policy_decision_for(stage=…)`) | stages with `guard_policy`: contacts, email, copy, deliver | `hold` with the decision's hold reason, or `needs_operator` | → `held`. If the lead is `approved`, its `generated` and `approved` messages are cancelled first |
| 3 | Company spend ≥ per-prospect ceiling | stages with `spends`: research, email, copy | `budget` | → `failed` for a stage that can fail a lead (all three can) |

A refusal on a stage that cannot fail a lead is deferred instead.

### Failure handling

| Error during `handle` or the write | Outcome |
|---|---|
| `ConcurrencyConflict` (the operator or another run changed the lead) | `undo()`; **skipped**: tried again next run |
| `NotFound`, and the lead no longer exists (deleted mid-run) | Logged as `lead_gone_during_run`; skipped |
| The lead could not even be loaded | Logged as `lead_unreadable`; skipped |
| Anything else | `undo()`; logged as `stage_failed` with the error (≤ 300 characters), a WARNING for the stage's own reason (`StageFailure`), an ERROR with a traceback for anything else. If the lead's status has moved meanwhile: skipped. Otherwise a stage in `STAGE_INPUT_STATUS` (research, gate, contacts, email, copy) → **failed**; deliver → **deferred** |

- **Failed:** `failed_stage`, `last_error` and `failure_kind` are set, `attempts` is incremented, and `next_action_at` is `now + 15 min × 2^attempts` (15 min, 30, 1 h, 2 h, 4 h; a day at most) for a broken step (`StageFailure.kind = error`, the default), `now + 24 h` when the stage said `no_person` or `no_email` (`outcome_delay`), or the growing vendor wait below when no vendor could answer (`vendor_wait`, no attempt counted).
- **Deferred:** the status is unchanged, `next_action_at = now + 1 h`, and a `deferred` event is written only when the reason differs from the last one, so an hourly retry does not fill the timeline.
- **Undo errors** are logged (`undo_failed`) and do not hide the original error.

### Retries

A broken step is retried by the engine on its own, waiting 15 minutes, 30, 1 hour, 2 and 4 (doubling, a day at most) between its five tries; nobody has to press Retry, and it is not looked at again in between.

**Tries never pass the limit** (`CompanyRepository.transition`, R-58): a failure adds one, capped at what its kind allows; leaving `failed` to try again keeps the count, but at most one below the limit, so a person's retry after the last automatic one is exactly one more try; any other move (the lead moving on past the stage) sets it to 0, so tries count one stage's failures. Migration 0038 brought existing rows into line and set leads already stopped by a vendor limit due with no tries counted.

`retry_failed(limit)` moves due `failed` leads with fewer attempts than their kind allows (`domain/outcomes.py::tries_allowed`: 5 for a broken step, 3 for `no_person` and `no_email`) back to their failed stage's input status (`retry_status_for`).

A lead that failed because no vendor could answer (`VendorUnavailable`), or because a vendor's own plan, credit or pay-as-you-go limit is reached or the platform's monthly cap for that vendor is (`providers/errors.py::VendorLimitReached`, raised by the shared HTTP client on 402 or an out-of-quota 429, by the adapters that read an out-of-credit answer, and by the meter for `budget.py::PLATFORM_CAP`; `runner.py::vendor_fault` also looks at what an error was raised from), is not counted against its tries and stays in the *working* bucket, never "needs a decision" (R-58). A per-prospect budget stop is still a counted failure. It waits two hours, then four, eight, sixteen and a day at most, for as long as no vendor answers. The count comes from the lead's own `status_changed` events carrying `vendor_wait` in the last two days (`EventRepository.vendor_waits_since`), so no column is needed; see [the email stage](stage-email.md). When the error carries a reset time (`VendorLimitReached.resets_at`, found by `runner.py::vendor_reset` through the same chain), the wait is cut to reach it (never below `MIN_VENDOR_WAIT`, five minutes), so a limit that lifts in an hour is not waited on for a day; chat answers say when the lead tries again and, for the platform cap, the day it lifts.

`retry_failed` is called by every workspace's own tick, which the worker now runs for every active workspace on a timer ([below](#the-worker-one-process-every-workspace)) — so retries happen in production by default, closing what was once a gap ([R-02](../tech-debt-and-risks.md#r-02--pipeline-scheduled-work-never-runs-in-production-b7--closed-2026-10-23), now closed). `outbound retry` still calls it by hand. The operator's **Retry** on the lead page (`LeadService.retry`) ignores both the limit and the back-off.

### The tick

`Tick.run(limit, skip_idle=False)`:

1. `retry_failed`.
2. If there are jobs, start a `sync` run and run each job inside `call_scope(run_id)`. One failing job is logged as `job_failed` and does not stop the others. Finish the sync run.
3. `run_pipeline(limit)` — unless `skip_idle` is set and no lead is waiting, in which case no pipeline run starts at all, so a quiet workspace's Runs screen does not fill up with empty runs. The worker's own timer always passes `skip_idle=True`; a direct `tick` from the CLI does not.

Before it calls `Tick.run`, the worker's tick job asks `services/autodiscovery.py::AutoDiscovery` whether the active campaign is due a search for new companies. `state()` weighs everything in one place and returns a `DiscoveryState` whose `reason` is `None` when a search is due, else why not (`off`, `engine_stopped`, `idle`, `no_campaign`, `no_credits`, `run_in_progress`, `recent_run`, `review_full`, `backlog`, `not_yet`), which `GET /api/runs/auto-discovery` and the Runs page show; `queue_due()` queues one ordinary discovery run (`RunRequest(mode=discovery, discover=10, automatic=True)`) when it is `None`, and the next planning pass claims it like any queued run. The rule, in this order: the workspace setting `auto_discovery` is not false; the workspace has an *active* campaign that has an ideal customer (`icp_description` or `icp_brief`); the engine may run and one lead's research (4 AI credits) is left (`metering.quota.quota_in`); no requested pipeline run is queued or running; no discovery run a person started (mode `discovery` or `mixed`, not `automatic`, any campaign) was created, started or finished within `AFTER_PERSON_HOURS` (6) (`recent_run`; `next_search` is then that time plus the gap); fewer than `auto_discovery_review_limit` (default 50) emails are `generated` (waiting in Review); the campaign's last discovery run, manual or automatic, however it ended, is older than `interval_for(auto_discovery_per_day)` (24 h divided by 1 to 6, default 4 so 6 h); fewer than `BACKLOG` (10) of its leads wait before the email step (`CompanyRepository.count_in`). A failure is logged as `auto_discovery_failed` and the tick still runs. When the reason is `review_full` the worker also tells the workspace's people (see below).

**Jobs in a tick.** `pipeline.assemble` adds the `AutoApprover` (`services/autoapprove.py`, name `auto_approve`) after the resume, resolver and mailbox jobs. With the workspace setting `auto_approve_cold` on it walks `ReviewService.queue()` and approves, through `ReviewService.approve` with the actor `auto`, every email whose lead's fit score is 75 or lower; it leaves an email whose lead is hot (above 75), has no score, or whose `QueueItem.skips` is not empty, and counts `ReviewError` or `ConcurrencyConflict` as left. The deliver stage then saves the approved email as a mailbox draft on the same tick's pipeline pass, re-checking every safety gate as for any approval.

**Notifying people.** The worker holds an optional `ActivityNotifier` (`services/activity_notices.py`). After a run it started for a person it calls `after_run(by_person=True)`; after the engine's own tick it calls `after_tick`; after a run that raised, `run_failed`. It reads the run's leads (`RunService.leads`) and writes notifications for every active member of the workspace: `drafts_ready` (leads that reached `copy_ready`, and how many are hot), `hot_lead` (once per lead), `needs_attention` (held or failed), `run_finished` (person-started runs only), `auto_approved` (from the job's `approved` count), and `discovery_paused` (at most daily). `NotificationRepository.upsert_unread` updates an unread line of the same kind and workspace instead of adding one. Every call goes through `Worker._notify`, which logs `notify_failed` and carries on: a broken bell never fails a run or a tick. `ActivityNotifier.prune` (a periodic job) deletes notifications older than 90 days. The workspace's slug and name come from `worker.workspace_names`, because only the worker may read platform tables.

**An idle workspace** (decision 105, [ADR 0063](../adr/0063-last-use-is-stamped-on-the-request-path.md)): `AutoDiscovery.state` returns `idle`, after `off` and `engine_stopped`, when `workspaces.last_used_at` is `IDLE_DAYS` (6) old (`autodiscovery.py::is_idle`). The stamp is written by `api/last_used.py::note_use` from `api/deps.py::tenant` and `api/mcp/access.py::Access.open`, at most hourly. Hand-started runs and leads already in the pipeline carry on; searches resume at the next tick after a person returns.

**A stopped engine** (`workspaces.engine_stop`, set by `services/engine.py::EngineService` or `AdminService.set_engine`): the worker's tick job runs `Tick.upkeep()` only, the mailbox jobs in `tick.py::UPKEEP` (`sent_sync`, `inbox_sync`, `mailbox_health`), logs `tick_upkeep_only`, and does not ask for discovery; the light due check (`Worker._pipeline_if_due`) moves nothing; `AutoDiscovery.state` answers `engine_stopped`. A queued run, which only a person or the API starts while stopped, runs as usual.

Everything is driven by status and `next_action_at`, so a tick that fires early repeats nothing.

### The worker: one process, every workspace

```mermaid
flowchart TB
    subgraph plan["plan(): once per poll"]
        direction LR
        K{"platform kill switch?"} -->|on| Z["no jobs"]
        K -->|off| Q["queued runs (platform read)"] --> J1["Job(ws, RUN)"]
        K --> A["active workspaces due a tick"] --> J2["Job(ws, TICK): skip any<br/>workspace already planned or busy;<br/>a late tick replaces its RUN"]
        K --> C["active workspaces not checked<br/>for check_every (2 min)"] --> J3["Job(ws, PIPELINE): light check"]
        J1 --> Sort["sort: least-recently-served first"]
        J2 --> Sort
        J3 --> Sort
    end
    Sort --> Pool["ThreadPoolExecutor<br/>(WORKER_THREADS, default 6)"]
    Pool -->|RUN| Claim["claim_next (FOR UPDATE SKIP LOCKED),<br/>then execute_run"]
    Pool -->|TICK| TickRun["Tick.run(limit, skip_idle=True)"]
    Pool -->|PIPELINE| Due["any_due? then run_pipeline(limit)"]
    Claim -->|exception| Fail["runs.finish(FAILED, counts)"]
    Loop["every ~60s"] --> Stale["recover_stale(): fail runs idle<br/>past stale_after (30 min)"]
    Loop --> Beat["heartbeat(): worker_status"]
```

- **Planning (`Worker.plan`)** reads two cheap, cross-workspace facts through the **platform** unit of work ([tenancy and isolation](tenancy-and-isolation.md)) — which workspaces have a queued run, and which active workspaces are due a tick (`tick_every`, default 15 minutes) — and nothing else; it never reads a workspace's own rows. A platform-wide kill switch (`PlatformSettingsRow.kill_runs`) short-circuits planning to nothing for anyone. At most one job per workspace is planned per pass, a run always outranks a tick for the same workspace, and a workspace already executing a job is skipped (`self._busy`). Jobs are sorted so the workspace that has waited longest is served first — simple least-recently-served fairness, not a priority queue.
- **Executing a job** (`Worker.execute` → `_execute`) runs in a fresh `contextvars.Context`, so one job's logging/request-scoped state cannot leak into the next. A `RUN` job claims the next queued run in that workspace's own unit of work (`uow.runs.claim_next`, `FOR UPDATE SKIP LOCKED` — safe with several workers on Postgres, a no-op on SQLite, which ignores `SKIP LOCKED`) and, if one was claimed, assembles a fresh `Pipeline` for that workspace and calls `execute_run`. A `TICK` job calls that workspace's `Tick.run(limit=tick_limit, skip_idle=True)` directly, with no run claimed first — a tick running into a `RunInProgress` for that workspace is logged as `tick_skipped`, not an error.
- **Stale-run recovery (`Worker.recover_stale`)**, run about every 60 seconds in `run_forever`, asks the platform unit of work which workspaces have a run whose heartbeat has gone quiet past `stale_after` (30 minutes), then fails each such run (`uow.runs.fail_stale`) in that workspace's own unit of work — closing what was once an open gap for a worker killed mid-run ([R-05](../tech-debt-and-risks.md#r-05--runs-a-stopped-worker-leaves-its-run-running-runs-can-overlap-b2-b3--closed-2026-10-23), now closed by this mechanism).
- **A fresh pipeline per job**, not one built once at process start, because the runner keeps per-run state and a long-lived worker now serves many workspaces, each needing its own metered providers scoped to its own workspace id.
- **Periodic (platform-wide) jobs** (`run_periodic`, e.g. usage notices) run once per `tick_every` interval, independent of any one workspace's own tick; one failing job is logged (`periodic_failed`) and does not stop the others.
- **Errors are contained** at every level: one job's exception is logged (`run_failed`/`tick_failed`/`pipeline_failed`) and reported to staff (`StaffAlerts`) and finishes that run as `FAILED` without affecting any other workspace's jobs; a database hiccup inside the loop itself is logged as `worker_error` and the loop continues.
- **Still no SIGTERM handler.** A stop or deploy kills the process after Docker's grace period; any run in flight is picked up by the *next* worker's `recover_stale` once its heartbeat goes stale, rather than being lost forever — this is the mechanism that replaced the earlier "no stale-run recovery" gap, not a graceful-shutdown path, so the run still briefly shows as `running` until the next recovery pass.
- **The light check (`Task.PIPELINE`)** runs every `due_check_every` (default 2 minutes, `--check-minutes`) for each active workspace that has no job planned: one query (`CompanyRepository.any_due`), and the pipeline only if a lead is due. A pass that moved leads (`_continue`: advanced, held, failed or suppressed) clears the workspace's last check, so the next poll looks again at once; a pass that moved nothing waits for the interval, so a lead that cannot go on is not retried in a loop. The 15-minute tick keeps its own timer, and a tick more than two intervals late goes before its workspace's queued run.
- **Leads in parallel.** `Runner(lead_concurrency, lead_flow)`: a stage's due leads run in a bounded thread pool, each in a copy of the context; with `lead_flow`, one task carries a lead through every stage that takes it before it takes the next (`_run_flow`, furthest-along leads first). `DeliverStage.parallel = False`. The worker CLI sets both from `WORKER_LEAD_CONCURRENCY`; `assemble` defaults to one lead, stage by stage, so tests and `outbound run` stay deterministic. Searches inside a lead's research run together (`stages/together.py`).
- **Status.** Every minute `run_forever` calls `heartbeat()`: it logs `worker_status` (`threads`, `busy`, `queued`, `oldest_queued_seconds`, `overdue_ticks`) and writes the same to the `platform_settings` row `id = 'worker'` (`PlatformSettingsRepository.beat_worker`), which the admin Overview's Worker card reads (alive when the row is under three minutes old).
- **`outbound worker`** takes `--threads` (default `WORKER_THREADS`, 6), `--lead-concurrency` (`WORKER_LEAD_CONCURRENCY`, 4), `--check-minutes` (2), `--tick-minutes` (default 15), `--stale-minutes` (default 30), `--tick-limit` (default 50); there is no `--workspace` flag any more — the worker always serves every active workspace, which also makes the earlier risk of the API and worker binding to different single workspaces moot ([R-22](../tech-debt-and-risks.md#r-22--configuration-the-api-and-the-worker-can-bind-to-different-workspaces--closed-2026-10-23), now closed).

### Run statuses

| Created by | Starts as | Moves to |
|---|---|---|
| API (`RunService.queue`) | `queued` | `running` (worker), `cancelled` (operator) |
| CLI `run`, `tick` | `running` | `succeeded`, `failed`, `cancelled` |
| Tick jobs | `running` (kind `sync`) | `succeeded`, or `failed` if any job failed |
| Worker, stale (no heartbeat past `stale_after`) | `running` | `failed` (`Worker.recover_stale`), with a `run_stale_failed` log line |

**Counts while running.** After each lead's step the runner makes one short write (`RunRepository.set_progress`) of the counts so far, keeping `phase`.

**A discovery run's phase and heartbeat.** `pipeline.py::execute_run` runs discovery before `run_pipeline`. While it looks, `Discoverer` calls `RunRepository.set_phase` between sources (`looking`) and screening batches (`screening`); `set_phase` merges `{"phase": …}` into the run's `counts` and touches `heartbeat_at`, so `recover_stale` does not fail a discovery that takes longer than `stale_after`. Before `run_pipeline` the phase becomes `researching`. `finish` replaces `counts`, so the key is gone once the run ends; `RunView.phase` (and `RunOut.phase`, `domain.enums.RunPhase`) is set only while the run is `running`. No migration: `counts` is JSON. If a person cancels the run during discovery, `execute_run` does not call `run_pipeline` (whose `mark_running` would leave a cancelled run alone but then work the leads); it `finish`es the run `cancelled` with the discovery counts.

`finish` keeps a status that is already final, so a run cancelled while running stays `cancelled`. Run transitions use `RUN.allows`, not `check`, and write no events ([R-15](../tech-debt-and-risks.md#r-15--p2--correctness-runs-and-three-tables-bypass-the-usual-guards)).

## Invariants

- A stage never holds a transaction open.
- Every lead write checks `row_version`.
- One lead's failure never stops the run.
- A lead in `held` or `failed`, or with a future `next_action_at`, is not picked.
- Suppression is checked before every stage.

## Transactions and concurrency

Per lead: a read and guard transaction, an admin read, then one write transaction.

**Two runs at once for the same workspace** (a CLI `run`, a worker-claimed run, a tick) are still not structurally prevented, though the worker's own planning (at most one job per workspace per pass, and a busy workspace skipped) makes it rare in production:

- Optimistic locking stops a double write: the second run's write conflicts and is skipped.
- Both runs may still pay for the same vendor call before either has cached it.

`claim_next` is safe with several workers on Postgres, but not on SQLite, which ignores `SKIP LOCKED`. Two *different* workspaces' jobs run concurrently on separate threads with no shared locking at all, by design — their rows are isolated by row-level security ([tenancy and isolation](tenancy-and-isolation.md)), so nothing about one workspace's run can affect another's.

## Configuration

`--threads` (6), `--lead-concurrency` (4), `--check-minutes` (2), `--tick-minutes` (15), `--stale-minutes` (30), `--tick-limit` (50) on `outbound worker`; `--limit` on `run`, `tick` and `retry` (50). `WORKER_THREADS`, `WORKER_LEAD_CONCURRENCY` and `WORKER_DATABASE_POOL_SIZE` (8) set the worker's capacity; check the connection budget before raising them ([capacity](../operations/capacity-and-limits.md)). The per-lead delays (15 min doubling to a day for a broken step, 1 h for a deferral, 24 h for an outcome, 2 h doubling to a day while no vendor answers) and the tries (5 for a broken step, 3 for an outcome) are constructor defaults of `Runner`, not settings.

## Observability

`notify_failed` (the bell could not be written; the run or tick is unaffected), `auto_approved` and `auto_approve_left` (cold drafts approved, or one left for a person), `auto_discovery_queued` and `auto_discovery_skipped` (DEBUG, with the reason, including `recent_run`), `run_started`, `run_finished`, `stage_done`, `guard_refused`, `stage_failed`, `lead_gone_during_run`, `lead_unreadable`, `undo_failed`, `job_failed`, `tick_skipped`, `pipeline_skipped`, `pipeline_failed`, `run_claimed`, `run_failed`, `tick_failed`, `worker_status`, `run_stale_failed`, `periodic_failed`, `worker_error`. Context (`run_id`, `workspace_id`, `company_id`, `stage`) is bound once and rides on every line. See [observability](../operations/observability.md).

## Tests

| File | Proves |
|---|---|
| `tests/db/test_runner.py` | Every stage in one run; events for every move; priority and limit; `only`; child rows written with the move; holds with a wake time; scheduled leads left alone; failures and illegal results; deferral recorded once; operator edits win; back-off growth and attempt limit; suppression, policy and budget guards; withdrawal on hold; undo of a saved draft; an unreadable lead |
| `tests/db/test_pipeline_e2e.py` | Targets to drafts with fake vendors, and a rerun at zero vendor cost |
| `tests/db/test_robustness.py` | Every paid path metered; misconfiguration errors |
| `tests/db/test_scheduler.py` | `SchedulerQueries` returns correctly filtered ids, scoped and unaffected by any one workspace's own data |
| `tests/db/test_runner_parallel.py`, `tests/db/test_runner_flow.py` | Leads in parallel give the outcomes of one at a time, each ledger row has its own lead, delivery stays one at a time, a cancelled run stops submitting; a lead goes from new to a draft in one pass and stops where it is held or failed |
| `tests/db/test_worker_due_check.py` | The light check plans only when a lead is due; progress is followed at once, no progress waits; a late tick goes before a queued run; `status` and `heartbeat` |
| `tests/stages/test_together.py` | Calls made together keep their order and scope; a failure waits for the others; a vendor error can be tolerated, a budget stop never |
| `tests/test_worker.py` | `plan()` fairness and busy/kill-switch exclusion; `recover_stale`; a job's exception does not affect another workspace's job; `tick_skipped` on `RunInProgress` |

## Known limitations

- Two runs for the *same* workspace can still race if started from different entry points (CLI and worker, say) at the same moment; optimistic locking stops a double write, but the duplicate vendor spend before either write is not prevented.
- The budget is read once per process ([R-10](../tech-debt-and-risks.md#r-10--p1--budget-a-running-worker-does-not-see-budget-changes-b4)) — now once per *worker process*, which serves every workspace, raising the cost of restarting the worker to pick up a budget change.
- The worker's health is not checked ([R-06](../tech-debt-and-risks.md#r-06--p1--operations-health-checks-do-not-see-a-broken-worker-or-database)) — a process alive but stuck in a loop (e.g. `recover_stale` itself failing) would not be caught by a liveness probe alone.

## Planned

- Phase 4 adds follow-up and reply jobs to the tick: [phase-4-close-the-loop.md](../../phases/phase-4-close-the-loop.md) (the opt-out/bounce half of this, [inbox and opt-outs](inbox-and-opt-outs.md), landed in Phase 4a).

## How to refresh this page

```bash
grep -n "def \|timedelta\|max_attempts" outbound/runner/runner.py
sed -n '/def check/,/return None/p' outbound/runner/guards.py
grep -n "def " outbound/worker.py outbound/runner/tick.py
uv run pytest tests/db/test_runner.py -q
```
