/**
 * Wide screens: the company list on Approve and on Network hides to a narrow rail and comes back,
 * and the choice is kept on this device. Your call shows a fit ring above a card's buttons, and no
 * ring for a lead with no score. Network sorts by best score in every state.
 */
import type { Page } from "@playwright/test";
import { addTarget, expect, leadOf, makeDrafts, signIn, test, track, unique } from "./helpers";

test("Approve: the list hides to a rail, the draft takes the width, and it stays hidden after a reload", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  await makeDrafts(api, [unique("rail-a"), unique("rail-b")]);
  await page.goto("/w/default/review");
  const queue = page.getByRole("navigation", { name: /to approve$/ });
  await expect(queue).toBeVisible();
  const hide = page.getByRole("button", { name: /^Hide the list of/ });
  await expect(hide).toHaveAttribute("aria-expanded", "true");
  const before = (await page.getByRole("textbox", { name: "Message" }).boundingBox())!.width;
  await hide.click();
  await expect(queue).toHaveCount(0);
  const show = page.getByRole("button", { name: /^Show the list of/ });
  await expect(show).toBeFocused();
  await expect(show).toHaveAttribute("aria-expanded", "false");
  expect((await page.getByRole("textbox", { name: "Message" }).boundingBox())!.width).toBeGreaterThan(before + 100);

  await page.reload();
  await expect(page.getByRole("button", { name: /^Show the list of/ })).toBeVisible();
  await expect(queue).toHaveCount(0);
  await page.getByRole("button", { name: /^Show the list of/ }).press("Enter");
  await expect(queue).toBeVisible();
  await expect(page.getByRole("button", { name: /^Hide the list of/ })).toBeFocused();
});

const row = (id: string) => ({
  company_name: `Company ${id}`,
  company_status: "ready",
  failure_kind: null,
  country_code: "US",
  domain: `${id}.example`,
  fit_score: 80,
  fit_reason: "Builds what you do",
  hot: false,
  person: "Person One",
  title: "Head of Operations",
  profile: "https://www.linkedin.com/in/example",
  item: { company_id: id, contact_id: `p-${id}`, created_at: "2026-12-01T10:00:00Z", edited: false, id: `m-${id}`, issues: [], message: "Hello there", note: "Hi, a short note", sent_at: null, state: "sent" },
});

async function serveLinkedIn(page: Page, asked: string[]) {
  await page.route("**/api/linkedin?**", (r) => {
    asked.push(r.request().url());
    return r.fulfill({ json: { items: [row("a"), row("b")], total: 2 } });
  });
}

test("Network: the list hides and comes back, and Sent sorts by best score by default", async ({ page }) => {
  await track(page);
  await signIn(page);
  const asked: string[] = [];
  await serveLinkedIn(page, asked);
  await page.goto("/w/default/linkedin?state=sent", { waitUntil: "networkidle" });
  expect(asked.some((u) => u.includes("sort=fit"))).toBe(true);
  expect(asked.some((u) => u.includes("sort=newest"))).toBe(false);

  const queue = page.getByRole("navigation", { name: /with messages$/ });
  await expect(queue).toBeVisible();
  await page.getByRole("button", { name: /^Hide the list of/ }).click();
  await expect(queue).toHaveCount(0);
  await page.reload({ waitUntil: "networkidle" });
  await expect(queue).toHaveCount(0);
  await page.getByRole("button", { name: /^Show the list of/ }).click();
  await expect(queue).toBeVisible();
});

test("Your call: a held card shows its fit ring above the button; a lead with no score shows none", { tag: ["@holds"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const scoredId = await addTarget(api, unique("ring-scored"));
  const blankId = await addTarget(api, unique("ring-blank"));
  const scored = (await leadOf(api, scoredId)).company;
  const blank = (await leadOf(api, blankId)).company;
  const held = (c: typeof scored, fit: number | null) => ({ ...c, status: "held", hold_reason: "needs_operator", fit_score: fit });
  await page.route(/\/api\/companies\?.*status=held/, (r) =>
    r.request().url().includes("catch_all_resolving") ? r.fulfill({ json: { items: [], total: 0 } }) : r.fulfill({ json: { items: [held(scored, 82), held(blank, null)], total: 2 } }),
  );
  await page.goto("/w/default/attention?tab=held", { waitUntil: "networkidle" });

  const withScore = page.getByRole("article", { name: scored.name ?? scored.domain });
  const ring = withScore.getByRole("img", { name: "Fit score 82, hot" });
  await expect(ring).toBeVisible();
  // The first held card opens its Resume at form; the button row still sits below the ring.
  const button = withScore.getByRole("button", { name: /^Skip the country rule/ });
  expect((await ring.boundingBox())!.y).toBeLessThan((await button.boundingBox())!.y);

  const without = page.getByRole("article", { name: blank.name ?? blank.domain });
  await expect(without.getByRole("button", { name: /^Skip the country rule/ })).toBeVisible();
  await expect(without.getByRole("img", { name: /^Fit score/ })).toHaveCount(0);
});
