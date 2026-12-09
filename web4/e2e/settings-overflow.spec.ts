/** No Settings tab sticks out sideways, at desktop and phone width. Real app, invented data. */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track, type Schemas } from "./helpers";

const TABS = ["setup", "sender", "mailboxes", "limits", "team", "plan", "chat", "webhook", "tokens", "me", "security"];

/** The page body (not the top bar, which belongs to the shell) may not reach past the window. */
async function culprits(page: Page): Promise<string> {
  return page.evaluate(() => {
    const w = window.innerWidth;
    return [...document.querySelectorAll("main, main *")]
      .map((e) => ({ e, r: e.getBoundingClientRect() }))
      .filter(({ r }) => r.width > 0 && r.right > w + 0.5)
      .sort((a, b) => b.r.right - a.r.right)
      .slice(0, 5)
      .map(({ e, r }) => `${e.tagName}.${String((e as HTMLElement).className).slice(0, 80)} right=${Math.round(r.right)}`)
      .join(" | ");
  });
}

for (const kind of ["seller", "job_seeker"] as const) {
  test(`settings tabs do not overflow (${kind})`, async ({ page }) => {
    test.setTimeout(120_000);
    await track(page);
    const first = await signIn(page);
    const made = await first.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name: `Overflow ${kind} ${Date.now().toString(36)}`, kind });
    await signIn(page, undefined, made.slug);
    for (const [width, height] of [[1280, 900], [390, 844]] as const) {
      await page.setViewportSize({ width, height });
      for (const tab of TABS) {
        await page.goto(`/w/${made.slug}/settings?tab=${tab}`);
        await expect(page.getByRole("heading").first()).toBeVisible();
        await page.waitForLoadState("networkidle");
        const found = await culprits(page);
        expect(found, `${tab} at ${width}px`).toBe("");
      }
    }
  });
}
