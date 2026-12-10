/**
 * A seller's Buying signals page and the reasons a search added nothing. The two endpoints are
 * answered here with invented rows so the page is checked whatever the fake world holds.
 */
import { asJobSeeker, expect, runEngine, signIn, test, track } from "./helpers";

const signal = (n: number, kind: string, extra: object = {}) => ({
  company_id: `00000000-0000-4000-8000-00000000000${n}`,
  company_name: `Signal Co ${n}`,
  domain: `signal-co-${n}.example`,
  kind,
  headline: `Headline ${n}`,
  detail: `Detail line ${n}`,
  date: "2026-12-01",
  url: `https://news.example/${n}`,
  ...extra,
});
const ALL = [signal(1, "news"), signal(2, "hiring", { date: "" }), signal(3, "tech")];

test("Buying signals lists, filters by kind, and opens an account", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.route(/\/api\/signals\?/, (route) => {
    const kind = new URL(route.request().url()).searchParams.get("kind");
    const items = kind ? ALL.filter((s) => s.kind === kind) : ALL;
    return route.fulfill({ json: { items, total: items.length, companies: items.length, by_kind: {} } });
  });
  await page.goto("/w/default/signals");
  await expect(page.getByRole("heading", { name: "Buying signals" })).toBeVisible();
  await expect(page.getByText("Headline 1")).toBeVisible();
  await expect(page.getByText("undated")).toBeVisible();
  await expect(page.getByRole("link", { name: /Source/ }).first()).toHaveAttribute("href", /news\.example/);
  await expect(page.getByText("Ideal Customer Profile (ICP)")).toBeVisible();

  const filtered = page.waitForResponse((r) => r.url().includes("/api/signals") && r.url().includes("kind=hiring"));
  await page.goto("/w/default/signals?kind=hiring");
  await filtered;
  await expect(page.getByText("Headline 2")).toBeVisible();
  await expect(page.getByText("Headline 1")).toHaveCount(0);

  await page.getByRole("link", { name: "Headline 2" }).click();
  await expect(page).toHaveURL(/\/leads\/00000000-0000-4000-8000-000000000002/);
});

test("Buying signals empty state names a reason and links to Prospect", async ({ page }) => {
  await signIn(page);
  await page.route(/\/api\/signals\?/, (route) => route.fulfill({ json: { items: [], total: 0, companies: 0, by_kind: {} } }));
  await page.goto("/w/default/signals");
  await expect(page.getByText("No buying signals yet")).toBeVisible();
  await expect(page.getByRole("link", { name: /Open Prospect/ })).toBeVisible();
});

test("a search that added nothing shows the reasons with a next step", async ({ page }) => {
  const api = await signIn(page);
  const runId = await runEngine(api);
  await page.route(new RegExp(`/api/runs/${runId}$`), async (route) => {
    const response = await route.fetch();
    const run = await response.json();
    await route.fulfill({ response, json: { ...run, params: { mode: "discover" }, counts: {} } });
  });
  await page.route(new RegExp(`/api/runs/${runId}/candidates`), (route) => route.fulfill({ json: [] }));
  await page.route(new RegExp(`/api/runs/${runId}/explanation`), (route) =>
    route.fulfill({
      json: {
        looked_at: 12,
        added: 0,
        left_out: { not_a_fit: 9, already_known: 3 },
        reasons: [
          { code: "too_narrow", count: 9, text: "did not fit your target customers." },
          { code: "all_contacted", count: 3, text: "were already in your list." },
        ],
      },
    }),
  );
  const explained = page.waitForResponse((r) => r.url().includes(`/api/runs/${runId}/explanation`));
  await page.goto(`/w/default/runs/${runId}`);
  await explained;
  await expect(page.getByText("Looked at 12, added none")).toBeVisible();
  await expect(page.getByRole("link", { name: "Widen the Ideal Customer Profile (ICP)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Look in new places" })).toBeVisible();
});

test("a job seeker has no Buying signals entry", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  await page.goto("/w/default/leads");
  await expect(page.getByRole("link", { name: "Open roles" }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Buying signals" })).toHaveCount(0);
});

test("a seller's menu has Buying signals", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/");
  await expect(page.getByRole("link", { name: "Buying signals" }).first()).toBeVisible();
});
