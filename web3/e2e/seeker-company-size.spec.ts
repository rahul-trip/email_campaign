import type { Page } from "@playwright/test";
import { expect, test } from "./helpers";
import { finishSetup, inWorkspace, seekerWorkspace } from "./seeker-helpers";

// The "Company size" chips of a job search: All sizes, Start-ups, Scale-ups, Large companies.
const group = (page: Page) => page.getByTestId("company-size").first();
const chip = (page: Page, name: RegExp | string) => group(page).getByRole("checkbox", { name });
const ALL = "All sizes";
const STARTUPS = /^Start-ups/;
const SCALEUPS = /^Scale-ups/;
const LARGE = /^Large companies/;

test.use({ actionTimeout: 10_000 });

test("a person picks company sizes on the job search; All follows the picks, and a save and a redraft keep them", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await seekerWorkspace(page, "size");
  await finishSetup(page, seeker);
  await page.goto(inWorkspace(seeker, "/campaigns"));
  await expect(group(page)).toBeVisible();

  // Nothing picked means any size.
  await expect(chip(page, ALL)).toBeChecked();
  await expect(chip(page, STARTUPS)).not.toBeChecked();

  // Picking one unchecks All.
  await chip(page, STARTUPS).check();
  await expect(chip(page, ALL)).not.toBeChecked();
  await expect(chip(page, STARTUPS)).toBeChecked();

  // Picking all three collapses to All.
  await chip(page, SCALEUPS).check();
  await chip(page, LARGE).click(); // the third pick turns itself into All, so check() would object
  await expect(chip(page, ALL)).toBeChecked();
  for (const name of [STARTUPS, SCALEUPS, LARGE]) await expect(chip(page, name)).not.toBeChecked();

  // Unchecking the last one returns to All.
  await chip(page, LARGE).check();
  await expect(chip(page, ALL)).not.toBeChecked();
  await chip(page, LARGE).uncheck();
  await expect(chip(page, ALL)).toBeChecked();

  // Save Start-ups and Large; a reload shows them.
  await chip(page, STARTUPS).check();
  await chip(page, LARGE).check();
  const saved = page.waitForResponse((r) => r.request().method() === "PATCH" && r.url().includes("/api/settings/campaigns/") && r.ok());
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await saved;
  await page.reload();
  await expect(chip(page, STARTUPS)).toBeChecked();
  await expect(chip(page, LARGE)).toBeChecked();
  await expect(chip(page, SCALEUPS)).not.toBeChecked();
  await expect(chip(page, ALL)).not.toBeChecked();

  // Drafting the search again keeps the choice.
  const drafted = page.waitForResponse((r) => r.url().includes("/brief/regenerate") && r.ok());
  await page.getByRole("button", { name: "Draft again" }).click();
  await drafted;
  await page.reload();
  await expect(chip(page, STARTUPS)).toBeChecked();
  await expect(chip(page, LARGE)).toBeChecked();
  await expect(chip(page, SCALEUPS)).not.toBeChecked();
});
