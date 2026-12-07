/**
 * Safety 3: approving a job seeker's note publishes its public page, so no path may approve one
 * while that page has not been opened. Review (wide and phone) and both onboarding steps.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, writes, type ReviewItem, type Session } from "./helpers";

const ADDRESS = "https://pages.example/p/default/secret-token-123";
const HEADLINE = "Backend engineer who has run grid forecasting";
const APPROVE = /\/approve$/;

let template: ReviewItem;
test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  [template] = (await makeDrafts(await signIn(page), [unique("proof")])) as [ReviewItem];
  await page.close();
});

/** A note that links its not-yet-public page. */
function withPage(): ReviewItem {
  const item = standIn(template, 1, {
    proof_page: {
      state: "draft",
      address: ADDRESS,
      row_version: 1,
      live: false,
      views: 0,
      can_restore: false,
      warnings: [],
      limits: {},
      content: { person: "Alex Rowe", headline: HEADLINE, company: "Stand-in 1", noticed: "You opened a Leeds office.", done: [], facts: [], links: [], facts_hidden: [], looking_for: "Backend roles.", ask: "Could we talk?" },
    },
  });
  item.message.generated_body = `Hi Jane,\n\nI wrote this up for you:\n\n${ADDRESS}\n\nBest,\nAlex\n\n-- \nReply "no" and I will stop.`;
  return item;
}

async function seeker(page: Page): Promise<{ api: Session; item: ReviewItem; approvals: { id: string }[] }> {
  await track(page);
  const api = await signIn(page);
  await asJobSeeker(page);
  const item = withPage();
  const approvals = await serveQueue(page, [item]);
  return { api, item, approvals };
}
const approveButton = (page: Page) => page.getByRole("button", { name: /^Approve & save (draft )?to/ });

async function reviewRefusesUntilSeen(page: Page, approvals: { id: string }[]) {
  await expect(approveButton(page)).toBeDisabled();
  await page.keyboard.press("a");
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("textbox", { name: /^Note/ }).press("ControlOrMeta+Enter");
  expect(await writes(page, APPROVE)).toEqual([]);

  await page.getByRole("button", { name: "See the page first" }).click();
  const preview = page.getByRole("dialog", { name: "Preview of your page" });
  await expect(preview.getByText(HEADLINE)).toBeVisible();
  expect(await writes(page, APPROVE)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(preview).toBeHidden();
  await approveButton(page).click();
  await expect.poll(() => approvals.length).toBe(1);
  expect(await writes(page, APPROVE)).toHaveLength(1);
}

for (const [size, viewport] of [["wide", { width: 1280, height: 800 }], ["phone", { width: 390, height: 844 }]] as const) {
  test(`To approve (${size}): the page is opened before the note can be approved`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const { approvals } = await seeker(page);
    await page.goto("/w/default/review");
    await reviewRefusesUntilSeen(page, approvals);
  });
}

/** Onboarding keeps Approve off until the preview was opened; then it approves once. */
async function onboardingRefusesUntilSeen(page: Page, name: RegExp, approvals: { id: string }[]) {
  const button = page.getByRole("button", { name });
  await expect(button).toBeDisabled();
  await page.keyboard.press("a");
  expect(await writes(page, APPROVE)).toEqual([]);

  await page.getByRole("button", { name: "See the page first" }).first().click();
  const preview = page.getByRole("dialog", { name: "Preview of your page" });
  await expect(preview.getByText(HEADLINE)).toBeVisible();
  expect(await writes(page, APPROVE)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(preview).toBeHidden();
  await expect(button).toBeEnabled();
  expect(approvals).toEqual([]);

  const sent = page.waitForResponse((r) => APPROVE.test(r.url()));
  await button.click();
  await sent;
  await expect(page).toHaveURL(/step=done/);
  expect(approvals.map((a) => a.id)).toEqual(["stand-in-1"]);
}

test("onboarding preview never approves a note whose page was not seen", async ({ page }) => {
  const { approvals } = await seeker(page);
  await page.goto("/w/default/onboarding?step=4");
  await expect(page.getByRole("region", { name: "Sample for Stand-in 1" })).toBeVisible();
  await onboardingRefusesUntilSeen(page, /^Approve & save to drafts/, approvals);
});

test("onboarding mailbox step never approves a note whose page was not seen", async ({ page }) => {
  const { api, item, approvals } = await seeker(page);
  await page.addInitScript(([key, id]) => localStorage.setItem(key!, id!), [`ob.approve.${api.workspace.id}`, item.message.id]);
  await page.goto("/w/default/onboarding?step=5");
  await onboardingRefusesUntilSeen(page, /^Approve & save draft to/, approvals);
});
