/**
 * Seller onboarding, step 2: three optional questions about the ideal customer come before the first
 * draft and are sent with it; a thin brief is met with its gaps and an explicit "Continue anyway".
 * The campaign routes are stand-ins (the brief is drafted by a model in real life); nothing is real.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track, type Schemas } from "./helpers";

type Campaign = Schemas["CampaignOut"];

/** A seller workspace of its own, so a reopened setup elsewhere cannot blank the forms. */
async function freshSeller(page: Page) {
  const api = await signIn(page);
  return api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name: `Ideal ${Date.now().toString(36)}`, kind: "seller" });
}

/** A campaign with a search but no brief yet; the draft and the saves are captured. */
async function serveCampaign(page: Page, brief: Record<string, unknown>) {
  const sent: { regenerate: unknown[]; patches: Record<string, unknown>[] } = { regenerate: [], patches: [] };
  let campaign: Campaign | null = null;
  await page.route("**/api/settings/campaigns**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!campaign) {
      campaign = { id: "c-e2e-ideal", name: "Outreach", min_fit_score: 60, research_questions: [], cadence_days: [0, 3, 8], status: "active", icp_description: "Grid operators that need forecasts", icp_brief: null, target_titles: ["CTO"], brief_gaps: [], title_warnings: [] } as unknown as Campaign;
    }
    if (request.method() === "POST" && path.endsWith("/brief/regenerate")) {
      sent.regenerate.push(request.postDataJSON());
      campaign = { ...campaign, icp_brief: brief };
      return route.fulfill({ json: campaign });
    }
    if (request.method() === "PATCH") {
      const patch = request.postDataJSON() as Record<string, unknown>;
      sent.patches.push(patch);
      campaign = { ...campaign, ...patch } as Campaign;
      return route.fulfill({ json: campaign });
    }
    return route.fulfill({ json: [campaign] });
  });
  return sent;
}

test("the ideal-customer answers are asked first, sent with the draft and kept as typed", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const ws = await freshSeller(page);
  const sent = await serveCampaign(page, {
    summary: "Grid operators",
    must_haves: [{ text: "Runs a grid", weight: 3 }],
    disqualifiers: ["Retail"],
    seed_companies: ["acme-example.com"],
    buying_signals: ["New wind farm"],
  });
  await page.goto(`/w/${ws.slug}/onboarding?step=2`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Who is your ideal customer?" })).toBeVisible();

  const add = async (label: string, text: string) => {
    const box = page.getByRole("textbox", { name: `${label}: add` });
    await box.fill(text);
    await box.press("Enter");
  };
  await add("Example customers", "acme-example.com");
  await add("Never sell to", "Retail");
  await add("Buying trigger", "New wind farm");

  // The answers are kept as they are typed: reloading brings them back, and nothing is drafted yet.
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByRole("group", { name: "Example customers" }).getByText("acme-example.com")).toBeVisible();
  expect(sent.regenerate).toEqual([]);

  await page.getByRole("button", { name: /Draft my brief/ }).click();
  await expect(page.getByRole("heading", { name: "Who should we look for?" })).toBeVisible();
  expect(sent.regenerate).toEqual([{ example_customers: ["acme-example.com"], never_sell_to: ["Retail"], buying_trigger: ["New wind farm"] }]);
  await expect(page.getByRole("group", { name: "Example customers" }).getByText("acme-example.com")).toBeVisible();
});

test("a thin brief shows its gaps and needs Continue anyway", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const ws = await freshSeller(page);
  const sent = await serveCampaign(page, { summary: "Grid operators", must_haves: [{ text: "Runs a grid", weight: 3 }] });
  await page.goto(`/w/${ws.slug}/onboarding?step=2`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Draft my brief/ }).click();
  await expect(page.getByRole("heading", { name: "Who should we look for?" })).toBeVisible();

  await page.getByRole("button", { name: /Continue to proof/ }).click();
  const notice = page.getByText("This brief is still thin");
  await expect(notice).toBeVisible();
  await expect(page.getByText(/at least two must-haves/).first()).toBeVisible();
  await expect(page.getByText(/Add a rule-out/).first()).toBeVisible();
  await expect(page).toHaveURL(/step=2/); // not passed silently

  // Only the explicit second button goes on.
  await page.getByRole("button", { name: "Continue anyway" }).click();
  await expect(page).toHaveURL(/step=3/);
  expect(sent.patches.length).toBeGreaterThan(0);
});
