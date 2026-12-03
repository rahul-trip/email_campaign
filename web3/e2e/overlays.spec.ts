import { expect, test, signIn, STAFF } from "./helpers";
import type { Locator } from "@playwright/test";

/** Whether the middle of an element is what a person sees and clicks there, not something over it. */
const onTop = (el: Locator) =>
  el.evaluate((node) => {
    const r = node.getBoundingClientRect();
    const seen = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    return Boolean(seen && node.contains(seen));
  });

const settled = (el: Locator) => el.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => null))).then(() => true));

test("a customer's More menu opens over the cards below it", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, STAFF, false);
  await expect(page.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  const rows = await (await page.request.get("/api/admin/customers")).json();
  await page.goto(`/admin/customers/${rows.find((r: { name: string }) => r.name === "default").id}`);
  await expect(page.getByText("Setup steps done")).toBeVisible();
  await page.getByRole("button", { name: "More actions" }).click();
  const items = page.getByRole("menuitem");
  await expect(items.last()).toBeVisible();
  await settled(items.last());
  for (let i = 0; i < (await items.count()); i++) expect(await onTop(items.nth(i)), `menu item ${i + 1}`).toBe(true);
});

test("Stop the engine asks in a dialog over the whole page", async ({ page }) => {
  await signIn(page);
  await page.goto("/runs");
  await page.getByRole("button", { name: "Stop the engine" }).click();
  const dialog = page.getByRole("dialog");
  await settled(dialog);
  for (const name of ["Cancel", "Stop the engine"]) expect(await onTop(dialog.getByRole("button", { name })), name).toBe(true);
  const behind = await dialog.evaluate((node) => node.parentElement!.getBoundingClientRect().toJSON());
  const size = page.viewportSize()!;
  expect([behind.x, behind.y, behind.width, behind.height]).toEqual([0, 0, size.width, size.height]);
  await dialog.getByRole("button", { name: "Cancel" }).click();
});
