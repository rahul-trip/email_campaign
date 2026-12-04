import type { Browser, Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { expect, test, unique } from "./helpers";
import { inWorkspace, READABILITY, resumePdf, seekerWorkspace, type Seeker } from "./seeker-helpers";

// "What we found": the step between About you and Your profile that lists every fact read in a job
// seeker's sources with where it came from, asks only where sources disagree or say nothing, and
// saves nothing. And the way in for someone who left setup half done. Every person here is invented.
const DRAFT_ROUTE = "/api/setup/profile-draft";
const FOUND_ROUTE = "**/api/setup/findings";

test.use({ actionTimeout: 15_000 });

// The fake model reads a line "Key: value" as that fact, and the website says "Backend engineer":
// the headline is a choice; where the person lives, the notice period and overlap are not found.
const RESUME = ["Name: Jo Found", "Headline: Data Engineer", "Years: 7", "Skills: Python, SQL", "Roles: Data Engineer, Platform Engineer", "Achievement: Cut a nightly job from five hours to forty minutes", "Wants: Remote in Europe"];

async function addSources(page: Page, seeker: Seeker, resume = true) {
  const { headers } = seeker;
  if (resume) {
    const sent = await page.request.post("/api/candidate/sources/resume/upload", { multipart: { file: { name: "jo-found.pdf", mimeType: "application/pdf", buffer: resumePdf(RESUME, []) } }, headers });
    expect(sent.ok(), await sent.text()).toBeTruthy();
  }
  for (const [kind, url] of [["github", "octocat"], ["website", `jo-${unique("found", "com")}`]] as const) {
    expect((await page.request.put(`/api/candidate/sources/${kind}`, { data: { url }, headers })).ok()).toBeTruthy();
  }
}

/** Sources added and the profile drafted on the server: What we found has something to show. */
async function drafted(page: Page, stem: string) {
  const seeker = await seekerWorkspace(page, stem);
  await addSources(page, seeker);
  expect((await page.request.post(DRAFT_ROUTE, { headers: seeker.headers })).ok()).toBeTruthy();
  return seeker;
}

const senderProfile = async (page: Page, seeker: Seeker) => (await page.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json();
const counter = (page: Page) => page.getByTestId("found-counter");
const headline = (page: Page) => page.getByRole("group", { name: /Headline: your sources disagree/ });
const missing = (page: Page, label: string) => page.locator(`[data-row=missing]`).filter({ hasText: label });
const steps = (page: Page) => page.getByRole("navigation", { name: "Setup steps" }).locator("visible=true").first();

test("Draft my profile opens What we found: what needs you is open, what agrees is folded, and Fill puts the choices into Your profile without saving", async ({ page }) => {
  test.setTimeout(150_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "found");
  await addSources(page, seeker);
  const before = await senderProfile(page, seeker);
  // The draft takes a while, as in production.
  await page.route(`**${DRAFT_ROUTE}`, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 2500));
    await route.fulfill({ response }).catch(() => undefined);
  });
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=2`);
  await page.getByRole("button", { name: "Draft my profile" }).click();

  // While it is drafted: the step is already here, says what is happening and that a reload is safe.
  await expect(page).toHaveURL(/step=found/);
  await expect(page.getByRole("heading", { name: "What we found", level: 1 })).toBeFocused();
  await expect(page).toHaveTitle("What we found · Step 3 of 6 · Outbound");
  await expect(page.getByTestId("found-drafting")).toContainText("We are reading your 3 sources and noting where each fact comes from. This takes about 20 seconds.");
  await expect(steps(page).getByRole("button", { name: "What we found" })).toHaveAttribute("aria-current", "step");

  // Then the facts. The line under the title says nothing is saved; the counter says what is left.
  await expect(page.getByTestId("found")).toBeVisible();
  await expect(page.getByText(/Nothing is saved yet: you check the wording on the next step/)).toBeVisible();
  await expect(counter(page)).toHaveText("1 to decide · 3 missing · 8 agreed");
  await expect(page.getByTestId("found-left")).toHaveText("1 still to decide. We use our pick if you don't.");
  await expect(page.getByRole("button", { name: "Fill my profile" })).toBeEnabled(); // never blocked

  // Sources: each with how many facts it gave.
  const strip = page.getByTestId("found-sources");
  await expect(strip.getByRole("button", { name: /Résumé \d+ facts/ })).toBeVisible();
  await expect(strip.getByRole("button", { name: /GitHub · octocat \d+ facts/ })).toBeVisible();

  // Needs you: the headline, where two sources disagree. One is picked already; each has its quote.
  await expect(headline(page).getByText("Pick one", { exact: true })).toBeVisible();
  await expect(headline(page).getByRole("radio", { name: /Data Engineer · our pick/ })).toBeChecked();
  await expect(headline(page).getByText("“Headline: Data Engineer”")).toBeVisible();
  await expect(headline(page).getByText("“builds grid forecasting software”")).toBeVisible();
  for (const label of ["Where you live", "Notice period", "Overlap hours"]) await expect(missing(page, label).getByText("Not found")).toBeVisible();

  // Agreed: folded, with its count. Nothing in it is on the screen until it is opened.
  const agreed = page.getByRole("button", { name: /^Agreed 8/ });
  await expect(agreed).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("[data-row=agreed]")).toHaveCount(0);

  // A source chip: pointing at it shows the words read there; a click keeps them open; Esc closes.
  const chip = headline(page).getByRole("button", { name: /Résumé/ });
  await chip.hover();
  await expect(page.getByTestId("evidence")).toContainText("“Headline: Data Engineer”");
  await expect(page.getByTestId("evidence")).toContainText("jo-found.pdf");
  await chip.click();
  await expect(chip).toHaveAttribute("aria-expanded", "true");
  await page.mouse.move(5, 5);
  await expect(page.getByTestId("evidence")).toBeVisible(); // kept open
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("evidence")).toHaveCount(0);

  // Pick the other one, then type one of your own.
  await headline(page).getByRole("radio", { name: /Backend engineer/ }).check();
  await expect(counter(page)).toContainText("0 to decide");
  await expect(headline(page).getByText("Picked", { exact: true })).toBeVisible();
  await headline(page).getByRole("radio", { name: "Type my own" }).check();
  await expect(counter(page)).toContainText("1 to decide"); // nothing typed yet
  await page.getByLabel("Your own: Headline").fill("Data platform engineer");
  await expect(counter(page)).toContainText("0 to decide");

  // A fact no source gives: Add opens a field.
  await page.getByRole("button", { name: "Add: Where you live" }).click();
  await page.getByLabel("Add: Where you live").fill("Leeds, UK");
  await expect(missing(page, "Where you live").getByText("Added")).toBeVisible();
  await expect(counter(page)).toHaveText("0 to decide · 2 missing · 8 agreed");
  await expect(page.getByTestId("found-left")).toHaveText("2 not found stay empty unless you add them.");

  // Agreed, opened: a list keeps every source; one fact is left out; "use all agreed" puts it back and folds.
  await agreed.click();
  const row = (label: string) => page.locator("[data-row=agreed]").filter({ hasText: label });
  await expect(row("Skills and tools").getByRole("button", { name: "Leave out Python" })).toBeVisible();
  await expect(row("Skills and tools").getByRole("button", { name: /Résumé \+1/ })).toBeVisible(); // the résumé and GitHub both say Python
  await expect(row("GitHub octocat")).toContainText("Shown only");
  await row("Years of experience").getByRole("button", { name: "Leave out Years of experience" }).click();
  await expect(row("Years of experience")).toContainText("Left out");
  await expect(counter(page)).toContainText("7 agreed");
  await page.getByRole("button", { name: "Looks right, use all agreed" }).click();
  await expect(page.getByTestId("found-accepted")).toHaveText("All 6 will be used");
  await expect(counter(page)).toContainText("8 agreed");
  await expect(page.getByRole("button", { name: /^Agreed 8/ })).toHaveAttribute("aria-expanded", "false");

  // A source filters the list to what it gives.
  await strip.getByRole("button", { name: /GitHub · octocat/ }).click();
  await expect(page.getByText("Showing only what GitHub · octocat gives.")).toBeVisible();
  await expect(page.locator("[data-row=agreed]").filter({ hasText: "Years of experience" })).toHaveCount(0);
  await expect(page.locator("[data-row=agreed]").filter({ hasText: "Skills and tools" })).toBeVisible();
  await page.getByRole("button", { name: "Show everything" }).click();

  // A reload in the middle keeps every choice.
  await page.reload();
  await expect(page).toHaveURL(/step=found/);
  await expect(headline(page).getByRole("radio", { name: "Type my own" })).toBeChecked();
  await expect(page.getByLabel("Your own: Headline")).toHaveValue("Data platform engineer");
  await expect(page.getByLabel("Add: Where you live")).toHaveValue("Leeds, UK");
  await expect(page.getByTestId("found-accepted")).toBeVisible();

  // Fill my profile: Your profile opens with the values in open fields, each with where it came from.
  await page.getByRole("button", { name: "Fill my profile" }).click();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(page.getByLabel("Headline")).toHaveValue("Data platform engineer");
  await expect(page.getByTestId("from-signature_title")).toHaveText("You");
  await expect(page.getByLabel("Where you live now")).toHaveValue("Leeds, UK");
  await expect(page.getByTestId("from-location")).toHaveText("You");
  await expect(page.getByLabel("Years of experience")).toHaveValue("7");
  await expect(page.getByTestId("from-years")).toContainText("Résumé");
  await page.getByTestId("from-years").click();
  await expect(page.getByTestId("evidence")).toContainText("“Years: 7”");
  await page.keyboard.press("Escape");
  // A value the person changes is theirs from then on.
  await page.getByLabel("Years of experience").fill("8");
  await expect(page.getByTestId("from-years")).toHaveText("You");
  await page.getByRole("button", { name: "Looks right" }).click();
  await expect(page.getByTestId("from-technologies")).toContainText("Résumé");

  // Nothing was saved: the profile on the server is what it was, and the step is still open.
  expect(await senderProfile(page, seeker)).toEqual(before);
  const setup = await (await page.request.get("/api/setup", { headers: seeker.headers })).json();
  expect(setup.items.find((i: { key: string }) => i.key === "profile").status).toBe("missing");

  // Back is What we found, with the choices as they were. Ticking and saving is what saves.
  await page.getByRole("button", { name: "Back", exact: true }).click(); // to part 1
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await expect(page).toHaveURL(/step=found/);
  await expect(page.getByLabel("Your own: Headline")).toHaveValue("Data platform engineer");
  await page.getByRole("button", { name: "Fill my profile" }).click();
  await expect(page.getByLabel("Years of experience")).toHaveValue("8"); // the edit made on Your profile is kept
  await page.getByRole("button", { name: "Looks right" }).click();
  await page.getByRole("checkbox", { name: "Everything here is true" }).check();
  await page.getByRole("button", { name: "Save my profile" }).click();
  await expect(page.getByRole("heading", { name: "What you want", level: 1 })).toBeVisible();
  const after = await senderProfile(page, seeker);
  expect(after.signature_title).toBe("Data platform engineer");
  expect(after.location).toBe("Leeds, UK");
  expect(after.reviewed_at).toBeTruthy();
});

test("a draft with nothing found beside it (204) goes straight to Your profile, as before", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "old");
  await addSources(page, seeker, false);
  await page.route(FOUND_ROUTE, (route) => route.fulfill({ status: 204 }));
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=2`);
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();
  await expect(page.getByLabel("Headline")).toHaveValue("Backend engineer");
  // Back from there is About you: there is nothing found to go back to.
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
});

test("What we found before any draft says so and points at About you", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "none");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=found`);
  await expect(page.getByTestId("found-none")).toContainText("Nothing is drafted yet");
  await page.getByRole("button", { name: "Go to About you" }).click();
  await expect(page.getByRole("heading", { name: "About you", level: 1 })).toBeVisible();
});

test("the keyboard alone: J and K move, a number picks, E adds, X leaves out, A uses all agreed, Ctrl+Enter fills", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await drafted(page, "keys");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=found`);
  await expect(page.getByTestId("found")).toBeVisible();
  await expect(page.getByTestId("found-keys")).toBeVisible();
  await page.keyboard.press("j");
  await expect(page.locator("[data-row=choose]")).toBeFocused();
  await page.keyboard.press("2");
  await expect(headline(page).getByRole("radio", { name: /Backend engineer/ })).toBeChecked();
  await expect(counter(page)).toContainText("0 to decide");
  await page.keyboard.press("j");
  await expect(missing(page, "Where you live")).toBeFocused();
  await page.keyboard.press("k");
  await expect(page.locator("[data-row=choose]")).toBeFocused();
  await page.keyboard.press("j");
  await page.keyboard.press("e");
  await expect(page.getByLabel("Add: Where you live")).toBeFocused();
  await page.keyboard.type("Leeds, UK"); // letters typed in a field are text, not shortcuts
  await expect(page.getByLabel("Add: Where you live")).toHaveValue("Leeds, UK");
  // X leaves an agreed fact out; A takes them all back.
  await page.getByRole("button", { name: /^Agreed/ }).click();
  await page.locator("[data-row=agreed][data-key=years]").focus();
  await page.keyboard.press("x");
  await expect(page.locator("[data-row=agreed][data-key=years]")).toContainText("Left out");
  await page.keyboard.press("a");
  await expect(page.getByTestId("found-accepted")).toBeVisible();
  await page.keyboard.press("Control+Enter");
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByLabel("Headline")).toHaveValue("Backend engineer");
  await expect(page.getByLabel("Where you live now")).toHaveValue("Leeds, UK");
  await expect(page.getByLabel("Years of experience")).toHaveValue("7");
});

async function phone(browser: Browser, theme: "dark" | "light" = "dark") {
  const context = await browser.newContext({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });
  const page = await context.newPage();
  await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
  return page;
}

test("on a phone: one column, nothing scrolls sideways, sources open in a sheet from the bottom, Fill stays at the bottom, and every control is 44px", async ({ browser }) => {
  test.setTimeout(90_000);
  const page = await phone(browser);
  const seeker = await drafted(page, "phone");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=found`);
  await expect(page.getByTestId("found")).toBeVisible();
  await page.waitForTimeout(450); // the step's rise animation
  const wide = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>("body *")].filter((el) => el.getBoundingClientRect().right > document.documentElement.clientWidth + 0.5 && !el.closest("[data-testid=found-sources]")).map((el) => `${el.tagName}.${el.className}`.slice(0, 90)));
  expect(wide, "nothing reaches past the screen").toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await expect(page.getByTestId("found-keys")).toBeHidden(); // no keyboard here

  // The primary button is stuck to the bottom of the screen, full width, while the list scrolls.
  const fill = page.getByRole("button", { name: "Fill my profile" });
  const at = async () => (await fill.boundingBox())!;
  expect((await at()).width).toBeGreaterThan(330);
  expect((await at()).y + (await at()).height).toBeLessThanOrEqual(812);
  expect((await at()).y).toBeGreaterThan(650);
  await page.evaluate(() => window.scrollTo(0, 300));
  expect((await at()).y).toBeGreaterThan(650);

  // A tap on a source chip opens a sheet from the bottom with the words read.
  await headline(page).getByRole("button", { name: /Résumé/ }).tap();
  const sheet = page.getByTestId("evidence-sheet");
  await expect(sheet).toBeVisible();
  await expect(sheet).toContainText("“Headline: Data Engineer”");
  await page.waitForTimeout(500); // the sheet rises into place
  const box = (await sheet.boundingBox())!;
  expect(Math.round(box.y + box.height)).toBe(812);
  expect(box.width).toBe(375);
  await sheet.getByRole("button", { name: "Close" }).tap();
  await expect(sheet).toHaveCount(0);

  // Every control here is at least 44px tall under a finger.
  await page.getByRole("button", { name: /^Agreed/ }).tap();
  await page.getByRole("button", { name: "Add: Notice period" }).tap();
  const small = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("[data-testid=found] button, [data-testid=found] label, [data-testid=found] input:not([type=radio])")]
      .filter((el) => el.getBoundingClientRect().width > 0 && !el.closest(".sr-only"))
      .filter((el) => el.getBoundingClientRect().height < 43.5)
      .map((el) => `${Math.round(el.getBoundingClientRect().height)}px: ${(el.textContent || el.getAttribute("aria-label") || el.tagName).trim().slice(0, 40)}`),
  );
  expect(small).toEqual([]);
  await page.context().close();
});

for (const theme of ["dark", "light"] as const) {
  test(`What we found in ${theme} mode: no text under 13px, and every text passes contrast`, async ({ page }) => {
    test.setTimeout(90_000);
    await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
    await page.setViewportSize({ width: 1440, height: 900 });
    const seeker = await drafted(page, `look${theme}`);
    await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=found`);
    await expect(page.getByTestId("found")).toBeVisible();
    // Everything open at once: a choice with one typed, a fact added, the agreed list with one left out, a quote kept open.
    await headline(page).getByRole("radio", { name: "Type my own" }).check();
    await page.getByRole("button", { name: "Add: Where you live" }).click();
    await page.getByLabel("Add: Where you live").fill("Leeds, UK");
    await page.getByRole("button", { name: /^Agreed/ }).click();
    await page.getByRole("button", { name: "Leave out Years of experience" }).click();
    await page.getByRole("button", { name: "Leave out SQL" }).click();
    await headline(page).getByRole("button", { name: /Résumé/ }).click();
    await page.waitForTimeout(450);
    expect(await page.evaluate(READABILITY), "open").toEqual([]);
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Looks right, use all agreed" }).click();
    expect(await page.evaluate(READABILITY), "all agreed").toEqual([]);
    // And Your profile with its source chips.
    await page.getByRole("button", { name: "Fill my profile" }).click();
    await expect(page.getByTestId("from-years")).toBeVisible();
    await page.waitForTimeout(450);
    expect(await page.evaluate(READABILITY), "Your profile").toEqual([]);
  });
}

test("a job seeker with sources but no confirmed profile who opens Today is sent to setup at Your profile; back on Today, one card says what is next, not What you want's form", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "half");
  await addSources(page, seeker, false);
  await page.goto(inWorkspace(seeker));
  await expect(page).toHaveURL(/\/onboarding\?step=3/);
  await expect(page.getByRole("heading", { name: "Your profile", level: 1 })).toBeVisible();

  // "Later" brings them back to stay: Today names the step that is open and links to it.
  await page.getByRole("link", { name: "Save and finish later" }).click();
  await expect(page.getByRole("heading", { name: "Finish setting up" })).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page).not.toHaveURL(/onboarding/);
  await expect(page.getByRole("region", { name: "Your setup" }).locator("[aria-current=step]")).toContainText("Your profile");
  await expect(page.getByRole("heading", { name: "What are you looking for?" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Save my job search" })).toHaveCount(0);
  const next = page.getByTestId("continue-setup");
  await expect(next).toContainText("Next: Your profile (not confirmed yet)");
  await next.getByRole("link", { name: "Continue setup: Your profile" }).click();
  await expect(page).toHaveURL(/\/onboarding\?step=3/);
});

test("once About you and Your profile are done, the gate is What you want's form again", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "gate");
  await addSources(page, seeker, false);
  const draft = await (await page.request.post(DRAFT_ROUTE, { headers: seeker.headers })).json();
  const saved = await page.request.put("/api/settings/sender-profile", { data: { ...draft.fields, company_name: draft.fields.signature_name }, headers: seeker.headers });
  expect(saved.ok()).toBeTruthy();
  await page.goto(inWorkspace(seeker));
  await expect(page.getByRole("heading", { name: "What are you looking for?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save my job search" })).toBeVisible();
  await expect(page.getByTestId("continue-setup")).toHaveCount(0);
  await expect(page).not.toHaveURL(/onboarding/);
});

// The website card says what the site is about in its own first sentence, and the résumé card
// tells the role from the employer.
test("About you: a website shows what we read, and a résumé's role and employer come apart without the legal form", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "read");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByLabel("Website address").fill("https://jo-read-site.com");
  await page.getByRole("button", { name: "Add Website" }).click();
  await expect(page.getByTestId("site-glance")).toHaveText("We read: jo-read-site.com builds grid forecasting software.");
  await expect(page.getByText(/characters read/)).toHaveCount(0);
  const card = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: "Résumé", exact: true }) });
  const pdf = resumePdf(["Jo Read", "Associate Manager GenAI - Gridco Technologies LLC", "2019 - Present", "Skills: Python, SQL"], []);
  await card.locator("input[type=file]").setInputFiles({ name: "jo-read.pdf", mimeType: "application/pdf", buffer: pdf });
  await expect(page.getByTestId("resume-glance")).toContainText("We read: Jo Read · Associate Manager GenAI at Gridco Technologies ·");
  await expect(page.getByTestId("resume-glance")).not.toContainText("LLC");
});

test("placeholders are examples, never something that reads as a person's own data", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "hints");
  await addSources(page, seeker, false);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=3`);
  await expect(page.getByLabel("Where you live now")).toHaveAttribute("placeholder", "City, country");
  await expect(page.getByLabel("Headline")).toHaveAttribute("placeholder", /^e\.g\. /);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByLabel("Where you want to work")).toHaveAttribute("placeholder", "e.g. Remote, or a city");
});

// Screenshots for a design review: WWF_SHOTS=/some/folder npx playwright test e2e/seeker-what-we-found.spec.ts -g shots
const SHOTS = process.env.WWF_SHOTS;
for (const theme of ["dark", "light"] as const) {
  for (const width of [1440, 375]) {
    test(`shots: ${theme} at ${width}`, async ({ browser }) => {
      test.skip(!SHOTS, "set WWF_SHOTS to a folder");
      test.setTimeout(150_000);
      mkdirSync(SHOTS!, { recursive: true });
      const context = width === 375 ? await browser.newContext({ viewport: { width, height: 812 }, hasTouch: true, isMobile: true }) : await browser.newContext({ viewport: { width, height: 900 } });
      const page = await context.newPage();
      await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
      const shot = async (name: string, fullPage = true) => {
        await page.waitForTimeout(500);
        await page.screenshot({ path: `${SHOTS}/${name}-${theme}-${width}.png`, fullPage });
      };
      const seeker = await seekerWorkspace(page, `shot${theme}${width}`);
      await addSources(page, seeker);
      // Today for someone half set up (after "Later").
      await page.goto(inWorkspace(seeker));
      await expect(page).toHaveURL(/onboarding/);
      await page.getByRole("link", { name: "Save and finish later" }).click();
      await expect(page.getByTestId("continue-setup")).toBeVisible();
      await shot("5-today-half-set-up");
      // Drafting.
      await page.route(`**${DRAFT_ROUTE}`, async (route) => {
        if (route.request().method() !== "POST") return route.continue();
        const response = await route.fetch();
        await new Promise((resolve) => setTimeout(resolve, 3000));
        await route.fulfill({ response }).catch(() => undefined);
      });
      await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=2`);
      await page.getByRole("button", { name: "Draft my profile" }).click();
      await expect(page.getByTestId("found-drafting")).toBeVisible();
      await shot("1-drafting");
      // What we found: a conflict and missing facts.
      await expect(page.getByTestId("found")).toBeVisible();
      await shot("2-what-we-found");
      await shot("2b-what-we-found-first-screen", false);
      if (width === 375) {
        await headline(page).getByRole("button", { name: /Résumé/ }).tap();
        await expect(page.getByTestId("evidence-sheet")).toBeVisible();
        await shot("2c-sources-sheet", false);
        await page.getByTestId("evidence-sheet").getByRole("button", { name: "Close" }).tap();
      } else {
        await headline(page).getByRole("button", { name: /Résumé/ }).click();
        await shot("2c-quote-kept-open", false);
        await page.keyboard.press("Escape");
      }
      // Decided, the agreed list opened, then "use all agreed".
      await headline(page).getByRole("radio", { name: /Backend engineer/ }).check();
      await page.getByRole("button", { name: "Add: Where you live" }).click();
      await page.getByLabel("Add: Where you live").fill("Leeds, UK");
      await page.getByRole("button", { name: /^Agreed/ }).click();
      await shot("3a-agreed-open");
      await page.getByRole("button", { name: "Looks right, use all agreed" }).click();
      await shot("3-after-use-all-agreed");
      // Your profile after Fill.
      await page.getByRole("button", { name: "Fill my profile" }).click();
      await expect(page.getByTestId("from-years")).toBeVisible();
      await shot("4-your-profile-after-fill");
      await context.close();
    });
  }
}

test("the counter and the Agreed section count the same facts, read-only GitHub rows included", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await drafted(page, "count");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=found`);
  await expect(page.getByTestId("found")).toBeVisible();
  const shown = Number(await page.locator("#found-agreed .tnum").innerText());
  await page.locator("#found-agreed").click();
  expect(await page.locator("[data-row=agreed]").count()).toBe(shown);
  await expect(counter(page)).toContainText(`${shown} agreed`);
});
