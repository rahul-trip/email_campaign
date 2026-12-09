/**
 * Open roles link to their pages: the title is the link; a role without its own link falls back to
 * the page that listed it (then the company's board or careers page); with none the title is plain
 * ("No link found"); only http(s) is ever linked. Job-seeker workspace with route mocks.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test, track, unique, type Schemas, type Session } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };


async function seeker(page: Page, api: Session) {
  const name = `Role Links ${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  const ws = await api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name, kind: "job_seeker" });
  const headers = { ...WRITE, "X-Workspace-Id": ws.id };
  await page.request.post("/api/settings/campaigns", {
    headers,
    data: { name: "Seeker Search", target_titles: ["CTO"], icp_description: "Backend Engineer.", research_questions: ["Hiring?"], min_fit_score: 60, cadence_days: [0, 3, 8] },
  });
  const domain = unique("role-links");
  await page.request.post("/api/targets", { headers, data: { website: domain, country: "US" } });
  const list = await page.request.get(`/api/companies?q=${encodeURIComponent(domain)}&limit=5`, { headers });
  const id = ((await list.json()) as { items: { id: string; domain: string }[] }).items.find((c) => c.domain === domain)!.id;
  await page.route("**/api/setup", async (route) => {
    const response = await route.fetch();
    const setup = (await response.json()) as Schemas["SetupOut"];
    setup.done = true;
    setup.items = setup.items.map((item) => ({ ...item, status: "ok" }));
    return route.fulfill({ response, json: setup });
  });
  return { ws, id };
}

test("an open role's title is the link, with fallbacks, a plain title and no unsafe link", { tag: ["@records"] }, async ({ page }) => {
  await track(page);
  await asJobSeeker(page);
  const api = await signIn(page);
  const { ws, id } = await seeker(page, api);
  const roles = [
    { title: "Own Link Engineer", place: "London", url: "https://boards.greenhouse.io/acme/jobs/1", source: "board", match: true },
    { title: "Listed Engineer", place: "Paris", url: "", listed_on: "https://boards.greenhouse.io/acme", source: "board", match: true },
    { title: "Company Board Engineer", place: "Rome", url: "", source: "board" },
    { title: "Nowhere Engineer", place: "Oslo", url: "" },
    { title: "Unsafe Engineer", place: "Bonn", url: "javascript:alert(1)" },
  ];
  await page.route(`**/api/companies/${id}`, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const lead = (await response.json()) as Schemas["LeadOut"];
    lead.company.research = { ...(lead.company.research ?? {}), open_roles_board: "https://jobs.example/acme", open_roles_read_at: "2026-12-07T09:00:00Z", open_roles: roles };
    return route.fulfill({ response, json: lead });
  });
  await page.goto(`/w/${ws.slug}/leads/${id}`, { waitUntil: "networkidle" });
  const card = page.locator('section[aria-labelledby="open-roles"]');

  const own = card.getByRole("link", { name: /Own Link Engineer/ });
  await expect(own).toHaveAttribute("href", "https://boards.greenhouse.io/acme/jobs/1");
  await expect(own).toHaveAttribute("target", "_blank");
  await expect(own).toHaveAttribute("rel", /noopener/);
  await expect(own).toContainText("(opens the posting in a new tab)");

  const listed = card.getByRole("link", { name: /Listed Engineer/ });
  await expect(listed).toHaveAttribute("href", "https://boards.greenhouse.io/acme");
  await expect(card.getByText("Listed on their job board · boards.greenhouse.io").first()).toBeVisible();

  // No listing page of its own: the company's job board address research stored.
  await expect(card.getByRole("link", { name: /Company Board Engineer/ })).toHaveAttribute("href", "https://jobs.example/acme");

  // An unsafe address is never linked: the role falls back to the board, not to javascript:.
  await expect(card.getByRole("link", { name: /Unsafe Engineer/ })).toHaveAttribute("href", "https://jobs.example/acme");
  await expect(card.getByText("javascript:")).toHaveCount(0);
});

test("a role with no link anywhere shows a plain title and No link found", { tag: ["@records"] }, async ({ page }) => {
  await track(page);
  await asJobSeeker(page);
  const api = await signIn(page);
  const { ws, id } = await seeker(page, api);
  await page.route(`**/api/companies/${id}`, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const lead = (await response.json()) as Schemas["LeadOut"];
    lead.company.research = { ...(lead.company.research ?? {}), open_roles_read_at: "2026-12-07T09:00:00Z", open_roles: [{ title: "Nowhere Engineer", place: "Oslo", url: "", match: true }] };
    return route.fulfill({ response, json: lead });
  });
  await page.goto(`/w/${ws.slug}/leads/${id}`, { waitUntil: "networkidle" });
  const card = page.locator('section[aria-labelledby="open-roles"]');
  await expect(card.getByText("Nowhere Engineer")).toBeVisible();
  await expect(card.getByRole("link", { name: /Nowhere Engineer/ })).toHaveCount(0);
  await expect(card.getByText("No link found")).toBeVisible();
});

test("the Open roles page links each title, with its listing page as the fallback", { tag: ["@records"] }, async ({ page }) => {
  await track(page);
  await asJobSeeker(page);
  const api = await signIn(page);
  const { ws } = await seeker(page, api);
  const item = (title: string, url: string, listed_on = "") => ({ company_id: null, company_name: "Acme", domain: "acme.example", title, place: "Berlin", remote: "no", team: "", published: "", url, listed_on, source: "board", closeness: "close", contact: "none", why: "" });
  await page.route("**/api/roles*", (route) =>
    route.fulfill({ json: { items: [item("Direct Engineer", "https://boards.greenhouse.io/acme/jobs/9"), item("Listed Engineer", "", "https://boards.greenhouse.io/acme"), item("Bare Engineer", "")], total: 3, close: 3, related: 0, companies: 1, read_at: null, yc_jobs: [] } }),
  );
  await page.goto(`/w/${ws.slug}/jobs`, { waitUntil: "networkidle" });
  await expect(page.getByRole("link", { name: /Direct Engineer/ })).toHaveAttribute("href", "https://boards.greenhouse.io/acme/jobs/9");
  await expect(page.getByRole("link", { name: /Listed Engineer/ })).toHaveAttribute("href", "https://boards.greenhouse.io/acme");
  await expect(page.getByRole("link", { name: /Bare Engineer/ })).toHaveCount(0);
  await expect(page.getByText("No link found")).toBeVisible();
  await page.screenshot({ path: "test-results/role-links-jobs.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 800 });
  await page.screenshot({ path: "test-results/role-links-jobs-390.png", fullPage: true });
});
