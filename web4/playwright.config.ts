import { defineConfig } from "@playwright/test";

// web4's browser specs (e2e/*.spec.ts), `npm run test:e2e`: build web4 first (`npm run build`).
// The server is the fake-vendor one (scripts/e2e_server.py: the real app and worker on a new
// throwaway database, serving web4/dist). Playwright starts it and stops it; locally, one already
// running at WEB4_URL is used instead. The specs make their own data, so no seed is needed.
// e2e/mcp-app.spec.ts needs no server. scripts/browser-pass.mjs is a separate check of every page.
const url = process.env.WEB4_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results/specs", // leaves the browser pass's own report beside it
  timeout: 60_000,
  retries: 0,
  // One server and one database for the whole run: the tests go in order.
  workers: 1,
  fullyParallel: false,
  // The machine's own Chrome, as scripts/browser-pass.mjs uses: no browser download.
  // Specs must never get cached pages; e2e/pwa.spec.ts alone allows the service worker.
  use: { serviceWorkers: "block", baseURL: url, channel: process.env.PLAYWRIGHT_CHANNEL || "chrome", trace: "retain-on-failure" },
  webServer: {
    command: `cd .. && E2E_PORT=${new URL(url).port || "8765"} uv run python -m scripts.e2e_server`,
    url: `${url}/api/health`,
    reuseExistingServer: !process.env.CI, // CI always gets a new one: the browser pass changes data
    timeout: 60_000,
  },
});
