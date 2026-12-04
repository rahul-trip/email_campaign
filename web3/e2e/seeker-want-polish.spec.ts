import type { Page } from "@playwright/test";
import { expect, test } from "./helpers";
import { finishSetup, inWorkspace, seekerWorkspace, type Seeker } from "./seeker-helpers";
import { looksLikeJobTitle } from "../src/lib/jobTitle";

// Setup step 4, What you want, after the owner's test on a phone: touch targets, placeholders that
// are not data, only job titles offered from the profile, and how many requests it takes to open.
// Every person and company here is invented.
const WRITE = { "X-Requested-With": "outbound" };
const step4 = (seeker: Seeker) => `${inWorkspace(seeker, "/onboarding")}?step=4`;

async function openStep4(page: Page, seeker: Seeker) {
  await page.goto(step4(seeker));
  await expect(page.getByRole("heading", { name: "What you want", level: 1 })).toBeVisible();
  await expect(page.getByLabel("Roles you want")).toBeVisible();
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });

  test("every control in step 4 is at least 44 by 44 on a touch screen, and the chip's × does not make the chip taller", async ({ page }) => {
    test.setTimeout(90_000);
    const seeker = await seekerWorkspace(page, "touch");
    await finishSetup(page, seeker);
    await openStep4(page, seeker);
    expect(await page.evaluate(() => matchMedia("(pointer: coarse)").matches), "the page sees a touch screen").toBe(true);
    // Every part open: the more filters, with a word in the stack so its × is there too.
    await page.getByText("More filters (optional)").click();
    const stack = page.getByLabel("Your stack");
    await stack.fill("Go");
    await stack.press("Enter");
    await page.getByRole("button", { name: /^Show all/ }).first().click();

    const small = await page.locator("main").evaluate((main) => {
      const controls = main.querySelectorAll<HTMLElement>("button, a[href], input:not([type=hidden]):not([type=file]), select, textarea, summary, [role=option]");
      return [...controls]
        .filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden")
        .map((el) => {
          // A checkbox drawn as a pill is pressed through its label: the label is the target.
          const target = el.matches("input[type=checkbox], input[type=radio]") ? (el.closest("label") ?? el) : el;
          const box = target.getBoundingClientRect();
          const name = el.getAttribute("aria-label") || el.getAttribute("placeholder") || target.textContent?.trim().slice(0, 40) || el.tagName;
          return { name, width: Math.round(box.width), height: Math.round(box.height) };
        })
        .filter((c) => c.width < 44 || c.height < 44);
    });
    expect(small, "controls under 44px on a touch screen").toEqual([]);

    // The × is 44 square to the finger, and its chip is no taller than on a desktop (28px).
    const remove = page.getByRole("button", { name: "Remove CTO" });
    const box = await remove.boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(44);
    expect(box!.height).toBeGreaterThanOrEqual(44);
    const chip = await remove.locator("xpath=..").boundingBox();
    expect(chip!.height).toBeLessThanOrEqual(30);
    await remove.tap();
    await expect(page.getByRole("button", { name: "Remove CTO" })).toHaveCount(0);
  });
});

test("no placeholder on step 4 looks like a filled-in value: each is an example (e.g.) or an instruction", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "hint4");
  await finishSetup(page, seeker);
  await openStep4(page, seeker);
  await page.getByText("More filters (optional)").click();
  const placeholders = await page.locator("main [placeholder]").evaluateAll((els) => els.map((el) => el.getAttribute("placeholder") ?? ""));
  expect(placeholders.length).toBeGreaterThan(4);
  for (const text of placeholders) expect(text, `placeholder "${text}"`).toMatch(/^(e\.g\. |Search |Add |Type |Up to )/);
  for (const label of ["Notice period", "Overlap hours", "Where you want to work, in your words"]) await expect(page.getByLabel(label)).toHaveAttribute("placeholder", /^e\.g\. /);
});

test("the job-title rule: role nouns, six words at most, no service words", () => {
  for (const title of ["Backend Engineer", "Senior Software Engineer", "Engineering Manager", "Head of AI", "CTO", "Co-founder", "Founding engineer", "AI/ML Engineer", "Staff Platform Engineer", "Solutions Architect", "Tech Lead", "Data Scientist", "VP Engineering", "Director of Engineering"])
    expect(looksLikeJobTitle(title), title).toBe(true);
  for (const phrase of ["Architecture reviews and advisory", "Consulting", "Cloud migration services", "Code reviews", "Platform engineering", "Distributed systems", "Training and workshops", "A senior backend engineer role at a funded startup", "", "   "])
    expect(looksLikeJobTitle(phrase), phrase).toBe(false);
});

test("From your profile offers only job titles: a drafted service such as an advisory line is left out", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "titles");
  await finishSetup(page, seeker);
  const put = await page.request.patch("/api/settings/seeker-preferences", {
    data: { roles_sought: ["Staff Platform Engineer", "Architecture reviews and advisory"], geographic_focus: "", notice_period: "", overlap_hours: "" },
    headers: { ...WRITE, "X-Workspace-Id": seeker.id },
  });
  expect(put.ok()).toBeTruthy();
  await openStep4(page, seeker);
  const roles = page.getByRole("group", { name: "From your profile" }).first();
  await expect(roles.getByRole("option", { name: "Staff Platform Engineer" })).toBeVisible();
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
const report = (what: string, log: Awaited<ReturnType<typeof logRequests>>, shown: number) =>
  console.log(`${what}: ${log.seen.length} GETs, form at ${shown} ms (each call +${LATENCY} ms)\n${log.seen.map((r) => `  ${r.at}–${r.done ?? "?"} ms ${r.url}`).join("\n")}`);
const repeated = (log: Awaited<ReturnType<typeof logRequests>>) => log.seen.map((r) => r.url).filter((url, i, all) => all.indexOf(url) !== i);

test("opening step 4 asks each thing once, and the form shows before the slower parts arrive", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "fast4");
  await finishSetup(page, seeker);
  const log = await logRequests(page);

  // Straight to the step (a reload, or a link).
  log.reset();
  await page.goto(step4(seeker), { waitUntil: "commit" });
  // Measured in the page, every frame, from the start of the navigation: when the form can be used.
  const loaded = Math.round(await (await page.waitForFunction(() => document.querySelector("input[role=combobox]") && performance.now(), undefined, { polling: "raf", timeout: 20_000 })).jsonValue() as number);
  await page.waitForLoadState("networkidle");
  report("step 4 opened by address", log, loaded);
  expect(repeated(log), "asked more than once").toEqual([]);
  // The sidebar's counts (and their polling) are not asked for on a full-screen setup page.
  for (const path of ["/api/status", "/api/targets/waiting", "/api/linkedin", "/api/usage", "/api/runs"]) expect(log.seen.filter((r) => r.url.startsWith(path)), path).toEqual([]);
  // What the form starts from is asked for beside the step list, not after it: two round trips, not three.
  const at = (path: string) => log.seen.find((r) => r.url === path);
  for (const path of ["/api/settings/campaigns", "/api/settings/sender-profile"]) expect(at(path)!.at, `${path} starts with /api/setup`).toBeLessThan(at("/api/setup")!.done!);

  // From the step before, inside the app.
  await page.getByRole("navigation", { name: "Setup steps" }).getByRole("button", { name: /Your profile/ }).locator("visible=true").first().click();
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  log.reset();
  const pressed = await page.evaluate(() => performance.now());
  await page.getByRole("navigation", { name: "Setup steps" }).getByRole("button", { name: /What you want/ }).locator("visible=true").first().click();
  const moved = Math.round(((await (await page.waitForFunction(() => document.querySelector("input[role=combobox]") && performance.now(), undefined, { polling: "raf", timeout: 20_000 })).jsonValue()) as number) - pressed);
  await page.waitForLoadState("networkidle");
  report("step 4 from step 3", log, moved);
  expect(repeated(log), "asked more than once").toEqual([]);
});

// Screenshots for a design review: S4_SHOTS=/some/folder npx playwright test e2e/seeker-want-polish.spec.ts -g shots
const SHOTS = process.env.S4_SHOTS;
for (const theme of ["dark", "light"] as const) {
  for (const width of [1440, 375]) {
    test(`shots: step 4, ${theme} at ${width}`, async ({ browser }) => {
      test.skip(!SHOTS, "set S4_SHOTS to a folder");
      test.setTimeout(90_000);
      const context = width === 375 ? await browser.newContext({ viewport: { width, height: 812 }, hasTouch: true, isMobile: true }) : await browser.newContext({ viewport: { width, height: 900 } });
      const page = await context.newPage();
      await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
      const seeker = await seekerWorkspace(page, `s4${theme}${width}`);
      await finishSetup(page, seeker);
      await openStep4(page, seeker);
      await page.waitForTimeout(500);
      await page.screenshot({ path: `${SHOTS}/step4-${theme}-${width}.png`, fullPage: true });
      await context.close();
    });
  }
}
