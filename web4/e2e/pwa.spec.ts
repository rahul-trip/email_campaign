/**
 * The installable app: the manifest and its icons, the service worker, the offline page, and that
 * the worker never answers an /api request; and the install panel in Settings → Name & look.
 */
import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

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
  await expect(page.getByRole("heading", { name: "You're offline" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Waiting for a connection…");
  // An API call is never answered from a cache.
  expect(await page.evaluate(() => fetch("/api/health").then(() => "answered", () => "rejected"))).toBe("rejected");
  await context.setOffline(false);
});

test("Settings offers to install only when the browser does, and the button opens its prompt", { tag: ["@pwa"] }, async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/settings?tab=me");
  await expect(page.getByRole("heading", { name: "Appearance" })).toBeVisible();
  // A browser that offers nothing (Playwright's Chrome on its own): no panel at all.
  await expect(page.getByRole("heading", { name: "Outbound app" })).toHaveCount(0);

  // A browser that offers to install: a stand-in for Chrome's own event, sent once the app is up.
  await page.addInitScript(() => {
    addEventListener("load", () => {
      const offer = new Event("beforeinstallprompt", { cancelable: true }) as Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };
      offer.prompt = async () => {
        (window as unknown as { __prompted: boolean }).__prompted = true;
        dispatchEvent(new Event("appinstalled"));
      };
      offer.userChoice = Promise.resolve({ outcome: "accepted" });
      dispatchEvent(offer);
    });
  });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Outbound app" })).toBeVisible();
  await page.getByRole("button", { name: "Install app" }).click();
  expect(await page.evaluate(() => (window as unknown as { __prompted?: boolean }).__prompted)).toBe(true);
  await expect(page.getByText("Installed. Open Outbound from your home screen or dock.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Install app" })).toHaveCount(0);
});
