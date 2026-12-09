import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test } from "./helpers";

const noOverflow = (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

for (const kind of ["seller", "job-seeker"]) {
  test(`the logo shows and links home on desktop and phone (${kind})`, async ({ page }) => {
    await signIn(page);
    if (kind === "job-seeker") await asJobSeeker(page);
    await page.setViewportSize({ width: 1400, height: 900 });
    await page.goto("/w/default/settings", { waitUntil: "networkidle" });
    const logo = page.getByTestId("logo-desktop");
    await expect(logo).toBeVisible();
    await expect(logo).toHaveAccessibleName("Outbound home");
    await page.screenshot({ path: `test-results/shell-logo-desktop-${kind}.png`, clip: { x: 0, y: 0, width: 700, height: 160 } });
    await logo.click();
    await expect(page).toHaveURL(/\/w\/default\/?$/);
    await page.setViewportSize({ width: 390, height: 844 });
    const phone = page.getByTestId("logo-phone");
    await expect(phone).toBeVisible();
    expect((await phone.boundingBox())!.width).toBeGreaterThanOrEqual(44);
    await noOverflow(page);
    await page.screenshot({ path: `test-results/shell-logo-phone-${kind}.png`, clip: { x: 0, y: 0, width: 390, height: 120 } });
  });
}

test("dark mode screenshots and the switcher still opens", async ({ page }) => {
  await signIn(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.screenshot({ path: "test-results/shell-logo-desktop-dark.png", clip: { x: 0, y: 0, width: 700, height: 160 } });
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /Switch workspace/ }).first().click();
  await expect(page.getByRole("menu").or(page.getByRole("listbox")).or(page.getByRole("dialog")).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "test-results/shell-logo-phone-dark.png", clip: { x: 0, y: 0, width: 390, height: 120 } });
});
