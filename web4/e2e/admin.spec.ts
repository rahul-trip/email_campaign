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
  await page.goto(`/admin/customers/${id}?tab=access`, { waitUntil: "networkidle" });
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

test("the notice board on the admin home says when nothing needs attention", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Notice board" })).toBeVisible();
  await expect(page.getByText("Nothing needs attention.")).toBeVisible();
});

test("AI models: a suggested model and a mismatch warning appear for the faster slots", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  const entry = (code: string, o: Record<string, unknown>) => ({ code, label: code.toUpperCase(), provider: "openai_compatible", model: `m/${code}`, base_url: "https://x.example/v1", temperature: 0.5, max_tokens: 6000, reasoning_effort: "", input_credits: 30, output_credits: 110, key: "", ...o });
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
        models: [entry("big", {}), entry("quick", { input_credits: 1, output_credits: 2, reasoning_effort: "low", max_tokens: 3000 }), entry("slow", { input_credits: 2, output_credits: 3, reasoning_effort: "high", max_tokens: 800 })],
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
});
