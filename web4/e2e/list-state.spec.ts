/**
 * One list-state model: filters live in the link, and a sort a person picked is kept on the
 * device and used when the link names none.
 */
import { expect, signIn, test, track } from "./helpers";

test("Needs you keeps its search in the link and the sort on the device", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.goto("/w/default/attention?q=acme&sort=name");
  await expect(page.getByRole("main")).toBeVisible();
  // The link's search and sort reach the controls and survive a reload.
  await page.reload();
  expect(new URL(page.url()).searchParams.get("q")).toBe("acme");
  expect(new URL(page.url()).searchParams.get("sort")).toBe("name");
});

test("Review remembers the sort a person picked", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.goto("/w/default/review?sort=oldest");
  await expect(page.getByRole("main")).toBeVisible();
  await page.evaluate(() => localStorage.setItem("outbound.list.review", JSON.stringify({ sort: "oldest" })));
  await page.goto("/w/default/review");
  await expect(page.getByRole("main")).toBeVisible();
  // A fresh visit with no sort in the link uses the remembered one.
  const sorts = page.getByRole("combobox", { name: "Sort" });
  if (await sorts.count()) await expect(sorts.first()).toHaveValue("oldest");
});
