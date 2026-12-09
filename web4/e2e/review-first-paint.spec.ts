/** Review shows the queue as soon as the slim list arrives; the chosen draft's own read may lag. */
import { expect, makeDrafts, signIn, test, track, unique } from "./helpers";

test("the queue and the first draft paint without a page skeleton while the heavy read is held", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [first] = await makeDrafts(api, [unique("paint-a"), unique("paint-b")]);

  const lists: string[] = [];
  await page.route(/\/api\/review(\?.*)?$/, async (route) => {
    lists.push(route.request().url());
    await new Promise((r) => setTimeout(r, 1000));
    await route.continue();
  });
  await page.route(/\/api\/review\/[^/?]+$/, async (route) => {
    await new Promise((r) => setTimeout(r, 1500));
    await route.continue();
  });

  await page.goto("/w/default/review");
  await expect(page.getByLabel("Loading").first()).toBeVisible(); // the list is still held
  const name = first!.company.name ?? first!.company.domain;
  await expect(page.getByText(name, { exact: false }).first()).toBeVisible({ timeout: 5000 });
  // The draft's own read (research, history) is still held: no whole-page skeleton by now.
  await expect(page.locator('[aria-busy="true"][aria-label="Loading"]')).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();
  expect(lists.every((u) => u.includes("slim=true"))).toBe(true);
});
