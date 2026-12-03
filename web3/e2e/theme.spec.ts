import { expect, test } from "./helpers";

test.use({ colorScheme: "light" }); // a computer set to light still starts dark

test("the app is dark until someone chooses otherwise, and the choice is kept", async ({ page }) => {
  const theme = () => page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.goto("/sign-in");
  await expect(page.getByRole("button", { name: /sign in/i }).first()).toBeVisible();
  expect(await theme()).toBe("dark");
  const dark = await background();

  for (const [choice, attribute] of [["light", "light"], ["system", null]] as const) {
    await page.evaluate((value) => localStorage.setItem("outbound.theme", value), choice);
    await page.reload();
    await expect(page.getByRole("button", { name: /sign in/i }).first()).toBeVisible();
    expect(await theme()).toBe(attribute);
    expect(await background()).not.toBe(dark); // this computer is set to light
  }
});
