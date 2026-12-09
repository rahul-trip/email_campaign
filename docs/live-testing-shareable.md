# Live testing on production, cheaply

A playbook for testing a deployed web product the way a real user uses it, watching the server logs alongside, fixing what you find and shipping it. It works for any project, with an AI coding agent doing most of the work, and keeps token spend low.

Replace everything in `<angle brackets>` with your own values.

## Before the first run: fill this in

| Item | Your value |
|---|---|
| Site address | `<https://app.example.com>` |
| Health check | `<command or URL that says the service is up>` |
| Running version | `<command that prints the deployed commit>` |
| Server logs | `<command that prints the last N minutes>` |
| Deploy | `<command or pipeline>` |
| Targeted tests | `<command that runs only the tests a change affects>` |
| Test account | `<an account that is safe to use, and how to reset it>` |
| Things that cost money or reach people | `<emails, payments, paid API calls, publishing>` |

Put this table in your project's instruction file (for example `CLAUDE.md`), so the agent never has to rediscover it.

## Ground rules

- **A person signs in themselves.** No script or agent types, reads, logs or stores a password. Keep the session in a browser profile outside the repository, because it holds cookies.
- **Agree what is allowed before starting.** By default, nothing outward or irreversible: no sending, publishing, buying, deleting, connecting accounts or changing keys. Say which paid actions are allowed, and their limit.
- **No personal or secret data leaves the machine:** not into external services, tests, commits or logs.
- **Confirm hard-to-reverse actions** (deleting an account or data) with the owner, naming the exact target.
- **Clean up:** stop every browser, server and watcher you started, by its own process ID.

## The loop

1. **Confirm what you are testing.** The deployment succeeded, the health check answers and the running version is the commit you mean.
2. **Take a log baseline,** so anything new stands out.
3. **Walk the real flows,** starting from a new account if onboarding matters.
4. **Check the logs** for the same window.
5. **Record findings,** one sentence each: where, what you saw, what you expected, and the evidence.
6. **Fix them as one batch,** with focused tests.
7. **Ship once:** merge, deploy, check health and logs.
8. **Verify each fix on the live site.** A result counts only if it happened *after* the deploy, so compare timestamps.

### What to look for

- Counts that disagree between pages.
- Buttons that are enabled when they cannot work, and overlays that block clicks.
- Raw error codes, vendor names or internal terms shown to users.
- Typed input lost after going back or reloading.
- Zeros or empty states shown while data is still loading.
- Long waits with no sign of progress and no way to skip. Time every slow step.
- Results that look plausible but are wrong (the wrong company, person, price or file). Check a few against the source.
- Background and scheduled jobs: that they actually ran.

## Use the right model for each job

Match the model to how much judgement the job needs. The examples are Claude models; use the equivalent tiers elsewhere.

| Job | Model tier | Effort | Example |
|---|---|---|---|
| Run an exact script or test command, poll, download, look something up | Small | Default | Haiku |
| Explore flows, diagnose, fix bugs, build features | Mid | Low | Sonnet |
| A problem the mid tier has clearly failed at, or a high-stakes design decision | Large | Only when the owner asks | Opus |

- Raise effort only when low clearly will not hold quality, and say why.
- A one-command check is cheaper done directly than by starting an agent.
- Start an agent only for independent work. Never have two agents do the same job.
- Give the agent the evidence you already have (log lines, file names, commands), so it does not rediscover them.
- End every agent prompt with "report in under 15 lines". Do not read its full transcript.
- Do not swap a running agent to another model.

## Save tokens

Most of the cost is reading things: logs, pages, screenshots, code and transcripts.

- **Summarise logs on the way in.** Never stream or paste raw logs. Take one-shot summaries at a few chosen points.
- **Read page text, not screenshots.** Save screenshots for people, and pass their file paths around.
- **Search code with an index** (for example CodeGraph or a language server) when it answers in fewer tokens than text search and file reads.
- **Run only the affected tests,** locally and in CI. Run the full suite on a schedule or on demand. Check that CI really is selecting: a widely imported file can pull in most of the suite.
- **Run long commands in the background** and be notified when they finish. Do not poll. Chain the steps: wait for CI, merge, deploy, health check, log summary.
- **Print only what you need:** cut long output, filter at the source.
- **Batch fixes** into one or two pull requests and one deploy.
- **Run the browser headless** unless a person wants to watch.
- **Save state, then compact** at a natural break, such as after a verified deploy, so the next session does not re-derive it.

## Two helpers worth having

### A log summary

This assumes one JSON object per log line with `level`, `event` and optionally `status`, `path` and `duration_ms`. Change the field names to match yours.

```python
# live_logs.py: <log command> | python3 live_logs.py
import collections, json, sys

problems, slow = collections.Counter(), []
for line in sys.stdin:
    try:
        d = json.loads(line)
        level = str(d.get("level", "")).lower()
        status, ms = int(d.get("status") or 0), float(d.get("duration_ms") or 0)
    except (ValueError, TypeError, AttributeError):
        continue
    if level in ("warning", "error", "critical") or status >= 400:
        problems[(level, d.get("event"), status or "", d.get("path", ""))] += 1
    if ms > 3000:
        slow.append((int(ms), d.get("path") or d.get("event")))

for key, count in problems.most_common(15):
    print(count, *key)
print("slow >3s:", sorted(slow, reverse=True)[:5])
```

An empty result can also mean the field names do not match, so check once against a line you know is an error.

### A browser session that stays signed in

Uses Playwright. The person signs in once in the window; later runs reuse the profile.

```js
// open.mjs: HEADED=1 node open.mjs https://app.example.com
// The first run must be headed, so the person can sign in.
import { chromium } from "@playwright/test";
import { homedir } from "node:os";

const headless = process.env.HEADED !== "1";
const ctx = await chromium.launchPersistentContext(`${homedir()}/.live-test-profile`, { headless });
const page = ctx.pages()[0] ?? (await ctx.newPage());
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("response", (r) => r.status() >= 400 && errors.push(`${r.status()} ${new URL(r.url()).pathname}`));
await page.goto(process.argv[2]);
if (!headless) await page.waitForEvent("close", { timeout: 600_000 }).catch(() => {});
else {
  await page.waitForTimeout(3000);
  console.log((await page.locator("body").innerText()).slice(0, 1500));
  console.log(errors.slice(0, 10));
}
await ctx.close();
```

## A prompt to start a run

> Live-test `<site>` following this playbook. Test these flows: `<list>`. Allowed: `<actions and spending limit>`. Not allowed: `<actions>`. I will sign in myself. Watch the server logs for the same window. Report findings in order of importance before fixing anything, and keep token use low.
