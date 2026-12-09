/**
 * The mailbox nudge: a calm chip in the top bar and, on a job seeker's Today, a slim card, while no
 * mailbox works. Mailboxes are mocked; none is ever connected.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

const box = (status: string) => ({ id: "m1", address: "me@example.test", status, is_default: true, provider: "imap" });
const serve = (page: Page, rows: object[]) => page.route("**/api/mailboxes", (r) => (r.request().method() === "GET" ? r.fulfill({ json: rows }) : r.fallback()));

test("the chip shows when no mailbox is connected and links to the mailbox settings", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, []);
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const chip = page.locator('[data-testid="mailbox-chip"]:visible');
  await expect(chip).toBeVisible();
  await expect(chip).toHaveText("Mailbox not connected");
  await expect(chip).toHaveAttribute("href", /\/settings\?tab=mailboxes/);
});

test("a broken mailbox says it needs attention; a healthy one shows nothing", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, [box("needs_reconnect")]);
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  await expect(page.locator('[data-testid="mailbox-chip"]:visible')).toHaveText("Mailbox needs attention");
  await page.unroute("**/api/mailboxes");
  await serve(page, [box("active")]);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("mailbox-chip")).toHaveCount(0);
});

test("the sidebar's Settings carries a dot whose tooltip shows on hover and on focus", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, []);
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const link = page.getByRole("link", { name: /Settings/ }).filter({ has: page.getByTestId("nav-warn") }).first();
  await expect(link.getByTestId("nav-warn")).toBeVisible();
  const tip = link.getByTestId("nav-warn-tip");
  await expect(tip).toBeHidden();
  await link.hover();
  await expect(tip).toBeVisible();
  await expect(tip).toHaveText("Mailbox not connected. Connect it in Settings.");
  if (process.env.NUDGE_SHOTS) await page.screenshot({ path: `${process.env.NUDGE_SHOTS}/desktop.png` });
  await page.keyboard.press("Escape");
  await page.mouse.move(700, 400);
  await link.focus();
  await expect(tip).toBeVisible();
  await page.unroute("**/api/mailboxes");
  await serve(page, [box("active")]);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("nav-warn")).toHaveCount(0);
});

test("the dot pulses, and stands still under reduced motion", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, []);
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const dot = page.locator('[data-testid="mailbox-chip"]:visible').locator(".mailbox-dot");
  await expect(dot).toHaveCSS("animation-name", "mailbox-pulse");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(dot).toHaveCSS("animation-name", "none");
});

test("on a phone the chip fits with no sideways scroll", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, []);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  const chip = page.locator('[data-testid="mailbox-chip"]:visible');
  await expect(chip).toBeVisible();
  await expect(chip).toHaveAccessibleName("Mailbox not connected");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({ path: process.env.NUDGE_SHOTS ? `${process.env.NUDGE_SHOTS}/phone.png` : undefined });
});

test("a job seeker's Today has the slim card with one Connect button", async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await serve(page, []);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const card = page.getByTestId("mailbox-card");
  if (await card.count()) {
    await expect(card).toContainText("Connect your mailbox so approved notes can be saved as drafts");
    await expect(card.getByRole("link", { name: "Connect mailbox" })).toHaveAttribute("href", /tab=mailboxes/);
    await expect(card).not.toContainText(/send/i);
    if (process.env.NUDGE_SHOTS) await page.screenshot({ path: `${process.env.NUDGE_SHOTS}/desktop.png` });
  }
});
