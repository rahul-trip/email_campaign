import { expect, test } from "./helpers";
import { finishSetup, inWorkspace, seekerWorkspace } from "./seeker-helpers";

// A job seeker points one run at places of their choosing (decision 79). The job search keeps
// its own places; only this run looks where they chose.
test("a run can look only where the person chooses, and the run says where", async ({
  page,
}) => {
  test.setTimeout(90_000);
  const seeker = await seekerWorkspace(page, "places");
  await finishSetup(page, seeker);

  await page.goto(inWorkspace(seeker, "/runs"));
  await page.getByRole("button", { name: "Start a run now" }).click();
  await page.getByRole("radio", { name: /Find new companies/ }).check();

  const where = page.getByRole("group", { name: "Where to look" });
  await expect(
    where.getByRole("button", { name: "Everywhere in your job search" }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("Another place to search").fill("  Germany ");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(where.getByRole("button", { name: "Germany" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(
    where.getByRole("button", { name: "Everywhere in your job search" }),
  ).toHaveAttribute("aria-pressed", "false");
  // The same place again is not added twice.
  await page.getByLabel("Another place to search").fill("germany");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(where.getByRole("button", { name: /germany/i })).toHaveCount(1);

  const started = page.waitForResponse(
    (r) => r.url().endsWith("/api/runs") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Start run", exact: true }).click();
  const body = await (await started).json();
  expect(body.params.places).toEqual(["Germany"]);
  await expect(page.getByTestId("run-places").first()).toHaveText("In Germany");
});
