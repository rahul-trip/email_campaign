import { defineConfig } from "@playwright/test";

const PORT = process.env.E2E_PORT ?? "8766"; // another port keeps tests off a server you are using by hand
// The job-seeker specs (seeker-*.spec.ts) run against a second server, with its own database. A
// job seeker's proof page has a public address only under https, and an https base address also
// switches on the OAuth part of the MCP server, which the other specs see switched off.
const SEEKER_PORT = process.env.E2E_SEEKER_PORT ?? String(Number(PORT) + 1);
const SEEKER_SPECS = /seeker-[^/]*\.spec\.ts$/;
const reuse = Boolean(process.env.E2E_REUSE); // set it to run against servers you started (to read their logs)

// The servers are Python: the real app and worker on a throwaway database with fake vendors. They
// serve the built app in web3/dist, so run `npm run build` first.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: 0,
  // One engine run at a time per workspace, and one shared database: run the tests in order.
  workers: 1,
  fullyParallel: false,
  // CI sets PLAYWRIGHT_CHANNEL=chrome to use the Google Chrome already on the runner, so it neither
  // downloads a browser nor runs apt (whose mirror made a shard wait over three minutes at times).
  // Locally it stays the browser Playwright installed.
  // Copy buttons need the clipboard, which a headless browser may refuse.
  use: { permissions: ["clipboard-write"], trace: "retain-on-failure", channel: process.env.PLAYWRIGHT_CHANNEL || undefined },
  projects: [
    { name: "main", testIgnore: SEEKER_SPECS, use: { baseURL: `http://127.0.0.1:${PORT}` } },
    { name: "seeker", testMatch: SEEKER_SPECS, use: { baseURL: `http://127.0.0.1:${SEEKER_PORT}` } },
  ],
  webServer: [
    {
      command: `cd .. && E2E_PORT=${PORT} uv run python -m scripts.e2e_server`,
      url: `http://127.0.0.1:${PORT}/api/health`,
      reuseExistingServer: reuse,
      timeout: 60_000,
    },
    {
      command: `cd .. && E2E_PORT=${SEEKER_PORT} E2E_BASE_URL=https://jobs.e2e.example uv run python -m scripts.e2e_server`,
      url: `http://127.0.0.1:${SEEKER_PORT}/api/health`,
      reuseExistingServer: reuse,
      timeout: 60_000,
    },
  ],
});
