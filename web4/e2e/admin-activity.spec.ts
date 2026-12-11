/**
 * Admin → Activity as staff: the Insights cards, the Insights period, then the Events list with a
 * group chip, search, an expanded row, "Show 50 more" and filters that survive a reload.
 * `POST /e2e/activity` (scripts/e2e_server.py) seeds about 140 events over ten days.
 */
import { expect, signInStaff, test } from "./helpers";

test("staff read the activity insights and filter the events", { tag: ["@admin"] }, async ({ page }) => {
  expect((await page.request.post("/e2e/activity")).ok()).toBeTruthy();
  await signInStaff(page);
  await page.goto("/admin/activity", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Activity", exact: true })).toBeVisible();

  // Insights: the tiles and the nine cards, with numbers.
  await expect(page.getByText("Time to first approval")).toBeVisible();
  await expect(page.getByText("Stickiness DAU/WAU")).toBeVisible();
  const active = page.locator("div.card", { hasText: "Active people" }).first().locator(".tnum");
  await expect(active).toHaveText(/^\d/);
  for (const name of ["Engagement trend", "When people use it", "Feature adoption", "Retention", "Time to first value", "Web vs chat apps", "Most engaged people", "Customers going quiet", "Where people came from"]) {
    await expect(page.getByRole("region", { name })).toBeVisible();
  }
  await expect(page.getByRole("region", { name: "When people use it" })).toContainText("Your local time (");
  await expect(page.getByRole("region", { name: "When people use it" }).locator("[title$='events']").first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Feature adoption" }).getByText("Review drafts")).toBeVisible();

  // Switching the Insights period asks the server again, and leaves the Events period alone.
  const refetch = page.waitForRequest((r) => r.url().includes("/api/admin/activity/insights") && r.url().includes("days=7") && r.url().includes("tz="));
  await page.getByRole("radiogroup", { name: "Insights period" }).getByRole("radio", { name: "7 days" }).click();
  await refetch;
  await expect(page).toHaveURL(/idays=7(&|$)/);
  await expect(page.getByRole("radiogroup", { name: "Events period" }).getByRole("radio", { name: "7 days" })).toHaveAttribute("aria-checked", "true");

  // Events: a chip filters the rows and shows its count.
  const rows = page.getByRole("region", { name: "Events" }).locator("li > button[aria-expanded]");
  await expect(rows.first()).toBeVisible();
  const summary = page.getByRole("status").filter({ hasText: /^Showing \d+ of \d+ events/ });
  const before = Number((await summary.innerText()).match(/of (\d+)/)![1]);
  const chip = page.getByRole("group", { name: "Show only" }).getByRole("button", { name: /^Review and drafts \d+/ });
  await chip.click();
  await expect(chip).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/group=review/);
  const filtered = Number((await summary.innerText()).match(/of (\d+)/)![1]);
  expect(filtered).toBeGreaterThan(0);
  expect(filtered).toBeLessThan(before);
  await expect(rows.first()).toContainText("Approved");

  // A row opens to its labelled properties and its details.
  await rows.first().click();
  await expect(rows.first()).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("heading", { name: "Properties" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Details" })).toBeVisible();
  await expect(page.getByText(/See everything .* did/)).toBeVisible();

  // Search: "/" focuses it.
  await page.getByRole("button", { name: "Clear all" }).click();
  await page.keyboard.press("/");
  const search = page.getByLabel("Search events");
  await expect(search).toBeFocused();
  await search.fill("zz-no-such-event");
  await expect(page.getByText("Nothing recorded for that")).toBeVisible();
  await search.fill("mailbox");
  await expect(rows.first()).toContainText(/mailbox/i);
  await expect(page).toHaveURL(/q=mailbox/);

  // Filters are in the address: a reload keeps them.
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByLabel("Search events")).toHaveValue("mailbox");
  await expect(page.getByRole("radiogroup", { name: "Insights period" }).getByRole("radio", { name: "7 days" })).toHaveAttribute("aria-checked", "true");

  // Show 50 more, on the unfiltered list.
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(rows.first()).toBeVisible();
  const first = (await rows.count());
  await page.getByRole("button", { name: "Show 50 more" }).click();
  await expect.poll(() => rows.count()).toBeGreaterThan(first);
});
