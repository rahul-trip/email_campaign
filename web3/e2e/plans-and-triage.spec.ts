import { addTarget, expect, leadId, openCard, signIn, test, unique } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

// A plan whose date has come is Outbound's reminder: it shows under Plans due on Today, and the
// Leads "Plan due now" filter lists it.
test("a plan whose date has come shows on Today and in the Leads filter", async ({ page }) => {
  await signIn(page);
  const domain = unique("due");
  await addTarget(page, { website: domain, country: "US" });
  const id = await leadId(page, domain);
  const saved = await page.request.put(`/api/companies/${id}/plan`, {
    data: { choice: "wait", note: "after their launch", until: "2020-01-01T00:00:00Z" },
    headers: WRITE,
  });
  expect(saved.ok()).toBeTruthy();

  await page.goto("/");
  await openCard(page, "Plans due");
  const due = page.getByTestId("plans-due");
  await expect(due.getByText(domain)).toBeVisible();
  await expect(due).toContainText("after their launch");

  await page.goto("/leads?plan=due");
  await expect(page.getByLabel("Plan")).toHaveValue("due");
  await expect(page.getByRole("row").filter({ hasText: domain })).toBeVisible();

  // A plan still to come is not due.
  await page.request.put(`/api/companies/${id}/plan`, {
    data: { choice: "wait", until: "2099-01-01T00:00:00Z" },
    headers: WRITE,
  });
  await page.goto("/leads?plan=due");
  await expect(page.getByRole("row").filter({ hasText: domain })).toHaveCount(0);
});

const row = (n: number, name: string, kind: string, action: string, extra: Record<string, unknown> = {}) => ({
  n,
  id: `co-${n}`,
  name,
  fit_score: 95 - n,
  kind,
  action,
  why: `Why ${name}`,
  state: "Email ready to approve",
  contact: "Ana Diaz",
  email: "Proven",
  do_it_at: kind === "approve" ? `/review?message=m-${n}` : `/leads/co-${n}`,
  lead_url: `/leads/co-${n}`,
  ...extra,
});

// The triage page: counts as filter chips, one row per hot lead with its action and where to go.
test("the hot-lead triage page lists each lead's next action and filters by it", async ({ page }) => {
  await page.route("**/api/triage/hot-leads", (route) =>
    route.fulfill({
      json: {
        items: [
          row(1, "Zep AI", "approve", "Approve the email", { email_waiting: true }),
          row(2, "Hatchet", "linkedin", "Send the LinkedIn message", { linkedin_ready: true, linkedin_to: "Alex" }),
          row(3, "Corvera", "skip", "Skip (your plan)", { your_plan: "Skip until 2027-03-01: call back in March" }),
        ],
        counts: { "Approve the email": 1, "Send the LinkedIn message": 1, "Skip (your plan)": 1 },
      },
    }),
  );
  await signIn(page);
  await page.goto("/triage");
  await expect(page.getByRole("heading", { name: "Hot leads: what to do" })).toBeVisible();
  const rows = page.getByTestId("triage-row");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toContainText("Approve the email");
  await expect(rows.nth(0)).toContainText("Email waiting");
  await expect(rows.nth(2)).toContainText("call back in March");
  await expect(rows.nth(0).getByRole("link", { name: "Open" })).toHaveAttribute("href", /\/review\?message=m-1/);

  await page.getByRole("button", { name: /Send the LinkedIn message/ }).click();
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Hatchet");
  await page.getByRole("button", { name: /^All/ }).click();
  await expect(rows).toHaveCount(3);
});
