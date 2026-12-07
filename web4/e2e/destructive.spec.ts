/** Safety 4: what cannot be undone is asked for twice, and archiving is not deleting. Real server. */
import type { Page } from "@playwright/test";
import { expect, leadOf, makeDrafts, signIn, test, track, unique, writes, type Schemas, type Session } from "./helpers";

async function openLead(page: Page) {
  await track(page);
  const api = await signIn(page);
  const domain = unique("danger");
  const [draft] = await makeDrafts(api, [domain]);
  await page.goto(`/w/default/leads/${draft!.company.id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  return { api, domain, id: draft!.company.id };
}
const suppressions = (api: Session) => api.read<Schemas["SuppressionOut"][]>("/api/settings/suppressions");

test("deleting a lead needs its domain typed", { tag: ["@records"] }, async ({ page }) => {
  const { api, domain, id } = await openLead(page);
  await page.getByRole("button", { name: /^Delete this / }).click();
  const dialog = page.getByRole("dialog", { name: /^Delete / });
  const confirm = dialog.getByRole("button", { name: /^Delete (account|company|lead)$/ });
  const typed = dialog.getByRole("textbox");
  for (const wrong of ["", domain.slice(0, -1), `x${domain}`]) {
    await typed.fill(wrong);
    // A disabled button and a click that does nothing are both correct.
    if (await confirm.isEnabled()) await confirm.click();
    expect(await writes(page), `sent after typing "${wrong}"`).toEqual([]);
  }
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);
  expect((await leadOf(api, id)).company.domain).toBe(domain);

  await page.getByRole("button", { name: /^Delete this / }).click();
  await expect(typed).toHaveValue(""); // what was typed before is not kept
  await typed.fill(domain);
  const sent = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/delete`));
  await confirm.click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ confirm_domain: domain });
  await expect(page).toHaveURL(/\/w\/default\/leads\/?(\?.*)?$/);
  expect((await page.request.get(`/api/companies/${id}`, { headers: api.headers })).status()).toBe(404);
});

test("Do not contact sends nothing on Cancel or Escape", { tag: ["@compliance"] }, async ({ page }) => {
  const { api, id } = await openLead(page);
  const before = (await suppressions(api)).length;
  const open = page.getByRole("button", { name: "Do not contact this company" });
  const dialog = page.getByRole("dialog", { name: /^Never contact / });

  await open.click();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await open.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);
  expect((await suppressions(api)).length).toBe(before);

  await open.click();
  const sent = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/suppress`));
  await dialog.getByRole("button", { name: "Do not contact", exact: true }).click();
  expect((await sent).ok()).toBe(true);
  expect(await writes(page)).toEqual([`POST /api/companies/${id}/suppress`]);
  expect((await suppressions(api)).length).toBe(before + 1);
});

test("erasing a person sends nothing on Cancel", { tag: ["@compliance"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const email = `robin.sample@${unique("erase")}`;
  const before = (await suppressions(api)).length;
  await page.goto("/w/default/compliance");
  await page.getByRole("textbox", { name: "Their email address" }).fill(email);
  const ask = page.getByRole("button", { name: "Erase this person" });
  const dialog = page.getByRole("dialog", { name: `Erase ${email}?` });

  await ask.click();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await ask.click();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);
  expect((await suppressions(api)).length).toBe(before);

  await ask.click();
  const sent = page.waitForResponse((r) => r.url().endsWith("/api/privacy/forget"));
  await dialog.getByRole("button", { name: "Erase permanently" }).click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ email });
  expect(await writes(page)).toEqual(["POST /api/privacy/forget"]);
});

test("a pasted Do not contact list adds exactly its entries, and nothing on Cancel", { tag: ["@compliance"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const domain = unique("pasted");
  const address = `casey.sample@${unique("pasted")}`;
  const before = (await suppressions(api)).length;
  const bodies: unknown[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/settings/suppressions")) bodies.push(r.postDataJSON());
  });
  await page.goto("/w/default/compliance");
  await page.getByRole("button", { name: "Add addresses or domains" }).click();
  await page.getByRole("textbox", { name: "Addresses or domains" }).fill(`${domain}\n${address}, not an entry\n${domain}`);
  await page.getByRole("button", { name: "Review the list" }).click();
  const dialog = page.getByRole("dialog", { name: "Never contact 2 entries?" });
  await expect(dialog.getByText(/not an entry/)).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);

  await page.getByRole("button", { name: "Review the list" }).click();
  await dialog.getByRole("button", { name: "Add to Do not contact" }).click();
  await expect(page.getByText("2 added to Do not contact.")).toBeVisible();
  expect(bodies).toEqual([
    { kind: "domain", value: domain, reason: "manual" },
    { kind: "email", value: address, reason: "manual" },
  ]);
  expect((await suppressions(api)).length).toBe(before + 2);
});

test("archiving keeps the lead and everything in it, and can be undone", { tag: ["@records"] }, async ({ page }) => {
  const { api, id } = await openLead(page);
  const before = await leadOf(api, id);

  const archived = page.waitForResponse((r) => r.url().endsWith("/api/companies/archive"));
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  const answer = await archived;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ company_ids: [id] });
  await expect(page.getByRole("button", { name: "Restore" })).toBeVisible();
  expect(await writes(page)).toEqual(["POST /api/companies/archive"]);

  const kept = await leadOf(api, id);
  expect(kept.company.archived_at).toBeTruthy();
  expect(kept.contacts.map((c) => c.id)).toEqual(before.contacts.map((c) => c.id));
  expect(kept.messages.map((m) => m.id)).toEqual(before.messages.map((m) => m.id));

  const restored = page.waitForResponse((r) => r.url().endsWith("/api/companies/unarchive"));
  await page.getByRole("button", { name: "Undo" }).click();
  expect((await restored).ok()).toBe(true);
  expect((await leadOf(api, id)).company.archived_at ?? null).toBeNull();
  expect(await writes(page)).toEqual(["POST /api/companies/archive", "POST /api/companies/unarchive"]);
});
