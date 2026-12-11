/**
 * The feedback button in the top bar and its panel: a chip sends at once, words send on Enter, an
 * empty Send is off, refusals are said in plain words, and a read-only viewer has no button.
 * POST /api/feedback is a page.route stand-in, so nothing is stored and no rate limit is reached.
 * The real screenshot capture and the browser's speech recognition are not exercised here.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, STAFF, test, track } from "./helpers";

type Sent = { chip?: string | null; text?: string | null; page: string; context?: { errors?: unknown[]; viewport?: string; browser?: string } };

async function serveFeedback(page: Page, status = 201): Promise<Sent[]> {
  const sent: Sent[] = [];
  await page.route("**/api/feedback", async (route) => {
    sent.push(route.request().postDataJSON() as Sent);
    if (status === 201) return route.fulfill({ status: 201, json: { id: "fb-1" } });
    const code = status === 429 ? "too_many_messages" : status === 413 ? "screenshot_too_big" : "unknown";
    return route.fulfill({ status, json: { code, detail: "raw server words" } });
  });
  return sent;
}

const panel = (page: Page) => page.getByRole("dialog", { name: /Send feedback|Thanks/ });

test("the speech bubble is on Your desk; a chip sends at once with the page and shows Thanks", { tag: ["@feedback"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const sent = await serveFeedback(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const button = page.getByRole("button", { name: "Send feedback", exact: true });
  await expect(button).toBeVisible();
  await button.click();
  await expect(panel(page)).toBeVisible();
  await expect(panel(page).getByText("Tap one to send it now")).toBeVisible();
  // Your desk has no chip of its own: the five common ones only.
  await expect(panel(page).getByRole("button", { name: "This draft is off" })).toHaveCount(0);
  await panel(page).getByRole("button", { name: "Something's broken" }).click();
  await expect(page.getByRole("dialog", { name: "Thanks. Add a detail?" })).toBeVisible();
  await expect(page.getByRole("dialog", { name: "Thanks. Add a detail?" })).toContainText("Something's broken");
  expect(sent).toHaveLength(1);
  expect(sent[0].chip).toBe("Something's broken");
  expect(sent[0].page).toBe("/w/default/");
  expect(sent[0].context?.viewport).toMatch(/^\d+x\d+$/);
  expect(Array.isArray(sent[0].context?.errors)).toBe(true);
});

test("Approve puts its own chip first; Add sends the detail with the same chip", { tag: ["@feedback"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const sent = await serveFeedback(page);
  await page.goto("/w/default/review", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Send feedback", exact: true }).click();
  const chips = panel(page).getByRole("button");
  await expect(panel(page).getByRole("button", { name: "This draft is off" })).toBeVisible();
  const names = await chips.allTextContents();
  expect(names.findIndex((n) => n.includes("This draft is off"))).toBeLessThan(names.findIndex((n) => n.includes("Something's broken")));
  await panel(page).getByRole("button", { name: "This draft is off" }).click();
  const thanks = page.getByRole("dialog", { name: "Thanks. Add a detail?" });
  await thanks.getByRole("textbox").fill("The subject names the wrong town.");
  await thanks.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Thanks. We got it." })).toBeVisible();
  expect(sent).toHaveLength(2);
  expect(sent[1]).toMatchObject({ chip: "This draft is off", text: "The subject names the wrong town." });
});

test("Send is off until there are words; Enter sends them, Shift+Enter makes a new line", { tag: ["@feedback"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const sent = await serveFeedback(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Send feedback", exact: true }).click();
  const box = panel(page).getByRole("textbox", { name: "What's wrong or what could be better?" });
  await expect(box).toBeFocused();
  await expect(panel(page).getByTestId("feedback-submit")).toBeDisabled();
  await box.pressSequentially("First line");
  await box.press("Shift+Enter");
  await box.pressSequentially("second line");
  await expect(panel(page).getByTestId("feedback-submit")).toBeEnabled();
  expect(sent).toHaveLength(0);
  await box.press("Enter");
  await expect(page.getByRole("dialog", { name: "Thanks. We got it." })).toBeVisible();
  expect(sent).toHaveLength(1);
  expect(sent[0].text).toBe("First line\nsecond line");
  expect(sent[0].chip ?? null).toBeNull();
});

test("too many messages is said in plain words, never the server's", { tag: ["@feedback"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveFeedback(page, 429);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Send feedback", exact: true }).click();
  await panel(page).getByRole("button", { name: "Too slow" }).click();
  await expect(panel(page).getByRole("alert")).toHaveText("You've sent a lot just now. Try again in a few minutes.");
  await expect(panel(page)).not.toContainText("raw server words");
});

test("Escape closes the panel and gives focus back to the button; the account menu opens it too", { tag: ["@feedback"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const button = page.getByRole("button", { name: "Send feedback", exact: true });
  await button.click();
  await expect(panel(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(panel(page)).toHaveCount(0);
  await expect(button).toBeFocused();
  await page.getByRole("button", { name: /^Account:/ }).click();
  await page.getByRole("menuitem", { name: "Send feedback" }).click();
  await expect(panel(page)).toBeVisible();
});

test("a read-only viewer has no feedback button", { tag: ["@feedback", "@roles"] }, async ({ page }) => {
  await track(page);
  await signIn(page, STAFF);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByRole("button", { name: /^Notifications/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send feedback", exact: true })).toHaveCount(0);
});
