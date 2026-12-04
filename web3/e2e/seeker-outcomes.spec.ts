import type { Page } from "@playwright/test";
import { addTarget, expect, leadId, openCard, runEngine, signIn, test, unique } from "./helpers";
import { findCompanies, finishSetup, inWorkspace, seekerWorkspace, staffLogin, type Seeker } from "./seeker-helpers";

// What came of a company, for a job seeker. One workspace is made once and shared, in order: the
// report is empty first, then fills as the tests record outcomes and mark a LinkedIn message sent.
test.describe.configure({ mode: "serial" });

const stamp = Date.now().toString(36);
const sites = { a: unique("outa", "com"), b: unique("outb", "com"), c: unique("outc", "com"), d: unique("outd", "com") };
let seeker: Seeker;
const ids: Record<"a" | "b" | "c" | "d", string> = { a: "", b: "", c: "", d: "" };
const put = (page: Page, id: string, outcome: string | null) =>
  page.request.put(`/api/companies/${id}/outcome`, { data: { outcome }, headers: seeker.headers });

test.beforeAll(async ({ browser }) => {
  test.setTimeout(150_000);
  const context = await browser.newContext({ baseURL: test.info().project.use.baseURL });
  const page = await context.newPage();
  seeker = await seekerWorkspace(page, `out${stamp}`);
  await finishSetup(page, seeker);
  await findCompanies(page, seeker, Object.values(sites));
  for (const key of ["a", "b", "c", "d"] as const) {
    const found = await (await page.request.get(`/api/companies?q=${encodeURIComponent(sites[key])}`, { headers: seeker.headers })).json();
    ids[key] = found.items[0].id;
  }
  await context.close();
});

/** Sign in again (each test has its own browser context) and skip the tour. */
async function enter(page: Page) {
  await staffLogin(page);
  await page.addInitScript((key: string) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${seeker.userId}`);
}

const choice = (page: Page, name: string) => page.getByTestId("lead-outcome").getByRole("button", { name, exact: true });
const row = (page: Page, domain: string) => page.getByRole("row").filter({ hasText: domain });
/** The Outcome filter, which sits under the advanced filters when they are folded. */
async function outcomeFilter(page: Page) {
  const filter = page.getByRole("combobox", { name: "Outcome" });
  if (!(await filter.isVisible())) await page.getByRole("button", { name: /filters/i }).first().click();
  return filter;
}

test("Reports before any contact says so, with a button to the companies", async ({ page }) => {
  await enter(page);
  await page.goto(inWorkspace(seeker, "/reports"));
  const card = page.getByTestId("report-outcomes");
  await expect(card).toContainText("No company contacted yet");
  await card.getByRole("link", { name: "Open companies" }).click();
  await expect(page.getByRole("heading", { name: "Companies" })).toBeVisible();
  await expect(page).toHaveURL(/\/leads/);
});

test("on the company page one tap saves, survives a reload, changes to another, clears, and Activity says so", async ({ page }) => {
  await enter(page);
  await page.goto(inWorkspace(seeker, `/leads/${ids.a}`));
  const panel = page.getByTestId("lead-outcome");
  await expect(panel).toContainText("Nothing is sent");
  await expect(panel.getByRole("button", { name: "Clear" })).toHaveCount(0);

  await choice(page, "Interview").click();
  await expect(choice(page, "Interview")).toHaveAttribute("aria-pressed", "true");
  await expect(panel.getByRole("status")).toContainText("saved");

  await page.reload();
  await expect(choice(page, "Interview")).toHaveAttribute("aria-pressed", "true");

  await choice(page, "Replied").click();
  await expect(choice(page, "Replied")).toHaveAttribute("aria-pressed", "true");
  await expect(choice(page, "Interview")).toHaveAttribute("aria-pressed", "false");
  await expect(panel.locator("[aria-pressed=true]")).toHaveCount(1);

  await panel.getByRole("button", { name: "Clear" }).click();
  await expect(panel.locator("[aria-pressed=true]")).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Clear" })).toHaveCount(0);
  await page.reload();
  await expect(panel.locator("[aria-pressed=true]")).toHaveCount(0);

  await page.getByRole("tab", { name: /^Activity/ }).click();
  await openCard(page, "Activity");
  const main = page.locator("main");
  await expect(main).toContainText("What came of it: Interview");
  await expect(main).toContainText("What came of it: Replied (was Interview)");
  await expect(main).toContainText("What came of it: cleared");
});

test("a tap made while the earlier save is still in flight is not lost: Replied then Clear ends cleared", async ({ page }) => {
  await enter(page);
  await page.goto(inWorkspace(seeker, `/leads/${ids.a}`));
  const panel = page.getByTestId("lead-outcome");
  await expect(panel).toContainText("Nothing is sent");
  let held = false;
  await page.route(`**/api/companies/${ids.a}/outcome`, async (route) => {
    if (route.request().method() === "PUT" && !held) {
      held = true;
      await new Promise((resolve) => setTimeout(resolve, 800)); // the first save is slow
    }
    await route.continue();
  });
  await choice(page, "Replied").click();
  await expect(choice(page, "Replied")).toHaveAttribute("aria-pressed", "true");
  await panel.getByRole("button", { name: "Clear" }).click(); // while "Replied" is still saving
  await expect(panel.locator("[aria-pressed=true]")).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Clear" })).toHaveCount(0);
  await expect(panel).toContainText("Nothing is sent"); // both saves done, nothing chosen
  await page.reload();
  await expect(panel.locator("[aria-pressed=true]")).toHaveCount(0);
});

test("Companies show the chip, and the filter finds it by value and by Any outcome", async ({ page }) => {
  await enter(page);
  expect((await put(page, ids.a, "interview")).ok()).toBeTruthy();
  await page.goto(inWorkspace(seeker, "/leads"));
  await expect(row(page, sites.a).getByTestId("outcome-tag")).toContainText("Interview");
  await expect(row(page, sites.b)).toBeVisible();
  await expect(row(page, sites.b).getByTestId("outcome-tag")).toHaveCount(0);

  const filter = await outcomeFilter(page);
  await filter.selectOption({ label: "Outcome: Interview" });
  await expect(page).toHaveURL(/outcome=interview/);
  await expect(row(page, sites.a)).toBeVisible();
  await expect(row(page, sites.b)).toHaveCount(0);

  await filter.selectOption({ label: "Any outcome" });
  await expect(page).toHaveURL(/outcome=any/);
  await expect(row(page, sites.a)).toBeVisible();
  await expect(row(page, sites.b)).toHaveCount(0);

  await filter.selectOption({ label: "Outcome: Replied" });
  await expect(page).toHaveURL(/outcome=replied/);
  await expect(row(page, sites.a)).toHaveCount(0);
});

test("Reports with one outcome counts 1 company contacted and its row opens the filtered list", async ({ page }) => {
  await enter(page);
  await page.goto(inWorkspace(seeker, "/reports"));
  const card = page.getByTestId("report-outcomes");
  await expect(card).toContainText("1 company contacted");
  await expect(card.getByRole("link", { name: /^Interview\s*1$/ })).toBeVisible();
  await expect(card.getByRole("link", { name: /^Replied\s*0$/ })).toBeVisible();
  await expect(card.getByRole("link", { name: /^Still waiting\s*0$/ })).toBeVisible();
  await card.getByRole("link", { name: /^Interview/ }).click();
  await expect(page).toHaveURL(/\/leads\?.*outcome=interview/);
  await expect(row(page, sites.a)).toBeVisible();
  await expect(row(page, sites.b)).toHaveCount(0);
});

// The fake world sends no email by itself, but the person can say they sent a LinkedIn message:
// that is a real SENT message. The draft written for another company stays a draft.
test("a company with a LinkedIn message marked sent waits for an answer; an unsent draft does not", async ({ page }) => {
  await enter(page);
  const headers = seeker.headers;
  const draftFor = async (id: string, handle: string) => {
    const detail = await (await page.request.get(`/api/companies/${id}`, { headers })).json();
    const contact = detail.contacts[0].id;
    const patched = await page.request.patch(`/api/contacts/${contact}`, { data: { linkedin_url: `https://www.linkedin.com/in/${handle}` }, headers });
    expect(patched.ok()).toBeTruthy();
    const written = await page.request.post(`/api/contacts/${contact}/linkedin`, { headers });
    expect(written.ok()).toBeTruthy();
    return (await written.json()).id as string;
  };
  const sentId = await draftFor(ids.c, `wait-${stamp}-c`);
  await draftFor(ids.d, `wait-${stamp}-d`); // written, never sent
  const sent = await page.request.post(`/api/linkedin/${sentId}/sent`, { headers });
  expect(sent.ok()).toBeTruthy();

  await page.goto(inWorkspace(seeker, "/reports"));
  const card = page.getByTestId("report-outcomes");
  await expect(card).toContainText("2 companies contacted");
  await expect(card.getByRole("link", { name: /^Still waiting\s*1$/ })).toBeVisible();
  await expect(card.getByRole("link", { name: /^Interview\s*1$/ })).toBeVisible();

  await page.goto(inWorkspace(seeker, "/leads"));
  const filter = await outcomeFilter(page);
  await filter.selectOption({ label: "No answer recorded" });
  await expect(page).toHaveURL(/outcome=none/);
  await expect(row(page, sites.c)).toBeVisible();
  await expect(row(page, sites.d)).toHaveCount(0);
  await expect(row(page, sites.a)).toHaveCount(0);
  await expect(row(page, sites.b)).toHaveCount(0);
});

test("a save the server refuses shows the error and keeps the earlier choice", async ({ page }) => {
  await enter(page);
  await page.goto(inWorkspace(seeker, `/leads/${ids.a}`));
  await expect(choice(page, "Interview")).toHaveAttribute("aria-pressed", "true");
  // 409, not 500: the shared `problems` fixture fails a test on any 5xx answer.
  await page.route(`**/api/companies/${ids.a}/outcome`, (route) =>
    route.fulfill({ status: 409, contentType: "application/problem+json", body: JSON.stringify({ type: "urn:outbound:action_not_allowed", title: "action_not_allowed", status: 409, detail: "Could not save that just now", code: "action_not_allowed" }) }),
  );
  await choice(page, "Replied").click();
  await expect(page.getByTestId("lead-outcome").getByRole("alert")).toContainText("Could not save that just now");
  await expect(choice(page, "Interview")).toHaveAttribute("aria-pressed", "true");
  await expect(choice(page, "Replied")).toHaveAttribute("aria-pressed", "false");
});

test("at 375 px the four choices are tall enough to tap and the page does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await enter(page);
  await page.goto(inWorkspace(seeker, `/leads/${ids.b}`));
  await expect(page.getByTestId("lead-outcome")).toBeVisible();
  const buttons = page.getByTestId("lead-outcome").getByRole("group").getByRole("button");
  await expect(buttons).toHaveCount(4);
  for (let i = 0; i < 4; i++) {
    const box = await buttons.nth(i).boundingBox();
    expect(box!.height, `choice ${i} height`).toBeGreaterThanOrEqual(44);
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test("a seller workspace has no outcome panel, no Outcome filter and no outcomes report", async ({ page }) => {
  test.setTimeout(90_000);
  await signIn(page);
  const base = new URL(page.url()).pathname.replace(/\/$/, "");
  const domain = unique("sellout", "com");
  await addTarget(page, { website: domain, country: "US" });
  await runEngine(page);
  const id = await leadId(page, domain);

  await page.goto(`${base}/leads/${id}`);
  await expect(page.getByRole("tab", { name: /^Activity/ })).toBeVisible();
  await expect(page.getByTestId("lead-outcome")).toHaveCount(0);

  await page.goto(`${base}/leads`);
  await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();
  const more = page.getByRole("button", { name: /filters/i }).first();
  if (await more.isVisible()) await more.click();
  await expect(page.getByRole("combobox", { name: "Outcome" })).toHaveCount(0);
  await expect(page.getByTestId("outcome-tag")).toHaveCount(0);

  await page.goto(`${base}/reports`);
  await expect(page.getByRole("heading", { name: "Reports" }).first()).toBeVisible();
  await expect(page.getByTestId("report-outcomes")).toHaveCount(0);
});
