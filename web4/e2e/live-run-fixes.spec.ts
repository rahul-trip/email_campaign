// E2E specs for fixes found on a live run: the guided tour only on Today, one name per pipeline step.
import { expect, makeDrafts, quietIcons, signIn, test, track, unique } from "./helpers";

test("the guided tour never covers a page other than Today", async ({ page }) => {
  await quietIcons(page);
  await signIn(page);
  await page.goto("/w/default/settings", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(1200); // the tour waits 600ms for the menu before it opens
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("link", { name: "Today" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("each pipeline step has one clean name", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("stepper")]);
  await page.goto(`/w/default/leads/${draft!.company.id}`, { waitUntil: "networkidle" });
  const steps = page.getByRole("list", { name: "Where this stands" }).getByRole("button");
  await expect(steps.first()).toHaveAccessibleName(/^Step 1, .+: .+$/);
  await expect(steps.first()).not.toHaveAccessibleName(/Journey/);
});
