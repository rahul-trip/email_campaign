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

/** The top bar fits at every desktop width and on a phone: no sideways scroll, no overlap, avatar inside. */
for (const mailbox of [false, true]) {
  test(`top bar fits (${mailbox ? "with" : "no"} mailbox)`, async ({ page }, info) => {
    test.setTimeout(180_000);
    await track(page);
    await signIn(page);
    const rows = mailbox ? [{ id: "m1", address: "me@example.test", status: "ok", is_default: true, provider: "imap" }] : [];
    await page.route("**/api/mailboxes", (r) => (r.request().method() === "GET" ? r.fulfill({ json: rows }) : r.fallback()));
    for (const theme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: theme });
      for (const [width, height] of [[768, 800], [900, 800], [1024, 800], [1100, 800], [1280, 900], [1440, 900], [390, 844]] as const) {
        await page.setViewportSize({ width, height });
        await page.goto("/w/default/leads", { waitUntil: "networkidle" });
        if (width === 1024) {
          await page.goto("/w/default/review", { waitUntil: "networkidle" });
          expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `review ${width}px ${theme}`).toBeLessThanOrEqual(0);
        }
        const tag = `${width}px ${theme} ${mailbox ? "mailbox" : "no mailbox"}`;
        const m = await page.evaluate(() => {
          const kids = [...document.querySelector("header")!.children]
            .map((e) => e.getBoundingClientRect())
            .filter((r) => r.width > 0);
          const avatar = document.querySelector('[data-tour="account-menu"]')!.getBoundingClientRect();
          return { sw: document.documentElement.scrollWidth, iw: window.innerWidth, kids: kids.map((r) => [r.left, r.right]), avatarRight: avatar.right, avatarLeft: avatar.left };
        });
        expect(m.sw, `scrollWidth ${tag}`).toBeLessThanOrEqual(m.iw);
        expect(m.avatarLeft, `avatar left ${tag}`).toBeGreaterThanOrEqual(0);
        expect(m.avatarRight, `avatar right ${tag}`).toBeLessThanOrEqual(m.iw);
        const sorted = [...m.kids].sort((a, b) => a[0] - b[0]);
        for (let i = 1; i < sorted.length; i++) expect(sorted[i][0], `overlap ${tag}`).toBeGreaterThanOrEqual(sorted[i - 1][1] - 0.5);
        if (theme === "light" && (width === 1280 || width === 1100)) await page.screenshot({ path: info.outputPath(`bar-${width}-${mailbox}.png`), clip: { x: 0, y: 0, width, height: 80 } });
      }
    }
  });
}
