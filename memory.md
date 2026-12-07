# Assistant Memory

## LLM model
- **Production and dev**: DeepSeek served by DeepInfra. `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=https://api.deepinfra.com/v1/openai`, `LLM_MODEL=deepseek-ai/DeepSeek-V4.1-Flash-1017`. Set in Doppler `outbound/dev` and `outbound/prd` and mirrored in the root `.env`.
- The earlier OpenRouter setup (Nemotron, `nvidia/nemotron-3-...`) was replaced. Do not use it.
- The code defaults in `outbound/config.py` (`anthropic`, `claude-sonnet-5-5`) are only fallbacks. The real values come from the environment.
- `LLM_PRICES` must match the model's prices (3b B5).

## Stitch (design)
- Stitch MCP is connected. Project: **Design System Generator** (`projects/7399113199558765054`), design system `Outbound` (matches `docs/design.md`).
- Base screen `c3ee94dee52547818ee58ce329eb84a2` ("Outbound — Home Dashboard"). Dashboard Variant 2 (`b82c0f5861154818bfab6fc0ea6a9c98`) is the one implemented.

<!-- [hydrogen] Updated project status and ship conventions to reflect web4 & prod deploy -->
## Project status (2026-12-07, [hydrogen])
- **web4 is live in production** (`web2/` and `web3/` are retired; `outbound serve` serves `web4/dist`).
  - PR #168 (`phase-6/web4-foundation`) retired `web3/` and shipped `web4/`.
  - PR #169 (`phase-6/web4-follow-up`) restored all 10 high, 41 medium, and 70 low items from `web4/INVENTORY-CHECK.md`, including the Journey section on `Record.tsx`, menu items (`Reports`, `Triage`, `LinkedIn`), and top-bar Add button.
  - PR #170 (`phase-6/web4-follow-up-2`) shipped `Record.tsx` Journey key fix, top-bar viewer check, and temporary `test.fixme` on `approval-guards.spec.ts` (deployed to VM `136.71.142.213`, release `094c15683fa1`).
  - Active branch `phase-6/web4-follow-up-3` completed the remaining handover items: triaged & restored the 5 `approval-guards.spec.ts` tests (`Review.tsx` + `review/Panel.tsx`), hid `Add`/`Run search` for read-only viewers in `Records.tsx` + `roles.spec.ts`, hardened `records/Journey.tsx`, added `web4/e2e/journey.spec.ts` and `web4/e2e/gaps-follow-up.spec.ts`, synced `docs/technical/lld/web-frontend.md` and `docs/USER_MANUAL.md`, and passed all 135 Playwright E2E tests (headed, `:8777`) plus `ruff`, `mypy`, `lint-imports`, `scripts.theme --check`, `typecheck`, `check:tokens`, and `vite build`. See `web4/memory.md` for full details.
- **Database & migrations**: Supabase Postgres (`us-east-1`, session pooler) at migration `0054` (`0053` archived leads, `0054` sign-in link).
- Permanent constraints: no separate owner role (admin is the top role). A workspace's creator becomes an admin.

## How the operator works ([hydrogen])
- VM: `jijianoagency@136.71.142.213` (SSH key `~/.ssh/gcp_key2`, public URL `https://reachout.thehumanfriend.com` via Cloudflare Tunnel).
- Deploy workflow: start from fresh `main`, open/merge PR, cancel PR/merge CI runs when shipping fast, and trigger `deploy.yml` with `host=136.71.142.213`, `username=jijianoagency`, `ref=main`, `run_checks=false` (PR CI is the single full check when running CI).
- `apgent.md` was a stray symlink to `agent.md` and was removed on 2026-11-06. `agent.md` is the single agent file.
