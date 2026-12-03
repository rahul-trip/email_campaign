import { expect, test, signIn, STAFF } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

test("staff switch a customer's country rules off, and the customer sees it without an alarm", async ({ browser }) => {
  const staff = await (await browser.newContext()).newPage();
  const customer = await (await browser.newContext()).newPage();
  await staff.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await customer.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await signIn(staff, STAFF, false);
  await expect(staff.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  const rows = await (await staff.request.get("/api/admin/customers")).json();
  const id = rows.find((r: { name: string }) => r.name === "default").id;
  try {
    await staff.goto("/admin/settings");
    await expect(staff.getByRole("checkbox", { name: "Apply country rules" })).not.toBeChecked(); // off for everyone by default

    await staff.goto(`/admin/customers/${id}`);
    await staff.getByRole("button", { name: "More actions" }).click();
    await staff.getByRole("menuitem", { name: "Country rules" }).click();
    await staff.getByRole("combobox", { name: "Country rules for this customer" }).selectOption("off");
    await staff.getByRole("dialog").getByRole("button", { name: "Save" }).click();
    await expect(staff.getByText("Country rules off")).toBeVisible();

    await signIn(customer);
    await customer.goto("/compliance");
    await expect(customer.getByText("Country rules are not used")).toBeVisible();
    await expect(customer.getByRole("button", { name: /Switch country rules/ })).toHaveCount(0);
    await expect(customer.getByText(/Country rules are switched off/)).toHaveCount(0);
  } finally {
    await staff.request.put(`/api/admin/customers/${id}/country-rules`, { data: { choice: "on" }, headers: WRITE });
  }
});
