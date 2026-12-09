/**
 * A seller's Today must not ask the job-seeker route /api/candidate/sources (it answers 409),
 * which showed as a console error.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track } from "./helpers";

/** Every /api answer that is a refusal or a miss, noted as the page gets it. */
function refusals(page: Page) {
  const seen: string[] = [];
  page.on("response", (r) => {
    if (r.url().includes("/api/") && [404, 409].includes(r.status())) seen.push(`${r.status()} ${new URL(r.url()).pathname}`);
  });
  return seen;
}

test("a seller's Today asks nothing a seller may not", async ({ page }) => {
  await track(page);
  await signIn(page);
  const seen = refusals(page);
  await page.goto("/w/default/today");
  await expect(page.getByRole("main")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(seen.filter((s) => s.includes("/candidate/"))).toEqual([]);
});
