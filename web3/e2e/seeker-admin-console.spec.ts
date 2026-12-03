import type { Page } from "@playwright/test";
import { emailedToken, expect, PASSWORD, test } from "./helpers";
import { seekerWithNotes, staffLogin } from "./seeker-helpers";

// What staff do for job seekers in the admin console: asked-for workspaces keep their kind, one
// public page goes down by its link, Pause hides pages and Make active brings them back, the
// Getting started message uses the customer's own words, an invitation to one's own workspace says
// so, and the free services are listed. Every person and company here is invented.
const WRITE = { "X-Requested-With": "outbound" };
const stamp = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 5);

async function customer(page: Page, name: string, email: string, kind: "seller" | "job_seeker"): Promise<string> {
  const made = await page.request.post("/api/admin/customers", { data: { name, admin_email: email, kind }, headers: WRITE });
  expect(made.status()).toBe(201);
  return (await made.json()).workspace_id;
}

async function moreAction(page: Page, item: string) {
  await page.getByRole("button", { name: "More actions" }).click();
  await page.getByRole("menuitem", { name: item }).click();
}

test("a returning job seeker's request keeps its kind, and approving it makes a job seeker's workspace", async ({ page, browser }) => {
  test.setTimeout(90_000);
  await staffLogin(page);
  const email = `back-${stamp()}@seeker-console.example`;
  const name = `Back Jobs ${stamp()}`;
  const id = await customer(page, name, email, "job_seeker");
  const person = await browser.newContext();
  const token = await emailedToken(page, "invite", email);
  const accepted = await person.request.post(`/api/auth/invitations/${token}/accept`, { data: { name: "Back Jobs", password: PASSWORD, accept_terms: true }, headers: WRITE });
  expect(accepted.ok()).toBeTruthy();
  expect((await page.request.post(`/api/admin/customers/${id}/delete`, { data: { confirm: name, now: true }, headers: WRITE })).ok()).toBeTruthy();
  // Deleting signed them out of everything: they sign in again to ask.
  expect((await person.request.post("/api/auth/login", { data: { email, password: PASSWORD }, headers: WRITE })).ok()).toBeTruthy();
  expect((await person.request.post("/api/me/workspace-request", { data: { name: "Back Again" }, headers: WRITE })).status()).toBe(201);

  await page.goto("/admin/");
  const row = page.getByRole("listitem").filter({ hasText: email });
  await expect(row.getByLabel("Kind")).toHaveValue("job_seeker"); // from their last workspace
  await row.getByRole("button", { name: "Make the workspace" }).click();
  await expect(row).toHaveCount(0);
  const mine = await (await person.request.get("/api/auth/me")).json();
  expect(mine.workspaces.map((w: { name: string; kind: string }) => [w.name, w.kind])).toEqual([["Back Again", "job_seeker"]]);
  await person.close();
});

test("staff take one page down by its link; a seller has no such item, a wrong link says so, and the right one is 404 in public with an audit row", async ({ page }) => {
  test.setTimeout(150_000);
  const { seeker } = await seekerWithNotes(page, "down");
  const queue = await (await page.request.get("/api/review", { headers: seeker.headers })).json();
  const approved = await page.request.post(`/api/review/${queue[0].message.id}/approve`, { data: { row_version: queue[0].message.row_version }, headers: seeker.headers });
  expect(approved.ok(), await approved.text()).toBeTruthy();
  const company = queue[0].company.id;
  const shown = await (await page.request.get(`/api/companies/${company}/proof-page`, { headers: seeker.headers })).json();
  expect(shown.live).toBe(true);
  const publicPath = new URL(shown.address).pathname;
  expect((await page.request.get(publicPath)).status()).toBe(200);

  // Pause hides the page at once; Make active brings the same link back.
  await page.goto(`/admin/customers/${seeker.id}`);
  await moreAction(page, "Pause all runs");
  await page.getByRole("dialog").getByRole("button", { name: "Confirm" }).click();
  await expect.poll(async () => (await page.request.get(publicPath)).status()).toBe(404);
  await page.reload();
  await moreAction(page, "Make it active again");
  await page.getByRole("dialog").getByRole("button", { name: "Confirm" }).click();
  await expect.poll(async () => (await page.request.get(publicPath)).status()).toBe(200);

  // A wrong link is refused in plain words and nothing is taken down.
  await page.reload();
  await moreAction(page, "Take down a public page");
  const dialog = page.getByRole("dialog", { name: /Take down a public page/ });
  await dialog.getByLabel("Link to the page").fill("https://jobs.e2e.example/p/nobody/not-a-token");
  await dialog.getByRole("button", { name: "Take it down" }).click();
  await expect(dialog.getByText(/no public page/i)).toBeVisible();
  expect((await page.request.get(publicPath)).status()).toBe(200);

  // The right link takes it down; the public answer is 404, and the audit log has the row.
  await dialog.getByLabel("Link to the page").fill(shown.address);
  await dialog.getByRole("button", { name: "Take it down" }).click();
  await expect(dialog.getByRole("status")).toContainText("is down");
  expect((await page.request.get(publicPath)).status()).toBe(404);
  const audit = await (await page.request.get(`/api/admin/audit?workspace_id=${seeker.id}&action=proof_page_taken_down`)).json();
  expect(audit).toHaveLength(1);
  expect(JSON.stringify(audit)).not.toContain(publicPath.split("/").pop()!);

  // A seller's customer page has no such item.
  const seller = await customer(page, `Acme ${stamp()}`, `boss-${stamp()}@seeker-console.example`, "seller");
  await page.goto(`/admin/customers/${seller}`);
  await page.getByRole("button", { name: "More actions" }).click();
  await expect(page.getByRole("menuitem", { name: "Change plan" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Take down a public page" })).toHaveCount(0);
});

test("Getting started speaks the customer's own words, and an invitation to one's own workspace says so", async ({ page, browser }) => {
  await staffLogin(page);
  const seekerEmail = `p-${stamp()}@seeker-console.example`;
  const seekerId = await customer(page, `Priya ${stamp()}`, seekerEmail, "job_seeker");
  const sellerName = `Acme ${stamp()}`;
  const sellerEmail = `s-${stamp()}@seeker-console.example`;
  const sellerId = await customer(page, sellerName, sellerEmail, "seller");

  await page.goto(`/admin/customers/${seekerId}`);
  await page.getByText("Day 1", { exact: true }).click();
  const message = page.getByLabel("Message to send");
  await expect(message).toHaveValue(/Notes ready/);
  await expect(message).not.toHaveValue(/Emails ready/);

  await page.goto(`/admin/customers/${sellerId}`);
  await page.getByText("Day 1", { exact: true }).click();
  await expect(message).toHaveValue(/Emails ready/);
  await expect(message).not.toHaveValue(/Notes ready/);

  const invited = await browser.newContext();
  const seekerPage = await invited.newPage();
  await seekerPage.goto(`/invite/${await emailedToken(page, "invite", seekerEmail)}`);
  await expect(seekerPage.getByRole("heading", { name: "Your workspace is ready" })).toBeVisible();
  const sellerPage = await invited.newPage();
  await sellerPage.goto(`/invite/${await emailedToken(page, "invite", sellerEmail)}`);
  await expect(sellerPage.getByRole("heading", { name: `Join ${sellerName}` })).toBeVisible();
  await invited.close();
});

test("Vendors lists the free services", async ({ page }) => {
  await staffLogin(page);
  await page.goto("/admin/vendors");
  await expect(page.getByText("Free services")).toBeVisible();
  await expect(page.getByRole("cell", { name: /^GitHub/ })).toBeVisible();
  await expect(page.getByRole("cell", { name: /^Job boards/ })).toBeVisible();
});
