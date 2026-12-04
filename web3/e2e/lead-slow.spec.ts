import { addTarget, expect, leadId, signIn, test, unique } from "./helpers";

// React error #310 ("Rendered more hooks than during the previous render"): on a slow load the lead
// page first shows a lead with no research yet, and research that lands on a later read must not
// change how many hooks a card calls. Every read of the lead is slowed, the first comes back
// without research and the next with it, and the page must never throw.
test("a slow lead page whose research arrives later renders without a React error", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await signIn(page);
  const domain = unique("slow");
  await addTarget(page, { website: domain, country: "US" });
  const id = await leadId(page, domain);

  let reads = 0;
  await page.route(new RegExp(`/api/companies/${id}(/(timeline|waterfall|journey|proof-page))?$`), async (route) => {
    await new Promise((done) => setTimeout(done, 800));
    if (route.request().method() !== "GET" || !new URL(route.request().url()).pathname.endsWith(id)) return route.continue();
    const real = await (await route.fetch()).json();
    reads += 1;
    if (reads === 1) {
      real.company.research = null;
      real.company.fit_reason = null;
      real.company.research_answers = {};
    } else {
      real.company.fit_reason = "Meets 1 of 1 must-haves.";
      real.company.research = { ...real.company.research, summary: "Builds a compiler for open models.", hooks: ["Series A last month"] };
    }
    await route.fulfill({ json: real });
  });
  await page.goto(`/leads/${id}`);

  const plan = page.getByTestId("lead-plan");
  await expect(plan.getByText("None yet.")).toBeVisible();
  await expect(page.locator("[data-tour=lead-research]")).toHaveCount(0);

  // Saving a plan reads the lead again, and this time research is there.
  await plan.getByRole("button", { name: "Set a plan" }).click();
  await plan.getByLabel("Next step").selectOption("skip");
  await plan.getByLabel("Plan note").fill("look again next week");
  await plan.getByRole("button", { name: "Save plan" }).click();
  await expect(page.locator("[data-tour=lead-research]")).toBeVisible();
  await expect(page.getByText("Builds a compiler for open models.")).toBeVisible();
  expect(reads).toBeGreaterThan(1);
  expect(errors).toEqual([]);
});
