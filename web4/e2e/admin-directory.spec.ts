/** The admin Directory page: the lookup is always visible and the search answers as you type. */
import { expect, signInStaff, test } from "./helpers";

test("the lookup is on the page and the search keeps its words in the address", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin/directory", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: /Reports to decide/ })).toBeVisible();
  await expect(page.getByRole("searchbox", { name: "Address or domain" })).toBeVisible();

  const search = page.getByRole("searchbox", { name: "Search the directory" });
  await page.keyboard.press("/");
  await expect(search).toBeFocused();
  await search.fill("nothing-like-this.example");
  await expect(page).toHaveURL(/q=nothing-like-this/);
  await expect(page.getByText("Nothing matches")).toBeVisible();
  await search.press("Escape");
  await expect(search).toHaveValue("");
});
