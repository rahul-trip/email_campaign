import { addTarget, expect, leadId, signIn, test, unique } from "./helpers";

// A person's own next step for a lead (ADR 0041): saved on the lead page, kept after a reload,
// shown on the Leads list, and cleared.
test("a plan for a lead is saved, shown on the list and cleared", async ({ page }) => {
  await signIn(page);
  const domain = unique("plan");
  await addTarget(page, { website: domain, country: "US" });
  const id = await leadId(page, domain);
  await page.goto(`/leads/${id}`);

  const plan = page.getByTestId("lead-plan");
  await expect(plan.getByText("None yet.")).toBeVisible();
  await plan.getByRole("button", { name: "Set a plan" }).click();
  await plan.getByLabel("Next step").selectOption("skip");
  await plan.getByLabel("Plan note").fill("call back in March");
  await plan.getByLabel("Plan until").fill("2027-03-01");
  await plan.getByRole("button", { name: "Save plan" }).click();
  await expect(plan.getByTestId("lead-plan-text")).toContainText("Skip until");
  await expect(plan.getByTestId("lead-plan-text")).toContainText("call back in March");

  await page.reload();
  await expect(page.getByTestId("lead-plan-text")).toContainText("call back in March");

  await page.goto("/leads");
  const row = page.getByRole("row").filter({ hasText: domain });
  await expect(row.getByTestId("plan-tag")).toContainText("Plan: Skip until");

  await page.goto(`/leads/${id}`);
  await page.getByTestId("lead-plan").getByRole("button", { name: "Clear" }).click();
  await expect(page.getByTestId("lead-plan").getByText("None yet.")).toBeVisible();
});
