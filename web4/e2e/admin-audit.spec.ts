/**
 * Admin → Audit log as staff: search, a chip, and an expanded row.
 */
import { expect, signInStaff, test } from "./helpers";

test("staff search the audit log, pick a chip and open an entry", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin/audit", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible();

  // "/" focuses the search, Esc clears it.
  await page.keyboard.press("/");
  const search = page.getByLabel("Search the log");
  await expect(search).toBeFocused();
  await search.fill("zz-no-such-entry");
  await expect(page.getByText("Nothing recorded for that")).toBeVisible();
  await search.press("Escape");
  await expect(search).toHaveValue("");

  // A chip filters the list; Clear all brings everything back.
  await expect(page).not.toHaveURL(/[?&]q=/); // the cleared search has reached the address
  const chip = page.getByRole("group", { name: "Show only" }).getByRole("button", { name: /^Access and roles/ });
  await chip.click();
  await expect(chip).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(chip).toHaveAttribute("aria-pressed", "false");

  // Expanding a row shows its details.
  await page.getByRole("button", { name: "Show details" }).first().click();
  await expect(page.getByRole("heading", { name: "Details" }).first()).toBeVisible();
});
