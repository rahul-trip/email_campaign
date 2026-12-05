import { test as base, expect, type Page } from "@playwright/test";
import { inWorkspace, seekerWithNotes } from "./seeker-helpers";

// e2e/tour.spec.ts runs the seller's tour only. A job seeker has four stops of their own. The tour
// opens by itself once the résumé, the profile and the job search are done (no mailbox needed), and
// the first test checks that; the others start it by hand from the account menu, as a person can at any time.
const test = base;
const tour = (page: Page) => page.getByRole("dialog", { name: "Product tour" });
const GATED = "This is not on the screen yet";

async function start(page: Page) {
  await page.addInitScript(() => localStorage.setItem("outbound.tour", "done")); // the seller's key, unrelated
  const { seeker } = await seekerWithNotes(page, "tour", undefined, false);
  await page.goto(inWorkspace(seeker, "/"));
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("menuitem", { name: "Take the guided tour" }).click();
  await expect(tour(page)).toBeVisible();
  return seeker;
}

test("the tour opens by itself once the résumé, the profile and the job search are done, with no mailbox", async ({ page }) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => localStorage.setItem("outbound.tour", "done")); // the seller's key, unrelated
  const { seeker } = await seekerWithNotes(page, "auto", undefined, false);
  await page.goto(inWorkspace(seeker, "/"));
  await expect(tour(page)).toBeVisible();
  await expect(tour(page)).toContainText("1 of 4");
});

test("the job seeker's tour has four stops, each pointing at something on its page", async ({ page }) => {
  test.setTimeout(120_000);
  await start(page);
  const stops: [string, RegExp, string][] = [
    ["Start here each day", /\/w\/[^/]+\/$/, "seeker-today"],
    ["Read the note and its page", /\/review$/, "seeker-notes"],
    ["See what was found", /\/leads$/, "leads-list"],
    ["Keep your profile true", /\/settings\?tab=profile$/, "seeker-profile"],
  ];
  for (const [i, [title, url, target]] of stops.entries()) {
    await expect(tour(page)).toContainText(`${i + 1} of 4`);
    await expect(tour(page)).toContainText(title);
    await expect(page).toHaveURL(url);
    await expect(page.locator(`[data-tour="${target}"]`).first()).toBeVisible();
    await expect(tour(page)).not.toContainText(GATED);
    if (i === 0) await expect(page.getByRole("button", { name: "Back" })).toHaveCount(0);
    if (i < 3) {
      await expect(page.getByRole("button", { name: "Skip tour" })).toBeVisible();
      await tour(page).getByRole("button", { name: "Next" }).click();
    }
  }
  // The last stop says Done, and Done closes it.
  await expect(tour(page).getByRole("button", { name: "Next" })).toHaveCount(0);
  await tour(page).getByRole("button", { name: "Done" }).click();
  await expect(tour(page)).toBeHidden();
});

test("Back goes back a stop, Skip tour ends it for good, and the tour can be taken again", async ({ page }) => {
  test.setTimeout(120_000);
  const seeker = await start(page);
  await tour(page).getByRole("button", { name: "Next" }).click();
  await expect(tour(page)).toContainText("2 of 4");
  await tour(page).getByRole("button", { name: "Back" }).click();
  await expect(tour(page)).toContainText("1 of 4");
  await page.getByRole("button", { name: "Skip tour" }).click();
  await expect(tour(page)).toBeHidden();
  await page.goto(inWorkspace(seeker, "/"));
  await expect(page.locator("[data-tour=seeker-today]").first()).toBeVisible();
  await expect(tour(page)).toBeHidden();
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("menuitem", { name: "Take the guided tour" }).click();
  await expect(tour(page)).toContainText("1 of 4");
});

test("Escape ends the tour", async ({ page }) => {
  test.setTimeout(120_000);
  await start(page);
  await page.keyboard.press("Escape");
  await expect(tour(page)).toBeHidden();
});
