import type { Page } from "@playwright/test";
import { expect, test, unique } from "./helpers";
import { finishSetup, inWorkspace, seekerWorkspace, type Seeker } from "./seeker-helpers";

// The rest of the job-seeker onboarding review: links found in the résumé, the profile draft kept on
// the server, an empty search that says why, a search that finds companies, one company of your own,
// the step in the address, and two plain-words fixes. Every person and company here is invented.
const DRAFT_ROUTE = "/api/setup/profile-draft";

test.use({ actionTimeout: 15_000 });

/** A small text PDF whose page carries these links as clickable areas (URI actions). Built here, so nothing is on disk. */
function resumePdf(lines: string[], links: string[]): Buffer {
  const text = lines.map((line, i) => `BT /F1 12 Tf 50 ${740 - i * 18} Td (${line.replace(/[()\\]/g, "")}) Tj ET`).join("\n");
  const annots = links.map((_, i) => `${6 + i} 0 R`).join(" ");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> /Annots [${annots}] >>`,
    `<< /Length ${Buffer.byteLength(text)} >>\nstream\n${text}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ...links.map((url, i) => `<< /Type /Annot /Subtype /Link /Rect [50 ${700 - i * 18} 300 ${715 - i * 18}] /Border [0 0 0] /A << /S /URI /URI (${url}) >> >>`),
  ];
  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((body, i) => {
    offsets.push(Buffer.byteLength(out));
    out += `${i + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = Buffer.byteLength(out);
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out);
}

/** A PDF with a page and no text at all: what a scan is to the reader. */
const scanPdf = () => resumePdf([], []);

const card = (page: Page, title: RegExp | string) => page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: title }) });

async function addSources(page: Page, seeker: Seeker) {
  for (const [kind, url] of [["github", "octocat"], ["website", `jo-${unique("site", "com")}`]] as const) {
    expect((await page.request.put(`/api/candidate/sources/${kind}`, { data: { url }, headers: seeker.headers })).ok()).toBeTruthy();
  }
}

const REASONS = { not_a_fit: 12, already_known: 3, no_website: 0, over_limit: 0, not_judged: 0 };

test("F12: links in an uploaded résumé are suggested, and one click adds the GitHub account as a source", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "links");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await expect(page.getByRole("heading", { name: "About you" })).toBeVisible();

  const pdf = resumePdf(
    ["Jo Onboard, backend engineer", "Six years building forecasting pipelines in Python and Go.", "Led a team of four on a payments rewrite."],
    ["https://github.com/octocat", "https://jo-onboard.dev/", "https://www.linkedin.com/in/jo-onboard"],
  );
  await card(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "jo-resume.pdf", mimeType: "application/pdf", buffer: pdf });
  await expect(card(page, "Résumé")).toContainText("jo-resume.pdf");

  const found = page.getByText("Found in your résumé").first();
  await expect(found).toBeVisible();
  const addGithub = card(page, "GitHub").getByRole("button", { name: /^Add .*octocat.* to GitHub$/ });
  await expect(addGithub).toBeVisible();
  await expect(card(page, "Website").getByRole("button", { name: /^Add .*jo-onboard\.dev.* to Website$/ })).toBeVisible();
  await expect(card(page, "LinkedIn").getByRole("button", { name: /^Add .*jo-onboard.* to LinkedIn$/ })).toBeVisible();
  await addGithub.click();

  // The account is now a source (through the same add call), and it leaves the suggestions.
  await expect.poll(async () => {
    const body = await (await page.request.get("/api/candidate/sources", { headers: seeker.headers })).json();
    return body.sources.some((s: { kind: string }) => s.kind === "github");
  }).toBe(true);
  await expect(card(page, "GitHub")).toContainText("Added");
  await expect(card(page, "GitHub").getByRole("button", { name: /^Add .* to GitHub$/ })).toHaveCount(0); // added ones leave the list
  await expect(card(page, "Website").getByRole("button", { name: /^Add .*jo-onboard\.dev.* to Website$/ })).toBeVisible(); // the others stay
});

test("B1-server: with no browser draft, the profile draft kept on the server is shown without asking for a new one", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "server");
  await addSources(page, seeker);
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(page.getByLabel("Headline")).toHaveValue("Backend engineer");

  // The server holds the draft.
  const held = await page.request.get(DRAFT_ROUTE, { headers: seeker.headers });
  expect(held.ok()).toBeTruthy();
  const heldBody = await held.json();
  expect(heldBody.fields).toBeTruthy();
  expect(heldBody.sources_signature).toMatch(/:/);

  // A new browser: nothing in local storage for the profile. Step 3 asks the server, never drafts again.
  const posts: string[] = [];
  const gets: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes(DRAFT_ROUTE)) (r.method() === "POST" ? posts : gets).push(r.url());
  });
  await page.evaluate((id) => window.localStorage.removeItem(`outbound.seeker-profile.${id}`), seeker.id);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=3`);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(page.getByLabel("Headline")).toHaveValue("Backend engineer");
  expect(posts, "no new draft was asked for").toHaveLength(0);
  expect(gets.length, "the kept draft was read from the server").toBeGreaterThan(0);
});

test("F6: an empty search says how many companies it looked at and why none fit, and Widen my search opens What you want", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "empty");
  await finishSetup(page, seeker);
  // The fake world finds companies, so the finished run is given an empty result with reasons, the way the server words it.
  const empty = async (route: import("@playwright/test").Route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const body = await response.json();
    for (const run of body) Object.assign(run, { counts: { ...(run.counts ?? {}), discovery: { "new leads": 0, "already leads": 0, searches: 1 } } });
    await route.fulfill({ response, json: body });
  };
  await page.route("**/api/runs", empty);
  await page.route("**/api/runs/*/screening", (route) => route.fulfill({ json: { looked_at: 15, left_out: REASONS } }));
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=5`);
  await expect(page.getByRole("heading", { name: "Find your first companies" })).toBeVisible();
  await page.getByRole("button", { name: "Start search" }).click();
  await expect(page.getByText("Looked at 15 companies; none fit.")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/12 did not fit your search/)).toBeVisible();
  await expect(page.getByText(/3 you already have/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Search again" })).toBeVisible();
  await page.getByRole("button", { name: "Widen my search" }).click();
  await expect(page.getByRole("heading", { name: "What you want" })).toBeVisible();
});

test("a first search finds companies in the fake world and lists them as added", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "found");
  await finishSetup(page, seeker);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=5`);
  await page.getByRole("button", { name: "Start search" }).click();
  await expect(page.getByText(/The search added \d+ compan/)).toBeVisible({ timeout: 90_000 });
  const run = (await (await page.request.get("/api/runs", { headers: seeker.headers })).json()).find((r: { params?: { mode?: string } }) => r.params?.mode === "discovery");
  const found = await (await page.request.get(`/api/runs/${run.id}/candidates`, { headers: seeker.headers })).json();
  expect(found.length).toBeGreaterThan(0);
  expect(found.some((c: { verdict: string }) => c.verdict === "accepted")).toBe(true);
  await expect(page.getByText(found.find((c: { verdict: string }) => c.verdict === "accepted").name).first()).toBeVisible();
});

test("F7: on First companies, a company you have in mind is added from one field and appears in the list", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "own");
  await finishSetup(page, seeker);
  const site = unique("mine", "com");
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=5`);
  await page.getByLabel("A company you already have in mind (website)").fill(site);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Find your first companies" })).toBeVisible(); // stays in setup
  await expect(page).toHaveURL(/\/onboarding/);
  await expect(page.getByText(site).first()).toBeVisible({ timeout: 30_000 });
  const leads = await (await page.request.get("/api/companies?source=manual", { headers: seeker.headers })).json();
  expect(JSON.stringify(leads)).toContain(site);
});

test("F8: the step is in the address; a reload opens the same step and Back moves one step", async ({ page }) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "steps");
  await addSources(page, seeker);
  await page.goto(`${inWorkspace(seeker, "/onboarding")}?step=2`);
  await expect(page.getByRole("heading", { name: "About you" })).toBeVisible();
  await page.getByRole("button", { name: "Draft my profile" }).click();
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(page).toHaveURL(/step=3/);

  await page.reload();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/step=2/);
  await expect(page.getByRole("heading", { name: "About you" })).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/step=3/);
  await expect(page.getByRole("heading", { name: "Check: You" })).toBeVisible();
});

test("F10: the LinkedIn card says the address is shown on your page and not read, and that the PDF export is what the draft reads", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "linkedin");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  const linkedin = card(page, "LinkedIn");
  await expect(linkedin).toBeVisible();
  await expect(linkedin).toContainText(/shown on your page/i);
  await expect(linkedin).toContainText(/(never|not) (open or )?read/i);
  await expect(linkedin).toContainText(/PDF/);
  await expect(linkedin).toContainText(/draft/i);
});

test("F11: a résumé that is a scan is refused with the way to go on, including adding two of the others", async ({ page }) => {
  const seeker = await seekerWorkspace(page, "scan");
  await page.goto(inWorkspace(seeker, "/onboarding"));
  await card(page, "Résumé").locator("input[type=file]").setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: scanPdf() });
  await expect(page.getByText(/We could not read text in this file/)).toBeVisible();
  await expect(page.getByText(/or add two of the others/)).toBeVisible();
});
