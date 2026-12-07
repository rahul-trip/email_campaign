/**
 * Safety 2: Approve waits until a flag or a skipped check was read, and the A key never approves
 * something the person is not looking at. The queue is served by the test: the fake vendors cannot
 * produce a flagged draft or a skipped check.
 *
 * "Nothing happened" is proved by what the next allowed approval looks like: it must be the first
 * one the app ever asked for.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, writes, type ReviewItem } from "./helpers";

const CHECKER = "The opening is about another company, not theirs.";
const SKIP = { kind: "email_check", text: "the address was not verified" };
const APPROVE = /\/approve$/;

let template: ReviewItem;
test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  [template] = (await makeDrafts(await signIn(page), [unique("guards")])) as [ReviewItem];
  await page.close();
});

const flagged = (n: number, change: Partial<ReviewItem> = {}) => {
  const item = standIn(template, n, { flagged: true, ...change });
  item.message.lint_report = { flagged: true, issues: [{ rule: "borrowed_opener", message: CHECKER }] };
  return item;
};

async function review(page: Page, items: ReviewItem[]) {
  await track(page);
  await signIn(page);
  const approvals = await serveQueue(page, items);
  await page.goto("/w/default/review");
  await expect(approveButton(page)).toBeVisible();
  return approvals;
}
const approveButton = (page: Page) => page.getByRole("button", { name: /^Approve & save draft to/ });
const showing = (page: Page, name: string) => expect(page.getByRole("heading", { level: 2, name: new RegExp(`${name}$`) })).toBeVisible();

test("a flagged draft shows what was flagged and cannot be approved until it is kept", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [flagged(1)]);
  await expect(page.getByText(CHECKER)).toBeVisible();
  await expect(approveButton(page)).toBeDisabled();
  await page.keyboard.press("a");
  expect(await writes(page, APPROVE)).toEqual([]);

  await page.getByRole("button", { name: "Keep as written" }).click();
  await expect(approveButton(page)).toBeEnabled();
  await page.keyboard.press("a");
  await expect.poll(() => approvals.length).toBe(1);
  expect(await writes(page, APPROVE)).toHaveLength(1);
  expect(approvals[0]!.body).toMatchObject({ acknowledge_flag: true, edited_body: null });
});

test("editing a flagged draft counts as reading it, and sends the edit", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [flagged(1)]);
  await expect(approveButton(page)).toBeDisabled();
  const editor = page.getByRole("textbox", { name: "Message" });
  await editor.fill(`${await editor.inputValue()}\n\nI changed the opening.`);
  await expect(approveButton(page)).toBeEnabled();
  await approveButton(page).click();
  await expect.poll(() => approvals.length).toBe(1);
  expect(approvals[0]!.body.acknowledge_flag).toBe(false);
  expect(approvals[0]!.body.edited_body).toContain("I changed the opening.");
});

test("a skipped check must be ticked; neither A nor Ctrl+Enter approves before", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [standIn(template, 1, { skips: [SKIP] })]);
  await expect(page.getByText("The address was not verified.")).toBeVisible();
  await expect(approveButton(page)).toBeDisabled();
  await page.keyboard.press("a");
  await page.getByRole("textbox", { name: "Message" }).press("ControlOrMeta+Enter");
  expect(await writes(page, APPROVE)).toEqual([]);

  await page.getByRole("checkbox", { name: /I know these checks were skipped/ }).check();
  await expect(approveButton(page)).toBeEnabled();
  await approveButton(page).click();
  await expect.poll(() => approvals.length).toBe(1);
  expect(await writes(page, APPROVE)).toHaveLength(1);
  expect(approvals[0]!.body.acknowledge_skips).toBe(true);
});

test("flagged and skipped needs both acknowledgements", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [flagged(1, { skips: [SKIP] })]);
  await page.getByRole("button", { name: "Keep as written" }).click();
  await expect(approveButton(page)).toBeDisabled();
  await page.keyboard.press("a");
  expect(await writes(page, APPROVE)).toEqual([]);
  await page.getByRole("checkbox", { name: /I know these checks were skipped/ }).check();
  await approveButton(page).click();
  await expect.poll(() => approvals.length).toBe(1);
  expect(approvals[0]!.body).toMatchObject({ acknowledge_flag: true, acknowledge_skips: true });
});

test("a job seeker sees what the checker flagged before approving", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  const approvals = await serveQueue(page, [flagged(1)]);
  await page.goto("/w/default/review");
  const approve = approveButton(page);
  await expect(approve).toBeDisabled();
  await page.keyboard.press("a");
  expect(await writes(page, APPROVE)).toEqual([]);
  await expect(page.getByRole("list", { name: "What the checker flagged" }).getByText(CHECKER)).toBeVisible();
  await page.getByRole("button", { name: "Keep", exact: true }).click();
  await approve.click();
  await expect.poll(() => approvals.length).toBe(1);
  expect(approvals[0]!.body.acknowledge_flag).toBe(true);
});

test("holding A approves one draft only, never the next one unread", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [standIn(template, 1), standIn(template, 2), standIn(template, 3)]);
  await showing(page, "Stand-in 1");
  await page.keyboard.down("a");
  await showing(page, "Stand-in 2");
  await page.keyboard.down("a"); // the key is still held: the browser marks this one as a repeat
  await page.keyboard.up("a");
  expect(await writes(page, APPROVE)).toEqual(["POST /api/review/stand-in-1/approve"]);
  expect(approvals.map((a) => a.id)).toEqual(["stand-in-1"]);
});

test("A with Shift, Ctrl, Cmd or Alt held does not approve", { tag: ["@review"] }, async ({ page }) => {
  const approvals = await review(page, [standIn(template, 1)]);
  await expect(approveButton(page)).toBeEnabled();
  for (const chord of ["Shift+A", "Shift+a", "Control+a", "Meta+a", "Alt+a"]) await page.keyboard.press(chord);
  expect(await writes(page, APPROVE)).toEqual([]);
  await page.keyboard.press("a");
  await expect.poll(() => approvals.length).toBe(1);
});

for (const { name, open, panel } of [
  {
    name: "the notifications panel",
    open: (page: Page) => page.getByRole("button", { name: /^Notifications/ }).click(),
    panel: (page: Page) => page.getByRole("dialog", { name: "Notifications" }),
  },
  {
    name: "the account menu",
    open: (page: Page) => page.getByRole("button", { name: /^Account: / }).click(),
    panel: (page: Page) => page.getByRole("menu", { name: "Account" }),
  },
  {
    name: "the workspace switcher",
    open: (page: Page) => page.getByRole("complementary").getByRole("button").first().click(),
    panel: (page: Page) => page.getByRole("menu", { name: "Your workspaces" }),
  },
  {
    name: "the command palette",
    open: (page: Page) => page.keyboard.press("ControlOrMeta+k"),
    panel: (page: Page) => page.getByRole("dialog").filter({ has: page.getByRole("combobox") }),
  },
  {
    name: "the shortcuts dialog",
    open: (page: Page) => page.keyboard.press("?"),
    panel: (page: Page) => page.getByRole("dialog", { name: /shortcuts/i }),
  },
]) {
  // Restored after fixing inReview() for focus landing on <main id="main" tabIndex={-1}>.
  test(`A does nothing while ${name} is open`, { tag: ["@review"] }, async ({ page }) => {
    const approvals = await review(page, [standIn(template, 1)]);
    await expect(approveButton(page)).toBeEnabled();
    await open(page);
    await expect(panel(page)).toBeVisible();
    await page.keyboard.press("a");
    expect(await writes(page, APPROVE)).toEqual([]);

    // The key does work once the page is in front again, so the check above meant something.
    await page.keyboard.press("Escape");
    await expect(panel(page)).toBeHidden();
    await page.getByRole("heading", { level: 1, name: "To approve" }).click(); // focus back on the page (the draft heading is a link now)
    await page.keyboard.press("a");
    await expect.poll(() => approvals.length).toBe(1);
  });
}
