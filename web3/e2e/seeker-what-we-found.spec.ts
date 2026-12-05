import type { Page } from "@playwright/test";
import { expect, test, unique } from "./helpers";
import { inWorkspace, seekerWorkspace, sideways, suggestRow as row, uploadResume, withSuggestions, type Seeker } from "./seeker-helpers";

// What we suggest: every value read from the sources is a suggestion with its source, added with a
// tap; what disagrees is a pick; what nothing said is a one-tap question; nothing is filled in or
// saved unasked. Every person and company here is invented.
test.use({ actionTimeout: 15_000 });

const suggest = (seeker: Seeker) => `${inWorkspace(seeker, "/onboarding")}?step=3`;
const counter = (page: Page) => page.getByTestId("suggest-counter");
const value = (page: Page, key: string, name: string) => row(page, key).getByRole("button", { name, exact: true });

async function open(page: Page, seeker: Seeker) {
  await page.goto(suggest(seeker));
  await expect(page.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
}

test("each suggestion carries its source, and the words read there are shown word for word; nothing is added yet", async ({ page }) => {
  test.setTimeout(60_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await withSuggestions(page, "source");
  await open(page, seeker);
  await expect(counter(page)).toContainText(/^0 added/);
  for (const key of ["signature_name", "signature_title", "years", "technologies", "case_studies", "roles_sought"]) await expect(row(page, key), key).toHaveAttribute("data-state", /suggested|pick/);
  await expect(page.getByTestId("suggest-sources")).toContainText("Résumé");
  await row(page, "signature_title").locator("[data-source-chip]").click();
  await expect(page.getByTestId("evidence")).toContainText("“Headline: Data Engineer”");
  // A worked-out value says how it was worked out instead.
  await expect(row(page, "target_titles")).toContainText("Usual hiring managers for these roles");
  // Nothing in the sources about where the person lives, their notice period or overlap: asked.
  for (const key of ["location", "notice_period", "overlap_hours"]) await expect(row(page, key), key).toHaveAttribute("data-state", "ask");
});

test("a tap adds a value and a second tap takes it away; Add all fills a section, Add everything the screen, and the counter follows", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await withSuggestions(page, "tap");
  await open(page, seeker);
  const python = value(page, "technologies", "Python");
  await python.click();
  await expect(python).toHaveAttribute("aria-pressed", "true");
  await expect(counter(page)).toContainText(/^1 added/);
  await python.click();
  await expect(python).toHaveAttribute("aria-pressed", "false");
  await expect(counter(page)).toContainText(/^0 added/);

  const you = page.locator("[data-section=you]");
  await you.getByRole("button", { name: /^Add all/ }).click();
  await expect(you.getByText("All added")).toBeVisible();
  await expect(value(page, "signature_name", "Jo Sample")).toHaveAttribute("aria-pressed", "true");
  await expect(value(page, "technologies", "Python")).toHaveAttribute("aria-pressed", "false"); // another section: untouched

  await page.getByRole("button", { name: "Add everything" }).click();
  await expect(page.getByRole("button", { name: "Add everything" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Add all/ })).toHaveCount(0);
  await expect(page.getByTestId("suggest-left")).toContainText(/to answer: one tap each, or leave/);
  // Only the questions are left, each answerable with a tap.
  const ask = await page.locator("[data-state=ask]").count();
  expect(ask).toBeGreaterThan(0);
  await expect(counter(page)).toContainText(`· ${ask} to answer`);
});

test("where the sources disagree the field is a pick: one value at a time, the other one tap away", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "pick");
  await uploadResume(page, seeker);
  // The fake world's website says "Backend engineer"; the résumé says "Data Engineer".
  expect((await page.request.put("/api/candidate/sources/website", { data: { url: `jo-${unique("site", "com")}` }, headers: seeker.headers })).ok()).toBeTruthy();
  expect((await page.request.post("/api/setup/profile-draft", { headers: seeker.headers })).ok()).toBeTruthy();
  await open(page, seeker);
  const headline = row(page, "signature_title");
  await expect(headline).toHaveAttribute("data-state", "pick");
  await expect(headline.getByText("Pick one")).toBeVisible();
  await expect(headline).toContainText("Your sources disagree.");
  const data = headline.getByRole("button", { name: /^Data Engineer/ }).first();
  const backend = headline.getByRole("button", { name: /^Backend engineer/i }).first();
  await backend.click();
  await expect(backend).toHaveAttribute("aria-pressed", "true");
  await data.click();
  await expect(data).toHaveAttribute("aria-pressed", "true");
  await expect(backend).toHaveAttribute("aria-pressed", "false");
  await expect(headline).toHaveAttribute("data-state", "added");
});

test("a question is one tap: notice period and overlap hours from chips, a place of your own typed only behind Type it; Check and confirm shows them with You", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await withSuggestions(page, "quick");
  await open(page, seeker);
  for (const answer of ["Immediately", "15 days", "30 days", "60 days", "90 days"]) await expect(value(page, "notice_period", answer)).toBeVisible();
  await value(page, "notice_period", "60 days").click();
  await expect(row(page, "notice_period")).toHaveAttribute("data-state", "added");
  // Overlap is two halves: how many hours, with which time; set once both are tapped.
  await value(page, "overlap_hours", "4 hours").click();
  await expect(row(page, "overlap_hours")).toHaveAttribute("data-state", "ask");
  await value(page, "overlap_hours", "UK time").click();
  await expect(row(page, "overlap_hours")).toHaveAttribute("data-state", "added");
  // No text box is shown until asked for.
  await expect(row(page, "location").getByRole("textbox")).toHaveCount(0);
  await row(page, "location").getByRole("button", { name: "Type your own: Where you live" }).click();
  await row(page, "location").getByRole("textbox").fill("Pune");
  await row(page, "location").getByRole("button", { name: "Add", exact: true }).click();
  await expect(value(page, "location", "Pune")).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Next: check and confirm" }).click();
  await expect(page.getByLabel("Notice period")).toHaveValue("60 days");
  await expect(page.getByLabel("Overlap hours")).toHaveValue("4 hours with UK time");
  await expect(page.getByLabel("Where you live")).toHaveValue("Pune");
  await expect(page.getByTestId("from-location")).toContainText("You");
});

test("nothing is filled in unasked: Check and confirm opened from the step list is empty where nothing was added, and holds only what was", async ({ page }) => {
  test.setTimeout(60_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const seeker = await withSuggestions(page, "empty");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByTestId("confirm")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Headline" })).toHaveValue("");
  await expect(page.getByRole("button", { name: "Remove Python" })).toHaveCount(0);
  await page.getByRole("navigation", { name: "Setup steps" }).getByRole("button", { name: /What we suggest/ }).click();
  await value(page, "signature_title", "Data Engineer").click();
  await page.getByRole("button", { name: "Next: check and confirm" }).click();
  await expect(page.getByRole("textbox", { name: "Headline" })).toHaveValue("Data Engineer");
  await expect(page.getByTestId("from-signature_title")).toContainText("Résumé");
  await expect(page.getByRole("button", { name: "Remove Python" })).toHaveCount(0);
});

test("nothing is filled in unasked, however late the kept draft arrives: Check and confirm stays empty", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await withSuggestions(page, "late");
  // The draft kept on the server comes after the suggestions (as on a busy server): it must not fill the fields.
  await page.route("**/api/setup/profile-draft", async (route) => {
    if (route.request().method() === "GET") await new Promise((done) => setTimeout(done, 1500));
    await route.continue();
  });
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=4`);
  await expect(page.getByTestId("confirm")).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(500);
  await expect(page.getByRole("textbox", { name: "Headline" })).toHaveValue("");
  await expect(page.getByRole("button", { name: "Remove Python" })).toHaveCount(0);
});

test("nothing is saved before the tick: adding, Next and typing on Check and confirm write nothing", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await withSuggestions(page, "unsaved");
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() !== "GET" && /\/api\/settings\//.test(r.url())) writes.push(`${r.method()} ${r.url()}`);
  });
  await open(page, seeker);
  await page.getByRole("button", { name: "Add everything" }).click();
  await value(page, "notice_period", "30 days").click();
  await page.getByRole("button", { name: "Next: check and confirm" }).click();
  await page.getByRole("textbox", { name: "Headline" }).fill("Staff data engineer");
  await page.waitForTimeout(500);
  expect(writes).toEqual([]);
  const profile = await (await page.request.get("/api/settings/sender-profile", { headers: seeker.headers })).json();
  expect(profile.reviewed_at).toBeFalsy();
  expect(profile.notice_period ?? "").toBe("");
});

test("before anything is read, What we suggest says so and points at Your résumé", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "none");
  await page.goto(suggest(seeker));
  await expect(page.getByTestId("suggest-none")).toContainText("Upload your résumé");
  await page.getByRole("button", { name: "Go to Your résumé" }).click();
  await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true });

  test("the words read open in a sheet from the bottom, and nothing scrolls sideways", async ({ page }) => {
    test.setTimeout(60_000);
    const seeker = await withSuggestions(page, "sheet");
    await open(page, seeker);
    expect(await sideways(page)).toBeLessThanOrEqual(0);
    await row(page, "signature_title").locator("[data-source-chip]").tap();
    const sheet = page.getByTestId("evidence-sheet");
    await expect(sheet).toBeVisible();
    await expect(sheet).toContainText("“Headline: Data Engineer”");
    // At rest (it rises into place), its bottom is the screen's.
    await expect.poll(async () => Math.round(((await sheet.boundingBox())?.y ?? 0) + ((await sheet.boundingBox())?.height ?? 0))).toBe(812);
    await sheet.getByRole("button", { name: "Close" }).tap();
    await expect(sheet).toHaveCount(0);
  });
});
