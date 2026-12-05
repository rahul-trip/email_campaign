import type { Page, Route } from "@playwright/test";
import { expect, test } from "./helpers";
import { addEverything, inWorkspace, READABILITY, RESUME, resumePdf, saveAll, seekerWorkspace, setupSteps, sideways, sourceCard, stepButton, uploadResume, withSuggestions, type Seeker } from "./seeker-helpers";

// How a job seeker moves through setup: where it opens, what a reload keeps, what a save in flight
// holds, and how it reads in both themes and at both widths. Every person and company here is invented.
const DRAFT_ROUTE = "/api/setup/profile-draft";
const BRIEF_ROUTE = "**/brief/regenerate";

test.use({ actionTimeout: 15_000, permissions: ["clipboard-read", "clipboard-write"] });

const header = (page: Page) => page.getByTestId("onboarding-header");
const setupOf = async (page: Page, seeker: Seeker) => (await page.request.get("/api/setup", { headers: seeker.headers })).json();
const onboarding = (seeker: Seeker, step?: number) => `${inWorkspace(seeker, "/onboarding")}${step ? `?step=${step}` : ""}`;

/** Hold a route's answer for `ms`, the way a slow production server would. */
const slow = (ms: number) => async (route: Route) => {
  await new Promise((resolve) => setTimeout(resolve, ms));
  await route.continue();
};

test("a brand-new job seeker opening Today is taken to Your résumé; after Save and finish later, Today shows the setup row and nothing to compete with it", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await seekerWorkspace(page, "fresh");
  await page.goto(inWorkspace(seeker));
  await expect(page).toHaveURL(/\/onboarding\?step=2/);
  await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  await page.getByRole("link", { name: "Save and finish later" }).click();
  await expect(page.getByRole("region", { name: "Your setup" })).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page).not.toHaveURL(/onboarding/);
  await expect(page.getByText(/of 50 ready/)).toHaveCount(0);
  await expect(page.locator("header").getByRole("link", { name: /Add companies/ })).toHaveCount(0);
});

test("half set up: a résumé read by nobody yet sends Today to What we suggest, which reads it by itself; after Next, setup returns to Check and confirm", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await seekerWorkspace(page, "half");
  await uploadResume(page, seeker); // as in Settings: uploaded, never drafted
  await page.goto(inWorkspace(seeker));
  await expect(page).toHaveURL(/\/onboarding\?step=3/);
  await expect(page.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
  await expect(stepButton(page, /Your résumé/).getByLabel("Done:")).toBeVisible();
  await addEverything(page);

  // Back on Today the row names the open step; setup opened again goes back to Check and confirm.
  await page.getByRole("link", { name: "Save and finish later" }).click();
  const row = page.getByRole("region", { name: "Your setup" });
  await expect(row.locator("[aria-current=step]")).toContainText("What we suggest");
  const setup = await setupOf(page, seeker);
  expect(setup.items.find((i: { key: string }) => i.key === "profile").status).toBe("missing");
  await page.goto(onboarding(seeker));
  await expect(page).toHaveURL(/step=4/);
  await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Headline" })).toHaveValue("Data Engineer");
});

test("a reload while the résumé is read opens What we suggest again with its suggestions, without reading it twice", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "midway");
  const posts: string[] = [];
  page.on("request", (r) => r.method() === "POST" && r.url().includes(DRAFT_ROUTE) && posts.push(r.url()));
  // The server drafts at once; its answer reaches the page only later, as on a slow day.
  await page.route(`**${DRAFT_ROUTE}`, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 4000));
    await route.fulfill({ response }).catch(() => undefined);
  });
  await page.goto(onboarding(seeker));
  await sourceCard(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "resume.pdf", mimeType: "application/pdf", buffer: resumePdf(RESUME, []) });
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByTestId("found-drafting")).toContainText("Reading your résumé");
  await expect(page.getByTestId("found-drafting")).toContainText("You can stay here or reload the page");
  await page.waitForTimeout(1000);
  await page.reload();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('[data-field="signature_title"]')).toContainText("Data Engineer");
  expect(posts).toHaveLength(1);
});

test("the step is in the address: a reload stays, Back and Forward move one step, and what was added stays", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "steps");
  await page.goto(onboarding(seeker, 2));
  await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Next: what we suggest" }).click();
  await expect(page).toHaveURL(/step=3/);
  await page.locator('[data-field="technologies"]').getByRole("button", { name: "Python", exact: true }).click();
  await page.reload();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.locator('[data-field="technologies"]').getByRole("button", { name: "Python", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Next: check and confirm" }).click();
  await expect(page).toHaveURL(/step=4/);
  await page.goBack();
  await expect(page).toHaveURL(/step=3/);
  await page.goBack();
  await expect(page).toHaveURL(/step=2/);
  await page.goForward();
  await page.goForward();
  await expect(page).toHaveURL(/step=4/);
  await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Python" })).toBeVisible();
});

test("Save and continue says what it does while it waits, cannot be pressed twice, and holds the way out", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "wait");
  await page.goto(onboarding(seeker, 3));
  await addEverything(page);
  const sent: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url()).pathname;
    if (["POST", "PATCH", "PUT"].includes(r.method()) && /\/api\/settings\//.test(url)) sent.push(`${r.method()} ${url}`);
  });
  await page.route(BRIEF_ROUTE, slow(3000));
  await page.getByRole("checkbox", { name: "Everything here is true" }).check();
  await page.getByRole("button", { name: "Save and continue" }).dblclick();

  const busy = page.getByRole("button", { name: /Saving…|Writing what we look for…/ });
  await expect(busy).toBeDisabled();
  await expect(page.getByTestId("confirm-progress")).toContainText("Writing what we look for from your answers (3 of 3)");
  expect(Number(await busy.evaluate((el) => getComputedStyle(el).opacity))).toBe(1);
  await expect(stepButton(page, /Your résumé/)).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByRole("link", { name: "Save and finish later" })).toHaveAttribute("aria-disabled", "true");
  await stepButton(page, /Your résumé/).click({ force: true });
  await expect(page).toHaveURL(/step=4/);

  await expect(page.getByRole("heading", { name: "Connect your mailbox", level: 1 })).toBeVisible({ timeout: 20_000 });
  const count = (what: RegExp) => sent.filter((s) => what.test(s)).length;
  expect(count(/PUT \/api\/settings\/sender-profile/), sent.join("\n")).toBe(1);
  expect(count(/brief\/regenerate/), sent.join("\n")).toBe(1);
  // The profile first, then the search, then its brief.
  expect(sent[0], sent.join("\n")).toBe("PUT /api/settings/sender-profile");
  const brief = sent.findIndex((x) => /brief\/regenerate/.test(x));
  expect(sent.slice(1, brief).filter((x) => /campaigns/.test(x)), sent.join("\n")).toHaveLength(1);
});

test("the header is opaque and a field scrolled or tabbed to stops below it, never under it", async ({ page }) => {
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await withSuggestions(page, "head");
  await page.goto(onboarding(seeker, 3));
  await addEverything(page);
  const look = await header(page).evaluate((el) => {
    const style = getComputedStyle(el);
    return { background: style.backgroundColor, filter: style.backdropFilter };
  });
  expect(look.background, "an opaque header").not.toMatch(/rgba\(.*,\s*0?\.\d+\)/);
  expect(look.filter === "none" || look.filter === "").toBe(true);
  await page.mouse.wheel(0, 3000);
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(100);
  const top = await page.evaluate(() => Boolean(document.elementFromPoint(window.innerWidth / 2, 32)?.closest("[data-testid=onboarding-header]")));
  expect(top).toBe(true);
  const bottom = (await header(page).boundingBox())!;
  expect(bottom.y).toBe(0);
  await page.getByRole("textbox", { name: "Headline" }).focus();
  const field = (await page.getByRole("textbox", { name: "Headline" }).boundingBox())!;
  expect(field.y).toBeGreaterThanOrEqual(bottom.y + bottom.height);
});

test("nothing of another page is under the setup: no side bar, no top bar, the frame covers the screen", async ({ page }) => {
  for (const size of [{ width: 1440, height: 900 }, { width: 375, height: 812 }]) {
    await page.setViewportSize(size);
    const seeker = await seekerWorkspace(page, "cover");
    await page.goto(onboarding(seeker));
    await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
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

for (const size of [
  { width: 1440, height: 900 },
  { width: 375, height: 812 },
]) {
  test(`every step keeps the same columns and nothing scrolls sideways at ${size.width}`, async ({ page }) => {
    test.setTimeout(90_000);
    await page.setViewportSize(size);
    const seeker = await withSuggestions(page, `cols${size.width}`);
    const boxes: string[] = [];
    for (const step of [2, 3, 4, 5]) {
      await page.goto(onboarding(seeker, step));
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("status", { name: "Loading" })).toHaveCount(0);
      await page.waitForTimeout(400); // the step's rise animation
      const main = (await page.locator("main").first().boundingBox())!;
      const nav = size.width >= 1024 ? (await setupSteps(page).boundingBox())! : null;
      boxes.push(JSON.stringify({ main: [Math.round(main.x), Math.round(main.width)], nav: nav && [Math.round(nav.x), Math.round(nav.width)] }));
      expect(await sideways(page), `step ${step} scrolls sideways`).toBeLessThanOrEqual(0);
    }
    expect(new Set(boxes).size, boxes.join("\n")).toBe(1);
  });
}

test("the step list says which steps are needed and which is optional, and every step names itself in the tab title", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await withSuggestions(page, "legend");
  await page.goto(onboarding(seeker, 2));
  await expect(setupSteps(page).getByTestId("steps-legend")).toContainText("Steps 2 to 4 are needed before any note is written.");
  await expect(stepButton(page, /Mailbox/)).toContainText("Optional");
  await expect(stepButton(page, /Your résumé/)).not.toContainText("Optional");
  for (const [step, title] of [
    [/Your résumé/, "Your résumé · Step 2 of 5 · Outbound"],
    [/What we suggest/, "Here's what we suggest · Step 3 of 5 · Outbound"],
    [/Check and confirm/, "Check and confirm · Step 4 of 5 · Outbound"],
    [/Mailbox/, "Connect your mailbox · Step 5 of 5 · Outbound"],
  ] as const) {
    await stepButton(page, step).click();
    await expect(page).toHaveTitle(title);
  }
  await expect(page.getByText("Nothing is sent until you press Send there yourself.")).toBeVisible();
});

test("your own chat assistant on Check and confirm: its JSON fills the form, a wrong value changes nothing, and nothing is saved", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await withSuggestions(page, "json");
  await page.goto(onboarding(seeker, 4));
  await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
  const box = page.getByTestId("own-assistant");
  await box.getByText("Use your own chat assistant").click();
  await box.getByRole("button", { name: "Copy the prompt" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain('"signature_title"');
  await box.getByLabel("Paste JSON").fill(JSON.stringify({ signature_name: "Jo Json", years: "many" }));
  await box.getByRole("button", { name: "Fill the form" }).click();
  await expect(box.getByRole("alert")).toContainText("years: should be a whole number");
  await expect(page.getByLabel("Name", { exact: true })).not.toHaveValue("Jo Json");
  await box.getByLabel("Paste JSON").fill(JSON.stringify({ signature_name: "Jo Json", signature_title: "Data engineer", years: 7 }));
  await box.getByRole("button", { name: "Fill the form" }).click();
  await expect(box.getByRole("status")).toContainText("Filled 3 fields");
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Jo Json");
  await expect(page.getByRole("textbox", { name: "Headline" })).toHaveValue("Data engineer");
  expect((await (await page.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json()).reviewed_at).toBeFalsy();
});

test("light mode is warm paper: no white page or card", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("outbound.theme", "light"));
  const seeker = await seekerWorkspace(page, "paper");
  await page.goto(onboarding(seeker));
  await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  await expect(page.locator(".card").first()).toBeVisible();
  const colours = await page.evaluate(() => [document.body, document.querySelector(".card")!].map((el) => getComputedStyle(el).backgroundColor));
  for (const colour of colours) expect(colour).not.toBe("rgb(255, 255, 255)");
});

for (const theme of ["dark", "light"] as const) {
  test(`every setup step in ${theme} mode: no text under 13px, and every text passes contrast`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript((t) => localStorage.setItem("outbound.theme", t), theme);
    await page.setViewportSize({ width: 1440, height: 900 });
    const seeker = await seekerWorkspace(page, `read${theme}`);
    await page.goto(onboarding(seeker));
    await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
    await page.getByTestId("more-sources").getByText("Add more sources (optional)").click();
    await page.waitForTimeout(400); // the step's rise animation
    expect(await page.evaluate(READABILITY), "Your résumé, with the other sources open").toEqual([]);
    await uploadResume(page, seeker);
    expect((await page.request.post(DRAFT_ROUTE, { headers: seeker.headers })).ok()).toBeTruthy();
    // What we suggest before and after adding (picks, quick answers, added values), then the rest.
    await page.goto(onboarding(seeker, 3));
    await expect(page.getByTestId("suggest")).toBeVisible();
    await page.waitForTimeout(400);
    expect(await page.evaluate(READABILITY), "What we suggest").toEqual([]);
    await page.getByRole("button", { name: "Add everything" }).click();
    await page.waitForTimeout(400); // the buttons' colour change
    expect(await page.evaluate(READABILITY), "What we suggest, all added").toEqual([]);
    await page.getByRole("button", { name: "Next: check and confirm" }).click();
    await expect(page.getByTestId("confirm")).toBeVisible();
    await page.waitForTimeout(400);
    expect(await page.evaluate(READABILITY), "Check and confirm").toEqual([]);
    await saveAll(page);
    await page.waitForTimeout(400);
    expect(await page.evaluate(READABILITY), "Mailbox").toEqual([]);
  });
}
