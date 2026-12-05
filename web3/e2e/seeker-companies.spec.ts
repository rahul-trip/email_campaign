import { expect, test } from "./helpers";
import { inWorkspace, seekerWithNotes } from "./seeker-helpers";
import { unique } from "./helpers";

// The fake job boards: a company whose board name holds "mismatch" lists only sales roles, and every
// other one lists a backend role, a senior software role and a sales role. The person looks for
// Backend Engineer: the backend role is the one they named and the software role is the same line
// of work (role families), so two of the three match and the sales role does not.
test("open roles show on Fit; Matching roles narrows the list; Check again is refused for ten minutes; the tabs switch", async ({ page }) => {
  test.setTimeout(120_000);
  const fits = unique("gridco", "com");
  const misfit = unique("mismatch", "com");
  const { seeker } = await seekerWithNotes(page, "roles", [fits, misfit]);

  await page.goto(inWorkspace(seeker, "/leads"));
  await expect(page.getByRole("heading", { name: "Companies" })).toBeVisible();
  const row = (domain: string) => page.getByRole("row").filter({ hasText: domain });
  await expect(row(fits)).toContainText("2 matching roles");
  await expect(row(misfit)).not.toContainText("matching role");

  // Matching roles keeps only the company with a role that suits the person.
  const filter = page.getByRole("button", { name: "Matching roles" });
  await expect(filter).toHaveAttribute("aria-pressed", "false");
  await filter.click();
  await expect(filter).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/roles=true/);
  await expect(row(fits)).toBeVisible();
  await expect(row(misfit)).toHaveCount(0);
  await filter.click();
  await expect(row(misfit)).toBeVisible();

  // The company with a match: its open roles are on Fit, the matching ones first.
  await row(fits).getByText(fits).click();
  const roles = page.getByTestId("open-roles");
  await expect(roles).toContainText("2 match you");
  await expect(roles).toContainText("Backend Engineer");
  await expect(roles).toContainText("Senior Software Engineer");
  await expect(roles).toContainText("Account Executive");
  await expect(roles.getByRole("img", { name: "Matches you:" })).toHaveCount(2);
  await expect(roles).toContainText("Checked");

  // Research just read them, so reading again is refused, in words, and nothing changes.
  await roles.getByRole("button", { name: "Check again" }).click();
  await expect(roles).toContainText("The open roles were read a moment ago. Try again in a few minutes.");
  await expect(roles).toContainText("Backend Engineer");

  // The tabs: Fit, People, Activity. Only Fit holds the open roles.
  for (const [name, text, roles] of [["People", /Jane Doe/, false], ["Activity", /Approved|Researched|Found|Written|Added/i, false], ["Fit", /How they fit/, true]] as const) {
    const tab = page.getByRole("tab", { name: new RegExp(`^${name}`) });
    await tab.click();
    await expect(tab).toHaveAttribute("aria-selected", "true");
    await expect(page.locator("main")).toContainText(text);
    await expect(page.getByTestId("open-roles"))[roles ? "toBeVisible" : "toBeHidden"]();
  }
});
