/** The campaign page suggests a redraft when the profile changed, and never redrafts by itself. */
import { expect, signIn, test } from "./helpers";

test("a changed profile suggests drafting the brief again, after a confirmation", { tag: ["@brief"] }, async ({ page }) => {
  await signIn(page);
  let regenerated = 0;
  let dismissed = 0;
  await page.route(/\/api\/settings\/campaigns$/, async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as Array<Record<string, unknown>>;
    await route.fulfill({
      response,
      json: body.map((c) => ({ ...c, icp_brief: c.icp_brief ?? { keywords: ["grid"] }, brief_profile_changed: dismissed === 0 })),
    });
  });
  await page.route(/\/brief\/regenerate$/, async (route) => {
    regenerated += 1;
    await route.fulfill({ status: 422, contentType: "application/json", body: '{"detail":"no"}' });
  });
  await page.route(/\/brief\/dismiss-refresh$/, async (route) => {
    dismissed += 1;
    await route.fulfill({ json: {} });
  });
  await page.goto("/w/default/campaigns");
  const notice = page.getByTestId("brief-refresh");
  await expect(notice).toContainText("Your profile changed after this was drafted");
  expect(regenerated).toBe(0); // nothing redrafts by itself
  await notice.getByRole("button", { name: /Draft it again/ }).click();
  await expect(page.getByRole("dialog")).toContainText("replaces what you see here");
  await page.getByRole("button", { name: "Cancel" }).click();
  expect(regenerated).toBe(0);
  await notice.getByRole("button", { name: "Keep it as it is" }).click();
  await expect(notice).toHaveCount(0);
  expect(dismissed).toBe(1);
});
