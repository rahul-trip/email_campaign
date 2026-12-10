/**
 * The collapsible sidebar, the grouped menu and the phone's More sheet (docs/USER_MANUAL.md, "The menu").
 * Desktop at 1400x900 unless said; phone at 390x844. Words come from the dictionary, never literals.
 */
import type { Page } from "@playwright/test";
import { DICTIONARY } from "../src/mode/dictionary";
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

const KEY = "outbound.web4.sidebar";
const aside = (page: Page) => page.locator("aside#sidebar");
const width = async (page: Page) => Math.round((await aside(page).boundingBox())!.width);
const open = async (page: Page, w = 1400, h = 900, path = "/w/default/") => {
  await track(page);
  await signIn(page);
  await page.setViewportSize({ width: w, height: h });
  await page.goto(path, { waitUntil: "networkidle" });
};
const noMailbox = (page: Page) => page.route("**/api/mailboxes", (r) => (r.request().method() === "GET" ? r.fulfill({ json: [] }) : r.fallback()));
const W = DICTIONARY.customer;

test("expanded by default at 1400: 248px, headings and labels showing, one Main landmark", async ({ page }) => {
  await open(page);
  expect(await width(page)).toBe(248);
  await expect(page.locator('[data-sidebar="expanded"]')).toHaveCount(1);
  const toggle = page.getByTestId("sidebar-toggle");
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(toggle).toHaveAttribute("aria-controls", "sidebar");
  await expect(toggle).toHaveAccessibleName("Sidebar");
  for (const h of ["Work", "Find", "Learn"]) await expect(aside(page).getByText(h, { exact: true })).toBeVisible();
  await expect(aside(page).getByText(W.toApprove, { exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(1);
  await expect(page.getByRole("navigation", { name: "Tabs" })).toHaveCount(0);
});

test("a rail by default at 1100, and the links keep their names", async ({ page }) => {
  await open(page, 1100, 800);
  await expect.poll(() => width(page)).toBe(64);
  await expect(page.getByTestId("sidebar-toggle")).toHaveAttribute("aria-expanded", "false");
  await expect(aside(page).getByText("Work", { exact: true })).toBeAttached();
  await expect(aside(page).getByRole("link", { name: new RegExp(`^${W.toApprove}`) })).toBeAttached();
  const label = aside(page).getByRole("link", { name: new RegExp(`^${W.toApprove}`) }).first().getByText(W.toApprove, { exact: true }).first();
  await expect.poll(async () => (await label.boundingBox())?.width ?? 0).toBeLessThanOrEqual(1);
});

test("the toggle folds and restores, is remembered per person and beats the width default", async ({ page }) => {
  await open(page);
  await page.getByTestId("sidebar-toggle").click();
  await expect.poll(() => width(page)).toBe(64);
  const stored = await page.evaluate((k) => JSON.parse(localStorage.getItem(k) ?? "{}"), KEY);
  expect(Object.values(stored)).toEqual(["rail"]);
  await page.reload({ waitUntil: "networkidle" });
  expect(await width(page)).toBe(64);
  await page.setViewportSize({ width: 1500, height: 900 });
  expect(await width(page)).toBe(64);
  await page.getByTestId("sidebar-toggle").click();
  await expect.poll(() => width(page)).toBe(248);
});

test("the [ key folds the sidebar, but not while typing, with a modifier or with a dialog open", async ({ page }) => {
  await open(page);
  await page.keyboard.press("[");
  await expect.poll(() => width(page)).toBe(64);
  await page.keyboard.press("Control+[");
  await page.keyboard.press("Meta+[");
  await page.waitForTimeout(300);
  expect(await width(page)).toBe(64);
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("[");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(300);
  expect(await width(page)).toBe(64);
  await page.keyboard.press("[");
  await expect.poll(() => width(page)).toBe(248);
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Keyboard shortcuts" })).toContainText("Collapse or expand the sidebar");
});

test("reduced motion: the grid snaps; normal motion animates the grid columns", async ({ page }) => {
  await open(page);
  const prop = () => page.locator("[data-sidebar]").evaluate((el) => getComputedStyle(el).transitionProperty);
  expect(await prop()).toContain("grid-template-columns");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.getByTestId("sidebar-toggle").click();
  await expect.poll(() => width(page), { timeout: 1000 }).toBe(64);
});

test("rail tooltips name the place, sit to its right and close on Escape", async ({ page }) => {
  await open(page, 1100, 800);
  const link = page.locator('[data-tour="nav-review"]:visible');
  await link.hover();
  const tip = page.getByRole("tooltip");
  await expect(tip).toContainText(W.toApprove);
  const [t, l] = [(await tip.boundingBox())!, (await link.boundingBox())!];
  expect(t.x).toBeGreaterThanOrEqual(l.x + l.width);
  await page.keyboard.press("Escape");
  await expect(tip).toHaveCount(0);
  await page.mouse.move(700, 400);
  await link.focus();
  await expect(page.getByRole("tooltip")).toContainText(W.toApprove);
});

test("rail badges keep their counts and read out", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.route(/\/api\/linkedin\?/, (route) => route.fulfill({ json: { items: [], total: 120, showing: 0, offset: 0, limit: 1, next_offset: null, truncated: false, note: null } }));
  await page.setViewportSize({ width: 1100, height: 800 });
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  // The name starts with the place's name even when a count follows it.
  const link = aside(page).getByRole("link", { name: /^LinkedIn network/ });
  await expect(link).toContainText("99+");
  await expect(link).toContainText("120 LinkedIn messages waiting");
});

test("the mailbox warning dot and its tip work in the rail", async ({ page }) => {
  await track(page);
  await signIn(page);
  await noMailbox(page);
  await page.setViewportSize({ width: 1100, height: 800 });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const link = aside(page).getByRole("link", { name: /Settings/ }).filter({ has: page.getByTestId("nav-warn") });
  await expect(link.getByTestId("nav-warn")).toBeVisible();
  await expect(page.getByTestId("nav-warn-tip")).toBeHidden();
  await link.hover();
  await expect(page.getByTestId("nav-warn-tip")).toBeVisible();
  await expect(page.getByTestId("nav-warn-tip")).toHaveText("Mailbox not connected. Connect it in Settings.");
});

test("in the rail the switcher, logo and avatar still work", async ({ page }) => {
  await open(page, 1100, 800);
  await expect(page.getByTestId("logo-desktop")).toBeVisible();
  await expect(page.getByTestId("logo-desktop")).toHaveAccessibleName("Outbound home");
  await aside(page).getByRole("button", { name: /Switch workspace/ }).click();
  const menu = page.getByRole("menu", { name: "Your workspaces" });
  await expect(menu).toBeVisible();
  await expect(menu).toContainText(DICTIONARY.customer.name);
  const box = (await menu.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(1100);
  await expect(aside(page).getByText("operator@e2e.example")).not.toBeInViewport();
});

for (const kind of ["seller", "job-seeker"] as const) {
  test(`groups and order (${kind}); Settings is pinned at the bottom`, async ({ page }) => {
    await track(page);
    await signIn(page);
    if (kind === "job-seeker") await asJobSeeker(page);
    await page.setViewportSize({ width: 1400, height: 900 });
    await page.goto("/w/default/", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link").first()).toBeVisible();
    const w = kind === "seller" ? DICTIONARY.customer : DICTIONARY.job;
    const names =(await page.getByRole("navigation", { name: "Main" }).getByRole("link").allInnerTexts()).map((n) => n.trim());
    const order = [w.home, w.toApprove, w.linkedin, w.needsYou, w.next, w.leads, w.searches, ...(kind === "job-seeker" ? [w.jobs] : []), w.criteria, w.reports, "Settings"];
    order.forEach((label, i) => expect(names[i], label).toContain(label));
    expect(names.length).toBe(order.length);
    const last = (await page.getByRole("navigation", { name: "Main" }).getByRole("link").last().boundingBox())!;
    const a = (await aside(page).boundingBox())!;
    expect(a.y + a.height - (last.y + last.height)).toBeLessThan(100);
    // The long label stays on one line.
    const crit = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: new RegExp(`^${w.criteria}`) });
    const h = (await crit.boundingBox())!.height;
    expect(h).toBeLessThan(48);
  });
}

test("Tab order: logo, switcher, toggle, then the first place", async ({ page }) => {
  await open(page);
  await page.getByTestId("logo-desktop").focus();
  await page.keyboard.press("Tab");
  await expect(aside(page).getByRole("button", { name: /Switch workspace/ })).toBeFocused();
  await page.keyboard.press("Tab");
  const toggle = page.getByTestId("sidebar-toggle");
  await expect(toggle).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(aside(page).getByRole("link", { name: new RegExp(`^${W.home}`) })).toBeFocused();
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(toggle).toBeFocused();
});

test("tour anchors exist expanded and folded, and on a phone fall back to More", async ({ page }) => {
  await open(page);
  const ids = ["nav-today", "nav-review", "nav-attention", "nav-leads", "nav-runs", "nav-campaigns"];
  for (const id of ids) await expect(page.locator(`[data-tour="${id}"]:visible`)).toHaveCount(1);
  await page.getByTestId("sidebar-toggle").click();
  await expect.poll(() => width(page)).toBe(64);
  for (const id of ids) {
    const b = (await page.locator(`[data-tour="${id}"]:visible`).boundingBox())!;
    expect(b.width).toBeGreaterThan(0);
    expect(b.height).toBeGreaterThan(0);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const id of ["nav-today", "nav-review", "nav-attention", "nav-more"]) await expect(page.locator(`[data-tour="${id}"]:visible`)).toHaveCount(1);
  await expect(page.locator('[data-tour="nav-leads"]:visible')).toHaveCount(0);
});

for (const kind of ["seller", "job-seeker"] as const) {
  test(`phone: four tabs and a More sheet that closes on navigate (${kind})`, async ({ page }) => {
    await track(page);
    await signIn(page);
    if (kind === "job-seeker") await asJobSeeker(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/w/default/", { waitUntil: "networkidle" });
    const w = kind === "seller" ? DICTIONARY.customer : DICTIONARY.job;
    await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
    const tabs = page.getByRole("navigation", { name: "Tabs" });
    const links = await tabs.getByRole("link").allInnerTexts();
    expect(links.length).toBe(4);
    [w.home, w.toApprove, w.linkedin, w.needsYou].forEach((label, i) => expect(links[i]).toContain(label));
    const more = tabs.getByRole("button", { name: /More/ });
    await expect(more).toHaveAttribute("aria-haspopup", "dialog");
    await expect(more).toHaveAttribute("aria-expanded", "false");
    await more.click();
    const sheet = page.getByRole("dialog", { name: "More" });
    await expect(sheet).toBeVisible();
    await expect(more).toHaveAttribute("aria-expanded", "true");
    for (const label of [w.next, w.leads, w.searches, w.criteria, w.reports, "Settings"]) await expect(sheet.getByRole("link", { name: new RegExp(`^${label}`) })).toBeVisible();
    if (kind === "job-seeker") await expect(sheet.getByRole("link", { name: new RegExp(`^${w.jobs}`) })).toBeVisible();
    else await expect(sheet.getByRole("link", { name: new RegExp(`^${DICTIONARY.job.jobs}`) })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
    await expect(more).toBeFocused();
    await more.click();
    await sheet.getByRole("link", { name: new RegExp(`^${w.reports}`) }).click();
    await expect(sheet).toBeHidden();
    await expect(page).toHaveURL(/\/reports/);
    await expect(more).toHaveAttribute("aria-expanded", "false");
  });
}

test("phone: the mailbox warning shows on More and as a line in the sheet", async ({ page }) => {
  await track(page);
  await signIn(page);
  await noMailbox(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const more = page.getByRole("navigation", { name: "Tabs" }).getByRole("button", { name: /More/ });
  await expect(more).toContainText("Mailbox not connected");
  await more.click();
  await expect(page.getByRole("dialog", { name: "More" })).toContainText("Mailbox not connected. Connect it in Settings.");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
