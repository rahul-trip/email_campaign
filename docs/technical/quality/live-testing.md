---
type: how-to
status: active
owner: "@rahul-trip"
last_verified: 2026-12-08 (b02193bc)
---

# Live testing on production

How to repeat a live run: reset a real account, onboard it from scratch on the production site, run a search, walk the main flows, read the backend logs alongside, and ship the fixes. This was done on 2026-12-08 and found 9 UI bugs and a 4-minute onboarding step that the test suite could not see.

It is written for the owner and for a Claude session (or its agents) doing the run. The [token-saving rules](#saving-tokens) apply throughout.

## Ground rules

- **The person signs in themselves.** No script types, reads, logs or stores a password. Scripts use a persistent Chrome profile that keeps the session (`web4/scripts/live-browser.mjs`).
- **Nothing outward without the owner's OK:** do not connect a mailbox, approve or send a note, publish the proof page, buy or grant credits, or change vendor keys. A normal search is allowed (it spends the workspace's AI credits).
- **No personal data leaves the machine:** do not put the person's email, name or résumé into an external service, a test, a commit or a log.
- Deleting an account is hard to reverse: confirm the address with the owner first.
- Stop scripts and browsers by PID, never `pkill`.

## 1. Before you start

1. Production is on the commit you mean to test: `gh run list --workflow deploy.yml -L1` shows `success`, and the health check answers:
   ```bash
   ssh -i ~/.ssh/gcp_key2 jijianoagency@136.71.142.213 'curl -s 127.0.0.1:8010/api/health'
   ```
2. Take a log baseline (see [Read the logs cheaply](#read-the-logs-cheaply)). The run starts from a clean slate, so whatever shows up later is new.
3. Decide the scenario: which kind of workspace (Job Search or Sales), which person, and which sources (résumé, website, GitHub, LinkedIn).
4. A free plan has 60 AI credits. A step 4 preview used 24, and the full search after it used the other 36 within a minute. If you want to run more than one search, have staff grant credits first (the owner decides).

## 2. Reset the account

1. Delete the person and their solo workspace with the ready-made script. Run it once without `--yes` to see the plan, then again with `--yes`:
   ```bash
   ssh -i ~/.ssh/gcp_key2 jijianoagency@136.71.142.213 \
     "docker exec -it outbound-api-1 doppler run --fallback /doppler/api.json -- \
      python -m scripts.delete_user <their email> --by <staff email> [--yes]"
   ```
   With `--yes` it asks for the address again. Runbook: [delete a person](../operations/runbooks/delete-a-person.md).
2. Invite them again from the admin console: **Customers → Invite** (staff profile). The invitation email holds the link.
3. The person opens the link, chooses their password, and pastes the workspace URL back. From here on, scripts use their profile (`LIVE_PROFILE=person`), never the staff one: staff see a different app.

## 3. Onboard from scratch

Drive the real flow. A Haiku or Sonnet-low agent can run it with `web4/scripts/live-browser.mjs` (see [Agents and models](#agents-and-models)). Check at each step:

| Step | What to check |
|---|---|
| 1 Résumé | The upload is accepted; the profile drafts from the sources; every field matches the résumé; nothing is invented |
| 2 Target roles | The roles and places are kept; going back to step 1 and forward again keeps what was typed (drafts) |
| 3 Proof & tone | Every proof point is true and traceable to a source; "Everything here is true" gates Continue; the preview note reads naturally |
| 4 Preview matches | The live phases move (looking, checking fit, researching); **Skip for now** is the highlighted button while it runs; companies and a sample note appear; time it (it was 4m19s on 2026-12-08, before PR #179) |
| 5 Mailbox | Asked only when a note is approved; don't connect one without the owner |

Then walk the main pages read-only: Today, To approve, Companies and one company page (the Journey), Needs you, Jobs, Searches, Settings → Your profile. Look for counts that disagree, overlays that block clicks, buttons that are on when they can't work, and wording that doesn't match what is shown.

## 4. Read the logs cheaply

Use one-shot summaries, never a live tail. `scripts/live_logs.py` groups warnings, errors, 4xx/5xx by route and slow requests into a few lines:

```bash
ssh -i ~/.ssh/gcp_key2 jijianoagency@136.71.142.213 \
  'docker logs --since 30m outbound-api-1 2>&1; docker logs --since 30m outbound-worker-1 2>&1' \
  | python3 scripts/live_logs.py
```

Run it at three points: before you start, after the onboarding steps, and after the search. Set `--since` to the window you are checking.

To see **where a slow step's time goes**, filter a run's own events instead of reading the logs:

```bash
ssh ... 'docker logs --since 60m outbound-worker-1 2>&1' | python3 -c '
import sys, json
for l in sys.stdin:
    try: d = json.loads(l)
    except ValueError: continue
    if d.get("event") in ("run_claimed","discovery_done","stage_done","stage_failed","run_finished","provider_call"):
        print(d["timestamp"][11:19], d["event"], d.get("stage",""), d.get("provider",""), d.get("latency_ms",""), str(d.get("reason",""))[:60])
' | tail -80
```

What the events tell you:
- The gaps between `run_claimed`, `discovery_done` and each `stage_done` give the time per phase.
- `stage_done ... reason: written in N attempt(s)` counts the note's rewrites.
- `vendor_key_skipped` and `vendor_failed_trying_next` show failing keys being set aside.

Expected and harmless:
- A slow `/api/setup/profile-draft` (a model call over the sources).
- `stage_failed kind=no_person` (no suitable person at that company; the app asks the person to add one).

## 5. Fix and ship

1. Write each finding as a sentence with the page, what was seen and what was expected, and a screenshot path if there is one.
2. Hand all of them to **one** Sonnet-low agent in a worktree, as a single batch, with the exact files or log evidence you already have. Its job: fix, add focused tests, run only the targeted tests, commit and push. It opens no PR and deploys nothing.
3. Open the PR. CI runs only the targeted tests. When it is green, merge, then deploy as usual:
   ```bash
   gh workflow run deploy.yml -f host=136.71.142.213 -f username=jijianoagency -f ref=main -f run_checks=false
   ```
4. Verify: health, a log summary over the five minutes after the restart, and a short headless script that checks each fix on the live site, read-only.
5. Remove the finished worktrees and branches.

## Saving tokens

Most of a live run's cost is in reading things: logs, pages, screenshots, agent transcripts. These habits kept the 2026-12-08 run cheap:

- **No live log monitors.** A tail that streams into the conversation costs tokens every minute, whether or not anything happens. Run `scripts/live_logs.py` at a few chosen points instead; a clean window prints two lines.
- **Filter on the server side of the pipe.** Pipe `docker logs` through a summariser or a `python3 -c` filter that prints only the events you need, cut to about 60 characters each. Never read raw logs.
- **Read page text, not screenshots.** `text(page, 800)` costs a fraction of an image. Take screenshots only for a person to look at, and pass their paths around, not the images.
- **Haiku for exact scripted work** (running tests, a scripted browser pass, polling, lookups). **Sonnet at low effort** for everything else, including the fix batch. Medium only with a stated reason; never Opus or high effort unless the owner asks.
- **One agent per job, with the evidence attached.** Give the agent the log lines and file names you already found, so it doesn't rediscover them. Never have two agents do the same work, and don't spawn an agent for a one-command check.
- **Ask for short reports.** End agent prompts with "report in under 15 lines". Never read an agent's transcript file; wait for its report.
- **Targeted tests only:** `uv run python -m scripts.affected_tests --run`, plus only the Playwright specs for the pages touched, with `--workers=1`. CI does the same; the full suite runs nightly, with the `full-tests` label, or on demand.
- **Run in the background and get notified when it ends.** Long commands (CI, deploys, tests) use `run_in_background`, and you are notified when they finish. Don't poll and don't sleep-loop. Chain the steps in one command, e.g. wait for CI, then merge, deploy, check health and summarise the logs.
- **Ship once.** Batch the fixes from one run into one or two PRs and one deploy.
- **Headless by default.** Run headed only when the owner wants to watch.
- **Compact at a natural break**, for example after a deploy is verified, with the state saved in memory so the next window resumes without re-deriving it.

## Agents and models

| Job | Model | Notes |
|---|---|---|
| Drive onboarding and the flows on the live site | Sonnet, low effort | Read-only except the steps above. Report under 15 lines, with screenshot paths |
| Run a scripted check, or tests from an exact command | Haiku | Reports evidence only, edits nothing |
| Fix batch | Sonnet, low effort, in a worktree | Gets the findings and evidence. Targeted tests only, pushes a branch, no PR |
| Logs, PRs, deploy, verification | the main session | Done directly: each is one command |

## Files

- `scripts/live_logs.py`: the log summary.
- `web4/scripts/live-browser.mjs`: `open`, `go`, `text` and `shot` for live scripts. Profiles are in `~/.outbound-live/` (outside the repo, because they hold session cookies).
- `scripts/delete_user.py`: resets an account.
