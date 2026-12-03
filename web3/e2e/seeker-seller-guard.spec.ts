import type { Locator, Page } from "@playwright/test";
import { expect, signIn, test } from "./helpers";

// A seller's screens never say a job seeker's words. (The reverse is covered by the API walk in
// tests/api/test_seeker_words.py; this is what the person actually reads.)
const SEEKER_WORDS = /\b(job search|job seeker|proof-of-work|proof page|open roles?|Notes ready|your résumé|GitHub|looking for a job|hires engineers)\b/i;
// What each page shows once loaded (Today has no heading of its own: its hero is marked).
const PAGES: [string, string, (page: Page) => Locator][] = [
  ["Today", "/", (page) => page.locator("[data-tour=today-hero]")],
  ["Emails ready", "/review", (page) => page.getByRole("heading", { name: "Emails ready" })],
  ["Leads", "/leads", (page) => page.getByRole("heading", { name: "Leads", exact: true })],
  ["Settings", "/settings", (page) => page.getByRole("heading", { name: "Settings", exact: true })],
];

test("a seller workspace shows no job-seeker wording on Today, Emails ready, Leads and Settings", async ({ page }) => {
  test.setTimeout(90_000);
  await signIn(page);
  const base = new URL(page.url()).pathname.replace(/\/$/, "");
  for (const [name, path, loaded] of PAGES) {
    await page.goto(`${base}${path === "/" ? "/" : path}`);
    await expect(loaded(page).first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    const text = await page.locator("body").innerText();
    expect(text, `${name} must not use a job seeker's words`).not.toMatch(SEEKER_WORDS);
  }
  // The navigation says it too.
  const nav = await page.getByRole("navigation").first().innerText();
  expect(nav).not.toMatch(SEEKER_WORDS);
  expect(nav).not.toMatch(/Notes ready|Companies/);
});

test("a seller's settings tabs and company list offer nothing for a job search", async ({ page }) => {
  await signIn(page);
  const base = new URL(page.url()).pathname.replace(/\/$/, "");
  await page.goto(`${base}/settings`);
  await expect(page.getByRole("button", { name: "Your profile" })).toHaveCount(0);
  await expect(page.getByText("Sender profile").first()).toBeVisible();
  await page.goto(`${base}/leads`);
  await expect(page.getByRole("button", { name: "Matching roles" })).toHaveCount(0);
});
