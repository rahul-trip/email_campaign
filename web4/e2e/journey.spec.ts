// E2E specs for the record Journey section, stepper navigation, email waterfall, stage incidents, and job-seeker wording.
/**
 * The Journey section on `/leads/$companyId`: headline, next step, credit tiles, 8 stages, origin,
 * `/leads/$companyId/journey` redirect, `RecordStepper` jump & open, email waterfall (`Found the
 * address` match + unmatched finder summary + non-pending empty state), hold/failure incidents, and
 * job-seeker mode wording.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, leadOf, makeDrafts, signIn, test, track, unique, writes, type ReviewItem, type Schemas, type Session } from "./helpers";

const SELLER_STAGES = ["Intake", "Research", "Fit check", "People", "Email address", "Email", "Review", "Draft and outreach"] as const;
const SEEKER_STAGES = ["Added", "Research", "Fit check", "People", "Work address", "Note", "Your check", "Draft in your mailbox"] as const;

// Ignore any in-flight route.fetch() triggered by background query invalidations during teardown.
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

let draft: ReviewItem;
test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  [draft] = await makeDrafts(await signIn(page), [unique("journey")]);
  await page.close();
});

async function openRecord(page: Page, path: string) {
  await page.goto(path, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator("main [aria-busy=true]")).toHaveCount(0);
}

async function openStage(page: Page, key: string) {
  const fold = page.locator(`#journey-stage-${key}`);
  await expect(fold).toBeVisible();
  if (!(await fold.evaluate((d: HTMLDetailsElement) => d.open))) {
    await fold.locator("summary").click();
  }
  await expect(fold).toHaveJSProperty("open", true);
  return fold;
}

// 1. Journey section on /leads/$companyId
test("Journey section shows headline, next step, 4 tiles, 8 numbered stages, and how it was added", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  const api: Session = await signIn(page);
  const id = draft.company.id;
  const journeyData = await api.read<Schemas["JourneyOut"]>(`/api/companies/${id}/journey`);

  await openRecord(page, `/w/default/leads/${id}`);
  const journey = page.getByRole("region", { name: "Journey" });
  await expect(journey).toBeVisible();
  await expect(journey.getByText(journeyData.headline, { exact: true })).toBeVisible();
  await expect(journey.getByText(`What happens next: ${journeyData.next_step}`)).toBeVisible();

  const doneCount = journeyData.stages.filter((s) => s.state === "done").length;
  await expect(journey.getByText("Stages done", { exact: true })).toBeVisible();
  await expect(journey.getByText(`${doneCount} of ${journeyData.stages.length}`, { exact: true })).toBeVisible();
  await expect(journey.getByText("Credits used on this account", { exact: true })).toBeVisible();
  await expect(journey.getByText("Per-account charges", { exact: true })).toBeVisible();
  await expect(journey.getByText("Credits on calls", { exact: true })).toBeVisible();

  const stagesList = journey.getByRole("list", { name: "Stages of this account" });
  const stageItems = stagesList.locator("> li");
  await expect(stageItems).toHaveCount(8);
  for (let i = 0; i < SELLER_STAGES.length; i++) {
    const item = stageItems.nth(i);
    await expect(item).toContainText(String(i + 1).padStart(2, "0"));
    await expect(item).toContainText(SELLER_STAGES[i]!);
  }

  await expect(journey.getByRole("heading", { level: 3, name: "How this account was added" })).toBeVisible();
  await expect(journey.getByText(journeyData.origin.how, { exact: true })).toBeVisible();
  expect(await writes(page)).toEqual([]);
});

// 2. /leads/$companyId/journey redirects to /leads/$companyId#journey
test("/leads/$companyId/journey redirects to /leads/$companyId#journey", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const id = draft.company.id;

  await openRecord(page, `/w/default/leads/${id}/journey`);
  await expect(page).toHaveURL(new RegExp(`/w/default/leads/${id}#journey$`));
  const journey = page.getByRole("region", { name: "Journey" });
  await expect(journey).toBeVisible();
  await expect(journey.getByRole("heading", { level: 2, name: "Journey" })).toBeVisible();
});

// 3. Clicking a step in RecordStepper opens & scrolls to that stage in Journey
test("clicking a step in RecordStepper opens and scrolls to that stage in Journey", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const id = draft.company.id;

  await openRecord(page, `/w/default/leads/${id}`);
  const researchFold = page.locator("#journey-stage-research");
  await expect(researchFold).toHaveJSProperty("open", false);

  await page.getByRole("region", { name: "Account pipeline" }).getByRole("button", { name: /Research/ }).click();
  await expect(researchFold).toHaveJSProperty("open", true);
  await expect(researchFold.locator("summary")).toBeInViewport();
  await expect(researchFold.getByText("What happened", { exact: true })).toBeVisible();
});

// 4. Email waterfall: ordered lookups, "Found the address" badge, and unmatched finder summary
test("email waterfall renders lookups in order and marks the find lookup matching primary found_by", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = draft.company.id;
  const lead = await leadOf(api, id);
  const contact = lead.contacts[0]!;
  const who = contact.full_name!;

  await page.route(new RegExp(`/api/companies/${id}$`), async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const data = (await response.json()) as Schemas["LeadOut"];
    data.contacts[0]!.emails[0]!.is_primary = true;
    data.contacts[0]!.emails[0]!.found_by = "apollo";
    return route.fulfill({ response, json: data });
  });
  await page.route(new RegExp(`/api/companies/${id}/waterfall$`), (route) =>
    route.fulfill({
      json: [
        {
          at: "2026-12-01T10:00:00Z",
          provider: "hunter",
          operation: "find",
          outcome: "miss",
          credits_milli: 500,
          latency_ms: 120,
          contact_id: contact.id,
          asked: `${who} at ${lead.company.domain}`,
          got: "Nothing found",
        },
        {
          at: "2026-12-01T10:01:00Z",
          provider: "apollo",
          operation: "find",
          outcome: "hit",
          credits_milli: 1000,
          latency_ms: 210,
          contact_id: contact.id,
          asked: `${who} at ${lead.company.domain}`,
          got: "Found",
        },
        {
          at: "2026-12-01T10:02:00Z",
          provider: "zerobounce",
          operation: "verify",
          outcome: "hit",
          credits_milli: 500,
          latency_ms: 95,
          contact_id: contact.id,
          asked: `jane@${lead.company.domain}`,
          got: "Valid",
        },
      ] satisfies Schemas["WaterfallOut"][],
    }),
  );

  await openRecord(page, `/w/default/leads/${id}`);
  const emailFold = await openStage(page, "email");
  await expect(emailFold.getByRole("heading", { level: 4, name: "How the email was found, in order" })).toBeVisible();

  const lookups = emailFold.locator("ol > li");
  await expect(lookups).toHaveCount(3);
  await expect(lookups.nth(0)).toContainText("1.");
  await expect(lookups.nth(0)).toContainText("Email finder");
  await expect(lookups.nth(0).getByText("Found the address")).toHaveCount(0);

  await expect(lookups.nth(1)).toContainText("2.");
  await expect(lookups.nth(1)).toContainText("Other service");
  await expect(lookups.nth(1).getByText("Found the address", { exact: true })).toBeVisible();

  await expect(lookups.nth(2)).toContainText("3.");
  await expect(lookups.nth(2)).toContainText("Email finder and checker");
  await expect(lookups.nth(2).getByText("Found the address")).toHaveCount(0);

  await expect(emailFold.getByText("3 tries, 2 credits in all.")).toBeVisible();
});

// 4b. Unmatched finder summary when no find call matches found_by
test("email waterfall shows unmatched finder summary when no find lookup matches found_by", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = draft.company.id;
  const lead = await leadOf(api, id);
  const contact = lead.contacts[0]!;
  const who = contact.full_name!;

  await page.route(new RegExp(`/api/companies/${id}$`), async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const data = (await response.json()) as Schemas["LeadOut"];
    data.contacts[0]!.emails[0]!.is_primary = true;
    data.contacts[0]!.emails[0]!.found_by = "site_scrape";
    return route.fulfill({ response, json: data });
  });
  await page.route(new RegExp(`/api/companies/${id}/waterfall$`), (route) =>
    route.fulfill({
      json: [
        {
          at: "2026-12-01T10:00:00Z",
          provider: "hunter",
          operation: "find",
          outcome: "miss",
          credits_milli: 500,
          latency_ms: 120,
          contact_id: contact.id,
          asked: `${who} at ${lead.company.domain}`,
          got: "Nothing found",
        },
        {
          at: "2026-12-01T10:01:00Z",
          provider: "zerobounce",
          operation: "verify",
          outcome: "hit",
          credits_milli: 500,
          latency_ms: 90,
          contact_id: contact.id,
          asked: `jane@${lead.company.domain}`,
          got: "Valid",
        },
      ] satisfies Schemas["WaterfallOut"][],
    }),
  );

  await openRecord(page, `/w/default/leads/${id}`);
  const emailFold = await openStage(page, "email");
  await expect(emailFold.getByText("Found the address")).toHaveCount(0);
  await expect(emailFold.getByText(`2 tries, 1 credit in all. ${who}'s address: found by Other service.`)).toBeVisible();
});

// 5. Hold/failure incidents inside opened stage and non-pending empty waterfall message
test("hold and failure incidents render inside opened stage and an empty waterfall (all a customer is sent) shows nothing.", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  const id = draft.company.id;

  await page.route(new RegExp(`/api/companies/${id}/journey$`), async (route) => {
    const response = await route.fetch();
    const data = (await response.json()) as Schemas["JourneyOut"];
    data.headline = "Held: Catch-all unverified";
    for (const stage of data.stages) {
      if (stage.key === "email") {
        stage.state = "held";
        stage.reached_at = null;
        stage.summary = "Held: Catch-all unverified";
        stage.calls = [];
        stage.credits_milli = 0;
        stage.incidents = [
          { at: "2026-12-01T09:00:00Z", text: "contacts found to failed: Finder timed out (system)" },
          { at: "2026-12-01T10:00:00Z", text: "contacts found to held: Catch all unverified (system)" },
        ];
      } else if (stage.key === "copy" || stage.key === "review" || stage.key === "outreach") {
        stage.state = "pending";
        stage.reached_at = null;
        stage.calls = [];
        stage.credits_milli = 0;
        stage.incidents = [];
      }
    }
    return route.fulfill({ response, json: data });
  });
  await page.route(new RegExp(`/api/companies/${id}/waterfall$`), (route) => route.fulfill({ json: [] }));

  await openRecord(page, `/w/default/leads/${id}`);
  const emailFold = page.locator("#journey-stage-email");
  await expect(emailFold).toHaveJSProperty("open", true);
  await expect(emailFold.getByRole("heading", { level: 4, name: "Holds, failures and overrides" })).toBeVisible();
  await expect(emailFold.getByText("contacts found to failed: Finder timed out (system)")).toBeVisible();
  await expect(emailFold.getByText("contacts found to held: Catch all unverified (system)")).toBeVisible();
  await expect(emailFold.getByText("No address lookups yet.", { exact: true })).toHaveCount(0);
});

// 6. Job-seeker mode wording in Journey
test("job-seeker mode shows company wording, job-seeker stage names, address heading, and Service and model calls", { tag: ["@journey", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  await asJobSeeker(page);
  const id = draft.company.id;
  const lead = await leadOf(api, id);
  const contact = lead.contacts[0]!;

  // Ensure deterministic research call and email waterfall lookup so both call headings render.
  await page.route(new RegExp(`/api/companies/${id}/journey$`), async (route) => {
    const response = await route.fetch();
    const data = (await response.json()) as Schemas["JourneyOut"];
    const research = data.stages.find((s) => s.key === "research");
    if (research && research.calls.length === 0) {
      research.calls = [
        {
          at: "2026-12-01T08:00:00Z",
          provider: "tavily",
          operation: "search",
          outcome: "hit",
          credits_milli: 1000,
          asked: "Company site",
          got: "3 pages",
        },
      ];
      research.credits_milli = 1000;
    }
    return route.fulfill({ response, json: data });
  });
  await page.route(new RegExp(`/api/companies/${id}/waterfall$`), (route) =>
    route.fulfill({
      json: [
        {
          at: "2026-12-01T10:00:00Z",
          provider: "apollo",
          operation: "find",
          outcome: "hit",
          credits_milli: 1000,
          latency_ms: 150,
          contact_id: contact.id,
          asked: `${contact.full_name} at ${lead.company.domain}`,
          got: "Found",
        },
      ] satisfies Schemas["WaterfallOut"][],
    }),
  );

  await openRecord(page, `/w/default/leads/${id}`);
  const journey = page.getByRole("region", { name: "Journey" });
  await expect(journey).toBeVisible();
  await expect(journey.getByText("Credits used on this company", { exact: true })).toBeVisible();
  await expect(journey.getByText("Per-company charges", { exact: true })).toBeVisible();
  await expect(journey.getByRole("heading", { level: 3, name: "How this company was added" })).toBeVisible();

  const stagesList = journey.getByRole("list", { name: "Stages of this company" });
  const stageItems = stagesList.locator("> li");
  await expect(stageItems).toHaveCount(8);
  for (let i = 0; i < SEEKER_STAGES.length; i++) {
    await expect(stageItems.nth(i)).toContainText(SEEKER_STAGES[i]!);
  }

  const researchFold = await openStage(page, "research");
  await expect(researchFold.getByRole("heading", { level: 4, name: "Service and model calls" })).toBeVisible();

  const emailFold = await openStage(page, "email");
  await expect(emailFold.getByRole("heading", { level: 4, name: "How the address was found, in order" })).toBeVisible();
});
