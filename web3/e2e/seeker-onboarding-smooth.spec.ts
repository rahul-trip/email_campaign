import { emailedToken, expect, PASSWORD, test } from "./helpers";
import { inWorkspace, seekerWithNotes, seekerWorkspace, withSuggestions } from "./seeker-helpers";

// Around a job seeker's setup: no search before the profile is confirmed, plain words where a
// mailbox is missing, Today once setup is through, and what a member sees meanwhile. (The setup
// steps themselves are in seeker-onboarding*.spec.ts.) Every person and company here is invented.
const WRITE = { "X-Requested-With": "outbound" };
const NO_MAILBOX = "Connect a mailbox and approved notes are saved there as drafts.";

test.use({ actionTimeout: 15_000 });

test("F4: with the profile not confirmed, Today offers no search and the server refuses one", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "gate");
  await page.goto(inWorkspace(seeker));
  await page.getByRole("link", { name: "Save and finish later" }).click();
  await expect(page.getByRole("region", { name: "Your setup" })).toBeVisible();
  await expect(page.getByTestId("first-companies")).toHaveCount(0);
  const started = await page.request.post("/api/runs", { data: {}, headers: seeker.headers });
  expect(started.status()).toBe(409);
  expect(await started.text()).toContain("Confirm your profile first: every note is written from it.");
});

test("B2: Notes ready names the mailbox when there is none, and keeps the 15 minutes line when there is one", async ({ page }) => {
  test.setTimeout(180_000);
  const { seeker } = await seekerWithNotes(page, "mail");

  // No mailbox: the hint beside Approve says to connect one.
  await page.goto(inWorkspace(seeker, "/review"));
  await expect(page.getByRole("heading", { name: "Notes ready" })).toBeVisible();
  const hint = page.getByTestId("no-mailbox").locator("visible=true").first();
  await expect(hint).toContainText(NO_MAILBOX);
  await expect(hint.getByRole("link", { name: "Connect a mailbox" })).toBeVisible();
  await expect(page.getByText("Saves a draft in your mailbox and makes the page public.")).toHaveCount(0);

  // With a mailbox (the setup list says so): the old hint stays. One handler for the rest of the
  // test, switched by a flag: unrouting it while a /api/setup request (Today polls it) is still in
  // the handler let Playwright hand that request on, and the handler's fulfill then failed.
  let mailbox = true;
  await page.route("**/api/setup", async (route) => {
    if (!mailbox) return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    body.items = body.items.map((item: { key: string }) => (item.key === "mailbox" ? { ...item, status: "ok" } : item));
    await route.fulfill({ response, json: body });
  });
  await page.reload();
  await expect(page.getByText("Saves a draft in your mailbox and makes the page public.")).toBeVisible();
  await expect(page.getByTestId("no-mailbox")).toHaveCount(0);
  await page.getByRole("button", { name: /^Approve/ }).first().click();
  await expect(page.getByText("No note waits for you")).toBeVisible();
  await expect(page.getByText(/saved as drafts within 15 minutes/)).toBeVisible({ timeout: 20_000 });

  // And again without one: the empty card says to connect, not to wait 15 minutes.
  mailbox = false;
  await page.reload();
  await expect(page.getByText("No note waits for you")).toBeVisible();
  await expect(page.getByTestId("no-mailbox")).toContainText(NO_MAILBOX);
  await expect(page.getByText(/within 15 minutes/)).toHaveCount(0);
});

test("F5: once sources, profile and search are done, Today leads with what is ready and the mailbox is one quiet line", async ({ page }) => {
  test.setTimeout(150_000);
  const { seeker } = await seekerWithNotes(page, "ready");
  await page.goto(inWorkspace(seeker));
  await expect(page.getByRole("link", { name: "Start reviewing" })).toBeVisible();
  await expect(page.getByText(/\d+ notes? ready/).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Continue setup" })).toHaveCount(0);
  const line = page.getByTestId("mailbox-line");
  await expect(line).toBeVisible();
  await expect(line.getByRole("link", { name: "Connect a mailbox" })).toBeVisible();
  await expect(page.getByTestId("mailbox-line")).toHaveCount(1);
});

test("F5/P4: a member sees no Continue setup while setup is unfinished; the admin does", async ({ page, browser }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "team");
  // A campaign exists (without one, a member meets the campaign gate instead of Today), but sources and profile are not done.
  const made = await page.request.post("/api/settings/campaigns", {
    data: { name: "Search", icp_description: "Companies that could hire me.", target_titles: ["CTO"], research_questions: ["Are they hiring engineers now?"], min_fit_score: 60, cadence_days: [0, 3, 8] },
    headers: seeker.headers,
  });
  expect(made.status()).toBe(201);
  expect((await page.request.post(`/api/settings/campaigns/${(await made.json()).id}/activate`, { headers: seeker.headers })).ok()).toBeTruthy();
  // The admin is taken to setup (no résumé yet); back on Today, Continue setup is there.
  await page.goto(inWorkspace(seeker));
  await expect(page).toHaveURL(/onboarding\?step=2/);
  await page.getByRole("link", { name: "Save and finish later" }).click();
  await expect(page.getByRole("link", { name: "Continue setup" })).toBeVisible();

  const email = `mia-${Date.now().toString(36)}@seeker-team.example`;
  const invited = await page.request.post("/api/team/invitations", { data: { email }, headers: seeker.headers });
  expect(invited.ok()).toBeTruthy();
  const token = await emailedToken(page, "invite", email);
  const context = await browser.newContext();
  const accepted = await context.request.post(`/api/auth/invitations/${token}/accept`, { data: { name: "Mia Member", password: PASSWORD, accept_terms: true }, headers: WRITE });
  expect(accepted.ok()).toBeTruthy();
  expect((await context.request.post("/api/auth/login", { data: { email, password: PASSWORD }, headers: WRITE })).ok()).toBeTruthy();
  const me = await (await context.request.get("/api/auth/me")).json();
  const member = await context.newPage();
  await member.addInitScript((key: string) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${me.user.id}`);
  await member.goto(inWorkspace(seeker));
  await expect(member.getByText("Your workspace admin is finishing setup")).toBeVisible();
  await expect(member.getByRole("link", { name: "Continue setup" })).toHaveCount(0);
  await context.close();
});
