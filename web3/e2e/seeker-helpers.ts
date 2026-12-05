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

/**
 * A résumé as the fake model reads it: a line "Key: value" is that fact, quoted as the line. It says
 * nothing of where the person lives, their notice period or overlap hours: those are asked.
 */
export const RESUME = ["Name: Jo Sample", "Headline: Data Engineer", "Years: 7", "Skills: Python, SQL", "Roles: Data Engineer, Platform Engineer", "Achievement: Cut a nightly job from five hours to forty minutes", "Size: startup", "Kind: Developer tools companies", "Avoid: Gambling"];

/** Upload a résumé through the API: by itself it is enough to draft from. */
export async function uploadResume(page: Page, seeker: Seeker, lines = RESUME) {
  const sent = await page.request.post("/api/candidate/sources/resume/upload", { multipart: { file: { name: "resume.pdf", mimeType: "application/pdf", buffer: resumePdf(lines, []) } }, headers: seeker.headers });
  expect(sent.ok(), await sent.text()).toBeTruthy();
}

/** A new job seeker whose résumé is uploaded and read (drafted on the server): What we suggest has something to show. */
export async function withSuggestions(page: Page, stem: string, lines = RESUME) {
  const seeker = await seekerWorkspace(page, stem);
  await uploadResume(page, seeker, lines);
  expect((await page.request.post("/api/setup/profile-draft", { headers: seeker.headers })).ok()).toBeTruthy();
  return seeker;
}

/** A card on Your résumé (the résumé, or one of the others under "Add more sources"), by its heading. */
export const sourceCard = (page: Page, title: RegExp | string) => page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: title, exact: typeof title === "string" }) });

/** The step list beside setup (or behind the header's chip on a small screen), and one of its steps. */
export const setupSteps = (page: Page) => page.getByRole("navigation", { name: "Setup steps" }).locator("visible=true").first();
export const stepButton = (page: Page, name: RegExp) => setupSteps(page).getByRole("button", { name });

/** One field's row on What we suggest. */
export const suggestRow = (page: Page, key: string) => page.locator(`[data-field="${key}"]`);

/** Controls in `main` smaller than 44 by 44 (a pill drawn over a checkbox counts by its label). */
export const SMALL_CONTROLS = (main: Element) => {
  const controls = main.querySelectorAll<HTMLElement>("button, a[href], input:not([type=hidden]):not([type=file]), select, textarea, summary, [role=option]");
  return [...controls]
    .filter((el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden" && !el.closest(".sr-only"))
    .map((el) => {
      const target = el.matches("input[type=checkbox], input[type=radio]") ? (el.closest("label") ?? el) : el;
      const box = target.getBoundingClientRect();
      const name = el.getAttribute("aria-label") || el.getAttribute("placeholder") || target.textContent?.trim().slice(0, 40) || el.tagName;
      return { name, width: Math.round(box.width), height: Math.round(box.height) };
    })
    .filter((c) => c.width < 44 || c.height < 44);
};

/** How far the page scrolls sideways (0 when it does not). */
export const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** On What we suggest: add everything and go on to Check and confirm. */
export async function addEverything(page: Page) {
  await expect(page.getByRole("heading", { name: "Here's what we suggest", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Add everything" }).click();
  await page.getByRole("button", { name: "Next: check and confirm" }).click();
  await expect(page.getByRole("heading", { name: "Check and confirm", level: 1 })).toBeVisible();
}

/** On Check and confirm: tick and save (profile and job search), ending on the mailbox step. */
export async function saveAll(page: Page) {
  await page.getByRole("checkbox", { name: "Everything here is true" }).check();
  await page.getByRole("button", { name: "Save and continue" }).click();
  await expect(page.getByRole("heading", { name: "Connect your mailbox", level: 1 })).toBeVisible({ timeout: 30_000 });
}

/** Every visible text on the page: its size, and its contrast with the colour really behind it (WCAG). */
export const READABILITY = () => {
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

