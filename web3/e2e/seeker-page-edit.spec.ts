import type { Page } from "@playwright/test";
import { expect, test } from "./helpers";
import { inWorkspace, seekerWithNotes } from "./seeker-helpers";

// A person edits the proof page of one company on the page itself, with the result beside it. Only
// text, roles and status codes are asserted; the page's looks are not.
const NEW_TEXT = "Moved nightly forecasts to a queue of workers and ended the five hour wait";
const ACHIEVEMENT = "Cut a nightly forecast job from five hours to forty minutes";

test.use({ actionTimeout: 10_000 });

const editor = (page: Page) => page.getByRole("dialog", { name: /^Edit your page for/ });
const preview = (page: Page) => editor(page).getByRole("group", { name: "Preview" });
const work = (page: Page, n: number) => editor(page).getByRole("region", { name: `Work ${n}` });

async function openEditor(page: Page) {
  await page.getByRole("button", { name: "Edit this page" }).first().click();
  await expect(editor(page)).toBeVisible();
}

test("a person edits a piece of work, adds one from their achievements, removes and undoes, fixes a bad link and saves", async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const { seeker } = await seekerWithNotes(page, "edit");
  await page.goto(inWorkspace(seeker, "/review"));
  await openEditor(page);
  const save = editor(page).getByRole("button", { name: "Save", exact: true });
  await expect(save).toBeDisabled(); // nothing changed yet

  // Edit a piece of work: the preview beside it follows, and Save wakes up.
  await editor(page).getByRole("button", { name: "Edit Work 1" }).click();
  await work(page, 1).getByLabel("What you did").fill(NEW_TEXT);
  await expect(preview(page)).toContainText(NEW_TEXT);
  await expect(save).toBeEnabled();
  await expect(work(page, 1)).toContainText("Yours");

  // Add one from the achievements in the profile.
  await editor(page).getByRole("button", { name: "Add a piece of work" }).click();
  await page.getByRole("region", { name: "Add a piece of work" }).getByRole("button", { name: new RegExp(ACHIEVEMENT) }).click();
  await expect(work(page, 2)).toBeVisible();
  await expect(preview(page)).toContainText(ACHIEVEMENT);

  // Remove it, then Undo puts it back.
  await work(page, 2).getByRole("button", { name: /^Remove/ }).first().click();
  await expect(editor(page).getByRole("status")).toContainText("Work 2 removed.");
  await expect(preview(page)).not.toContainText(ACHIEVEMENT);
  await editor(page).getByRole("button", { name: "Undo" }).click();
  await expect(editor(page).getByRole("status")).toContainText("Put back.");
  await expect(preview(page)).toContainText(ACHIEVEMENT);

  // A link that is not public is refused by the server and marked beside its own field.
  await editor(page).getByRole("button", { name: "Edit Work 1" }).click();
  const link = work(page, 1).getByLabel("Link to it (optional)");
  await link.fill("http://localhost/x");
  await save.click();
  await expect(link).toHaveAttribute("aria-invalid", "true");
  await expect(editor(page).getByText("Not saved. Fix the marked field.")).toBeVisible();
  await expect(editor(page)).toBeVisible();

  // Fixed, it saves and closes; the page is marked Yours when opened again.
  await link.fill("https://github.com/octocat/grid");
  await save.click();
  await expect(editor(page)).toBeHidden();
  await openEditor(page);
  await expect(preview(page)).toContainText(NEW_TEXT);
  await editor(page).getByRole("button", { name: "Edit Work 1" }).click();
  await expect(work(page, 1)).toContainText("Yours");
  await expect(editor(page).getByRole("button", { name: /Start again from the engine/ })).toBeVisible();
});

test("a live page changes when saved, can start again from the engine's version, and Escape with changes asks first", async ({ page, browser }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  const { seeker, websites } = await seekerWithNotes(page, "live");
  await page.goto(inWorkspace(seeker, "/review"));
  await page.getByRole("button", { name: /^Approve/ }).first().click();
  await expect(page.getByText("No note waits for you")).toBeVisible();
  const company = (await (await page.request.get("/api/companies?limit=1", { headers: seeker.headers })).json()).items[0].id;
  const address: string = (await (await page.request.get(`/api/companies/${company}/proof-page`, { headers: seeker.headers })).json()).address;
  const url = `${page.url().split("/w/")[0]}${new URL(address).pathname}`;
  const outside = (await browser.newContext()).request;
  const original = await (await outside.get(url)).text();
  expect(original).not.toContain(NEW_TEXT);

  await page.goto(inWorkspace(seeker, `/leads/${company}`));
  await expect(page.getByText(websites[0]).first()).toBeVisible();
  await openEditor(page);
  await expect(editor(page)).toContainText("Changes go live when you save.");
  await editor(page).getByRole("button", { name: "Edit Work 1" }).click();
  await work(page, 1).getByLabel("What you did").fill(NEW_TEXT);
  await editor(page).getByRole("button", { name: "Save", exact: true }).click();
  await expect(editor(page)).toBeHidden();
  // The public page changed at once.
  expect(await (await outside.get(url)).text()).toContain(NEW_TEXT);

  // Start again from the engine's version: asked first, then the public page is the engine's again.
  await openEditor(page);
  await editor(page).getByRole("button", { name: /Start again from the engine/ }).click();
  const ask = page.getByRole("dialog", { name: "Start again?" });
  await expect(ask).toContainText("The public page changes at once.");
  await ask.getByRole("button", { name: "Keep my version" }).click();
  await expect(ask).toBeHidden();
  expect(await (await outside.get(url)).text()).toContain(NEW_TEXT); // nothing happened
  await editor(page).getByRole("button", { name: /Start again from the engine/ }).click();
  await ask.getByRole("button", { name: /Use the engine.s version/ }).click();
  await expect(editor(page).getByRole("status")).toContainText(/The engine.s version is back\./);
  await expect(preview(page)).not.toContainText(NEW_TEXT);
  expect(await (await outside.get(url)).text()).not.toContain(NEW_TEXT);

  // Escape with changes asks; Keep editing stays, Discard changes leaves.
  await editor(page).getByRole("button", { name: "Edit Work 1" }).click();
  await work(page, 1).getByLabel("What you did").fill("A change that is not saved");
  await page.keyboard.press("Escape");
  const leave = page.getByRole("dialog", { name: "Leave without saving?" });
  await expect(leave).toBeVisible();
  await leave.getByRole("button", { name: "Keep editing" }).click();
  await expect(leave).toBeHidden();
  await expect(editor(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(leave).toBeVisible();
  await leave.getByRole("button", { name: "Discard changes" }).click();
  await expect(editor(page)).toBeHidden();
  expect(await (await outside.get(url)).text()).not.toContain("A change that is not saved");
});
