import type { Browser, Page } from "@playwright/test";
import { emailedToken, expect, signIn, STAFF, test } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

/** A customer invited by staff, who has gone through steps 1 to 3 of setup and is on First leads. */
async function newCustomerAtFirstLeads(page: Page, browser: Browser): Promise<Page> {
  await signIn(page, STAFF, false);
  await expect(page.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  const email = `boss-${Date.now().toString(36)}@initech.example`;
  const made = await page.request.post("/api/admin/customers", { data: { name: "Initech Ltd", website: "initech-sensors.com", admin_email: email }, headers: WRITE });
  expect(made.status()).toBe(201);
  const token = await emailedToken(page, "invite", email);

  const boss = await (await browser.newContext()).newPage();
  await boss.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await boss.goto(`/invite/${token}`);
  await boss.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await boss.getByText("I accept the Terms of Service").click();
  await boss.getByRole("button", { name: "Create my account" }).click();
  await expect(boss).toHaveURL(/\/onboarding$/);

  // 1. What you sell: the website is read, the draft fills blanks, and the company's name stays as it was.
  await boss.getByRole("button", { name: "Let's set up my engine" }).click();
  await expect(boss.getByText("Step 1 of 5")).toBeVisible();
  await expect(boss.getByLabel("Your website")).toHaveValue("initech-sensors.com");
  await boss.getByRole("button", { name: "Read my website" }).click();
  await expect(boss.getByText(/Drafted from \d+ pages? of your website/)).toBeVisible();
  await expect(boss.getByLabel("Industry")).toHaveValue("industrial sensors");
  await expect(boss.getByLabel("Company name")).toHaveValue("Initech Ltd");
  await boss.getByRole("button", { name: "Confirm and continue" }).click();

  // 2. Who signs: the legal address came from the site; the person still gives their name and title.
  await expect(boss.getByText("Step 2 of 5")).toBeVisible();
  await expect(boss.getByLabel("Postal address")).toHaveValue("2 Dock Road, Hull");
  await boss.getByLabel("Your name").fill("Peter Gibbons");
  await boss.getByLabel("Your title").fill("Head of Sales");
  await boss.getByRole("button", { name: "Confirm and continue" }).click();

  // 3. Who to reach: suggested from the profile, saved by the person, and the brief appears.
  await expect(boss.getByText("Step 3 of 5")).toBeVisible();
  await expect(boss.getByLabel("Wanted job titles")).toHaveValue(/Head of Maintenance/);
  await boss.getByRole("button", { name: "Save campaign" }).click();
  await expect(boss.getByText("This is who we will look for")).toBeVisible();
  await boss.getByRole("button", { name: "Looks right, find my first leads" }).click();
  await expect(boss.getByText("Step 4 of 5")).toBeVisible();
  return boss;
}

test("a new customer reads their website, confirms, and has a search started without opening Settings", async ({ page, browser }) => {
  const boss = await newCustomerAtFirstLeads(page, browser);

  // 4. First leads: one press starts the search, and the page shows it.
  await expect(boss.getByText("Step 4 of 5")).toBeVisible();
  await boss.getByRole("button", { name: "Find 10 companies now" }).click();
  await expect(boss.getByRole("link", { name: "Watch this run" })).toBeVisible();

  for (const step of [/What you sell/, /Who signs/, /Who to reach/]) {
    await expect(boss.getByRole("button", { name: step }).getByLabel("Done")).toBeVisible();
  }
});

test("First leads reads the found list once more when the search ends, so its last verdicts show", async ({ page, browser }) => {
  test.setTimeout(150_000);
  const boss = await newCustomerAtFirstLeads(page, browser);
  // The race: the list's last read while the search works can come before the final verdicts are
  // saved. Here the list is empty while the runs list says the search works, and holds one added
  // company once it says the search ended (a seller's fake world finds none of its own), so only
  // a read made after the end can show it.
  let ended = false;
  await boss.route("**/api/runs", async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const runs: { status: string; params?: { mode?: string } }[] = await response.json();
    if (runs.some((r) => r.params?.mode === "discovery" && r.status !== "queued" && r.status !== "running")) ended = true;
    await route.fulfill({ response, json: runs });
  });
  const lastVerdict = {
    id: "01a00000-0000-7000-8000-000000000001",
    name: "Late Verdict Sensors",
    domain: "late-verdict-sensors.example",
    description: "",
    evidence: "",
    company_id: null,
    rank_score: 80,
    reason: "Fits the brief.",
    run_id: null,
    screen_score: 80,
    source_urls: [],
    sources: ["yc_directory"],
    verdict: "accepted",
  };
  await boss.route("**/api/runs/*/candidates", (route) => route.fulfill({ json: ended ? [lastVerdict] : [] }));
  await boss.getByRole("button", { name: "Find 10 companies now" }).click();
  await expect(boss.getByText("The search has finished")).toBeVisible({ timeout: 120_000 });
  await expect(boss.getByText("Companies found")).toBeVisible();
  await expect(boss.getByText("Late Verdict Sensors")).toBeVisible();
});
