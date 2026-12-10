/**
 * A reopened setup (by staff or from Settings) asks first: keep what is saved, start fresh, or skip.
 * Keep opens step 1 filled in; Start fresh opens it blank; Skip ends the reopen and opens the app.
 * Against the real server: nothing is deleted by any choice.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track } from "./helpers";

async function reopen(page: Page) {
  const api = await signIn(page);
  await api.write("/api/setup/reopen");
  return api;
}

/** How many text boxes on the step hold something. */
const filled = (page: Page) =>
  page.locator("main input[type=text], main input:not([type]), main textarea").evaluateAll((els) => els.filter((e) => (e as HTMLInputElement).value.trim()).length);

test("keep opens step 1 filled in, and start fresh opens it blank", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await reopen(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Set up again" })).toBeVisible();
  await page.getByRole("button", { name: "Keep and continue" }).click();
  await expect(page).toHaveURL(/onboarding\?step=1/);
  await expect.poll(() => filled(page)).toBeGreaterThan(0);

  await page.goto("/w/default/onboarding", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Start fresh" }).click();
  await expect(page).toHaveURL(/onboarding\?step=1/);
  await expect(page.locator("main textarea, main input").first()).toBeVisible();
  expect(await filled(page)).toBe(0);
  // Nothing saved yet, so nothing changed on the server.
  const profile = await api.read<Record<string, unknown>>("/api/settings/sender-profile");
  expect(Object.values(profile).some((v) => typeof v === "string" && v.trim())).toBe(true);
  await api.write("/api/setup/reopen/finish");
});

test("skip ends the reopen and opens the app", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await reopen(page);
  await page.goto("/w/default/settings", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Set up again" })).toBeVisible();
  await page.getByRole("button", { name: "Skip setup" }).click();
  await expect(page).not.toHaveURL(/onboarding/);
  const setup = await api.read<{ reopened?: boolean }>("/api/setup");
  expect(setup.reopened ?? false).toBe(false);
});

test("an earlier profile can be put back from Settings", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const put = (legal_name: string) => page.request.put("/api/settings/sender-profile", { data: { legal_name }, headers: api.headers });
  expect((await put("Before Ltd")).ok()).toBeTruthy();
  expect((await put("After Ltd")).ok()).toBeTruthy();
  await page.goto("/w/default/settings?tab=setup", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Earlier versions" })).toBeVisible();
  await page.getByRole("button", { name: "Restore" }).first().click();
  const restored = page.waitForResponse((r) => r.url().includes("/restore") && r.request().method() === "POST");
  await page.getByRole("dialog").getByRole("button", { name: "Restore" }).click();
  expect((await restored).ok()).toBeTruthy();
  const now = await api.read<{ legal_name?: string }>("/api/settings/sender-profile");
  expect(now.legal_name).toBe("Before Ltd");
});
