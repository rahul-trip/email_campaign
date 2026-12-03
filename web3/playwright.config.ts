import { defineConfig } from "@playwright/test";

const PORT = process.env.E2E_PORT ?? "8766"; // another port keeps tests off a server you are using by hand

// The server is Python: the real app and worker on a throwaway database with fake vendors. It
// serves the built app in web3/dist, so run `npm run build` first.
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
  use: { permissions: ["clipboard-write"], baseURL: `http://127.0.0.1:${PORT}`, trace: "retain-on-failure", channel: process.env.PLAYWRIGHT_CHANNEL || undefined },
  webServer: {
    command: `cd .. && E2E_PORT=${PORT} uv run python -m scripts.e2e_server`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: Boolean(process.env.E2E_REUSE), // set it to run against a server you started (to read its log)
    timeout: 60_000,
  },
});
