/** The seller Today welcome: greeting, next step and profile snapshot (a job seeker has the desk instead: desk.spec.ts). Profile reads are stood in; every person is invented. */
import type { Page } from "@playwright/test";
import { expect, signIn, test } from "./helpers";

const mock = (page: Page, glob: string, json: unknown) => page.route(glob, (r) => (r.request().method() === "GET" ? r.fulfill({ json }) : r.continue()));
const noOverflow = async (page: Page) => expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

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
