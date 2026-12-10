/**
 * X12 (one polling map) and X8 (one zero-results card), plus X9's hint on a disabled button.
 * Nothing waits on a fixed timer: the page's clock is driven and every step waits on a response or an element.
 */
import { expect, signIn, test } from "./helpers";

test("counts are asked again every 20 seconds and not before", async ({ page }) => {
  await page.clock.install();
  await signIn(page);
  let seen = 0;
  page.on("request", (r) => /\/api\/status(\?|$)/.test(r.url()) && seen++);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const first = seen;
  expect(first).toBeGreaterThan(0);
  await page.clock.fastForward(5_000);
  expect(seen).toBe(first);
  const again = page.waitForResponse((r) => /\/api\/status(\?|$)/.test(r.url()));
  await page.clock.fastForward(20_000);
  await again;
  expect(seen).toBeGreaterThan(first);
});

test("a hidden tab stops asking, and the tab asks at once when it returns", async ({ page }) => {
  await page.clock.install();
  await signIn(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  let seen = 0;
  page.on("request", (r) => /\/api\/status(\?|$)/.test(r.url()) && seen++);
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    Object.defineProperty(document, "hidden", { value: true, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await page.clock.fastForward(65_000);
  expect(seen).toBe(0);
  const back = page.waitForResponse((r) => /\/api\/status(\?|$)/.test(r.url()));
  await page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    Object.defineProperty(document, "hidden", { value: false, configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await back;
});

test("a search that matches nothing gets the one zero-results card, with a way back", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/leads?q=zzz-nothing-matches-this");
  const zero = page.getByTestId("zero-results");
  await expect(zero).toBeVisible();
  await expect(zero).toContainText("match");
  await expect(zero.getByRole("button").first()).toBeVisible();
});

test("a disabled button says why on focus", async ({ page }) => {
  await page.goto("/sign-in");
  const submit = page.getByRole("button", { name: /^sign in$/i });
  await expect(submit).toBeDisabled();
  await submit.locator("xpath=..").focus();
  await expect(page.getByRole("tooltip")).toContainText("Enter your email and password");
});
