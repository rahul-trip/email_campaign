/**
 * The installable app: the manifest and its icons, the service worker, the offline page, and that
 * the worker never answers an /api request.
 */
import { expect, test } from "@playwright/test";

test.use({ serviceWorkers: "allow" });

test("the manifest is linked and its icons load", { tag: ["@pwa"] }, async ({ page, request }) => {
  await page.goto("/sign-in");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  expect(href).toBe("/manifest.webmanifest");
  const manifest = await (await request.get(href!)).json();
  expect(manifest.display).toBe("standalone");
  for (const icon of manifest.icons) expect((await request.get(icon.src)).status()).toBe(200);
});

test("the service worker registers, controls the page, and offline shows the offline page", { tag: ["@pwa"] }, async ({ page, context }) => {
  await page.goto("/sign-in");
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await page.reload();
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  await context.setOffline(true);
  await page.goto("/w/default/").catch(() => undefined);
  await expect(page.getByRole("heading", { name: "Outbound is offline" })).toBeVisible();
  // An API call is never answered from a cache.
  expect(await page.evaluate(() => fetch("/api/health").then(() => "answered", () => "rejected"))).toBe("rejected");
  await context.setOffline(false);
});
