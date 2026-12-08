// Helpers for live testing on production (docs/technical/quality/live-testing.md).
// A persistent Chrome profile keeps the sign-in between scripts, so a person signs in once by hand
// and no password is ever typed, read or stored by a script. Profiles live OUTSIDE the repo.
//
//   LIVE_URL=https://reachout.thehumanfriend.com/w/<slug> LIVE_PROFILE=person HEADED=1 node my-check.mjs
//
// my-check.mjs:
//   import { open, go, text, shot } from "/abs/path/web4/scripts/live-browser.mjs";
//   const { ctx, page } = await open();
//   await go(page, "/runs"); console.log(await text(page, 800)); await ctx.close();
import { chromium } from "@playwright/test";
import { homedir } from "node:os";
import { mkdirSync } from "node:fs";

export const BASE = process.env.LIVE_URL ?? "https://reachout.thehumanfriend.com";
const DIR = process.env.LIVE_PROFILE_DIR ?? `${homedir()}/.outbound-live`;
export const SHOTS = `${DIR}/shots`;
mkdirSync(SHOTS, { recursive: true });

/** Chrome with the named profile ("person" or "staff"); headless unless HEADED=1. */
export async function open(profile = process.env.LIVE_PROFILE ?? "person") {
  const headed = process.env.HEADED === "1";
  const ctx = await chromium.launchPersistentContext(`${DIR}/${profile}`, {
    channel: "chrome",
    headless: !headed,
    slowMo: headed ? 200 : 0,
    viewport: { width: 1400, height: 900 },
  });
  const page = ctx.pages()[0] ?? (await ctx.newPage());
  return { ctx, page };
}

/** Go to a path under BASE; on a sign-in page, wait up to ten minutes for the person to sign in. */
export async function go(page, path) {
  await page.goto(BASE + path);
  for (let i = 0; i < 60 && /sign-?in|login/.test(page.url()); i++) {
    if (i === 0) console.log("WAITING for a person to sign in in the Chrome window");
    await page.waitForTimeout(10000);
  }
  await page.waitForTimeout(2500);
}

/** The page's main text, cut short: read this instead of screenshots to save tokens. */
export async function text(page, max = 3000) {
  const main = page.locator("main").first();
  const t = (await main.count()) ? await main.innerText() : await page.locator("body").innerText();
  return t.replace(/\s+\n/g, "\n").slice(0, max);
}

/** A screenshot for a person to look at; agents report the path, not the image. */
export async function shot(page, name) {
  const path = `${SHOTS}/${name}.png`;
  await page.screenshot({ path, fullPage: true });
  return path;
}
