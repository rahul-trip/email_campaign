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

/** A small text PDF whose page carries these links as clickable areas (URI actions). Built here, so nothing is on disk. */
export function resumePdf(lines: string[], links: string[]): Buffer {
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
