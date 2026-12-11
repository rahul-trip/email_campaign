/** The wait for a model: shown after a short delay, gone when the answer comes, still under reduced motion. */
import { expect, signIn, test } from "./helpers";

test("the brief draft shows a thinking button only while it waits", { tag: ["@thinking"] }, async ({ page }) => {
  await signIn(page);
  let release: () => void = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route(/\/brief\/regenerate$/, async (route) => {
    await held;
    await route.fulfill({ status: 422, contentType: "application/json", body: '{"detail":"no"}' });
  });
  await page.goto("/w/default/campaigns");
  const draft = page.getByRole("button", { name: /^(Draft it|Regenerate brief)$/ }).first();
  await draft.click();
  await expect(draft).toHaveAttribute("aria-busy", "true");
  await expect(draft.locator("[data-thinking-dots=moving]")).toBeVisible();
  release();
  await expect(draft).not.toHaveAttribute("aria-busy", "true");
  await expect(page.locator("[data-thinking-dots]")).toHaveCount(0);
});

test("reduced motion shows still dots", { tag: ["@thinking"] }, async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page);
  await page.route(/\/brief\/regenerate$/, () => {});
  await page.goto("/w/default/campaigns");
  const draft = page.getByRole("button", { name: /^(Draft it|Regenerate brief)$/ }).first();
  await draft.click();
  await expect(draft.locator("[data-thinking-dots=still]")).toBeVisible();
  await expect(draft.locator(".animate-think-dot")).toHaveCount(0);
});
