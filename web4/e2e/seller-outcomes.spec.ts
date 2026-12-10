/**
 * Seller outcomes: an account can record what came of it (Replied, Meeting booked, Not now, No),
 * the Accounts table and its Outcome filter show it, and the Scoreboard counts it. A job seeker's
 * screens keep their own four.
 */
import { asJobSeeker, expect, makeDrafts, signIn, test, track, unique } from "./helpers";

test("a seller records an outcome; the column, the filter and the Scoreboard show it", { tag: ["@records"] }, async ({ page }) => {
  test.setTimeout(90_000);
  await track(page);
  const api = await signIn(page);
  const domain = unique("seller-outcome");
  const [draft] = await makeDrafts(api, [domain]);
  const id = draft!.company.id;

  await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
  const card = page.locator('section[aria-labelledby="outcome"]');
  await expect(card.getByRole("button", { name: "Meeting booked" })).toBeVisible();
  await expect(card.getByRole("button", { name: "Not now" })).toBeVisible();
  await expect(card.getByRole("button", { name: "Interview" })).toHaveCount(0);
  await card.getByRole("button", { name: "Meeting booked" }).click();
  const put = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/outcome`) && r.request().method() === "PUT");
  await card.getByRole("button", { name: "Save", exact: true }).click();
  const res = await put;
  expect(res.ok()).toBe(true);
  expect(res.request().postDataJSON()).toEqual({ outcome: "meeting" });
  await expect(page.getByText("Saved. Scoreboard counts it.")).toBeVisible();

  // The Accounts table: an Outcome column, and a filter that takes the seller's words.
  const list = page.waitForResponse((r) => r.url().includes("/api/companies?") && r.url().includes("outcome=meeting"));
  await page.goto(`/w/default/leads?outcome=meeting&q=${encodeURIComponent(domain)}`);
  expect((await list).ok()).toBe(true);
  await expect(page.getByText("Outcome: Meeting booked")).toBeVisible();
  await expect(page.getByText("Meeting booked").first()).toBeVisible();
  const pill = page.getByRole("combobox", { name: /Outcome/ }).first();
  await expect(pill.locator("option", { hasText: "Not now" })).toHaveCount(1);
  await expect(pill.locator("option", { hasText: "Interview" })).toHaveCount(0);

  // The Scoreboard counts it.
  const quality = page.waitForResponse((r) => r.url().includes("/api/reports/quality"));
  await page.goto("/w/default/reports");
  expect((await quality).ok()).toBe(true);
  await expect(page.getByRole("heading", { name: "What came of it" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Meeting booked/ })).toBeVisible();
});

test("a job seeker's Outcome filter keeps its own four", { tag: ["@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  const list = page.waitForResponse((r) => r.url().includes("/api/companies?"));
  await page.goto("/w/default/leads");
  await list;
  const pill = page.getByRole("combobox", { name: /Outcome/ }).first();
  await expect(pill.locator("option", { hasText: "Interview" })).toHaveCount(1);
  await expect(pill.locator("option", { hasText: "Meeting booked" })).toHaveCount(0);
});
