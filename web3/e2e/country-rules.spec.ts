import type { Browser, Page } from "@playwright/test";
import { addTarget, expect, signIn, STAFF, test, unique } from "./helpers";

// Outbound's country rules: the console's page, one customer's dialog, and what the customer sees. The server is shared
// with every other test, so each test starts and ends with none of Outbound's rules and nothing mandatory.
const WRITE = { "X-Requested-With": "outbound" };

async function staffPage(browser: Browser): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.addInitScript(() => localStorage.setItem("outbound.tour", "done"));
  await signIn(page, STAFF, false);
  await expect(page.getByRole("heading", { name: "Choose a workspace" })).toBeVisible();
  return page;
}

const customerId = async (staff: Page): Promise<string> => {
  const rows: { id: string; slug: string }[] = await (await staff.request.get("/api/admin/customers")).json();
  return rows.find((row) => row.slug === "default")!.id;
};

async function setForced(staff: Page, forced: boolean) {
  const { version } = await (await staff.request.get("/api/admin/country-rules")).json();
  expect((await staff.request.put("/api/admin/country-rules/forced", { data: { forced, version }, headers: WRITE })).ok()).toBeTruthy();
}

async function clear(staff: Page) {
  const platform = await (await staff.request.get("/api/admin/country-rules")).json();
  for (const rule of platform.rules) await staff.request.delete(`/api/admin/country-rules/${rule.country_code}`, { headers: WRITE });
  if (platform.forced) await setForced(staff, false);
  const one = `/api/admin/customers/${await customerId(staff)}/country-rules`;
  const own = await (await staff.request.get(one)).json();
  for (const rule of own.override) await staff.request.delete(`${one}/${rule.country_code}`, { headers: WRITE });
  if (own.forced != null) await staff.request.put(`${one}/forced`, { data: { forced: null }, headers: WRITE });
}

let staff: Page;
test.beforeEach(async ({ browser }) => {
  staff = await staffPage(browser);
  await clear(staff);
});
test.afterEach(async () => {
  await clear(staff);
  await staff.context().close();
});

test("staff add, edit and remove a rule for every customer", async () => {
  await staff.goto("/admin");
  await staff.getByRole("navigation", { name: "Admin", exact: true }).getByRole("link", { name: "Country rules" }).click();
  await expect(staff.getByText("No rules yet")).toBeVisible();

  await staff.getByRole("button", { name: "Add country" }).click();
  const dialog = staff.getByRole("dialog");
  await dialog.getByLabel("Country", { exact: false }).first().fill("ZZ");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog.getByRole("alert")).toBeVisible(); // ZZ is refused in a sentence
  await dialog.getByLabel("Country", { exact: false }).first().fill("fr");
  await dialog.getByRole("combobox", { name: "Rule" }).selectOption("consent_required");
  await dialog.getByLabel("Incorporated companies only").check();
  await dialog.getByLabel("A referral").check();
  await dialog.getByLabel("Reviewed by").fill("Counsel");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog).toHaveCount(0);
  const row = staff.getByRole("row").filter({ hasText: "FR" });
  await expect(row).toContainText("Consent required · incorporated companies only · only addresses: A referral");
  await expect(row).toContainText("Counsel");

  await staff.getByRole("button", { name: "Edit FR" }).click();
  await staff.getByRole("dialog").getByRole("combobox", { name: "Rule" }).selectOption("block");
  await staff.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(row).toContainText("Block");

  await staff.getByRole("button", { name: "Check every customer" }).click();
  await expect(staff.getByText(/No lead would be held|customers? affected/)).toBeVisible();

  await staff.getByRole("button", { name: "Remove FR" }).click();
  await staff.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(staff.getByText("No rules yet")).toBeVisible();
});

test("making the rules mandatory shows the effect first, refuses an old version, and locks the customer's switch", async ({ page }) => {
  await staff.goto("/admin/country-rules");
  await staff.getByRole("button", { name: "Make them mandatory for every customer…" }).click();
  const dialog = staff.getByRole("dialog");
  await expect(dialog.getByText(/No lead would be held|customers? affected/)).toBeVisible();

  await setForced(staff, false); // someone else saves meanwhile
  await dialog.getByRole("button", { name: "Make them mandatory" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Reload and try again");
  await dialog.getByRole("button", { name: "Reload" }).click();
  await expect(dialog).toHaveCount(0);
  await staff.reload();
  await staff.getByRole("button", { name: "Make them mandatory for every customer…" }).click();
  await staff.getByRole("dialog").getByRole("button", { name: "Make them mandatory" }).click();
  await expect(staff.getByRole("heading", { name: "Country rules are mandatory for every customer" })).toBeVisible();

  await signIn(page);
  await page.goto("/compliance");
  await expect(page.getByRole("button", { name: "Switch country rules off…" })).toBeDisabled();
  await expect(page.locator("#rules-forced")).not.toBeEmpty();
});

test("staff set a stricter rule for one customer, who sees it as set by Outbound", async ({ page }) => {
  await signIn(page);
  await addTarget(page, { website: unique("rules"), country: "US" });
  await staff.goto(`/admin/customers/${await customerId(staff)}`);
  await staff.getByRole("button", { name: "More actions" }).click();
  await staff.getByRole("menuitem", { name: "Country rules" }).click();
  const dialog = staff.getByRole("dialog");
  const us = dialog.getByRole("listitem", { name: "US" });
  await expect(us).toContainText("from the customer's own rule");

  await us.getByRole("button", { name: "Set a rule for this customer" }).click();
  await dialog.getByRole("combobox", { name: "Rule" }).selectOption("consent_required");
  await dialog.getByLabel("Incorporated companies only").check();
  await dialog.getByLabel("Published by them").check();
  await dialog.getByRole("button", { name: "Save the rule" }).click();
  await expect(us).toContainText("from Outbound's rule for this customer");
  await expect(dialog.getByText("What it does to their leads")).toBeVisible(); // the new US lead is stopped

  await dialog.getByLabel("Mandatory for this customer").selectOption("yes");
  await expect(dialog.getByText("What it does to their leads")).toHaveCount(2);
  await dialog.getByRole("button", { name: "Save", exact: true }).click();
  await expect(dialog.getByRole("button", { name: "Save", exact: true })).toHaveCount(0);
  await expect(dialog.getByLabel("Mandatory for this customer")).toHaveValue("yes");
  await dialog.getByRole("button", { name: "Release leads this no longer holds" }).click();
  await expect(dialog.getByRole("status").filter({ hasText: "went on" })).toBeVisible();

  // The customer: the rule says who set it, and what is looser cannot be chosen.
  await staff.request.put("/api/admin/country-rules/BE", { data: { rule: "block" }, headers: WRITE });
  await page.goto("/compliance");
  await expect(page.getByRole("button", { name: "Switch country rules off…" })).toBeDisabled();
  const row = page.getByRole("row", { name: "US" });
  await expect(row).toContainText("Set by Outbound");
  const rule = page.getByLabel("Rule for US");
  await expect(rule).toHaveValue("consent_required");
  await expect(rule.locator("option[value=allow]")).toBeDisabled();
  await expect(rule.locator("option[value=block]")).toBeEnabled();
  await expect(row.getByLabel("Incorporated companies only")).toBeDisabled();
  await expect(row.getByLabel("A referral")).toBeDisabled();
  await expect(row.getByLabel("Published by them")).toBeEnabled();
  await expect(row.getByRole("button", { name: "Save" })).toBeDisabled(); // showing Outbound's choice is not a change of theirs
  await expect(page.getByRole("row", { name: "BE" })).toContainText("Set by Outbound"); // they have no rule of their own there

  await us.getByRole("button", { name: "Remove it" }).click();
  await us.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(us).toContainText("from the customer's own rule");
});

test("the country rules fit a phone", async ({ page }) => {
  await staff.request.put("/api/admin/country-rules/NL", { data: { rule: "block", footer_template: "A long footer ".repeat(20) }, headers: WRITE });
  await staff.setViewportSize({ width: 390, height: 844 });
  await page.setViewportSize({ width: 390, height: 844 });
  const over = (p: Page) => p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  await staff.goto("/admin/country-rules");
  await expect(staff.getByRole("button", { name: "Edit NL" })).toBeVisible();
  expect(await over(staff)).toBeLessThanOrEqual(1);
  await staff.goto(`/admin/customers/${await customerId(staff)}`);
  await staff.getByRole("button", { name: "More actions" }).click();
  await staff.getByRole("menuitem", { name: "Country rules" }).click();
  await expect(staff.getByRole("listitem", { name: "NL" })).toBeVisible();
  expect(await over(staff)).toBeLessThanOrEqual(1);
  await signIn(page);
  await page.goto("/compliance");
  await expect(page.getByText("Set by Outbound").first()).toBeVisible();
  expect(await over(page)).toBeLessThanOrEqual(1);
});
