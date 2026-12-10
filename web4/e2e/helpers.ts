/**
 * Shared by the safety specs. They run against scripts/e2e_server.py (real app and worker, invented
 * vendors), which playwright.config.ts starts.
 *
 * Waiting for "nothing was sent": never a sleep. `track` wraps fetch in the page so every write is
 * noted the moment the app asks for it, and `writes` reads that list after the page has finished
 * the work it had queued.
 */
import { expect, test as base, type Browser, type BrowserContext, type Page, type Route } from "@playwright/test";
import type { components } from "../src/api/schema";

export type Schemas = components["schemas"];
export type ReviewItem = Schemas["ReviewItemOut"];

export const OPERATOR = "operator@e2e.example"; // admin of the "default" workspace
export const STAFF = "staff@e2e.example"; // superadmin, member of no workspace
export const PASSWORD = "E2e-password-1234567!";
const WRITE = { "X-Requested-With": "outbound" };

/** A 1x1 transparent GIF: every company logo, so no test asks the network for one. */
const PIXEL = Buffer.from("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7", "base64");

/** Company logos come from DuckDuckGo's icon service; here they are answered locally, never fetched. */
export async function quietIcons(target: Page | BrowserContext) {
  await target.route(/^https:\/\/icons\.duckduckgo\.com\//, (route) => route.fulfill({ status: 200, contentType: "image/gif", body: PIXEL }));
}

/** Every test fails if the page throws or the server answers 5xx. */
export const test = base.extend<{ healthy: void }>({
  healthy: [
    async ({ context }, use) => {
      await quietIcons(context);
      const problems: string[] = [];
      context.on("page", (page) => page.on("pageerror", (e) => problems.push(`page error: ${e.message}`)));
      context.on("response", (r) => {
        if (r.status() >= 500) problems.push(`HTTP ${r.status()} ${r.url()}`);
      });
      await use();
      expect(problems, "the app reported errors").toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

/** Note every write the page asks for, and keep the guided tour from covering the page. */
export async function track(page: Page) {
  await quietIcons(page); // pages opened outside the test's context too
  await page.addInitScript(() => {
    const real = Storage.prototype.getItem;
    Storage.prototype.getItem = function (key: string) {
      return key.startsWith("outbound.web4.tour.") ? "done" : real.call(this, key);
    };
    const send = window.fetch.bind(window);
    const log: string[] = [];
    Object.assign(window, { __writes: log });
    window.fetch = (input, init) => {
      const method = input instanceof Request ? input.method : (init?.method ?? "GET");
      const url = input instanceof Request ? input.url : String(input);
      if (method !== "GET" && method !== "HEAD") log.push(`${method} ${new URL(url, location.href).pathname}`);
      return send(input, init);
    };
  });
}

/** The writes asked for since the page loaded that match, once queued work has run. */
export async function writes(page: Page, match: RegExp = /./): Promise<string[]> {
  const all = await page.evaluate(
    () => new Promise<string[]>((done) => requestAnimationFrame(() => setTimeout(() => done((window as unknown as { __writes: string[] }).__writes.slice())))),
  );
  return all.filter((w) => match.test(w));
}

/** Calls to the API as the signed-in person, in the workspace `slug`. */
export async function signIn(page: Page, email = OPERATOR, slug = "default") {
  const response = await page.request.post("/api/auth/login", { data: { email, password: PASSWORD }, headers: WRITE });
  expect(response.ok(), `signing in as ${email}`).toBeTruthy();
  const me = (await response.json()) as Schemas["Me"];
  const workspace = me.workspaces.find((w) => w.slug === slug);
  expect(workspace, `workspace ${slug} for ${email}`).toBeTruthy();
  const headers = { ...WRITE, "X-Workspace-Id": workspace!.id };
  const read = async <T>(path: string): Promise<T> => {
    const r = await page.request.get(path, { headers });
    expect(r.ok(), `GET ${path}: ${r.status()}`).toBeTruthy();
    return (await r.json()) as T;
  };
  const write = async <T>(path: string, data: unknown = {}): Promise<T> => {
    const r = await page.request.post(path, { data, headers });
    expect(r.ok(), `POST ${path}: ${r.status()} ${await r.text()}`).toBeTruthy();
    return (await r.json()) as T;
  };
  return { me, workspace: workspace!, headers, read, write };
}
export type Session = Awaited<ReturnType<typeof signIn>>;

let made = 0;
/** A domain no other test uses. */
export const unique = (stem: string) => `${stem}-${Date.now().toString(36)}${made++}.com`;

export async function runEngine(api: Session, data: object = {}): Promise<string> {
  const run = await api.write<Schemas["RunOut"]>("/api/runs", data);
  await expect
    .poll(async () => (await api.read<Schemas["RunOut"]>(`/api/runs/${run.id}`)).status, { timeout: 30_000 })
    .toMatch(/succeeded|failed|cancelled/);
  return run.id;
}

/** Add targets, run the engine once, and give back each one's draft waiting for a person. */
export async function makeDrafts(api: Session, domains: string[]): Promise<ReviewItem[]> {
  for (const website of domains) await api.write("/api/targets", { website, country: "US" });
  await runEngine(api);
  const queue = await api.read<ReviewItem[]>("/api/review?limit=100");
  return domains.map((domain) => {
    const item = queue.find((i) => i.company.domain === domain);
    expect(item, `a draft for ${domain}`).toBeTruthy();
    return item!;
  });
}

export async function leadOf(api: Session, companyId: string) {
  return api.read<Schemas["LeadOut"]>(`/api/companies/${companyId}`);
}

/** A copy of a real review item under made-up ids, for states the fake vendors cannot produce. */
export function standIn(template: ReviewItem, n: number, change: Partial<ReviewItem> = {}): ReviewItem {
  const item = structuredClone(template);
  item.message.id = `stand-in-${n}`;
  item.company.id = `stand-in-company-${n}`;
  item.company.name = `Stand-in ${n}`;
  item.company.fit_score = 99 - n; // the page lists the best fit first
  return Object.assign(item, change);
}

export type Approval = { id: string; body: Schemas["ApproveIn"] };

/**
 * Serve these items as the queue, with a working mailbox. An approval is recorded, answered and
 * takes the item off the queue; the real server never hears of it.
 */
export async function serveQueue(page: Page, items: ReviewItem[]): Promise<Approval[]> {
  let queue = [...items];
  const approvals: Approval[] = [];
  await page.route(/\/api\/review(\?.*)?$/, (route: Route) => route.fulfill({ json: queue }));
  await page.route(/\/api\/review\/stand-in-\d+$/, (route) => {
    const item = items.find((i) => route.request().url().endsWith(`/${i.message.id}`));
    return route.fulfill({ json: { item, notes: [], history: [] } });
  });
  await page.route(/\/api\/review\/[^/]+\/approve$/, (route) => {
    const id = route.request().url().split("/").at(-2)!;
    approvals.push({ id, body: route.request().postDataJSON() as Schemas["ApproveIn"] });
    const item = queue.find((i) => i.message.id === id);
    queue = queue.filter((i) => i.message.id !== id);
    return route.fulfill({ json: { ...item?.message, state: "approved" } });
  });
  return approvals;
}

/** Show the signed-in person their workspace as a job seeker's. Only `/api/auth/me` is changed. */
export async function asJobSeeker(page: Page) {
  await page.route("**/api/auth/me", async (route) => {
    // A navigation can dispose the in-flight response; then let the request go on as it was.
    try {
      const response = await route.fetch();
      const me = (await response.json()) as Schemas["Me"];
      for (const w of me.workspaces) w.kind = "job_seeker";
      await route.fulfill({ response, json: me });
    } catch {
      await route.continue().catch(() => undefined);
    }
  });
}

/** Invite `email` to the admin's workspace with `role`, and accept as them (name Mia). */
export async function invite(api: Session, browser: Browser, baseURL: string | undefined, email: string, role: "member" | "admin" = "member") {
  await api.write("/api/team/invitations", { email, role });
  const joiner = await browser.newPage({ baseURL });
  const sent = (await (await joiner.request.get("/e2e/outbox")).json()) as { to: string; text: string }[];
  const token = sent.filter((m) => m.to === email).at(-1)?.text.match(/\/invite\/([\w-]+)/)?.[1];
  expect(token, "the invitation link").toBeTruthy();
  const accepted = await joiner.request.post(`/api/auth/invitations/${token}/accept`, {
    data: { name: "Mia", password: PASSWORD, accept_terms: true },
    headers: WRITE,
  });
  expect(accepted.ok(), await accepted.text()).toBeTruthy();
  await joiner.close();
}

/** Sign in as staff, who belong to no workspace: for the admin console. */
export async function signInStaff(page: Page) {
  const response = await page.request.post("/api/auth/login", { data: { email: STAFF, password: PASSWORD }, headers: WRITE });
  expect(response.ok(), "signing in as staff").toBeTruthy();
}

/** Add one target and give back its lead's id. */
export async function addTarget(api: Session, website: string, country = "US"): Promise<string> {
  await api.write("/api/targets", { website, country });
  const found = await api.read<{ items: { id: string; domain: string }[] }>(`/api/companies?q=${encodeURIComponent(website)}&limit=5`);
  const lead = found.items.find((c) => c.domain === website);
  expect(lead, `the lead for ${website}`).toBeTruthy();
  return lead!.id;
}
