import { expect, signIn, test, unique } from "./helpers";
import { inWorkspace, seekerWithNotes } from "./seeker-helpers";

// The fake job boards list a backend role, a senior software role and a sales role for every
// company whose board name does not hold "mismatch"; a board holding "mismatch" lists sales only.
test("Jobs lists the open roles closest to the person first, each title opening its own posting", async ({ page }) => {
  test.setTimeout(120_000);
  const fits = unique("gridco", "com");
  const misfit = unique("mismatch", "com");
  const { seeker } = await seekerWithNotes(page, "jobs", [fits, misfit]);

  await page.goto(inWorkspace(seeker, "/"));
  await page.getByRole("navigation").first().getByRole("link", { name: "Jobs" }).click();
  await expect(page.getByRole("heading", { name: "Jobs", exact: true })).toBeVisible();
  await expect(page.getByText("Open roles at the companies we found, the ones closest to what you look for first.")).toBeVisible();

  // Where they are: the counts, only the company with roles that suit them.
  await expect(page.getByTestId("jobs-counts")).toHaveText(/^[1-9]\d* close · \d+ related · at 1 company · checked \d+ \w+/);

  // The close match comes first, and its title opens the role's own posting in a new tab.
  const list = page.getByTestId("jobs-list");
  const first = list.getByRole("row").first();
  await expect(first).toContainText("Backend Engineer");
  await expect(first).toContainText("Close match");
  const title = first.getByRole("link", { name: /Backend Engineer/ });
  await expect(title).toHaveAttribute("href", new RegExp(`/${fits.split(".")[0]}/1$`));
  await expect(title).toHaveAttribute("target", "_blank");
  await expect(list).not.toContainText("Account Executive"); // nothing like what they look for

  // The company opens its page here.
  await expect(first.locator('a[href*="/leads/"]').first()).toHaveAttribute("href", /\/leads\/[\w-]+$/);

  // Close keeps only close matches; a search that matches nothing says so.
  await page.getByRole("button", { name: /^Close/ }).click();
  await expect(page).toHaveURL(/closeness=close/);
  await expect(list.getByRole("row").filter({ hasText: "Related" })).toHaveCount(0);
  await page.getByLabel("Search by role or company").fill("zzz-nothing");
  await expect(page.getByText("No role or company matches “zzz-nothing”")).toBeVisible();
  await page.getByRole("button", { name: "Show all roles" }).click();
  await expect(list.getByRole("row").first()).toContainText("Backend Engineer");
});

test("a role at a company with nobody to write to says so and offers its posting", async ({ page }) => {
  test.setTimeout(120_000);
  const nobody = unique("noonehere", "com"); // the fake site names no one
  const { seeker } = await seekerWithNotes(page, "jobs-nobody", [nobody]);

  await page.goto(inWorkspace(seeker, "/jobs"));
  const row = page.getByTestId("jobs-list").getByRole("row").filter({ hasText: "Backend Engineer" }).first();
  await expect(row.getByTestId("no-contact")).toContainText("No contact yet — apply on their page");
  const apply = row.getByRole("link", { name: /^Apply/ });
  await expect(apply).toHaveAttribute("href", new RegExp(`/${nobody.split(".")[0]}/1$`));
  await expect(apply).toHaveAttribute("target", "_blank");
});

test("a seller has no Jobs page and no Jobs in the menu", async ({ page }) => {
  await signIn(page);
  const base = new URL(page.url()).pathname.replace(/\/$/, "");
  await expect(page.getByRole("navigation").first().getByRole("link", { name: "Jobs" })).toHaveCount(0);
  await page.goto(`${base}/jobs`);
  await expect(page.getByText("This page does not exist")).toBeVisible();
});
