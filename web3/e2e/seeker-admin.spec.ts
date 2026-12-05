import { emailedToken, expect, test } from "./helpers";
import { staffLogin } from "./seeker-helpers";

// Staff invite a Job seeker customer: the kind is chosen deliberately, shown in the list and on the
// customer's page, filterable, and what the invited person finds is a job seeker's own setup.
test("staff invite a job seeker; the Kind is shown and filterable; the person lands in a job seeker's setup", async ({ page, browser }) => {
  test.setTimeout(90_000);
  await staffLogin(page);
  const stamp = Date.now().toString(36);
  const name = `Priya Seeker ${stamp}`;
  const email = `priya-${stamp}@seeker-admin.example`;

  await page.goto("/admin/customers");
  await expect(page.getByRole("heading", { name: "Customers" })).toBeVisible();
  await page.getByRole("button", { name: "Invite customer" }).click();
  const dialog = page.getByRole("dialog", { name: "Invite a customer" });
  // The usual kind is set, and the person is not named a company.
  await expect(dialog.getByLabel("Kind")).toHaveValue("seller");
  await expect(dialog.getByLabel("Company name")).toBeVisible();
  await dialog.getByLabel("Kind").selectOption("job_seeker");
  await expect(dialog.getByLabel("Their name")).toBeVisible();
  await expect(dialog.getByLabel("Website")).toHaveCount(0);
  await expect(dialog.getByText("Company name")).toHaveCount(0);
  await dialog.getByLabel("Their name").fill(name);
  await dialog.getByLabel("Their email").fill(email);
  await dialog.getByRole("button", { name: "Create and invite" }).click();
  await expect(dialog.getByRole("status")).toContainText(email);
  await dialog.getByText("Close", { exact: true }).click();

  // In the list the row says Job seeker; filtering by kind keeps it, and Seller drops it.
  const row = page.getByRole("row").filter({ hasText: name });
  await expect(row).toContainText("Job seeker");
  const kind = page.locator("label").filter({ hasText: /^Kind/ }).locator("select");
  await kind.selectOption("job_seeker");
  await expect(row).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "Seller" })).toHaveCount(0);
  await kind.selectOption("seller");
  await expect(row).toHaveCount(0);
  await kind.selectOption("");
  await expect(row).toBeVisible();

  // The customer's own page also says it.
  await row.getByRole("link").first().click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page.getByText("Job seeker").first()).toBeVisible();

  // The invitation leads to the job seeker's setup, not the seller's.
  const token = await emailedToken(page, "invite", email);
  const invited = await (await browser.newContext()).newPage();
  await invited.goto(`/invite/${token}`);
  await invited.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await invited.getByText("I accept the Terms of Service").click();
  await invited.getByRole("button", { name: "Create my account" }).click();
  await expect(invited).toHaveURL(/\/onboarding\?step=2$/); // setup opens on its first step not done
  await expect(invited.getByRole("heading", { name: "Your résumé", level: 1 })).toBeVisible();
  await expect(invited.getByText("Let's set up my engine")).toHaveCount(0);
});
