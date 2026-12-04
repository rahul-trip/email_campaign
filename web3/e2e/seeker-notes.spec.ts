import { expect, test } from "./helpers";
import { inWorkspace, seekerWithNotes } from "./seeker-helpers";

// The proof page's markup and looks are not asserted here (they are being redesigned): only the text
// the person reads, the status codes and the headers of its public address.
const ADDRESS = /jobs\.e2e\.example(\/p\/[^/\s]+\/[A-Za-z0-9_-]+)/;

test("a note waits with its page; approving makes the page public; taking it down makes it 404 for good", async ({ page }) => {
  test.setTimeout(120_000);
  const { seeker, websites } = await seekerWithNotes(page, "noted");

  // Notes ready: the note, its page, the address it will have, and the open role it is about.
  await page.goto(inWorkspace(seeker, "/review"));
  await expect(page.getByRole("heading", { name: "Notes ready" })).toBeVisible();
  await expect(page.getByText(websites[0]).locator("visible=true").first()).toBeVisible();
  await expect(page.getByText(/Your page/)).toBeVisible();
  await expect(page.getByText("Goes live when you approve")).toBeVisible();
  // This workspace has no mailbox, so the hint beside Approve says to connect one (the old line comes back with a mailbox).
  await expect(page.getByTestId("no-mailbox").locator("visible=true").first()).toContainText("Connect a mailbox and approved notes are saved there as drafts.");
  await expect(page.getByText(/Open role: Backend Engineer/)).toBeVisible();
  await expect(page.locator("main")).toContainText(/Backend engineer/i);
  const shown = (await page.locator("main").innerText()).match(ADDRESS);
  expect(shown, "the page's address is shown beside the note").not.toBeNull();
  const path = shown![1]!;
  // The note carries the same address, so the reader of the note finds the page.
  await expect(page.getByRole("textbox").filter({ hasText: path.split("/")[3]! }).first()).toBeVisible();

  // Before approval nobody can read it.
  expect((await page.request.get(path)).status()).toBe(404);

  await page.getByRole("button", { name: /^Approve/ }).first().click();
  await expect(page.getByText("No note waits for you")).toBeVisible();

  // Approved: the address answers 200 for anyone, with no cookie and the safe headers.
  const live = await page.context().browser()!.newContext();
  const anonymous = live.request;
  const open = await anonymous.get(`${page.url().split("/w/")[0]}${path}`);
  expect(open.status()).toBe(200);
  expect(await open.text()).toContain("Jo Rivers");
  expect(open.headers()["x-robots-tag"]).toContain("noindex");
  expect(open.headers()["content-security-policy"]).toContain("default-src 'none'");
  expect(open.headers()["set-cookie"]).toBeUndefined();

  // The company's page says it is live, counts the view and offers to take it down.
  await page.goto(inWorkspace(seeker, "/leads"));
  await page.getByText(websites[0]).locator("visible=true").first().click();
  await expect(page.getByText("Your proof-of-work page")).toBeVisible();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();
  await expect(page.getByText(/^1 view$/)).toBeVisible();
  await page.getByRole("button", { name: "Take it down…" }).click();
  const dialog = page.getByRole("dialog", { name: "Take this page down?" });
  await expect(dialog).toContainText("Its address stops working for good");
  await dialog.getByRole("button", { name: "Take it down", exact: true }).click();
  await expect(page.getByText(/^Taken down /)).toBeVisible();
  await expect(page.getByRole("button", { name: "Take it down…" })).toHaveCount(0);

  const gone = await anonymous.get(`${page.url().split("/w/")[0]}${path}`);
  expect(gone.status()).toBe(404);
  expect((await anonymous.get(`${page.url().split("/w/")[0]}${path}`)).status()).toBe(404); // and stays so
  await live.close();
});
