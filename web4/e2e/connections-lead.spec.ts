/**
 * Connected objects, the lead's own: a lead links to the search that found it, to its campaign
 * (the brief it was found for) and to the person's plan for it; the search lists its people with
 * their links; the campaign lists its leads. Both kinds of workspace, in their own words. Real
 * server, fake vendors; every company and person is invented. The fake world's discovery finds no
 * new company, so a target worked by one engine run stands in, and that run for the search that
 * found it: `found_by`, the one field it cannot produce, is set on the real answer (its server side
 * is tested in tests/api/test_lead_connections.py).
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, runEngine, signIn, test, unique, type ReviewItem, type Schemas, type Session } from "./helpers";

let runId = "";
let companyId = "";
let messageId = "";
let campaignId = "";

/** A target worked by one engine run, with a plan set on it; that run stands for the search that found it. */
async function foundLead(page: Page, api: Session) {
  if (companyId === "") {
    // The fake world finds no new company, so found_by (which it cannot produce) is set on the real
    // answer below; its server side is tested in test_lead_connections.py.
    const domain = unique("connected-lead");
    // A seller names the campaign; a job seeker would join the active one anyway.
    const campaigns = await api.read<Schemas["CampaignOut"][]>("/api/settings/campaigns");
    const active = campaigns.find((c) => c.status === "active") ?? campaigns[0];
    await api.write("/api/targets", { website: domain, country: "US", campaign_id: active?.id });
    runId = await runEngine(api);
    const queue = await api.read<ReviewItem[]>("/api/review?limit=100");
    const item = queue.find((i) => i.company.domain === domain);
    expect(item, "a draft for the target").toBeTruthy();
    companyId = item?.company.id ?? "";
    messageId = item?.message.id ?? "";
    const until = new Date(Date.now() + 9 * 86_400_000).toISOString();
    const lead = "/api/companies/" + companyId;
    const planned = await page.request.put(lead + "/plan", { data: { choice: "wait", note: "", until }, headers: api.headers });
    expect(planned.ok(), await planned.text()).toBeTruthy();
    const links = await api.read<Schemas["ConnectionsOut"]>(lead + "/connections");
    expect(links.plan?.choice).toBe("wait");
    expect(links.campaign, "the campaign of the lead").toBeTruthy();
    campaignId = links.campaign?.id ?? "";
  }
  await page.route(new RegExp("/api/companies/" + companyId + "/connections"), async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as Schemas["ConnectionsOut"];
    const found_by = { run_id: runId, kind: "pipeline", started_at: new Date().toISOString() };
    await route.fulfill({ response, json: { ...body, found_by } });
  });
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

  // The search → the people of a company it worked, read only when opened.
  await page.getByRole("button", { name: /^People at / }).first().click();
  await expect(page.getByRole("button", { name: "Hide people" }).first()).toBeVisible();
  await expect(page.getByRole("navigation", { name: /^Connected to / }).first()).toBeVisible();

  // Company page → its campaign → that campaign's accounts (the list filtered to it).
  links = await openLead(page);
  await links.getByRole("link", { name: /^ICP: / }).click();
  await expect(page).toHaveURL(new RegExp(`/campaigns\\?c=${campaignId}`));
  await page.getByTestId("campaign-leads").click();
  await expect(page).toHaveURL(new RegExp(`/leads\\?campaign=${campaignId}`));
  await expect(page.getByText(/^1 filter · 1 company/)).toBeVisible();
});

test("a job seeker's company links in their own words, and Approve links to the plan", { tag: ["@records"] }, async ({ page }) => {
  await asJobSeeker(page);
  const api = await signIn(page);
  await foundLead(page, api);

  const links = await openLead(page);
  await expect(links.getByRole("link", { name: /^Ideal role: / })).toBeVisible();
  await expect(links.getByRole("link", { name: /^Found by a search/ })).toBeVisible();

  // Away from the company page the plan is a link to its card.
  await page.goto(`/w/default/review?message=${messageId}`, { waitUntil: "networkidle" });
  const fromNote = page.getByRole("navigation", { name: /was found and what is planned/ }).first();
  await fromNote.getByRole("link", { name: /^Game plan: Wait/ }).click();
  await expect(page).toHaveURL(new RegExp(`/leads/${companyId}#plan`));
});
