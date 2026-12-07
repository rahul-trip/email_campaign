/**
 * TEST-GAPS 7 and 12: skipping the country rule needs a reason and sends exactly what was chosen;
 * stopping the engine asks first, the banner says so everywhere, and starting it again works.
 * Real server.
 */
import { addTarget, expect, leadOf, runEngine, signIn, test, track, unique, writes } from "./helpers";

test("skipping the country rule on a record needs a reason, and sends the step and the reason", { tag: ["@holds"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("skip-why"), "IN");
  await runEngine(api);
  expect((await leadOf(api, id)).company.status).toBe("held");

  await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
  const card = page.getByRole("region", { name: "Country rule" });
  await card.getByRole("button", { name: /^Skip the country rule for this/ }).click();
  const form = card.getByRole("form", { name: "Skip the country rule" });
  const skip = form.getByRole("button", { name: "Skip the rule" });
  await expect(skip).toBeDisabled();
  await form.evaluate((f: HTMLFormElement) => f.requestSubmit());
  await form.getByRole("textbox", { name: "Why (required)" }).fill("   ");
  await expect(skip).toBeDisabled();
  await form.evaluate((f: HTMLFormElement) => f.requestSubmit());
  expect(await writes(page)).toEqual([]);

  // Cancel closes it and sends nothing.
  await form.getByRole("button", { name: "Cancel" }).click();
  await expect(form).toBeHidden();
  expect(await writes(page)).toEqual([]);

  await card.getByRole("button", { name: /^Skip the country rule for this/ }).click();
  const from = await form.getByRole("combobox", { name: "From step" }).inputValue();
  await form.getByRole("textbox", { name: "Why (required)" }).fill("  They wrote to us first  ");
  const sent = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/policy-skip`));
  await skip.click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ from_stage: from, reason: "They wrote to us first" });
  expect(await writes(page)).toEqual([`POST /api/companies/${id}/policy-skip`]);
  await expect(card.getByText("Why: They wrote to us first")).toBeVisible();
  expect((await leadOf(api, id)).company.policy_skip_from).toBe(from);
});

test("stopping the engine asks first, shows the banner, and the banner starts it again", { tag: ["@engine", "@today"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  try {
    await page.goto("/w/default/runs", { waitUntil: "networkidle" });
    const stop = page.getByRole("main").getByRole("button", { name: "Stop the engine" });
    const dialog = page.getByRole("dialog", { name: "Stop the engine?" });
    await stop.click();
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toBeHidden();
    expect(await writes(page)).toEqual([]);

    await stop.click();
    const stopped = page.waitForResponse((r) => r.url().endsWith("/api/engine/stop"));
    await dialog.getByRole("button", { name: "Stop the engine" }).click();
    expect((await stopped).ok()).toBe(true);
    await expect(page.getByRole("main").getByRole("button", { name: "Start the engine" })).toBeVisible();

    await page.goto("/w/default/", { waitUntil: "networkidle" });
    await expect(page.getByText("The engine is stopped. Nothing new is found or written.")).toBeVisible();
    const started = page.waitForResponse((r) => r.url().endsWith("/api/engine/start"));
    await page.getByRole("button", { name: "Start the engine" }).first().click();
    expect((await started).ok()).toBe(true);
    await expect(page.getByText("The engine is stopped. Nothing new is found or written.")).toBeHidden();
    expect(await writes(page)).toEqual(["POST /api/engine/start"]); // this page only: the stop was on Searches
  } finally {
    // Whatever happened above, the other specs need the engine running.
    await api.write("/api/engine/start");
  }
});
