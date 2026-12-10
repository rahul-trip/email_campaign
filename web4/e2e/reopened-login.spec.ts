/** Staff reopened a workspace's setup: the admin who signs in next lands on setup, from any page. */
import { expect, signIn, test, track } from "./helpers";

test("a reopened setup leads every page to setup for an admin", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.route("**/api/setup", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...((await response.json()) as object), reopened: true } });
  });
  for (const path of ["/w/default/", "/w/default/settings"]) {
    await page.goto(path, { waitUntil: "networkidle" });
    await expect(page).toHaveURL(/\/onboarding/);
  }
});
