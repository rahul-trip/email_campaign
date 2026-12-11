/**
 * Staff Analytics (ADR 0057): the four tabs draw their charts, a legend chip hides a series, a drag
 * zooms and Reset zoom undoes it, a click on a bar filters the table; Vendors → Keys opens a key's
 * panel with the day-by-day status strip; a workspace member gets neither page nor data.
 * `POST /e2e/calls` (scripts/e2e_server.py) seeds a fortnight of fake vendor calls.
 */
import { expect, signIn, signInStaff, test } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

test.describe.configure({ mode: "serial" });

test("staff see the Analytics tabs and charts; legend, zoom and filter work", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  expect((await page.request.post("/e2e/calls")).ok()).toBeTruthy();
  await page.goto("/admin/analytics", { waitUntil: "networkidle" });

  await expect(page.getByRole("heading", { name: "Analytics", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Export CSV" })).toBeEnabled();
  for (const name of ["Vendors", "Email finding", "Discovery sources", "AI models", "Costs"]) await expect(page.getByRole("tab", { name })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Vendors" })).toHaveAttribute("aria-selected", "true");

  const calls = page.getByRole("region", { name: "Calls per day" });
  await expect(calls.locator(".recharts-surface").first()).toBeVisible();
  await expect(page.getByText("Across 2 active vendors")).toBeVisible();
  await expect(page.getByText("Threshold: 5.0%")).toBeVisible();

  // Hover: a tooltip with one line per vendor.
  await calls.scrollIntoViewIfNeeded();
  const box = (await calls.locator(".recharts-surface").first().boundingBox())!;
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.5);
  await expect(calls.locator(".recharts-tooltip-wrapper").getByText(/Hunter/)).toBeVisible();

  // The legend hides and shows a series.
  const chip = calls.getByRole("button", { name: "Hunter" });
  await expect(chip).toHaveAttribute("aria-pressed", "true");
  await chip.click();
  await expect(chip).toHaveAttribute("aria-pressed", "false");
  await chip.click();

  // A drag across a chart zooms every time chart; Reset zoom undoes it.
  await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.7, box.y + box.height * 0.5, {
    steps: 6,
  });
  await expect(calls.locator(".recharts-reference-area")).toBeVisible(); // the selection is drawn
  await page.mouse.up();
  await expect(page.getByText(/^Zoomed to /)).toBeVisible();
  await page.getByRole("button", { name: "Reset zoom" }).click();
  await expect(page.getByText("Drag across a chart to zoom into a date range.")).toBeVisible();

  // A click on a bar filters the table below to that vendor, and the chip clears it.
  const table = page.getByRole("table");
  await expect(table.getByRole("row")).toHaveCount(3); // heading and two vendors
  await page.getByRole("region", { name: "Cost by vendor" }).locator(".recharts-bar-rectangle").first().click();
  await expect(page.getByRole("button", { name: /^Clear the filter on / })).toBeVisible();
  await expect(table.getByRole("row")).toHaveCount(2);
  await page.getByRole("button", { name: /^Clear the filter on / }).click();
  await expect(table.getByRole("row")).toHaveCount(3);

  // A sortable column, and the other tabs open (keyboard-reachable tabs).
  await table.getByRole("button", { name: "Calls" }).click();
  await expect(table.getByRole("columnheader", { name: /Calls/ })).toHaveAttribute("aria-sort", "ascending");
  for (const name of ["Email finding", "Discovery sources", "AI models", "Costs"]) {
    await page.getByRole("tab", { name }).click();
    await expect(page.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tabpanel")).toBeVisible();
  }
  await expect(page.getByText("Margin at list value")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Providers" })).toBeVisible();
});

test("Vendors and keys: the Keys tab opens a key's panel with the status strip", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  const added = await page.request.post("/api/admin/vendors/hunter/keys", {
    data: { keys: ["a-stand-in-key-for-the-test-0001"] },
    headers: WRITE,
  });
  expect(added.ok()).toBeTruthy();
  await page.goto("/admin/vendors", { waitUntil: "networkidle" });
  for (const name of ["Vendors", "Keys", "Caps"]) await expect(page.getByRole("tab", { name })).toBeVisible();

  await page.getByRole("tab", { name: "Keys" }).click();
  await expect(page.getByText(/key slots? ·/)).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: "key 1" }).first();
  await row.click();
  const panel = page.getByRole("complementary", { name: /key 1/ });
  await expect(panel.getByRole("button", { name: "Test key" })).toBeVisible();
  await expect(panel.getByTestId("status-strip").getByRole("listitem").first()).toBeAttached();
  await expect(panel.getByText(/Working|Refusing/).first()).toBeVisible();
  await expect(panel.getByText(/refusals/i)).toHaveCount(0);
  await expect(panel.locator(".recharts-surface").first()).toBeVisible();
  await page.getByRole("tab", { name: "Caps" }).click();
  await expect(page.getByRole("button", { name: /cap/i }).first()).toBeVisible();
});

test("a workspace member cannot open Analytics or read its data", { tag: ["@admin"] }, async ({ page }) => {
  await signIn(page);
  await page.goto("/admin/analytics", { waitUntil: "networkidle" });
  await expect(page.getByText("This is for the platform's own team")).toBeVisible();
  await expect(page.getByRole("tab", { name: "Vendors" })).toHaveCount(0);
  const response = await page.request.get("/api/admin/analytics/vendors");
  expect(response.status()).toBe(403);
});
