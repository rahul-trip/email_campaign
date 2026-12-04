import { expect, test } from "./helpers";

// A browser with no saved choice follows the computer (decision 67); a choice in the app wins and is kept.
for (const scheme of ["light", "dark"] as const) {
  test.describe(`on a computer set to ${scheme}`, () => {
    test.use({ colorScheme: scheme });

    test("the app follows the computer until someone chooses otherwise, and the choice is kept", async ({ page }) => {
      const theme = () => page.evaluate(() => document.documentElement.getAttribute("data-theme"));
      const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      const signInButton = page.getByRole("button", { name: /sign in/i }).first();
      await page.goto("/sign-in");
      await expect(signInButton).toBeVisible();
      expect(await theme()).toBeNull();
      const system = await background();

      const other = scheme === "light" ? "dark" : "light";
      await page.evaluate((value) => localStorage.setItem("outbound.theme", value), other);
      await page.reload();
      await expect(signInButton).toBeVisible();
      expect(await theme()).toBe(other);
      expect(await background()).not.toBe(system);

      await page.evaluate(() => localStorage.setItem("outbound.theme", "system"));
      await page.reload();
      await expect(signInButton).toBeVisible();
      expect(await theme()).toBeNull();
      expect(await background()).toBe(system);
    });
  });
}
