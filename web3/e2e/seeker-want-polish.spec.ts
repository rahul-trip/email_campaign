import type { Page } from "@playwright/test";
import { expect, test } from "./helpers";
import { addEverything, inWorkspace, SMALL_CONTROLS, withSuggestions, type Seeker } from "./seeker-helpers";
import { looksLikeJobTitle } from "../src/lib/jobTitle";

// Check and confirm (setup step 4) after the owner's test on a phone: touch targets, placeholders
// that are not data, only job titles offered from the profile, and how many requests it takes to
// open. Every person and company here is invented.
const step4 = (seeker: Seeker) => `${inWorkspace(seeker, "/onboarding")}?step=4`;

async function openStep4(page: Page, seeker: Seeker) {
  await page.goto(step4(seeker));
  await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
  await expect(page.getByLabel("Roles you want")).toBeVisible();
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });

  test("every control on Check and confirm is at least 44 by 44 on a touch screen, and a chip's × does not make the chip taller", async ({ page }) => {
    test.setTimeout(90_000);
    const seeker = await withSuggestions(page, "touch");
    await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=3`);
    await addEverything(page);
    expect(await page.evaluate(() => matchMedia("(pointer: coarse)").matches), "the page sees a touch screen").toBe(true);
    await page.getByText("Use your own chat assistant").click();
    expect(await page.locator("main").evaluate(SMALL_CONTROLS), "controls under 44px on a touch screen").toEqual([]);
    const remove = page.getByRole("button", { name: "Remove CTO" });
    const box = (await remove.boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
    expect((await remove.locator("xpath=..").boundingBox())!.height).toBeLessThanOrEqual(30);
    await remove.tap();
    await expect(page.getByRole("button", { name: "Remove CTO" })).toHaveCount(0);
  });
});

test("no placeholder on Check and confirm looks like a filled-in value: each is an example (e.g.) or an instruction", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "hint4");
  await openStep4(page, seeker);
  const placeholders = await page.locator("main [placeholder]").evaluateAll((els) => els.filter((el) => !el.closest("[data-testid=own-assistant]")).map((el) => el.getAttribute("placeholder") ?? "")); // the JSON box shows its format
  expect(placeholders.length).toBeGreaterThan(4);
  for (const text of placeholders) expect(text, `placeholder "${text}"`).toMatch(/^(e\.g\. |Search |Add |Type |Up to )/);
  for (const label of ["Notice period", "Overlap hours", "Kind of company", "What to avoid"]) await expect(page.getByLabel(label)).toHaveAttribute("placeholder", /^e\.g\. /);
});

test("the job-title rule: role nouns, six words at most, no service words", () => {
  for (const title of ["Backend Engineer", "Senior Software Engineer", "Engineering Manager", "Head of AI", "CTO", "Co-founder", "Founding engineer", "AI/ML Engineer", "Staff Platform Engineer", "Solutions Architect", "Tech Lead", "Data Scientist", "VP Engineering", "Director of Engineering"])
    expect(looksLikeJobTitle(title), title).toBe(true);
  for (const phrase of ["Architecture reviews and advisory", "Consulting", "Cloud migration services", "Code reviews", "Platform engineering", "Distributed systems", "Training and workshops", "A senior backend engineer role at a funded startup", "", "   "])
    expect(looksLikeJobTitle(phrase), phrase).toBe(false);
});

test("Roles you want offers the headline from the profile only when it is a job title", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "titles");
  await openStep4(page, seeker);
  const headline = page.getByRole("textbox", { name: "Headline" });
  await headline.fill("Staff Platform Engineer");
  await page.getByLabel("Roles you want").click();
  await expect(page.getByRole("group", { name: "From your profile" }).first().getByRole("option", { name: "Staff Platform Engineer" })).toBeVisible();
  await headline.fill("Architecture reviews and advisory");
  await page.getByLabel("Roles you want").click();
  await expect(page.getByRole("option", { name: /Architecture reviews/ })).toHaveCount(0);
});

/** A production-like round trip: every API call here waits this long before it reaches the server. */
const LATENCY = 400;

/** What the page asks the server: each GET under /api, with when it started and ended. Every call is delayed by LATENCY. */
async function logRequests(page: Page) {
  const seen: { url: string; at: number; done?: number }[] = [];
  let start = Date.now();
  await page.route("**/api/**", async (route) => {
    await new Promise((r) => setTimeout(r, LATENCY));
    await route.continue();
  });
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (request.method() === "GET" && url.pathname.startsWith("/api/")) seen.push({ url: url.pathname + url.search, at: Date.now() - start });
  });
  page.on("requestfinished", (request) => {
    const url = new URL(request.url());
    const row = seen.find((r) => r.url === url.pathname + url.search && r.done === undefined);
    if (row) row.done = Date.now() - start;
  });
  return {
    seen,
    reset: () => {
      seen.length = 0;
      start = Date.now();
    },
  };
}
const repeated = (log: Awaited<ReturnType<typeof logRequests>>) => log.seen.map((r) => r.url).filter((url, i, all) => all.indexOf(url) !== i);

test("opening Check and confirm asks each thing once, and never the sidebar's counts", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await withSuggestions(page, "fast4");
  const log = await logRequests(page);
  log.reset();
  await page.goto(step4(seeker), { waitUntil: "commit" });
  await page.waitForFunction(() => document.querySelector("input[role=combobox]"), undefined, { polling: "raf", timeout: 20_000 });
  await page.waitForLoadState("networkidle");
  console.log(`step 4 by address: ${log.seen.length} GETs\n${log.seen.map((r) => `  ${r.at}–${r.done ?? "?"} ms ${r.url}`).join("\n")}`);
  expect(repeated(log), "asked more than once").toEqual([]);
  for (const path of ["/api/status", "/api/targets/waiting", "/api/linkedin", "/api/usage", "/api/runs"]) expect(log.seen.filter((r) => r.url.startsWith(path)), path).toEqual([]);
  // What the form starts from is asked for beside the step list, not after it.
  const at = (path: string) => log.seen.find((r) => r.url === path);
  for (const path of ["/api/settings/campaigns", "/api/settings/sender-profile"]) expect(at(path)!.at, `${path} starts with /api/setup`).toBeLessThan(at("/api/setup")!.done!);
});
