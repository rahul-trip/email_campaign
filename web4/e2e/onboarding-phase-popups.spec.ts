/**
 * Onboarding step 4: the three search-phase tiles open a popup. On a phone it must fit the screen,
 * stay readable and close. The run is a stand-in (the fake vendors finish too fast to hold one).
 * Set PHASE_SHOTS=/some/dir to save a screenshot of each popup.
 */
import { expect, signIn, test, track } from "./helpers";

const NOW = new Date().toISOString();
const run = (status: string, phase: string | null) => ({
  id: "run-standin",
  kind: "discovery",
  status,
  phase,
  params: {},
  counts: { discovery: { "new leads": 7, "already leads": 5, searches: 4 } },
  created_at: NOW,
  started_at: status === "queued" ? null : NOW,
  finished_at: null,
  credits_milli: 0,
  leads_reached: 0,
  leads_researched: 0,
});

const CASES = [
  { name: "waiting", status: "queued", phase: null },
  { name: "looking", status: "running", phase: "looking" },
  { name: "screening", status: "running", phase: "screening" },
  { name: "researching", status: "running", phase: "researching" },
] as const;

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

for (const c of CASES) {
  test(`phase popups fit a phone screen and close (${c.name})`, { tag: ["@onboarding"] }, async ({ page }) => {
    await track(page);
    await signIn(page);
    await page.route("**/api/runs", (route) => (route.request().method() === "GET" ? route.fulfill({ json: [run(c.status, c.phase)] }) : route.continue()));
    await page.route("**/api/review", (route) => (route.request().method() === "GET" ? route.fulfill({ json: [] }) : route.continue()));
    await page.goto("/w/default/onboarding?step=4", { waitUntil: "networkidle" });
    const tiles = page.getByRole("list", { name: "Search progress" }).getByRole("button");
    await expect(tiles).toHaveCount(3);
    await expect(page.getByTestId("live-run-note")).toContainText("real search running now");
    await expect(page.getByTestId("skip-hint")).toHaveCount(0);
    await expect(page.getByTestId("skip-hint")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByRole("button", { name: /Skip for now/ })).toBeVisible();
    const shots = process.env.PHASE_SHOTS;
    if (shots) await page.screenshot({ path: `${shots}/${c.name}-page.png` });
    for (let i = 0; i < 3; i++) {
      const tile = tiles.nth(i);
      expect((await tile.boundingBox())!.height).toBeGreaterThanOrEqual(44);
      await tile.click();
      const dialog = page.getByRole("dialog");
      await expect(dialog).toBeVisible();
      const box = (await dialog.boundingBox())!;
      const vp = page.viewportSize()!;
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.y).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(vp.width);
      expect(box.y + box.height).toBeLessThanOrEqual(vp.height);
      const close = dialog.getByRole("button", { name: "Close" });
      const cb = (await close.boundingBox())!;
      expect(cb.height).toBeGreaterThanOrEqual(44);
      expect(cb.y + cb.height).toBeLessThanOrEqual(vp.height);
      if (shots) await page.screenshot({ path: `${shots}/${c.name}-${i + 1}.png` });
      await close.click();
      await expect(dialog).toBeHidden();
    }
  });
}
