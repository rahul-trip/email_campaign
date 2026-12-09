/**
 * A seller's Today must not ask the job-seeker route /api/candidate/sources (it answers 409), and a
 * record with no note yet must not ask for a proof page (it answers 404). Both showed as console errors.
 */
import type { Page } from "@playwright/test";
import { addTarget, asJobSeeker, expect, signIn, test, track, unique } from "./helpers";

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

test("a record with no note asks for no proof page", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("quiet"));
  await asJobSeeker(page);
  const seen = refusals(page);
  await page.goto(`/w/default/leads/${id}`);
  await expect(page.getByRole("main")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(seen.filter((s) => s.includes("/proof-page"))).toEqual([]);
});
