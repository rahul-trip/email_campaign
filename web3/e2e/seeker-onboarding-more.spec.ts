import type { Route } from "@playwright/test";
import { expect, test, unique } from "./helpers";
import { finishSetup, inWorkspace, RESUME, resumePdf, seekerWorkspace, sourceCard, suggestRow, withSuggestions } from "./seeker-helpers";

// The rest of a job seeker's setup: links in the résumé, the draft kept on the server, a résumé that
// is a scan, the LinkedIn card's words, and the first search, which now starts from Today. Every
// person and company here is invented.
const DRAFT_ROUTE = "/api/setup/profile-draft";
const REASONS = { not_a_fit: 12, already_known: 3, no_website: 0, over_limit: 0, not_judged: 0 };

test.use({ actionTimeout: 15_000 });

test("links in an uploaded résumé are suggested for the profile, and one press adds them as sources under Add more sources", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "links");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const pdf = resumePdf(RESUME, ["https://github.com/octocat", "https://jo-onboard.dev/"]);
  await sourceCard(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "jo-resume.pdf", mimeType: "application/pdf", buffer: pdf });
  // Read by itself; the links are suggestions for the profile's Links.
  await expect(page.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
  await expect(suggestRow(page, "contact_info")).toContainText("github.com/octocat");

  // Back on Your résumé they are offered as sources too: one press adds every one.
  await page.getByRole("button", { name: "Add more sources (optional)", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  const all = page.getByTestId("found-all");
  await expect(all).toContainText("Found in your résumé");
  await all.getByRole("button", { name: /Add all found \(2\)/ }).click();
  await expect(page.getByTestId("found-all")).toHaveCount(0);
  const kinds = (await (await page.request.get("/api/candidate/sources", { headers: seeker.headers })).json()).sources.map((s: { kind: string }) => s.kind);
  expect(kinds).toEqual(expect.arrayContaining(["resume", "github", "website"]));
  // The sources changed, so the suggestions are read again from all of them.
  await expect(page.getByTestId("more-sources")).toContainText("2 added");
  await page.getByRole("button", { name: "See what we suggest" }).click();
  await expect(page.getByTestId("suggest")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("suggest-sources")).toContainText("GitHub");
});

test("with no browser draft, the suggestions kept on the server are shown without reading the résumé again", async ({ page }) => {
  test.setTimeout(60_000);
  const seeker = await withSuggestions(page, "server");
  const posts: string[] = [];
  page.on("request", (r) => r.method() === "POST" && r.url().includes(DRAFT_ROUTE) && posts.push(r.url()));
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=3`);
  await expect(page.getByTestId("suggest")).toBeVisible();
  await expect(suggestRow(page, "signature_title")).toContainText("Data Engineer");
  expect(posts, "no new draft was asked for").toHaveLength(0);
});

test("a résumé that is a scan is refused with the way to go on", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "scan");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await sourceCard(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: resumePdf([], []) });
  await expect(page.getByText(/We could not read text in this file/)).toBeVisible();
  await expect(page.getByText(/or add two of the other sources/)).toBeVisible();
  await expect(page).toHaveURL(/step=2/);
});

test("the other sources wait under Add more sources; the LinkedIn card says the address is shown and not read, and the PDF is what is read", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "linkedin");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await expect(sourceCard(page, "LinkedIn")).toBeHidden();
  await page.getByTestId("more-sources").getByText("Add more sources (optional)").click();
  const linkedin = sourceCard(page, "LinkedIn");
  await expect(linkedin).toBeVisible();
  await expect(linkedin).toContainText(/show the address on your proof-of-work page/i);
  await expect(linkedin).toContainText(/(never|not) (open or )?read/i);
  await expect(linkedin).toContainText(/PDF/);
});

test("after setup, Today offers the first search; it finds companies in the fake world and lists them", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "found");
  await finishSetup(page, seeker);
  await page.goto(inWorkspace(seeker));
  const first = page.getByTestId("first-companies");
  await first.getByRole("button", { name: "Start search" }).click();
  await expect(first.getByText(/The search added \d+ compan/)).toBeVisible({ timeout: 90_000 });
  const run = (await (await page.request.get("/api/runs", { headers: seeker.headers })).json()).find((r: { params?: { mode?: string } }) => r.params?.mode === "discovery");
  const found = await (await page.request.get(`/api/runs/${run.id}/candidates`, { headers: seeker.headers })).json();
  expect(found.some((c: { verdict: string }) => c.verdict === "accepted")).toBe(true);
});

test("an empty first search on Today says how many companies it looked at and why none fit", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "empty");
  await finishSetup(page, seeker);
  const empty = async (route: Route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const body = await response.json();
    for (const run of body) Object.assign(run, { counts: { ...(run.counts ?? {}), discovery: { "new leads": 0, "already leads": 0, searches: 1 } } });
    await route.fulfill({ response, json: body });
  };
  await page.route("**/api/runs", empty);
  await page.route("**/api/runs/*/screening", (route) => route.fulfill({ json: { looked_at: 15, left_out: REASONS } }));
  await page.goto(inWorkspace(seeker));
  await page.getByTestId("first-companies").getByRole("button", { name: "Start search" }).click();
  await expect(page.getByText("Looked at 15 companies; none fit.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/12 did not fit your search/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Search again" })).toBeVisible();
});

test("on Today, a company you have in mind is added from one field and appears in the list", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "own");
  await finishSetup(page, seeker);
  const site = unique("mine", "com");
  await page.goto(inWorkspace(seeker));
  await page.getByLabel("A company you already have in mind (website)").fill(site);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText(site).first()).toBeVisible({ timeout: 30_000 });
  const leads = await (await page.request.get("/api/companies?source=manual", { headers: seeker.headers })).json();
  expect(JSON.stringify(leads)).toContain(site);
});
