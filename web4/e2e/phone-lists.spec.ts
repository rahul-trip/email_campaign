/**
 * Lists on a phone (390x844): one row of controls, one row of status pills, filters and sort in
 * bottom sheets, chips for what is on. Desktop is untouched (filters.spec.ts and the other list
 * specs run at desktop size).
 */
import type { Page } from "@playwright/test";
import { addTarget, expect, signIn, test, unique } from "./helpers";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

const emptyCounts = { buckets: {}, hot: 0, matching_roles: 0, min_fit_70: 0, source_discovery: 0, total: 0 };

/** The list and its counts answer with nothing, whatever is in the database. */
async function noCompanies(page: Page) {
  await page.route(/\/api\/companies\?/, (route) => route.fulfill({ json: { items: [], total: 0, limit: 25, offset: 0 } }));
  await page.route(/\/api\/companies\/counts/, (route) => route.fulfill({ json: emptyCounts }));
}

const noSideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

async function box(page: Page, selector: string) {
  const b = await page.locator(selector).first().boundingBox();
  expect(b, selector).toBeTruthy();
  return b!;
}

test("Records on a phone: controls are compact when empty, tabs are one row", async ({ page }) => {
  await signIn(page);
  await noCompanies(page);
  await page.goto("/w/default/leads");
  await expect(page.getByText(/^No .* yet$/)).toBeVisible();
  // Everything above the empty card is under 35% of the screen.
  const card = await box(page, "main .card");
  expect(card.y / 844).toBeLessThan(0.35);
  // The status pills are one row, 32px high or a 44px touch area.
  const tabs = page.getByRole("tab");
  const rects = await tabs.evaluateAll((els) => els.map((e) => e.getBoundingClientRect()));
  expect(rects.length).toBeGreaterThan(0);
  expect(new Set(rects.map((r) => Math.round(r.y))).size).toBe(1);
  for (const r of rects) expect(r.height).toBeGreaterThanOrEqual(32);
  // Zero-count tabs are hidden except All.
  await expect(page.getByRole("tab", { name: /^All/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: /^Working/ })).toHaveCount(0);
  // No filter is on: no chips.
  await expect(page.getByRole("group", { name: "Filters on" })).toHaveCount(0);
  expect(await noSideways(page)).toBe(true);
});

test("Records on a phone: filter sheet, sort sheet, chips, zero results", async ({ page }) => {
  const api = await signIn(page);
  for (let i = 0; i < 3; i++) await addTarget(api, unique("phone-list"));
  const asked: string[] = [];
  page.on("request", (r) => /\/api\/companies\?/.test(r.url()) && asked.push(r.url()));
  await page.goto("/w/default/leads");
  const cards = page.locator("main ul > li");
  await expect(cards.first()).toBeVisible();
  // With results, the controls take under 45% before the first card.
  expect((await box(page, "main ul > li")).y / 844).toBeLessThan(0.45);
  expect(await noSideways(page)).toBe(true);

  // Touch targets.
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  const sort = page.getByRole("button", { name: /^Sort:/ });
  for (const b of [filters, sort]) {
    const r = (await b.boundingBox())!;
    expect(r.width).toBeGreaterThanOrEqual(44);
    expect(r.height).toBeGreaterThanOrEqual(44);
  }

  // The filter sheet traps focus and Escape closes it, returning focus to its button.
  await filters.click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await expect(sheet).toBeVisible();
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press("Tab");
    expect(await sheet.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(filters).toBeFocused();

  // A switch writes the link and the query; its chip and the badge appear.
  await filters.click();
  await sheet.getByRole("switch", { name: "Added this week" }).click();
  await expect(page).toHaveURL(/added=7/);
  await expect.poll(() => asked.at(-1)).toContain("added_days=7");
  await expect(sheet.getByRole("button", { name: /^Show \d+ / })).toBeVisible();
  for (const b of await sheet.getByRole("button").all()) expect((await b.boundingBox())!.height).toBeGreaterThanOrEqual(40);
  await sheet.getByRole("button", { name: /^Show / }).click();
  await expect(page.getByRole("button", { name: "Filters, 1 on" })).toBeVisible();
  const chip = page.getByRole("button", { name: /^Remove filter Added/ });
  await expect(chip).toBeVisible();
  expect((await chip.boundingBox())!.height).toBeGreaterThanOrEqual(32);

  // Clear all inside the sheet takes the filters off.
  await page.getByRole("button", { name: "Filters, 1 on" }).click();
  await sheet.getByRole("button", { name: "Clear all" }).click();
  await expect(page).not.toHaveURL(/added=/);
  await sheet.getByRole("button", { name: /^Show / }).click();
  await expect(chip).toHaveCount(0);

  // A chip removes its filter.
  await page.goto("/w/default/leads?added=7");
  await page.getByRole("button", { name: /^Remove filter Added/ }).click();
  await expect(page).not.toHaveURL(/added=/);

  // Sort: a key, then the other direction.
  await sort.click();
  const sortSheet = page.getByRole("dialog", { name: "Sort" });
  await sortSheet.getByRole("radio", { name: "Name" }).click();
  await expect(page).toHaveURL(/sort=name/);
  await sortSheet.getByRole("radio", { name: "Z to A" }).click();
  await expect(page).toHaveURL(/dir=desc/);
  await expect.poll(() => asked.at(-1)).toMatch(/sort=name.*direction=desc|direction=desc.*sort=name/);
  await sortSheet.getByRole("radio", { name: "A to Z" }).click();
  await expect(page).not.toHaveURL(/dir=/);
  await page.keyboard.press("Escape");
  await expect(sortSheet).toBeHidden();

  // Zero results: a card with Clear filters and one to remove a filter.
  await page.goto("/w/default/leads?country=NO&added=7");
  await expect(page.getByRole("heading", { name: "Nothing matches these filters" })).toBeVisible();
  await page.getByRole("button", { name: /^Remove / }).first().click();
  await expect(page).toHaveURL(/leads/);
  await page.goto("/w/default/leads?country=NO&added=7");
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page).not.toHaveURL(/country=/);
  expect(await noSideways(page)).toBe(true);
});

test("Your call on a phone: controls are compact, the filter sheet narrows, a chip removes", async ({ page }) => {
  const api = await signIn(page);
  for (let i = 0; i < 3; i++) await addTarget(api, unique("phone-call"));
  const real = await api.read<{ items: Record<string, unknown>[]; total: number }>("/api/companies?limit=3");
  // Held leads of different fit: the page narrows what it was given, so a stand-in answer is enough.
  const held = real.items.map((c, i) => ({ ...c, status: "held", bucket: "decision", hold_reason: "needs_operator", fit_score: 60 + i * 15, hot: i === 2 }));
  await page.route(/\/api\/companies\?.*bucket=decision/, (route) => route.fulfill({ json: { items: held, total: held.length, limit: 200, offset: 0 } }));
  await page.goto("/w/default/attention");
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  await expect(filters).toBeVisible();
  const tabs = await page.getByRole("tab").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().y)));
  expect(new Set(tabs).size).toBe(1);
  expect(await noSideways(page)).toBe(true);
  await filters.click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await sheet.getByRole("radio", { name: "80+" }).click();
  await expect(sheet.getByRole("button", { name: /^Show 1 / })).toBeVisible();
  await sheet.getByRole("button", { name: /^Show / }).click();
  const chip = page.getByRole("button", { name: "Remove filter Fit 80+" });
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(chip).toHaveCount(0);
  await page.getByRole("button", { name: /^Sort:/ }).click();
  await page.getByRole("dialog", { name: "Sort" }).getByRole("radio", { name: "A to Z" }).click();
  await expect(page.getByRole("button", { name: "Sort: A to Z" })).toBeVisible();
});
