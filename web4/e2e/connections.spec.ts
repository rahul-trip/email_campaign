/**
 * Connected objects: from one person's email in Approve to the same person's LinkedIn message in
 * Network and back, and from either to the person on the company's page. Real server, fake vendors;
 * every company and person is invented.
 */
import { expect, makeDrafts, signIn, test, unique } from "./helpers";

test("an email leads to the same person's LinkedIn message and back", async ({ page }) => {
  const api = await signIn(page);
  const [item] = await makeDrafts(api, [unique("connected")]);
  const contactId = item!.contact.id;
  const companyId = item!.company.id;
  const messageId = item!.message.id;
  // Give the person a profile and write their LinkedIn message.
  const patched = await page.request.patch(`/api/contacts/${contactId}`, { data: { linkedin_url: "https://www.linkedin.com/in/invented-person" }, headers: api.headers });
  expect(patched.ok(), await patched.text()).toBeTruthy();
  const note = await api.write<{ id: string }>(`/api/contacts/${contactId}/linkedin`);

  const connections = await api.read<{ people: { contact_id: string; email: { message_id: string } | null; linkedin: { draft_id: string } | null }[] }>(`/api/companies/${companyId}/connections`);
  const person = connections.people.find((p) => p.contact_id === contactId)!;
  expect(person.email?.message_id).toBe(messageId);
  expect(person.linkedin?.draft_id).toBe(note.id);

  // Approve → Network: the same person's message is the one opened.
  await page.goto(`/w/default/review?message=${messageId}`);
  const fromEmail = page.getByRole("navigation", { name: /^Connected to / }).first();
  await fromEmail.getByRole("link", { name: /LinkedIn: ready to send/ }).click();
  await expect(page).toHaveURL(new RegExp(`/linkedin\\?.*draft=${note.id}`));
  await expect(page.locator('[data-tour="linkedin-reader"]')).toBeVisible();

  // Network → Approve: back to that person's email.
  const fromNote = page.locator('[data-tour="linkedin-reader"]').getByRole("navigation", { name: /^Connected to / });
  await fromNote.getByRole("link", { name: /Email: waiting for you/ }).click();
  await expect(page).toHaveURL(new RegExp(`/review\\?message=${messageId}`));

  // Either one → the person on the company's page, marked.
  await page.getByRole("navigation", { name: /^Connected to / }).first().getByRole("link", { name: new RegExp(` at |${item!.company.domain}`) }).first().click();
  await expect(page).toHaveURL(new RegExp(`/leads/${companyId}#person-${contactId}`));
  const row = page.locator(`#person-${contactId}`);
  await expect(row).toBeVisible();
  await expect(row.getByRole("link", { name: /LinkedIn: ready to send/ })).toBeVisible();
  await expect(row.getByRole("link", { name: /Email: waiting for you/ })).toBeVisible();
});
