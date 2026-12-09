/** The Today welcome: greeting, next step and profile snapshot. Profile reads are stood in; every person is invented. */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test } from "./helpers";

const mock = (page: Page, glob: string, json: unknown) => page.route(glob, (r) => (r.request().method() === "GET" ? r.fulfill({ json }) : r.continue()));
const noOverflow = async (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

test("a corporate seeker with a profile sees the snapshot and a next step", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  await mock(page, "**/api/settings/sender-profile", { signature_name: "Sam Sample", signature_title: "Total Rewards Manager", years: 7, location: "Pune, India", timezone: "Asia/Kolkata", roles_sought: ["Total Rewards Manager"], notice_period: "30 days" });
  await mock(page, "**/api/settings/campaigns", [{ id: "c1", status: "active", name: "Search", icp_description: "Companies that could hire me.\nSalary floor: INR 25,00,000 (a note for me; it is not scored).", icp_brief: {} }]);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: /^Good (morning|afternoon|evening), / })).toBeVisible();
  const snap = page.getByTestId("profile-snapshot");
  await expect(snap).toContainText("INR 25,00,000");
  await expect(snap).toContainText("Asia/Kolkata");
  await expect(snap).toContainText("7 years");
  await expect(page.locator("#next-step")).toBeVisible();
  await expect(page.locator("section[aria-labelledby=next-step] a")).toHaveCount(1);
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow(page);
});

test("an empty profile shows Needs check rows with Add links", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  await mock(page, "**/api/settings/sender-profile", {});
  await mock(page, "**/api/settings/campaigns", []);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const snap = page.getByTestId("profile-snapshot");
  await expect(snap.getByText("Needs check").first()).toBeVisible();
  await expect(snap.getByRole("link", { name: "Add salary floor" })).toBeVisible();
  await expect(snap).toContainText("0 of 6 details filled");
});

test("a seller workspace shows the company snapshot", async ({ page }) => {
  await signIn(page);
  await mock(page, "**/api/settings/sender-profile", { company_name: "Examplecorp", mission: "Pay benchmarking tools", target_verticals: ["Retail"], signature_name: "Pat Example", signature_title: "Founder", domain: "examplecorp.test" });
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const snap = page.getByTestId("profile-snapshot");
  await expect(snap).toContainText("Examplecorp");
  await expect(snap).toContainText("Profile complete");
  await page.setViewportSize({ width: 390, height: 844 });
  await noOverflow(page);
});
