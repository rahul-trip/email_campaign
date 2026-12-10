# web4: the dual-mode redesign

One app for both kinds of workspace ([ADR 0051](../docs/technical/adr/0051-web4-one-app-for-both-kinds-of-workspace.md)).
A `seller` workspace is **Customer Search**, a `job_seeker` workspace is **Job Search**; the kind is fixed when
the workspace is made, so the mode is too. Most screens are shared; the two modes differ by words
(`src/mode/dictionary.ts`) and by one accent colour (`--accent-mode`: aubergine for Customer Search, the logo
teal for Job Search). Palette: the existing one, from `theme/theme.toml`.

**web4 is the only web app.** web3 and web2 stay in the repository but are retired: nothing builds, tests or
serves them. Status of each screen, owner decisions and history: `memory.md`.

## Run it

```
cd web4 && npm install && npm run dev        # http://localhost:5176, proxies /api to :8000
uv run python -m scripts.e2e_server          # from the repo root: fake-vendor server on :8765
API_TARGET=http://127.0.0.1:8765 npm run dev # web4 against it
```

Sign in as `operator@e2e.example` / `E2e-password-1234567!` (not staff). With two workspaces you land on the
chooser at `/`; open `/w/<slug>/` directly. For a Job Search workspace, create one with
`POST /api/me/workspaces {"name": "...", "kind": "job_seeker"}`.

## Checks

```
npx tsc --noEmit                       # types (npm run typecheck)
node scripts/check-tokens.mjs          # colours and font sizes are tokens only (npm run check:tokens)
uv run python -m scripts.theme --check # from the repo root: generated theme is current, no stray colours
npm run build                          # tsc, then vite build into web4/dist
npm run gen:api                        # after any API change: regenerates openapi.json and src/api/schema.ts
```

## How it is served

`outbound serve` hands out `web4/dist` (`outbound/api/app.py::WEB_DIST`); the Docker image builds it. There is
no setting to choose another app.

CI (`.github/workflows/ci.yml`) has two jobs for it. **web4** runs on every change: the generated client must
match the API, then `tsc`, `check-tokens` and the build. **web4-crawl** (page code changed, or a full run) serves the build from the fake-vendor server and runs
`scripts/browser-pass.mjs` (every page, both kinds of workspace, and a few flows) in four parts (`FLOWS`), and
**web4-specs** (the app or the server changed) runs `npm run test:e2e` (`e2e/*.spec.ts`: the safety specs and the
chat-app card), in three shards on a whole run.
Both use the machine's own Chrome. To run them as CI does:

```
cd web4 && npm run build && cd ..
uv run python -m scripts.e2e_server &        # note its PID, and stop it afterwards
sh web4/scripts/seed-e2e.sh && sleep 30
cd web4 && WEB4_URL=http://127.0.0.1:8765 node scripts/browser-pass.mjs
# stop that server, then: the specs start their own new one (playwright.config.ts)
npm run test:e2e
# one area only: npx playwright test --grep @review (tags: e2e/*.spec.ts, CI picks them from the diff)
```

## Design references

`design-refs/` holds the Stitch screens the pages follow: part 1 (`00-61`, project `15443564456104898467`) and
part 2 (`part2/70-100`, project `13658747076910735734`, index in `part2/README.md`). `design-refs/manifest-all.json`
lists both parts (current and superseded screens). The screens are the spec, but a page never claims what the
server does not hold or do.

## Rules for this folder

- Colours are tokens only. The mode accent marks the mode badge's icon, the strip over the top bar and the
  selected menu bar; never text (teal on paper is under 4.5:1) and never a status.
- A status is an icon and a word. One primary button per view.
- A card slot the API does not hold as a field shows "Not known"; never invent a value (`src/lib/cards.ts`).
- Shared components never write a domain noun: ask `useMode().words`.

## Known gaps

- Card facts that are not API fields (company size and stage, salary, timezone overlap) read "Not known".
- Pass / Fail / Unknown comes from `research.qualification.criteria` and needs an ICP brief.
- Server texts still say "lead" in places (`services/setup.py`, the policy refusal "Edit this lead").
- No sign-in with Google or Microsoft (email and password, or an emailed link).
- Triage "Skip" lasts for the browser tab only; LinkedIn page counts are capped at 200; run summaries still show
  per-call credits (0 since ADR 0045, R-78).
- The Needs you menu badge leaves out the address checks shown on the page.
- Members can save a campaign; the gates say "an admin has to set this up" only where an admin-only step blocks.
- A rollback to code before migration 0053 would list and work archived leads again.
- The browser pass loads every page and tries a few flows; most actions have no browser test, and no test walks
  the guided tour.
