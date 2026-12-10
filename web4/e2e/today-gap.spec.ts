/** The Today heading and the Next step box sit close together, on a desktop and on a phone. */
import { asJobSeeker, expect, signIn, test } from "./helpers";

for (const [name, size] of [["desktop", { width: 1400, height: 900 }], ["phone", { width: 390, height: 844 }]] as const) {
  test(`Today heading is close to the Next step box (${name})`, async ({ page }) => {
    await page.setViewportSize(size);
    await signIn(page);
    await asJobSeeker(page);
    await page.goto("/w/default/", { waitUntil: "networkidle" });
    const heading = page.getByRole("heading", { name: /^Good (morning|afternoon|evening)/ });
    const box = page.locator("section[aria-labelledby=next-step]");
    await expect(box).toBeVisible();
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}-${name}.png`, fullPage: true });
    const h = await heading.boundingBox();
    const b = await box.boundingBox();
    expect(b!.y - (h!.y + h!.height)).toBeLessThan(48);
    // The page heading is read aloud only: the greeting above already says what waits.
    await expect(page.getByRole("heading", { level: 1, name: "Your desk" })).toHaveCount(1);
  });
}
