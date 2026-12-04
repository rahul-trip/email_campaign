import type { Page } from "@playwright/test";
import { emailedToken, expect, PASSWORD, test, unique } from "./helpers";
import { fillFromFound, inWorkspace, seekerWithNotes, seekerWorkspace, type Seeker } from "./seeker-helpers";

// The smoother job-seeker setup: a profile draft that is kept, roles asked once, a two-part
// profile, no search before the profile is confirmed, plain words where a mailbox is missing.
// Every person and company here is invented.
const WRITE = { "X-Requested-With": "outbound" };
const DRAFT_ROUTE = "/api/setup/profile-draft";
const NO_MAILBOX = "Connect a mailbox and approved notes are saved there as drafts.";

test.use({ actionTimeout: 15_000 });

/** Two sources through the API (enough to draft from). */
async function addSources(page: Page, seeker: Seeker, count = 2) {
  const kinds = [["github", "octocat"], ["website", `jo-${unique("site", "com")}`]] as const;
  for (const [kind, url] of kinds.slice(0, count)) {
    const put = await page.request.put(`/api/candidate/sources/${kind}`, { data: { url }, headers: seeker.headers });
    expect(put.ok()).toBeTruthy();
  }
}

/** Count the requests that ask the server to draft the profile. */
function countDrafts(page: Page) {
  const seen: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes(DRAFT_ROUTE)) seen.push(request.url());
  });
  return seen;
}

const stepButton = (page: Page, name: RegExp) => page.getByRole("navigation", { name: "Setup steps" }).getByRole("button", { name }).locator("visible=true").first();
const senderProfile = async (page: Page, seeker: Seeker) => (await page.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json();

/** About you, drafted; then the two parts read, the tick and Save. Ends on What you want. */
async function confirmProfile(page: Page) {
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await fillFromFound(page);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await page.getByRole("button", { name: "Looks right" }).click();
  await expect(page.getByRole("heading", { name: "Check: Your work" })).toBeVisible();
  await page.getByRole("checkbox", { name: "Everything here is true" }).check();
  await page.getByRole("button", { name: "Save my profile" }).click();
  await expect(page.getByRole("heading", { name: "What you want" })).toBeVisible();
}

test("B1: the draft and the person's edit survive a reload and going back; only Draft again asks for a new draft", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "keep");
  await addSources(page, seeker);
  const drafts = countDrafts(page);

  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await fillFromFound(page);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  const headline = page.getByLabel("Headline");
  await expect(headline).toHaveValue("Backend engineer");
  await headline.fill("Staff platform engineer");
  expect(drafts).toHaveLength(1);

  // A reload: the draft is not asked for again, and the edit is back.
  await page.reload();
  // (Setup opens on the first step not done: the profile.)
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(page.getByLabel("Headline")).toHaveValue("Staff platform engineer");
  expect(drafts).toHaveLength(1);

  // Back to What we found, to About you and forward again: still no new request, and filling
  // the profile again keeps the edit.
  await page.getByRole("button", { name: "Back" }).first().click();
  await expect(page.getByRole("heading", { name: "What we found" })).toBeVisible();
  await page.getByRole("button", { name: "Back" }).first().click();
  await expect(page.getByRole("heading", { name: "About you" })).toBeVisible();
  await page.getByRole("button", { name: "Next: what we found" }).click();
  await fillFromFound(page);
  await expect(page.getByLabel("Headline")).toHaveValue("Staff platform engineer");
  expect(drafts).toHaveLength(1);

  // "Draft again" is the one thing that asks.
  const again = page.waitForResponse((r) => r.url().includes(DRAFT_ROUTE) && r.request().method() === "POST");
  await page.getByRole("button", { name: "Draft again" }).click();
  await again;
  expect(drafts).toHaveLength(2);
});

test("F1/F2: What you want shows the profile's roles every time, and what is saved there reaches the profile without confirming it again", async ({ page }) => {
  test.setTimeout(240_000);
  for (let round = 1; round <= 3; round += 1) {
    const seeker = await seekerWorkspace(page, `want${round}`);
    await addSources(page, seeker);
    await page.goto(inWorkspace(seeker, "/onboarding"));
    await confirmProfile(page);

    // The role the profile drafted is there, ready to keep.
    await expect(page.getByRole("button", { name: "Remove Backend engineer" }), `round ${round}: the profile's role fills Roles you want`).toBeVisible();
    const confirmed = (await senderProfile(page, seeker)).reviewed_at;
    expect(confirmed).toBeTruthy();

    await page.getByRole("button", { name: /Funded AI startups, backend, remote/ }).click();
    const roles = page.getByLabel("Roles you want");
    await roles.fill("Platform engineer");
    await roles.press("Enter");
    await expect(page.getByRole("button", { name: "Remove Platform engineer" })).toBeVisible();
    await page.getByLabel("Notice period").fill("30 days");
    await page.getByLabel("Overlap hours").fill("4 hours with UK time");
    await page.getByRole("button", { name: "Save and continue" }).click();
    await expect(page.getByRole("heading", { name: "Find your first companies" })).toBeVisible();

    const profile = await senderProfile(page, seeker);
    expect(profile.roles_sought).toEqual(expect.arrayContaining(["Backend engineer", "Platform engineer"]));
    expect(profile.notice_period).toBe("30 days");
    expect(profile.overlap_hours).toBe("4 hours with UK time");
    expect(profile.reviewed_at, "saving what you want leaves the profile confirmed, as it was").toBe(confirmed);
  }
});

test("F3: the profile has two parts, You and Your work, and the tick comes only after both were read", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "parts");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await fillFromFound(page);

  const parts = page.getByRole("list", { name: "Parts of your profile" }).getByRole("listitem");
  const tick = page.getByRole("checkbox", { name: "Everything here is true" });
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(parts).toHaveCount(2);
  await expect(page.getByText("1 of 2", { exact: true })).toBeVisible();
  await expect(tick).toHaveCount(0);
  await page.getByRole("button", { name: "Looks right" }).click();

  await expect(page.getByRole("heading", { name: "Check: Your work" })).toBeVisible();
  await expect(page.getByText("2 of 2", { exact: true })).toBeVisible();
  await expect(tick).toBeEnabled();
  await expect(page.getByText("2 of 2 parts read")).toBeVisible();
  // The moved fields are not asked here.
  for (const gone of ["Looking for", "More"]) await expect(page.getByRole("heading", { name: `Check: ${gone}` })).toHaveCount(0);
  await expect(page.getByLabel("Notice period")).toHaveCount(0);
  await tick.check();
  await page.getByRole("button", { name: "Save my profile" }).click();
  await expect(page.getByRole("heading", { name: "What you want" })).toBeVisible();
});

test("F4: with the profile not confirmed, First companies asks to confirm it first, and the server refuses a search", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "gate");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await stepButton(page, /First companies/).click();
  await expect(page.getByRole("heading", { name: "Find your first companies" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start search" })).toHaveCount(0);
  const confirmFirst = page.getByRole("button", { name: "Confirm your profile first" });
  await expect(confirmFirst).toBeVisible();
  await expect(confirmFirst).toHaveAccessibleDescription(/confirm/i); // the line that says why
  await confirmFirst.click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();

  // Not only the button: a direct start is refused.
  const started = await page.request.post("/api/runs", { data: {}, headers: seeker.headers });
  expect(started.status()).toBe(409);
  expect(await started.text()).toContain("Confirm your profile first: every note is written from it.");
});

test("F9: with one source the Draft button says it is unavailable and why, and can still be focused", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "one");
  await addSources(page, seeker, 1);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const draft = page.getByRole("button", { name: "Draft my profile" });
  await expect(page.getByRole("status").filter({ hasText: "1 of 4 added. Add one more to draft your profile." })).toBeVisible();
  await expect(draft).toHaveAttribute("aria-disabled", "true");
  await expect(draft).toHaveAttribute("aria-describedby", /.+/);
  await expect(draft).toHaveAccessibleDescription(/1 of 4 added\. Add one more/);
  await draft.focus();
  await expect(draft).toBeFocused();
  await draft.click({ force: true }); // Playwright treats aria-disabled as disabled; the click must be ignored: no draft, no move
  await expect(page.getByRole("heading", { name: "About you" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Check: You" })).toHaveCount(0);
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

  // With a mailbox (the setup list says so): the old hint stays.
  const mailboxOk = async (route: import("@playwright/test").Route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.items = body.items.map((item: { key: string }) => (item.key === "mailbox" ? { ...item, status: "ok" } : item));
    await route.fulfill({ response, json: body });
  };
  await page.route("**/api/setup", mailboxOk);
  await page.reload();
  await expect(page.getByText("Saves a draft in your mailbox and makes the page public.")).toBeVisible();
  await expect(page.getByTestId("no-mailbox")).toHaveCount(0);
  await page.getByRole("button", { name: /^Approve/ }).first().click();
  await expect(page.getByText("No note waits for you")).toBeVisible();
  await expect(page.getByText(/saved as drafts within 15 minutes/)).toBeVisible({ timeout: 20_000 });

  // And again without one: the empty card says to connect, not to wait 15 minutes.
  await page.unroute("**/api/setup", mailboxOk);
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
  await page.goto(inWorkspace(seeker));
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

test("P3: every setup step names itself in the tab title", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "titles");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const titles: [RegExp, string][] = [
    [/About you/, "About you · Step 2 of 6 · Outbound"],
    [/Your profile/, "Your profile · Step 3 of 6 · Outbound"],
    [/What you want/, "What you want · Step 4 of 6 · Outbound"],
    [/First companies/, "Find your first companies · Step 5 of 6 · Outbound"],
    [/Mailbox/, "Connect your mailbox · Step 6 of 6 · Outbound"],
  ];
  for (const [step, title] of titles) {
    await stepButton(page, step).click();
    await expect(page).toHaveTitle(title);
  }
});
