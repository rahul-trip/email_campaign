import { emailedToken, expect, test, signIn, addTarget, unique, STAFF } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

test("a customer out of AI credits waits, the admin grants credits in the console, and the lead is added", async ({ browser }) => {
  // The customer is made for this test, not the shared "default" workspace: zeroing that one's credits would make every
  // other spec's leads wait while this one runs (and the grant would count their leads too).
  const staff = await (await browser.newContext()).newPage();
  const customer = await (await browser.newContext()).newPage();
  await staff.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await customer.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await signIn(staff, STAFF, false);
  await expect(staff.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  const suffix = Date.now().toString(36);
  const email = `owner-${suffix}@credits.example`;
  const made = await staff.request.post("/api/admin/customers", { data: { name: `Credits ${suffix} Ltd`, admin_email: email }, headers: WRITE });
  expect(made.status()).toBe(201);
  const { workspace_id: id } = await made.json();
  // A new customer is on the Free plan; its month's AI credits are all used.
  const none = await staff.request.put(`/api/admin/customers/${id}/overrides`, { data: { key: "monthly_credits", value: 0 }, headers: WRITE });
  expect(none.ok()).toBeTruthy();

  await customer.goto(`/invite/${await emailedToken(staff, "invite", email)}`);
  await customer.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await customer.getByText("I accept the Terms of Service").click();
  await customer.getByRole("button", { name: "Create my account" }).click();
  await expect(customer).toHaveURL(/\/w\/[^/]+\/onboarding$/);
  const slug = new URL(customer.url()).pathname.split("/")[2];
  // The workspace needs its campaign before any page but Settings opens.
  const [first] = await (await customer.request.get("/api/settings/campaigns")).json();
  const filled = await customer.request.patch(`/api/settings/campaigns/${first.id}`, { data: { target_titles: ["COO"], icp_description: "Energy traders." }, headers: WRITE });
  expect(filled.ok()).toBeTruthy();
  await addTarget(customer, { website: unique("waits"), country: "UK" });
  await customer.goto(`/w/${slug}/targets`);
  await expect(customer.getByText(/waiting for AI credits/).first()).toBeVisible();

  // The admin grants AI credits from the console, setting waiting work going.
  await staff.goto(`/admin/customers/${id}`);
  await staff.getByRole("button", { name: "Grant AI credits" }).click();
  await staff.getByRole("dialog").getByRole("spinbutton", { name: "AI credits" }).fill("100");
  await staff.getByRole("button", { name: /^Grant 100 credits/ }).click();
  await expect(staff.getByText(/1 waiting added as leads/)).toBeVisible();

  await customer.reload();
  await expect(customer.getByText(/waiting for AI credits/)).toHaveCount(0);
});

test("a superadmin opens a customer's workspace and can look but not change anything", async ({ page }) => {
  await signIn(page, STAFF, false);
  await expect(page.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  const rows = await (await page.request.get("/api/admin/customers")).json();
  const id = rows.find((r: { name: string }) => r.name === "default").id;
  await page.getByRole("link", { name: /default/ }).click();
  await expect(page.getByText(/Superadmin view of .*read-only/)).toBeVisible();
  const refused = await page.request.post("/api/targets", { data: { website: unique("nope"), country: "UK" }, headers: { ...WRITE, "X-Workspace-Id": id } });
  expect(refused.status()).toBe(403);
});

test("anyone can ask to be removed from the lead directory and confirm from the emailed link", async ({ page }) => {
  const address = `${unique("person")}`.replace(".com", "") + "@removal.example";
  await page.goto("/remove-my-data");
  await page.getByLabel("Your work email").fill(address);
  await page.getByRole("button", { name: "Email me a link" }).click();
  await expect(page.getByText("Check your email")).toBeVisible();
  const token = await emailedToken(page, "remove", address);
  await page.goto(`/remove-my-data?token=${token}`);
  await page.getByRole("button", { name: "Remove my details" }).click();
  await expect(page.getByText(/removed from the directory/)).toBeVisible();
});
