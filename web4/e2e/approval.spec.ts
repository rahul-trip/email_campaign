/** Safety 1: only what a person approves, with their words, ever becomes a draft. Real server. */
import { expect, leadOf, makeDrafts, runEngine, signIn, test, track, unique, writes, type Schemas } from "./helpers";

test("approving one edited draft approves that one alone; the other is never drafted", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [chosen, other] = await makeDrafts(api, [unique("approve-me"), unique("leave-me")]);

  await page.goto(`/w/default/review?message=${chosen!.message.id}`);
  const editor = page.getByRole("textbox", { name: "Message" });
  await expect(editor).toBeVisible();
  const words = `${await editor.inputValue()}\n\nP.S. Happy to share the method first.`;
  await editor.fill(words);

  const sent = page.waitForResponse((r) => r.url().endsWith(`/api/review/${chosen!.message.id}/approve`));
  await page.getByRole("button", { name: /^Approve & save draft to/ }).click();
  const answer = await sent;
  expect(answer.status()).toBe(200);
  const body = answer.request().postDataJSON() as Schemas["ApproveIn"];
  const footer = chosen!.message.generated_body.slice(chosen!.message.generated_body.indexOf("\n\n-- "));
  expect(body.edited_body).toBe(words + footer); // their words, with the opt-out line still on
  expect(body.row_version).toBe(chosen!.message.row_version);
  expect(body.acknowledge_flag).toBe(false);
  expect(body.acknowledge_skips).toBe(false);
  expect(await writes(page, /\/approve$/)).toEqual([`POST /api/review/${chosen!.message.id}/approve`]);

  const after = await leadOf(api, chosen!.company.id);
  expect(after.messages.map((m) => [m.state, m.final_body])).toEqual([["approved", body.edited_body]]);
  const untouched = await leadOf(api, other!.company.id);
  expect(untouched.messages.map((m) => [m.state, m.row_version])).toEqual([["generated", other!.message.row_version]]);

  // The next run drafts what was approved, and only that.
  await runEngine(api);
  expect((await leadOf(api, chosen!.company.id)).messages.map((m) => m.state)).toEqual(["drafted"]);
  expect((await leadOf(api, other!.company.id)).messages.map((m) => m.state)).toEqual(["generated"]);
});

test("rejecting a draft needs a reason, and then ends the lead without drafting it", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("reject-me")]);
  const path = `/api/review/${draft!.message.id}/reject`;

  await page.goto(`/w/default/review?message=${draft!.message.id}`);
  await page.getByRole("button", { name: /^Not a fit/ }).click();
  const dialog = page.getByRole("dialog", { name: /^Not a fit:/ });
  const confirm = dialog.getByRole("button", { name: "Not a fit", exact: true });
  await confirm.click();
  await expect(dialog.getByText(/^Say why/)).toBeVisible();
  expect(await writes(page, /\/api\/review\//)).toEqual([]);

  await dialog.getByRole("textbox", { name: "Why" }).fill("   ");
  await confirm.click();
  expect(await writes(page, /\/api\/review\//)).toEqual([]);

  await dialog.getByRole("textbox", { name: "Why" }).fill("Wrong person");
  const sent = page.waitForResponse((r) => r.url().endsWith(path));
  await confirm.click();
  const answer = await sent;
  expect(answer.status()).toBe(200);
  expect(answer.request().postDataJSON()).toEqual({ reason: "Wrong person" });
  await expect(dialog).toBeHidden();
  expect(await writes(page, /\/api\/review\//)).toEqual([`POST ${path}`]);

  await runEngine(api);
  const lead = await leadOf(api, draft!.company.id);
  expect(lead.company.status).toBe("rejected");
  expect(lead.messages.map((m) => m.state)).toEqual(["rejected"]);
});
