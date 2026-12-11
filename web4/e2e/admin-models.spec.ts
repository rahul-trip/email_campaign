/**
 * Admin → AI models as staff: add a model and edit every setting, with a stand-in key.
 */
import { expect, signInStaff, test } from "./helpers";

const KEY = "a stand-in, not a key";

test("staff add an Anthropic model and edit every setting", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin/models", { waitUntil: "networkidle" });
  const code = `claude-${Date.now().toString(36)}`;

  await page.getByRole("button", { name: "Add a model", exact: true }).first().click();
  const add = page.getByRole("dialog");
  await add.getByLabel("Name shown here").fill("Claude stand-in");
  await add.getByLabel("Code").fill(code);
  await add.getByLabel("Provider type").selectOption("anthropic");
  await add.getByLabel("Model name at the provider").fill("claude-stand-in");
  await add.getByLabel("API key").fill(KEY);
  await add.getByRole("button", { name: "Save model" }).click();
  await expect(add).toBeHidden();
  const row = page.getByRole("row").filter({ hasText: "Claude stand-in" });
  await expect(row).toBeVisible();

  await row.getByRole("button", { name: "Edit" }).click();
  const edit = page.getByRole("dialog");
  await edit.getByLabel("Provider type").selectOption("openai");
  await edit.getByLabel("Model name at the provider").fill("stand-in-2");
  await edit.getByLabel(/Base URL/).fill("https://proxy.example/v1");
  await edit.getByLabel("Temperature").fill("0.3");
  await edit.getByLabel("Max tokens").fill("8000");
  await edit.getByLabel("Reasoning effort").selectOption("high");
  await edit.getByLabel("Price per million input tokens (USD)").fill("5");
  await edit.getByLabel("Price per million output tokens (USD)").fill("15");
  await edit.getByLabel("API key").fill(`${KEY} again`);
  await edit.getByRole("button", { name: "Save model" }).click();
  await expect(edit).toBeHidden();
  await expect(row).toContainText("stand-in-2");
  await expect(row).toContainText("temperature 0.3");
  await expect(row).toContainText("reasoning high");
  await expect(row).toContainText("$5 in · $15 out");
  await expect(row).toContainText("https://proxy.example/v1");
  await expect(row).not.toContainText(KEY);

  await row.getByRole("button", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(row).toBeHidden();
});

test("a setting the provider refuses is named next to its field", { tag: ["@admin"] }, async ({ page }) => {
  await signInStaff(page);
  await page.goto("/admin/models", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Add a model", exact: true }).first().click();
  const add = page.getByRole("dialog");
  await add.getByLabel("Name shown here").fill("No temperature stand-in");
  await add.getByLabel("Code").fill(`notemp-${Date.now().toString(36)}`);
  await add.getByLabel("Provider type").selectOption("anthropic");
  await expect(add.getByLabel("Reasoning effort")).toHaveCount(0);
  await add.getByLabel("Model name at the provider").fill("claude-no-temperature");
  await add.getByLabel("API key").fill(KEY);
  await add.getByLabel("Temperature").fill("0.7");
  await add.getByRole("button", { name: "Save model" }).click();
  await expect(add.getByRole("alert")).toContainText("leave Temperature empty");
  await add.getByLabel("Temperature").fill("");
  await add.getByRole("button", { name: "Save model" }).click();
  await expect(add).toBeHidden();
  await expect(page.getByRole("row").filter({ hasText: "No temperature stand-in" })).toContainText("no temperature");
});
