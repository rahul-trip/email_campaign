/**
 * Connected objects, the lead's own: a lead a search found links to that search, to its campaign
 * (the brief it was found for) and to the person's plan for it; the search lists its people with
 * their links; the campaign lists its leads. Both kinds of workspace, in their own words. Real
 * server, fake vendors; every company and person is invented.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, runEngine, signIn, test, type Schemas, type Session } from "./helpers";

let runId = "";
let companyId = "";
let companyName = "";
let campaignId = "";

/** One discovery run, and one lead it found with a plan set on it. */
async function foundLead(page: Page, api: Session) {
  if (companyId) return;
  runId = await runEngine(api, { mode: "discovery", discover: 2 });
  const found = (await api.read<Schemas["CandidateOut"][]>(`/api/runs/${runId}/candidates`)).find((c) => c.verdict === "accepted" && c.company_id);
  expect(found, "a lead the search found").toBeTruthy();
  companyId = found!.company_id!;
  companyName = found!.name;
  const until = new Date(Date.now() + 9 * 86_400_000).toISOString();
  const planned = await page.request.put(`/api/companies/${companyId}/plan`, { data: { choice: "wait", note: "", until }, headers: api.headers });
  expect(planned.ok(), await planned.text()).toBeTruthy();
  const links = await api.read<Schemas["ConnectionsOut"]>(`/api/companies/${companyId}/connections`);
  expect(links.found_by?.run_id).toBe(runId);
  expect(links.plan?.choice).toBe("wait");
  campaignId = links.campaign!.id;
}

async function openLead(page: Page) {
  await page.goto(`/w/default/leads/${companyId}`, { waitUntil: "networkidle" });
  return page.getByRole("navigation", { name: /was found and what is planned/ });
}

test("a seller's account links to its search, its ICP and back", { tag: ["@records"] }, async ({ page }) => {
  const api = await signIn(page);
  await foundLead(page, api);

  // Company page → the search that found it; the plan card is on this page, so no plan link.
  let links = await openLead(page);
  await expect(links.getByRole("link", { name: /^ICP: / })).toBeVisible();
  await expect(links.getByRole("link", { name: /^Game plan:/ })).toHaveCount(0);
  await links.getByRole("link", { name: /^Found by a search/ }).click();
  await expect(page).toHaveURL(new RegExp(`/runs/${runId}`));

  // The search → its people, read only when opened.
  const people = page.getByRole("button", { name: `People at ${companyName}` }).first();
  await people.click();
  await expect(page.getByRole("button", { name: "Hide people" }).first()).toBeVisible();

  // Company page → its campaign → that campaign's accounts, the filter named on the list.
  links = await openLead(page);
  await links.getByRole("link", { name: /^ICP: / }).click();
  await expect(page).toHaveURL(new RegExp(`/campaigns\\?c=${campaignId}`));
  await page.getByTestId("campaign-leads").click();
  await expect(page).toHaveURL(new RegExp(`/leads\\?campaign=${campaignId}`));
  await expect(page.getByText(/^ICP: /).first()).toBeVisible();
});

test("a job seeker's company links in their own words, plan included elsewhere", { tag: ["@records"] }, async ({ page }) => {
  await asJobSeeker(page);
  const api = await signIn(page);
  await foundLead(page, api);

  const links = await openLead(page);
  await expect(links.getByRole("link", { name: /^Ideal role: / })).toBeVisible();
  await expect(links.getByRole("link", { name: /^Found by a search/ })).toBeVisible();

  // Away from the company page the plan is a link to its card.
  const touched = await api.read<Schemas["ConnectionsOut"]>(`/api/companies/${companyId}/connections`);
  const note = touched.people.find((p) => p.linkedin || p.email);
  test.skip(!note?.email, "the fake world wrote no email for this lead");
  await page.goto(`/w/default/review?message=${note!.email!.message_id}`, { waitUntil: "networkidle" });
  const fromNote = page.getByRole("navigation", { name: /was found and what is planned/ }).first();
  await fromNote.getByRole("link", { name: /^Game plan: Wait/ }).click();
  await expect(page).toHaveURL(new RegExp(`/leads/${companyId}#plan`));
});
