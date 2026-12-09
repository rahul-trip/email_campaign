/**
 * The engine chip's dot pulses only while the engine is idle: running, no run queued or running.
 * Runs and engine are mocked.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track } from "./helpers";

const run = (status: string) => ({ id: "r1", status, created_at: new Date().toISOString(), started_at: new Date().toISOString() });
const serve = async (page: Page, runs: object[], engine?: object) => {
  await page.route("**/api/runs", (r) => (r.request().method() === "GET" ? r.fulfill({ json: runs }) : r.fallback()));
  if (engine) await page.route("**/api/engine", (r) => (r.request().method() === "GET" ? r.fulfill({ json: engine }) : r.fallback()));
};
const open = async (page: Page) => {
  await page.setViewportSize({ width: 1400, height: 900 });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  return page.getByRole("banner").locator("a:visible", { hasText: /^(Engine|Search)/ }).first();
};

test("the dot pulses while the engine is idle, and stands still under reduced motion", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, []);
  const chip = await open(page);
  await expect(chip).toContainText("Engine running");
  const dot = chip.locator(".pulse-dot");
  await expect(dot).toHaveCSS("animation-name", "engine-pulse");
  if (process.env.NUDGE_SHOTS) await page.screenshot({ path: `${process.env.NUDGE_SHOTS}/engine-desktop.png` });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(dot).toHaveCSS("animation-name", "none");
});

test("no pulse while a run is active", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, [run("running")]);
  const chip = await open(page);
  await expect(chip).toContainText("Search running");
  await expect(page.locator(".pulse-dot")).toHaveCount(0);
});

test("no pulse while a run is queued", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, [run("queued")]);
  const chip = await open(page);
  await expect(chip).toContainText("Engine waiting");
  await expect(page.locator(".pulse-dot")).toHaveCount(0);
});

test("no pulse when the engine is stopped", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serve(page, [], { running: false, stopped_by: "workspace", stopped_at: new Date().toISOString() });
  const chip = await open(page);
  await expect(chip).toContainText("Engine stopped");
  await expect(page.locator(".pulse-dot")).toHaveCount(0);
});
