import type { Page } from "@playwright/test";
import { expect, PASSWORD, STAFF, unique } from "./helpers";

/** Helpers for the job-seeker specs. Every person and company here is invented. */
const WRITE = { "X-Requested-With": "outbound" };
export const SEEKER_HTTPS = "https://jobs.e2e.example"; // the base address the e2e server needs for a proof page

export type Seeker = { id: string; slug: string; name: string; userId: string; headers: Record<string, string> };

/**
 * Sign in as the staff account (it has no workspace of its own), make a job-seeker workspace and
 * mark its tour as seen. Nothing is set up yet.
 */
export async function staffLogin(page: Page) {
  const login = await page.request.post("/api/auth/login", { data: { email: STAFF, password: PASSWORD }, headers: WRITE });
  expect(login.ok()).toBeTruthy();
}

export async function seekerWorkspace(page: Page, stem = "jo", tourSeen = true): Promise<Seeker> {
  await staffLogin(page);
  const me = await (await page.request.get("/api/auth/me")).json();
  const name = `${stem} ${Date.now().toString(36)}`;
  const made = await page.request.post("/api/me/workspaces", { data: { name, kind: "job_seeker" }, headers: WRITE });
  expect(made.status()).toBe(201);
  const body = await made.json();
  const userId: string = me.user.id;
  if (tourSeen) await page.addInitScript((key: string) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${userId}`);
  return { id: body.id, slug: body.slug, name, userId, headers: { ...WRITE, "X-Workspace-Id": body.id } };
}

/** The sources, the confirmed profile and the search of a person past setup (all through the API). */
export async function finishSetup(page: Page, seeker: Seeker) {
  const { headers } = seeker;
  for (const [kind, url] of [["github", "octocat"], ["website", `jo-${unique("site", "com")}`]] as const) {
    expect((await page.request.put(`/api/candidate/sources/${kind}`, { data: { url }, headers })).ok()).toBeTruthy();
  }
  const draft = await (await page.request.post("/api/setup/profile-draft", { headers })).json();
  const fields = draft.fields;
  const saved = await page.request.put("/api/settings/sender-profile", { data: { ...fields, company_name: fields.signature_name, outreach_goal: "A short call with the engineering team" }, headers });
  expect(saved.ok()).toBeTruthy();
  const made = await page.request.post("/api/settings/campaigns", {
    data: { name: "Search", icp_description: "Companies that could hire me.\nRoles I want: Backend Engineer.", target_titles: ["CTO"], research_questions: ["Are they hiring engineers now?"], min_fit_score: 60, cadence_days: [0, 3, 8] },
    headers,
  });
  expect(made.status()).toBe(201);
  const campaign = await made.json();
  expect((await page.request.post(`/api/settings/campaigns/${campaign.id}/activate`, { headers })).ok()).toBeTruthy();
}

/** Add companies by website, run the engine, and wait for the run to end. */
export async function findCompanies(page: Page, seeker: Seeker, websites: string[]) {
  for (const website of websites) {
    const added = await page.request.post("/api/targets", { data: { website, country: "US" }, headers: seeker.headers });
    expect(added.ok()).toBeTruthy();
  }
  const run = await (await page.request.post("/api/runs", { data: {}, headers: seeker.headers })).json();
  await expect
    .poll(async () => (await (await page.request.get(`/api/runs/${run.id}`, { headers: seeker.headers })).json()).status, { timeout: 40_000 })
    .toMatch(/succeeded|failed|cancelled/);
}

/** A seeker with everything set up and these companies found (their notes waiting in Review). */
export async function seekerWithNotes(page: Page, stem = "jo", websites = [unique("gridco", "com")], tourSeen = true) {
  const seeker = await seekerWorkspace(page, stem, tourSeen);
  await finishSetup(page, seeker);
  await findCompanies(page, seeker, websites);
  return { seeker, websites };
}

export const inWorkspace = (seeker: Seeker, path = "/") => `/w/${seeker.slug}${path === "/" ? "/" : path}`;
