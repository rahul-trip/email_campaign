import { emailedToken, expect, test } from "./helpers";
import { RESUME, resumePdf, saveAll, sideways, SMALL_CONTROLS, sourceCard, staffLogin, suggestRow, withSuggestions } from "./seeker-helpers";

// A job seeker's setup, résumé first: the résumé is the one thing asked for; everything else is
// suggested from it and added with a tap; one tick and one Save confirm the profile and the job
// search together. Every person and company here is invented.
const WRITE = { "X-Requested-With": "outbound" };

test("a person chooses 'looking for a job', uploads a résumé, adds everything we suggest, answers one question with a tap, confirms once and reaches Today", async ({ page, browser }) => {
  test.setTimeout(180_000);
  await staffLogin(page);
  const email = `jo-${Date.now().toString(36)}@seeker-onboard.example`;
  expect((await page.request.post("/api/admin/invitations", { data: { email }, headers: WRITE })).status()).toBe(201);
  const token = await emailedToken(page, "invite", email);

  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const jo = await context.newPage();
  const errors: string[] = [];
  jo.on("pageerror", (e) => errors.push(e.message));
  jo.on("response", (r) => r.status() >= 500 && errors.push(`${r.status()} ${r.url()}`));
  await jo.goto(`/invite/${token}`);
  await jo.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await jo.getByText("I accept the Terms of Service").click();
  await jo.getByRole("button", { name: "Create my account" }).click();

  // 1. Your workspace: "looking for a job" makes a job-seeker workspace.
  await jo.getByRole("radio", { name: /I am looking for a job/ }).check();
  await jo.getByLabel("Your name").fill("Jo Onboard");
  await expect(jo.getByText("This cannot be changed later.")).toBeVisible();
  await jo.getByRole("button", { name: "Create workspace" }).click();
  await expect(jo).toHaveURL(/\/onboarding\?step=2$/);
  const me = await (await jo.request.get("/api/auth/me")).json();
  await jo.evaluate((key) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${me.user.id}`);
  const ws = me.workspaces[0];
  const headers = { ...WRITE, "X-Workspace-Id": ws.id };

  // 2. Your résumé: one upload; the other sources wait, closed, under "Add more sources".
  await expect(jo.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  await expect(jo).toHaveTitle("Your résumé · Step 2 of 5 · Outbound");
  await expect(jo.getByTestId("sources-need")).toContainText("Upload your résumé to go on.");
  const more = jo.getByTestId("more-sources");
  await expect(more).not.toHaveAttribute("open", "");
  await expect(more).toContainText("Add more sources (optional)");
  await expect(jo.getByLabel("GitHub username")).toBeHidden();
  await sourceCard(jo, "Résumé").locator("input[type=file]").setInputFiles({ name: "jo-resume.pdf", mimeType: "application/pdf", buffer: resumePdf(RESUME, []) });

  // 3. It is read by itself, and what we suggest opens: nothing added yet, nothing saved.
  await expect(jo).toHaveURL(/step=3/, { timeout: 20_000 });
  await expect(jo.getByRole("heading", { name: "Here's what we suggest", level: 1 })).toBeVisible();
  await expect(jo.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
  const counter = jo.getByTestId("suggest-counter");
  await expect(counter).toContainText(/^0 added · \d+ to answer/);
  for (const section of ["About you", "Your work", "Your job search"]) await expect(jo.getByRole("heading", { name: new RegExp(`^${section}`), level: 2 })).toBeVisible();
  await expect(suggestRow(jo, "signature_title").getByRole("button", { name: "Data Engineer", exact: true, pressed: false })).toBeVisible();

  await jo.getByRole("button", { name: "Add everything" }).click();
  await expect(jo.getByRole("button", { name: "Add everything" })).toHaveCount(0);
  const before = Number((await counter.innerText()).match(/(\d+) to answer/)![1]);
  expect(before).toBeGreaterThan(0);
  // A question nothing could answer is one tap.
  const notice = suggestRow(jo, "notice_period");
  await expect(notice).toHaveAttribute("data-state", "ask");
  await notice.getByRole("button", { name: "30 days" }).click();
  await expect(notice).toHaveAttribute("data-state", "added");
  await expect(counter).toContainText(`${before - 1} to answer`);
  const profileBefore = await (await jo.request.get("/api/settings/sender-profile", { headers })).json();
  expect(profileBefore.reviewed_at, "nothing is confirmed by adding").toBeFalsy();
  await jo.getByRole("button", { name: "Next: check and confirm" }).click();

  // 4. Check and confirm: open fields with where each came from; still nothing saved.
  await expect(jo.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
  await expect(jo.getByRole("textbox", { name: "Headline" })).toHaveValue("Data Engineer");
  await expect(jo.getByTestId("from-signature_title")).toContainText("Résumé");
  await expect(jo.getByTestId("from-case_studies")).toContainText("Résumé"); // a sentence per line keeps its source too
  await expect(jo.getByLabel("Notice period")).toHaveValue("30 days");
  // The workspace's blank search is still blank: no titles, no description.
  for (const c of await (await jo.request.get("/api/settings/campaigns", { headers })).json()) expect([c.target_titles, c.icp_description], "no job search before the Save").toEqual([[], null]);
  await saveAll(jo);

  // One Save confirmed the profile and made the job search.
  const profile = await (await jo.request.get("/api/settings/sender-profile", { headers })).json();
  expect(profile.reviewed_at).toBeTruthy();
  expect(profile.signature_title).toBe("Data Engineer");
  expect(profile.notice_period).toBe("30 days");
  expect(profile.roles_sought).toContain("Data Engineer");
  const search = (await (await jo.request.get("/api/settings/campaigns", { headers })).json()).find((c: { status: string }) => c.status === "active");
  expect(search.target_titles).toContain("CTO");

  // 5. Mailbox can wait; Today follows, with the first search one press away.
  await jo.getByRole("button", { name: "Do this later" }).click();
  await expect(jo.getByRole("heading", { name: "Today" })).toBeVisible();
  await expect(jo.getByRole("region", { name: "Your setup" })).toHaveCount(0);
  await expect(jo.getByTestId("first-companies").getByRole("button", { name: "Start search" })).toBeVisible();
  const setup = await (await jo.request.get("/api/setup", { headers })).json();
  const ok = new Set(setup.items.filter((i: { status: string }) => i.status === "ok").map((i: { key: string }) => i.key));
  for (const key of ["sources", "profile", "signature", "campaign"]) expect(ok.has(key), key).toBe(true);
  expect(errors).toEqual([]);
  await context.close();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });

  test("the same walk on a phone: one column, nothing sideways, every control 44px, one tap per answer", async ({ page }) => {
    test.setTimeout(120_000);
    const seeker = await withSuggestions(page, "phone");
    await page.goto(`/w/${seeker.slug}/onboarding`);
    // Setup opens where the person is: the résumé is read, so What we suggest.
    await expect(page).toHaveURL(/step=3/);
    await expect(page.getByTestId("suggest")).toBeVisible();
    expect(await page.evaluate(() => matchMedia("(pointer: coarse)").matches), "the page sees a touch screen").toBe(true);
    await page.getByRole("button", { name: "Add everything" }).tap();
    await suggestRow(page, "notice_period").getByRole("button", { name: "Immediately" }).tap();
    await page.waitForTimeout(400);
    expect(await sideways(page), "What we suggest scrolls sideways").toBeLessThanOrEqual(0);
    expect(await page.locator("main").evaluate(SMALL_CONTROLS), "controls under 44px on What we suggest").toEqual([]);
    // The bar with Next stays at the bottom of the screen.
    const bar = (await page.getByTestId("suggest-bar").boundingBox())!;
    expect(Math.round(bar.y + bar.height)).toBeLessThanOrEqual(812);
    expect(bar.y + bar.height).toBeGreaterThan(812 - 4);

    await page.getByRole("button", { name: "Next: check and confirm" }).tap();
    await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
    await expect(page.getByLabel("Notice period")).toHaveValue("Immediately");
    await page.waitForTimeout(400);
    expect(await sideways(page), "Check and confirm scrolls sideways").toBeLessThanOrEqual(0);
    expect(await page.locator("main").evaluate(SMALL_CONTROLS), "controls under 44px on Check and confirm").toEqual([]);
    await saveAll(page);
  });
});
