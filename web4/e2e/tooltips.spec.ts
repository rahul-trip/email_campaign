import type { Page } from "@playwright/test";
import { HINTS } from "../src/lib/hints";
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

const tip = (page: Page) => page.getByRole("tooltip");
const inside = (page: Page) =>
  tip(page).evaluate((el) => {
    const r = el.getBoundingClientRect();
    return r.left >= 0 && r.top >= 0 && r.right <= document.documentElement.clientWidth && r.bottom <= window.innerHeight;
  });

for (const [name, width, height] of [["desktop", 1400, 900], ["phone", 390, 844]] as const) {
  test(`hover and focus show a hint, Escape closes it, nothing clips (${name})`, async ({ page }) => {
    await signIn(page);
    await track(page);
    await page.setViewportSize({ width, height });
    await page.goto("/w/default/", { waitUntil: "networkidle" });
    const bell = page.getByRole("button", { name: /^Notifications/ });
    await bell.hover();
    await expect(tip(page)).toHaveText(HINTS.bell);
    await expect(bell).toHaveAttribute("aria-describedby", /.+/);
    expect(await inside(page)).toBe(true);
    await expect(bell).toHaveAccessibleName(/^Notifications/);
    const box = (await bell.boundingBox())!;
    const clip = { x: Math.max(0, box.x - 260), y: 0, width: Math.min(width - Math.max(0, box.x - 260), 520), height: 140 };
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.screenshot({ path: `test-results/tooltips-${name}-${scheme}.png`, clip });
    }
    await page.emulateMedia({ colorScheme: "light" });
    await page.keyboard.press("Escape");
    await expect(tip(page)).toHaveCount(0);
    await page.mouse.move(5, 500);
    await bell.focus();
    await expect(tip(page)).toHaveText(HINTS.bell);
    await page.keyboard.press("Escape");
    await expect(tip(page)).toHaveCount(0);
  });
}

test("a sidebar nav hint keeps the workspace's own words", async ({ page }) => {
  await signIn(page);
  await track(page);
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByRole("link", { name: /^Prospect/ }).hover();
  await expect(tip(page)).toHaveText(HINTS["nav.customer./runs"]);
  await page.mouse.move(700, 500);
  await asJobSeeker(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByRole("link", { name: /^Discover/ }).hover();
  await expect(tip(page)).toHaveText(HINTS["nav.job./runs"]);
});

test("a long press shows the hint on touch", async ({ page }) => {
  await signIn(page);
  await track(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const bell = page.getByRole("button", { name: /^Notifications/ });
  await bell.dispatchEvent("touchstart");
  await expect(tip(page)).toHaveText(HINTS.bell, { timeout: 3000 });
  await expect(bell).toHaveAccessibleName(/^Notifications/);
});

test("self-explanatory text has no hint", async ({ page }) => {
  await signIn(page);
  await track(page);
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto("/w/default/settings", { waitUntil: "networkidle" });
  await page.getByRole("heading", { level: 1 }).first().hover();
  await page.waitForTimeout(700);
  await expect(tip(page)).toHaveCount(0);
});
