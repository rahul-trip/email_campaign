import type { Page, Route } from "@playwright/test";
import { emailedToken, expect, test, unique } from "./helpers";
import { finishSetup, inWorkspace, resumePdf, seekerWorkspace, staffLogin, type Seeker } from "./seeker-helpers";

// A new job seeker's setup, walked as a person walks it, and the rough edges found in production
// (2026-12-04) each held by a test: the header that let content show through, the long wait with a
// dead-looking button, a later step ticked while the profile was open with nothing saying why, a
// jump back to Your profile, columns that moved between steps, Today before setup. Every person and
// company here is invented.
const WRITE = { "X-Requested-With": "outbound" };
const DRAFT_ROUTE = "/api/setup/profile-draft";
const BRIEF_ROUTE = "**/brief/regenerate";

test.use({ actionTimeout: 15_000, permissions: ["clipboard-read", "clipboard-write"] });

const steps = (page: Page) => page.getByRole("navigation", { name: "Setup steps" }).locator("visible=true").first();
const stepButton = (page: Page, name: RegExp) => steps(page).getByRole("button", { name });
const header = (page: Page) => page.getByTestId("onboarding-header");
const setupOf = async (page: Page, seeker: Seeker) => (await page.request.get("/api/setup", { headers: seeker.headers })).json();

async function addSources(page: Page, seeker: Seeker) {
  for (const [kind, url] of [["github", "octocat"], ["website", `jo-${unique("site", "com")}`]] as const) {
    expect((await page.request.put(`/api/candidate/sources/${kind}`, { data: { url }, headers: seeker.headers })).ok()).toBeTruthy();
  }
}

/** Draft, read both parts, tick and save: ends on What you want. */
async function confirmProfile(page: Page) {
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await page.getByRole("button", { name: "Looks right" }).click();
  await page.getByRole("checkbox", { name: "Everything here is true" }).check();
  await page.getByRole("button", { name: "Save my profile" }).click();
  await expect(page.getByRole("heading", { name: "What you want", level: 1 })).toBeVisible();
}

/** Hold a route's answer for `ms`, the way a slow production server would. */
const slow = (ms: number) => async (route: Route) => {
  await new Promise((resolve) => setTimeout(resolve, ms));
  await route.continue();
};

test("a new job seeker walks setup from the invitation to Today, every step asserted", async ({ page, browser }) => {
  test.setTimeout(180_000);
  await staffLogin(page);
  const email = `jo-${Date.now().toString(36)}@seeker-flow.example`;
  expect((await page.request.post("/api/admin/invitations", { data: { email }, headers: WRITE })).status()).toBe(201);
  const token = await emailedToken(page, "invite", email);
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["clipboard-read", "clipboard-write"] });
  const jo = await context.newPage();
  const errors: string[] = [];
  jo.on("pageerror", (e) => errors.push(e.message));
  jo.on("response", (r) => r.status() >= 500 && errors.push(`${r.status()} ${r.url()}`));
  jo.on("console", (m) => m.type() === "error" && !/status of 4\d\d/.test(m.text()) && errors.push(m.text()));

  // 1. Your workspace.
  await jo.goto(`/invite/${token}`);
  await jo.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await jo.getByText("I accept the Terms of Service").click();
  await jo.getByRole("button", { name: "Create my account" }).click();
  await jo.getByRole("radio", { name: /I am looking for a job/ }).check();
  await jo.getByLabel("Your name").fill("Jo Flow");
  await jo.getByRole("button", { name: "Create workspace" }).click();
  await expect(jo).toHaveURL(/\/onboarding\?step=2$/);
  const me = await (await jo.request.get("/api/auth/me")).json();
  await jo.evaluate((key) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${me.user.id}`);
  const ws = me.workspaces[0];
  const seeker: Seeker = { id: ws.id, slug: ws.slug, name: ws.name, userId: me.user.id, headers: { ...WRITE, "X-Workspace-Id": ws.id } };

  // 2. About you: where you are, what to do, and two GitHub accounts plus a website.
  await expect(jo.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
  await expect(jo).toHaveTitle("About you · Step 2 of 6 · Outbound");
  await expect(stepButton(jo, /About you/)).toHaveAttribute("aria-current", "step");
  await expect(jo.getByText(/Give us at least two of these four\. We read them and write a first draft of your profile; you check every line/)).toBeVisible();
  const count = jo.getByRole("status").filter({ hasText: /of 4 added/ });
  await jo.getByLabel("GitHub username").fill("octocat");
  await jo.getByRole("button", { name: "Add GitHub" }).click();
  await expect(count).toContainText("1 of 4 added");
  await jo.getByRole("button", { name: "Add another GitHub" }).click();
  await jo.getByLabel("GitHub username").fill("octocat-two");
  await jo.getByRole("button", { name: "Add GitHub" }).click();
  await expect(jo.getByRole("list", { name: "GitHub: added" }).getByRole("listitem")).toHaveCount(2);
  await jo.getByLabel("Website address").fill("https://jo-flow.com");
  await jo.getByRole("button", { name: "Add Website" }).click();
  await expect(count).toContainText("2 of 4 added");
  await jo.getByRole("button", { name: "Draft my profile" }).click();

  // 3. Your profile: the keyboard is on the step's name; the step says it is not done until saved.
  await expect(jo).toHaveURL(/step=3/);
  await expect(jo.getByRole("heading", { name: "Your profile", level: 1 })).toBeFocused();
  await expect(jo.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(jo.getByTestId("profile-state")).toContainText("Not done yet. Check both parts");
  await expect(jo.getByLabel("Headline")).toHaveValue("Backend engineer");
  await confirmProfile(jo);
  await expect(stepButton(jo, /Your profile/).getByLabel("Done:")).toBeVisible();

  // 4. What you want: the keyboard on its name, nothing says the profile is open, roles and titles picked from the lists.
  await expect(jo).toHaveURL(/step=4/);
  await expect(jo.getByRole("heading", { name: "What you want", level: 1 })).toBeFocused();
  await expect(jo.getByTestId("profile-open")).toHaveCount(0);
  await jo.getByRole("button", { name: /Funded AI startups, backend, remote/ }).click();
  await jo.getByLabel("Roles you want").fill("data");
  await jo.getByRole("option", { name: "Data Engineer", exact: true }).click();
  await expect(jo.getByRole("button", { name: "Remove Data Engineer" })).toBeVisible();
  await jo.getByLabel("Job titles to write to, best first").fill("talent");
  await jo.getByRole("option", { name: "Head of Talent", exact: true }).click();
  await jo.getByLabel("Notice period").fill("30 days");
  await jo.getByRole("button", { name: "Save and continue" }).click();

  // 5. First companies: forward, and a reload stays here.
  await expect(jo).toHaveURL(/step=5/);
  await expect(jo.getByRole("heading", { name: "Find your first companies", level: 1 })).toBeFocused();
  await jo.reload();
  await expect(jo.getByRole("heading", { name: "Find your first companies", level: 1 })).toBeVisible();
  const search = (await (await jo.request.get("/api/settings/campaigns", { headers: seeker.headers })).json())[0];
  expect(search.target_titles).toContain("Head of Talent");
  const profile = await (await jo.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json();
  expect(profile.roles_sought).toContain("Data Engineer");
  expect(profile.notice_period).toBe("30 days");
  expect(profile.reviewed_at).toBeTruthy();
  await jo.getByRole("button", { name: "Do this later" }).click();

  // 6. Mailbox, then Today.
  await expect(jo.getByRole("heading", { name: "Connect your mailbox", level: 1 })).toBeVisible();
  await jo.getByRole("button", { name: "Do this later" }).click();
  await expect(jo.getByRole("heading", { name: "Today" })).toBeVisible();

  // Today agrees with the server's list: About you, Your profile and What you want are done, so
  // what is ready leads and the setup row is gone.
  const setup = await setupOf(jo, seeker);
  const ok = new Set(setup.items.filter((i: { status: string }) => i.status === "ok").map((i: { key: string }) => i.key));
  for (const key of ["sources", "profile", "signature", "campaign"]) expect(ok.has(key), key).toBe(true);
  await expect(jo.getByRole("region", { name: "Your setup" })).toHaveCount(0);
  await expect(jo.getByRole("link", { name: "Continue setup" })).toHaveCount(0);
  await expect(jo.getByTestId("guide")).toBeVisible();
  expect(errors).toEqual([]);
  await context.close();
});

test("the header is opaque and a field scrolled or tabbed to stops below it, never under it", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "head");
  await finishSetup(page, seeker);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByLabel("Roles you want")).toBeVisible();
  await page.getByRole("button", { name: /More filters/ }).click();
  const look = await header(page).evaluate((el) => {
    const style = getComputedStyle(el);
    return { background: style.backgroundColor, filter: style.backdropFilter };
  });
  expect(look.background, "an opaque header").not.toMatch(/rgba\(.*,\s*0?\.\d+\)/);
  expect(look.filter === "none" || look.filter === "").toBe(true);

  await page.mouse.wheel(0, 3000);
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(100);
  // What is at the header's place is the header, not the step's content.
  const top = await page.evaluate(() => {
    const at = document.elementFromPoint(window.innerWidth / 2, 32);
    return Boolean(at?.closest("[data-testid=onboarding-header]"));
  });
  expect(top).toBe(true);
  const bottom = (await header(page).boundingBox())!;
  expect(bottom.y).toBe(0);
  // The first field, focused from the bottom of the page, comes into view below the header.
  await page.getByLabel("Roles you want").focus();
  const field = (await page.getByLabel("Roles you want").boundingBox())!;
  expect(field.y).toBeGreaterThanOrEqual(bottom.y + bottom.height);
});

test("nothing of another page is under the setup: no side bar, no top bar, the frame covers the screen", async ({ page }) => {
  for (const size of [{ width: 1440, height: 900 }, { width: 375, height: 812 }]) {
    await page.setViewportSize(size);
    const seeker = await seekerWorkspace(page, "cover");
    await page.goto(inWorkspace(seeker, "/onboarding"));
    await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Open menu" })).toHaveCount(0);
    const frame = await page.evaluate(() => {
      const root = document.getElementById("root")!.firstElementChild as HTMLElement;
      return { height: root.getBoundingClientRect().height, background: getComputedStyle(root).backgroundColor };
    });
    expect(frame.height).toBeGreaterThanOrEqual(size.height);
    expect(frame.background).not.toBe("rgba(0, 0, 0, 0)");
  }
});

test("Save and continue says what it does while it waits, cannot be pressed twice, and holds the way out", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "wait");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await confirmProfile(page);
  const sent: string[] = [];
  page.on("request", (r) => {
    const url = r.url();
    if (["POST", "PATCH"].includes(r.method()) && /\/api\/settings\/(campaigns|seeker-preferences)/.test(url)) sent.push(`${r.method()} ${new URL(url).pathname}`);
  });
  await page.route(BRIEF_ROUTE, slow(3000));
  await page.getByRole("button", { name: /Funded AI startups, backend, remote/ }).click();
  await page.getByRole("button", { name: "Save and continue" }).dblclick();

  const busy = page.getByRole("button", { name: /Saving…|Writing what we look for…/ });
  await expect(busy).toBeDisabled();
  await expect(page.getByTestId("want-progress")).toContainText("Writing what we look for from your answers (2 of 2)");
  await expect(page.getByTestId("want-progress")).toContainText("up to a minute");
  // The button stays readable (not faded), and moving away waits.
  expect(Number(await busy.evaluate((el) => getComputedStyle(el).opacity))).toBe(1);
  await expect(stepButton(page, /About you/)).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByRole("link", { name: "Save and finish later" })).toHaveAttribute("aria-disabled", "true");
  await stepButton(page, /About you/).click({ force: true });
  await expect(page).toHaveURL(/step=4/);

  await expect(page.getByRole("heading", { name: "Find your first companies", level: 1 })).toBeVisible({ timeout: 20_000 });
  const once = (what: RegExp) => sent.filter((s) => what.test(s)).length;
  expect(once(/seeker-preferences/), sent.join("\n")).toBe(1);
  // The search is saved once before its brief is written (the brief may then keep the sizes chosen, with one more change).
  const beforeBrief = sent.slice(0, sent.findIndex((x) => /brief\/regenerate/.test(x)));
  expect(beforeBrief.filter((x) => /campaigns(\/[^/]+)?$/.test(x)), sent.join("\n")).toHaveLength(1);
  expect(once(/brief\/regenerate/), sent.join("\n")).toBe(1);
});

test("Back keeps what was typed on What you want, and so does a reload", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "back");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await confirmProfile(page);
  const roles = page.getByLabel("Roles you want");
  await roles.fill("Robotics Engineer");
  await roles.press("Enter");
  await page.getByLabel("Notice period").fill("45 days");
  await page.getByRole("button", { name: "Back", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
  await stepButton(page, /What you want/).click();
  await expect(page.getByRole("button", { name: "Remove Robotics Engineer" })).toBeVisible();
  await expect(page.getByLabel("Notice period")).toHaveValue("45 days");
  await page.reload();
  await expect(page).toHaveURL(/step=4/);
  await expect(page.getByRole("button", { name: "Remove Robotics Engineer" })).toBeVisible();
  await expect(page.getByLabel("Notice period")).toHaveValue("45 days");
});

test("a reload while the profile is drafted opens the same step with the draft, without drafting again", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "midway");
  await addSources(page, seeker);
  const posts: string[] = [];
  page.on("request", (r) => r.method() === "POST" && r.url().includes(DRAFT_ROUTE) && posts.push(r.url()));
  // The server drafts at once; its answer reaches the page only later, as on a slow day.
  await page.route(`**${DRAFT_ROUTE}`, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 4000));
    await route.fulfill({ response }).catch(() => undefined);
  });
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page.getByText("Drafting your profile")).toBeVisible();
  await page.waitForTimeout(1000);
  await page.reload();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByLabel("Headline")).toHaveValue("Backend engineer", { timeout: 20_000 });
  expect(posts).toHaveLength(1);
});

test("profile left open: setup goes forward from What you want, and the step list, the step and Today say what is missing", async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "open");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  // Straight to What you want, without confirming.
  await stepButton(page, /What you want/).click();
  await expect(page.getByTestId("profile-open")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm your profile" })).toBeVisible();
  await page.getByRole("button", { name: /Funded AI startups, backend, remote/ }).click();
  await page.getByRole("button", { name: "Save and continue" }).click();

  // Forward to First companies, never back to Your profile.
  await expect(page).toHaveURL(/step=5/);
  await expect(page.getByRole("heading", { name: "Find your first companies", level: 1 })).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page).toHaveURL(/step=5/);
  await expect(stepButton(page, /Your profile/)).toContainText("Not confirmed yet");
  await expect(stepButton(page, /What you want/).getByLabel("Done:")).toBeVisible();

  // Today: the row shows Your profile as the step, and the line under it says why and links to it.
  await page.getByRole("link", { name: "Save and finish later" }).click();
  await expect(page.getByRole("heading", { name: "Today" })).toBeVisible();
  const setup = await setupOf(page, seeker);
  expect(setup.items.find((i: { key: string }) => i.key === "profile").status).toBe("missing");
  expect(setup.items.find((i: { key: string }) => i.key === "campaign").status).toBe("ok");
  const row = page.getByRole("region", { name: "Your setup" });
  await expect(row.locator("[aria-current=step]")).toContainText("Your profile");
  await expect(page.getByTestId("setup-note")).toContainText("Your profile is not done (not confirmed yet)");
  await page.getByTestId("setup-note").getByRole("link", { name: "Confirm your profile" }).click();
  await expect(page).toHaveURL(/onboarding\?step=3/);
  await expect(page.getByTestId("profile-state")).toContainText("Not done yet");
});

for (const size of [
  { width: 1440, height: 900 },
  { width: 375, height: 812 },
]) {
  test(`every step keeps the same columns and nothing scrolls sideways at ${size.width}`, async ({ page }) => {
    test.setTimeout(90_000);
    await page.setViewportSize(size);
    const seeker = await seekerWorkspace(page, `cols${size.width}`);
    await finishSetup(page, seeker);
    const boxes: string[] = [];
    for (const step of [2, 3, 4, 5, 6]) {
      await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=${step}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForTimeout(400); // the step's rise animation
      const main = (await page.locator("main").first().boundingBox())!;
      const nav = size.width >= 1024 ? (await steps(page).boundingBox())! : null;
      boxes.push(JSON.stringify({ main: [Math.round(main.x), Math.round(main.width)], nav: nav && [Math.round(nav.x), Math.round(nav.width)] }));
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(wide, `step ${step} scrolls sideways`).toBeLessThanOrEqual(0);
    }
    expect(new Set(boxes).size, boxes.join("\n")).toBe(1);
  });
}

test("a brand-new job seeker opening Today is taken to setup; after Later, Today shows the setup row and nothing to compete with it", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await seekerWorkspace(page, "fresh");
  await page.goto(inWorkspace(seeker));
  await expect(page).toHaveURL(/\/onboarding\?step=2/);
  await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
  await page.getByRole("link", { name: "Save and finish later" }).click();
  // Back on the home page it stays (no second trip to setup): the setup row leads.
  await expect(page.getByRole("region", { name: "Your setup" })).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page).not.toHaveURL(/onboarding/);
  await expect(page.getByText(/of 50 ready/)).toHaveCount(0);
  await expect(page.locator("header").getByRole("link", { name: /Add companies/ })).toHaveCount(0);
});

test("roles and titles: search, add, remove, a value of your own, the keyboard, and saved after a reload", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "pick");
  await finishSetup(page, seeker);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  const titles = page.getByLabel("Job titles to write to, best first");
  await expect(titles).toHaveAttribute("role", "combobox");
  const list = page.getByRole("listbox", { name: "Suggestions" }).nth(1);
  // The saved titles are shown chosen; a few suggestions, then all of them.
  await expect(list.getByRole("option", { name: "CTO", exact: true })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("button", { name: /Show all \(\d+\)/ }).nth(1).click();
  await expect(list.getByRole("option", { name: "Head of Talent", exact: true })).toBeVisible();
  // Search narrows; a click adds; a second click removes.
  await titles.fill("recruit");
  await expect(list.getByRole("option", { name: "Head of Talent", exact: true })).toHaveCount(0); // narrowed
  await expect(list.getByRole("option", { name: "Add “recruit”", exact: true })).toBeVisible(); // and offered as typed
  await list.getByRole("option", { name: "Technical Recruiter", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove Technical Recruiter" })).toBeVisible();
  await titles.fill("recruit");
  await list.getByRole("option", { name: "Technical Recruiter", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove Technical Recruiter" })).toHaveCount(0);
  // A value of your own.
  await titles.fill("Chief Scientist");
  await expect(list.getByRole("option", { name: "Add “Chief Scientist”", exact: true })).toBeVisible();
  await titles.press("Enter");
  await expect(page.getByRole("button", { name: "Remove Chief Scientist" })).toBeVisible();
  // The keyboard: arrows to an option, Enter adds it; Backspace in the empty box removes the last.
  await titles.fill("founder");
  await titles.press("ArrowDown");
  await titles.press("ArrowDown");
  await titles.press("Enter");
  await expect(page.getByRole("button", { name: "Remove Co-founder" })).toBeVisible();
  await titles.press("Backspace");
  await expect(page.getByRole("button", { name: "Remove Co-founder" })).toHaveCount(0);
  // Best first: move one up.
  await page.getByRole("button", { name: "Move Chief Scientist up" }).click();
  await page.getByRole("button", { name: "Save and continue" }).click();
  await expect(page.getByRole("heading", { name: "Find your first companies", level: 1 })).toBeVisible();
  const search = (await (await page.request.get("/api/settings/campaigns", { headers: seeker.headers })).json()).find((c: { status: string }) => c.status === "active");
  expect(search.target_titles).toContain("Chief Scientist");
  expect(search.target_titles).not.toContain("Technical Recruiter");
  expect(search.target_titles.indexOf("Chief Scientist")).toBe(search.target_titles.length - 2);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByRole("button", { name: "Remove Chief Scientist" })).toBeVisible();
});

test("your own chat assistant: the prompt is copied, its JSON fills the form, a wrong value or a big file changes nothing", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "json");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  const box = page.getByTestId("own-assistant");
  await box.getByText("Use your own chat assistant").click();
  await box.getByRole("button", { name: "Copy the prompt" }).click();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toContain("Use ONLY what I tell you");
  expect(copied).toContain('"signature_title"');

  // A wrong value: nothing changes, and the field is named.
  await box.getByLabel("Paste JSON").fill(JSON.stringify({ signature_name: "Jo Json", years: "many" }));
  await box.getByRole("button", { name: "Fill the form" }).click();
  await expect(box.getByRole("alert")).toContainText("years: should be a whole number");
  await expect(page.getByLabel("Name", { exact: true })).not.toHaveValue("Jo Json");

  // A good one fills the form (not saved, not ticked); an unknown key is left out and said.
  await box.getByLabel("Paste JSON").fill(JSON.stringify({ signature_name: "Jo Json", signature_title: "Data engineer", years: 7, roles_sought: ["Data Engineer"], favourite_colour: "green" }));
  await box.getByRole("button", { name: "Fill the form" }).click();
  await expect(box.getByRole("status")).toContainText("Filled 4 fields");
  await expect(box.getByRole("status")).toContainText("favourite_colour");
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Jo Json");
  await expect(page.getByLabel("Headline")).toHaveValue("Data engineer");
  await expect(page.getByLabel("Years of experience")).toHaveValue("7");
  expect((await (await page.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json()).reviewed_at).toBeFalsy();

  // A file over 100 KB is refused.
  await box.locator("input[type=file]").setInputFiles({ name: "big.json", mimeType: "application/json", buffer: Buffer.alloc(101 * 1024, " ") });
  await expect(box.getByRole("alert")).toContainText("larger than 100 KB");
  await expect(page.getByLabel("Headline")).toHaveValue("Data engineer");
});

test("light mode is warm paper: no white page or card", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("outbound.theme", "light"));
  const seeker = await seekerWorkspace(page, "paper");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
  await expect(page.locator(".card").first()).toBeVisible();
  const colours = await page.evaluate(() => [document.body, document.querySelector(".card")!].map((el) => getComputedStyle(el).backgroundColor));
  for (const colour of colours) expect(colour).not.toBe("rgb(255, 255, 255)");
});

// ----------------------------------------------------------------- the 2026-12-04 polish pass

const card = (page: Page, title: string) => page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: title, exact: true }) });

test("About you: the résumé shows what we read, Add all found adds every link, and the count says what is missing", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "glance");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const need = page.getByTestId("sources-need");
  await expect(need).toContainText("0 of 4 added. Add 2 more to draft your profile.");
  // Each of the four says what it gives; the placeholders are not someone else's name.
  await expect(card(page, "GitHub")).toContainText("What you build and the languages you use");
  await expect(page.getByLabel("GitHub username")).toHaveAttribute("placeholder", "your-username");
  await expect(card(page, "LinkedIn")).toContainText("We show the address on your proof-of-work page");
  await expect(card(page, "LinkedIn").getByText("Upload your LinkedIn profile as a PDF")).toBeVisible();

  const pdf = resumePdf(["Jo Glance", "Senior Backend Engineer", "Gridco, 2017 - Present", "Skills: Python, Go, PostgreSQL"], ["https://github.com/octocat", "https://www.linkedin.com/in/jo-glance"]);
  await card(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "jo-glance.pdf", mimeType: "application/pdf", buffer: pdf });
  const glance = page.getByTestId("resume-glance");
  await expect(glance).toContainText("We read: Jo Glance · Senior Backend Engineer");
  await expect(glance).toContainText("Python");
  await expect(glance).toContainText("Not right? You check every line on the next step.");
  await expect(card(page, "Résumé")).not.toContainText("characters read");
  // One more is needed, and the fastest way is named beside the button.
  await expect(need).toContainText("1 of 4 added. Add one more to draft your profile. The GitHub or LinkedIn found in your résumé are one click.");
  const all = page.getByRole("button", { name: "Add all found (2)" });
  await expect(all).toBeVisible();
  // Single adds stay in their cards.
  await expect(card(page, "GitHub").getByRole("button", { name: /^Add .*octocat.* to GitHub$/ })).toBeVisible();
  await all.click();
  await expect(need).toContainText("3 of 4 added.");
  await expect(need).toContainText("Ready to draft your profile.");
  await expect(page.getByTestId("found-all")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Draft my profile" })).not.toHaveAttribute("aria-disabled", "true");
});

test("About you: the Draft button that cannot draft yet is readable, has its reason beside it, and a press says it louder", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "nudge");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const draft = page.getByRole("button", { name: "Draft my profile" });
  const need = page.getByTestId("sources-need");
  await expect(draft).toHaveAttribute("aria-disabled", "true");
  expect(Number(await draft.evaluate((el) => getComputedStyle(el).opacity))).toBe(1);
  // The reason is on the same row, right before the button.
  const [a, b] = [(await need.boundingBox())!, (await draft.boundingBox())!];
  expect(Math.abs(a.y + a.height / 2 - (b.y + b.height / 2))).toBeLessThan(30);
  expect(b.x - (a.x + a.width)).toBeLessThan(40);
  const before = await need.evaluate((el) => getComputedStyle(el).color);
  await draft.click({ force: true });
  await expect.poll(() => need.evaluate((el) => getComputedStyle(el).color)).not.toBe(before);
  await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
});

test("the step list says which steps are needed, which are optional, and which one needs you", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "legend");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await expect(steps(page).getByTestId("steps-legend")).toContainText("Steps 2 to 4 are needed before any note is written.");
  await expect(stepButton(page, /First companies/)).toContainText("Optional");
  await expect(stepButton(page, /Mailbox/)).toContainText("Optional");
  await expect(stepButton(page, /About you/)).not.toContainText("Optional");
  // Each step says what it is for and what happens next.
  for (const [step, line] of [
    [4, "We use it to find companies and to choose who to write to."],
    [5, "Nothing is sent from here. You can skip this and search later."],
    [6, "Nothing is sent until you press Send there yourself."],
  ] as const) {
    await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=${step}`);
    await expect(page.getByText(line)).toBeVisible();
  }
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByText("Start from an example")).toBeVisible();
  const roles = page.getByText("Roles you want", { exact: true }).locator("xpath=../..");
  await expect(roles).toContainText("Required");
});

/** Every visible text on the page: its size, and its contrast with the colour really behind it (WCAG). */
const READABILITY = () => {
  const parse = (c: string) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    const p = m ? m[1]!.split(/[ ,/]+/).filter(Boolean).map(Number) : [0, 0, 0, 1];
    return [p[0]!, p[1]!, p[2]!, p[3] === undefined ? 1 : p[3]];
  };
  const over = (t: number[], u: number[]) => [0, 1, 2].map((i) => t[i]! * t[3]! + u[i]! * (1 - t[3]!)).concat(1);
  const lum = (c: number[]) => {
    const f = (v: number) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * f(c[0]!) + 0.7152 * f(c[1]!) + 0.0722 * f(c[2]!);
  };
  const back = (el: Element) => {
    const layers: number[][] = [];
    for (let n: Element | null = el; n; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c[3]! > 0) {
        layers.push(c);
        if (c[3]! >= 1) break;
      }
    }
    let base = layers.length && layers[layers.length - 1]![3]! >= 1 ? layers.pop()! : parse(getComputedStyle(document.body).backgroundColor);
    for (let i = layers.length - 1; i >= 0; i--) base = over(layers[i]!, base);
    return base;
  };
  const found: string[] = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    const el = t.parentElement;
    const text = (t.textContent ?? "").trim();
    if (!el || !text || el.closest("[aria-hidden=true],.sr-only,[disabled],[aria-disabled=true],script,style")) continue;
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    if (r.width < 1 || r.height < 1 || s.visibility === "hidden") continue;
    const size = parseFloat(s.fontSize);
    if (size < 13) found.push(`${size}px: ${text.slice(0, 40)}`);
    let opacity = 1;
    for (let n: Element | null = el; n; n = n.parentElement) opacity *= Number(getComputedStyle(n).opacity);
    const bg = back(el);
    const fg = parse(s.color);
    const shown = over([fg[0]!, fg[1]!, fg[2]!, fg[3]! * opacity], bg);
    const [x, y] = [lum(shown), lum(bg)].sort((m, n) => n - m);
    const ratio = (x! + 0.05) / (y! + 0.05);
    const large = size >= 24 || (Number(s.fontWeight) >= 700 && size >= 18.66);
    if (ratio < (large ? 3 : 4.5)) found.push(`contrast ${ratio.toFixed(2)}: ${text.slice(0, 40)}`);
  }
  return found;
};

for (const theme of ["dark", "light"] as const) {
  test(`every setup step in ${theme} mode: no text under 13px, and every text passes contrast`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
    await page.setViewportSize({ width: 1440, height: 900 });
    const seeker = await seekerWorkspace(page, `read${theme}`);
    // About you empty, then with a résumé (its glance and the found links), then the rest set up.
    await page.goto(inWorkspace(seeker, "/onboarding"));
    await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
    await page.waitForTimeout(400); // the step's rise animation
    expect(await page.evaluate(READABILITY), "About you").toEqual([]);
    const pdf = resumePdf(["Jo Read", "Data Engineer", "Skills: Python, SQL"], ["https://github.com/octocat"]);
    await card(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "jo-read.pdf", mimeType: "application/pdf", buffer: pdf });
    await expect(page.getByTestId("resume-glance")).toBeVisible();
    expect(await page.evaluate(READABILITY), "About you with a résumé").toEqual([]);
    await finishSetup(page, seeker);
    for (const step of [3, 4, 5, 6]) {
      await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=${step}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("status", { name: "Loading" })).toHaveCount(0);
      await page.waitForTimeout(400); // the step's rise animation
      expect(await page.evaluate(READABILITY), `step ${step}`).toEqual([]);
    }
  });
}
