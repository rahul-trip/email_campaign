/** "Set up again" for Customer Search: reopen from Settings → Setup check, steps prefilled, finishing clears it. Against the real server. */
import { expect, signIn, test, track } from "./helpers";

test("a seller reopens setup, sees saved answers, and finishing returns to the app", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const setup = page.waitForResponse((r) => /\/api\/setup$/.test(r.url()) && r.request().method() === "GET");
  await page.goto("/w/default/settings?tab=setup", { waitUntil: "networkidle" });
  await setup;
  const opened = page.waitForResponse((r) => r.url().endsWith("/api/setup/reopen") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Set up again" }).click();
  expect((await opened).status()).toBe(200);
  // The choice comes first; keeping what is saved opens step 1.
  await expect(page.getByRole("heading", { name: "Set up again" })).toBeVisible();
  await page.getByRole("button", { name: "Keep and continue" }).click();
  await expect(page).toHaveURL(/onboarding\?step=1/);
  // Step 1 is filled from the saved company profile.
  await expect(page.locator("input, textarea").first()).toBeVisible();

  const reopened = page.waitForResponse((r) => /\/api\/setup$/.test(r.url()) && r.request().method() === "GET");
  await page.goto("/w/default/onboarding?step=5", { waitUntil: "networkidle" });
  expect(((await (await reopened).json()) as { reopened?: boolean }).reopened).toBe(true);
  const finished = page.waitForResponse((r) => r.url().endsWith("/api/setup/reopen/finish") && r.request().method() === "POST");
  await page.getByRole("button", { name: /Not now|Finish/ }).first().click();
  expect((await finished).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "You're all set" })).toBeVisible();
  const after = await page.request.get("/api/setup");
  expect(((await after.json()) as { reopened?: boolean }).reopened ?? false).toBe(false);
});
