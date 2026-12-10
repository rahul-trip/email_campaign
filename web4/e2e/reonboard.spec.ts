/**
 * "Set up again": a job seeker reopens the five setup steps from Settings → Setup check. The server's
 * job-seeker side is stood in for here (the e2e workspace is a seller's): the setup answer carries
 * `reopened`, and the two new routes flip it. The server rules are tested in
 * tests/api/test_reopen_setup.py.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

async function standIn(page: Page) {
  const state = { reopened: false, calls: [] as string[] };
  await page.route("**/api/setup", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const data = (await response.json()) as object;
    await route.fulfill({ response, json: { ...data, reopened: state.reopened } });
  });
  await page.route("**/api/setup/reopen", async (route) => {
    state.reopened = true;
    if (route.request().method() === "POST") state.calls.push("reopen"); // PUT only picks keep or fresh
    await route.fulfill({ json: { items: [], done: true, next: null, reopened: true } });
  });
  await page.route("**/api/setup/reopen/finish", async (route) => {
    state.reopened = false;
    state.calls.push("finish");
    await route.fulfill({ json: { items: [], done: true, next: null, reopened: false } });
  });
  return state;
}

test("Set up again opens step 1, step 4 offers Skip, and finishing clears it", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  const state = await standIn(page);

  await page.goto("/w/default/settings?tab=setup", { waitUntil: "networkidle" });
  await expect(page.getByText("Go through the 5 setup steps again. Nothing is deleted.")).toBeVisible();
  await page.getByRole("button", { name: "Set up again" }).click();
  await page.getByRole("button", { name: "Keep and continue" }).click();
  await expect(page).toHaveURL(/onboarding\?step=1/);
  expect(state.calls).toEqual(["reopen"]);

  // Every step is open, so step 4 can be reached, and it says what the search will do.
  const setupAnswered = page.waitForResponse((r) => /\/api\/setup$/.test(r.url()) && r.request().method() === "GET");
  await page.goto("/w/default/onboarding?step=4", { waitUntil: "networkidle" });
  await setupAnswered; // the reopened flag arrives with this answer
  await expect(page.getByRole("button", { name: /^Skip for now/ })).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: /^Skip for now/ }).click();
  // Skipping step 4 shows step 5; finishing it clears the reopened setup and says "all set".
  await expect(page).toHaveURL(/onboarding\?step=5/);
  await page.getByRole("button", { name: /Not now: keep it in Outbound/ }).click();
  await expect.poll(() => state.calls).toEqual(["reopen", "finish"]);
  await expect(page.getByRole("heading", { name: "You're all set" })).toBeVisible();
  await page.unrouteAll({ behavior: "ignoreErrors" }); // a late setup refetch must not outlive the test
});
