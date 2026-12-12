/**
 * TEST-GAPS 11: the admin console as staff. Deleting a customer needs their name typed; a grant
 * sends what was chosen. Each test makes its own customer, so the default workspace is untouched.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, signInStaff, test, track, writes, type Schemas } from "./helpers";

async function newCustomer(page: Page, stem: string) {
  const api = await signIn(page);
  const name = `${stem} ${Date.now().toString(36)}`;
  const made = await api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name, kind: "seller" });
  await track(page);
  await signInStaff(page);
  return { id: made.id, name };
}

test("deleting a customer needs their name typed, and Cancel sends nothing", { tag: ["@admin"] }, async ({ page }) => {
  const { id, name } = await newCustomer(page, "Delete Check");
  await page.goto(`/admin/customers/${id}`, { waitUntil: "networkidle" });
  const dialog = page.getByRole("dialog", { name: `Delete ${name}?` });
  const confirm = dialog.getByRole("button", { name: "Delete in 30 days" });
  const typed = dialog.getByRole("textbox", { name: `Type “${name}” to confirm` });

  await page.getByRole("button", { name: "Delete the customer" }).click();
  await expect(confirm).toBeDisabled();
  for (const wrong of [name.slice(0, -1), name.toUpperCase(), `${name}x`]) {
    await typed.fill(wrong);
    await expect(confirm).toBeDisabled();
  }
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);

  await page.getByRole("button", { name: "Delete the customer" }).click();
  await expect(typed).toHaveValue("");
  await typed.fill(name);
  const path = `/api/admin/customers/${id}/delete`;
  const sent = page.waitForResponse((r) => r.url().endsWith(path));
  await confirm.click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ confirm: name, now: false, note: "" });
  expect(await writes(page)).toEqual([`POST ${path}`]);
  await expect(page.getByRole("button", { name: "Delete the customer" })).toHaveCount(0);
});

test("granting AI credits sends the amount and expiry chosen, once", { tag: ["@admin", "@credits"] }, async ({ page }) => {
  const { id, name } = await newCustomer(page, "Grant Check");
  await page.goto(`/admin/customers/${id}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Grant AI credits" }).click();
  const dialog = page.getByRole("dialog", { name: `Grant AI credits · ${name}` });
  await dialog.getByRole("spinbutton", { name: "AI credits" }).fill("0");
  await expect(dialog.getByRole("button", { name: /^Grant / })).toBeDisabled();
  await dialog.getByRole("spinbutton", { name: "AI credits" }).fill("750");
  await dialog.getByRole("radio", { name: "Never" }).click();
  await dialog.getByRole("textbox", { name: "Note" }).fill("Alpha thank-you");
  const path = `/api/admin/customers/${id}/grants`;
  const sent = page.waitForResponse((r) => r.url().endsWith(path));
  await dialog.getByRole("button", { name: /^Grant / }).click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toMatchObject({ amount: 750, expires_at: null, note: "Alpha thank-you" });
  await expect(dialog.getByText(/^Granted /)).toBeVisible();
  expect(await writes(page)).toEqual([`POST ${path}`]);
});

test("the notice board card on the admin home counts people and platform notices apart", { tag: ["@admin", "@board"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Notice board" })).toBeVisible();
  await expect(page.getByText(/^\d+ (person|people) waiting$/)).toBeVisible();
  await expect(page.getByText(/^\d+ platform notices?$/)).toBeVisible();
});

test("the overview's workspaces table narrows by search and by a chip with its count", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin", { waitUntil: "networkidle" });
  const table = page.getByRole("region", { name: "Workspaces" });
  const rows = table.locator("tbody tr");
  const before = await rows.count();
  expect(before).toBeGreaterThan(0);
  await page.keyboard.press("/");
  await expect(table.getByRole("searchbox", { name: "Search workspaces" })).toBeFocused();
  await page.keyboard.type("zzz-no-such-workspace");
  await expect(table.getByText("No workspace matches")).toBeVisible();
  await table.getByRole("button", { name: "Clear filters" }).first().click();
  await expect(rows).toHaveCount(before);
  const chip = table.getByRole("group", { name: "Show only" }).getByRole("button").first();
  const count = Number((await chip.innerText()).match(/(\d+)\s*$/)?.[1]);
  await chip.click();
  await expect(rows).toHaveCount(count);
});

test("AI models: a suggested model and a mismatch warning appear for the faster slots", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  const entry = (code: string, o: Record<string, unknown>) => ({ code, label: code.toUpperCase(), provider: "openai_compatible", model: `m/${code}`, base_url: "https://x.example/v1", temperature: 0.5, max_tokens: 6000, reasoning_effort: "", input_usd: 30, output_usd: 110, key: "", ...o });
  await page.route("**/api/admin/vendors", async (route) => {
    const real = await (await route.fetch()).json();
    await route.fulfill({
      json: {
        ...real,
        default_model: "big",
        writer_model: "",
        extract_model: "",
        draft_model: "",
        screening_model: "slow",
        planning_model: "",
        brief_model: "",
        models: [entry("big", {}), entry("quick", { input_usd: 1, output_usd: 2, reasoning_effort: "low", max_tokens: 3000 }), entry("slow", { input_usd: 2, output_usd: 3, reasoning_effort: "high", max_tokens: 800 })],
      },
    });
  });
  await page.goto("/admin/models", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Faster models for simple steps" })).toBeVisible();
  const planning = page.locator('[data-slot="planning"]');
  await expect(planning.getByText("Suggested", { exact: true })).toBeVisible();
  await expect(planning).toContainText("QUICK");
  const screening = page.locator('[data-slot="screening"]');
  await expect(screening).toContainText("slower and dearer");
  await expect(screening).toContainText("800 tokens");
  await expect(page.locator('[data-chips="slow"]')).toContainText("used for: Screening model");
  // The profile draft and the brief are onboarding steps: a strong model, no small suggestion.
  await expect(page.getByRole("heading", { name: "Onboarding: profile and brief" })).toBeVisible();
  for (const slot of ["draft", "brief"]) {
    await expect(page.locator(`[data-slot="${slot}"]`)).toContainText("leave unset");
    await expect(page.locator(`[data-slot="${slot}"]`).getByText("Suggested", { exact: true })).toHaveCount(0);
  }
});

test("AI models: Copy opens a filled form and saves a new model that reuses the original's key", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  const big = { code: "big", label: "BIG", provider: "openai_compatible", model: "m/big", base_url: "https://x.example/v1", temperature: 0.5, max_tokens: 6000, reasoning_effort: "", input_usd: 30, output_usd: 110, key: "••••9876" };
  await page.route("**/api/admin/vendors", async (route) => route.fulfill({ json: { ...(await (await route.fetch()).json()), models: [big] } }));
  let sent: Record<string, unknown> | null = null;
  await page.route("**/api/admin/models/big-copy", async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ json: { ...(await (await page.request.get("/api/admin/vendors")).json()), models: [big] } });
  });
  await page.goto("/admin/models", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Copy", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Copy BIG" });
  await expect(dialog.getByRole("textbox", { name: "Code" })).toHaveValue("big-copy");
  await expect(dialog).toContainText("Uses the saved key of BIG (••••9876)");
  await dialog.getByRole("textbox", { name: "Model name at the provider" }).fill("m/big-2");
  await dialog.getByRole("button", { name: "Save model" }).click();
  await expect.poll(() => sent).not.toBeNull();
  expect(sent).toMatchObject({ model: "m/big-2", base_url: "https://x.example/v1", api_key: null, key_from: "big", label: "BIG (copy)" });

  // Another address: the original's key is not offered.
  sent = null;
  await page.getByRole("button", { name: "Copy", exact: true }).click();
  await dialog.getByRole("textbox", { name: /Base URL/ }).fill("https://elsewhere.example/v1");
  await expect(dialog).toContainText("the original's key is not sent there");
});

test("customers: grouped by access, searched as you type, narrowed by quick filters with counts", { tag: ["@admin"] }, async ({ page }) => {
  const { id, name } = await newCustomer(page, "List Check");
  await page.goto("/admin/customers", { waitUntil: "networkidle" });
  const open = page.getByRole("rowgroup", { name: "Open" });
  await expect(open.getByRole("link", { name })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /customers$/ })).toBeVisible();

  await page.keyboard.press("/");
  await expect(page.getByRole("searchbox", { name: "Search" })).toBeFocused();
  await page.keyboard.type(name);
  await expect(page.getByRole("link", { name })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /^1 of \d+$/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/admin/customers/${id}`));

  await page.goto("/admin/customers?show=quiet", { waitUntil: "networkidle" });
  const quiet = page.getByRole("button", { name: /^Quiet 14\+ days/ });
  await expect(quiet).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("link", { name })).toBeVisible(); // a new customer has never been active
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(quiet).toHaveAttribute("aria-pressed", "false");
  await expect(page).not.toHaveURL(/show=/);
});

test("users: grouped with staff apart, searched as you type, narrowed by quick filters", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin/users", { waitUntil: "networkidle" });
  await expect(page.getByRole("rowgroup", { name: "Platform staff" }).getByText("staff@e2e.example")).toBeVisible();
  await page.keyboard.press("/");
  await expect(page.getByRole("searchbox", { name: "Search users" })).toBeFocused();
  await page.keyboard.type("operator@e2e.example");
  await expect(page.getByRole("status").filter({ hasText: /^1 of \d+$/ })).toBeVisible();
  await page.getByRole("button", { name: "Clear all" }).click();
  const staff = page.getByRole("group", { name: "Show only" }).getByRole("button", { name: /^Platform staff/ });
  await staff.click();
  await expect(staff).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(/show=staff/);
  await expect(page.getByRole("rowgroup", { name: "Active" })).toHaveCount(0);
});
