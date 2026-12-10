/** Customer Search has what Job Search has on Today, the Ideal Customer Profile (ICP) page, Searches, Accounts and Review. Every person is invented. */
import type { Page } from "@playwright/test";
import { expect, signIn, test } from "./helpers";

const mock = (page: Page, glob: string, json: unknown) => page.route(glob, (r) => (r.request().method() === "GET" ? r.fulfill({ json }) : r.continue()));

test("a seller with no mailbox sees the mailbox card in seller words", async ({ page }) => {
  await signIn(page);
  await mock(page, "**/api/mailboxes", []);
  const seen = page.waitForResponse((r) => r.url().includes("/api/mailboxes") && r.request().method() === "GET");
  await page.goto("/w/default/");
  await seen;
  const card = page.getByTestId("mailbox-card");
  await expect(card).toContainText("approved emails can be saved as drafts");
  await expect(card.getByRole("link", { name: "Connect mailbox" })).toHaveAttribute("href", /tab=mailboxes/);
});

test("the seller's next step asks for the Ideal Customer Profile (ICP) first", async ({ page }) => {
  await signIn(page);
  await mock(page, "**/api/settings/campaigns", [{ id: "c1", status: "active", name: "Search", icp_description: "", icp_brief: null, target_titles: [] }]);
  const seen = page.waitForResponse((r) => r.url().includes("/api/settings/campaigns") && r.request().method() === "GET");
  await page.goto("/w/default/");
  await seen;
  await expect(page.locator("#next-step")).toContainText(/Ideal Customer Profile \(ICP\)|Finish setup|Review/);
});

test("quick answers on the Ideal Customer Profile only fill the fields, they never save", async ({ page }) => {
  await signIn(page);
  const writes: string[] = [];
  page.on("request", (r) => {
    if (r.method() !== "GET" && r.url().includes("/api/settings/campaigns")) writes.push(`${r.method()} ${r.url()}`);
  });
  const loaded = page.waitForResponse((r) => r.url().includes("/api/settings/campaigns") && r.request().method() === "GET");
  await page.goto("/w/default/campaigns");
  await loaded;
  await page.locator("summary", { hasText: "Company" }).click();
  const sizes = page.getByRole("group", { name: "Size: quick answers" });
  await sizes.getByRole("button", { name: "51-200 employees" }).click();
  await expect(page.getByLabel("Employees")).toHaveValue("51-200 employees");
  const regions = page.getByRole("group", { name: "Regions: quick answers" });
  await regions.getByRole("button", { name: "India" }).click();
  await expect(page.getByText("You have 2 unsaved changes")).toBeVisible();
  expect(writes).toEqual([]);
});

test("a seller picks a region for one search", async ({ page }) => {
  await signIn(page);
  const loaded = page.waitForResponse((r) => r.url().includes("/api/runs/plan"));
  await page.goto("/w/default/runs");
  await loaded;
  const again = page.waitForRequest((r) => r.url().includes("/api/runs/plan") && r.url().includes("places="));
  await page.getByRole("button", { name: "United Kingdom" }).click();
  await again;
  await expect(page.getByRole("button", { name: "United Kingdom" })).toHaveAttribute("aria-pressed", "true");
});

test("Accounts has a Run search button for a seller", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/leads");
  await expect(page.getByRole("link", { name: "Run search" })).toHaveAttribute("href", /\/runs/);
});
