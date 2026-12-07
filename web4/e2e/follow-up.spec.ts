/**
 * Safety checks for the follow-up release (INVENTORY-CHECK high items): who a draft goes to is
 * visible before approving; Do not contact for one person; a skipped country rule is shown and only
 * an admin puts it back; staff stop and start a customer's automatic work; adding a person with
 * consent releases only the holds consent answers. Real server unless a state needs standing in for.
 */
import type { Page } from "@playwright/test";
import {
  addTarget,
  expect,
  invite,
  leadOf,
  makeDrafts,
  OPERATOR,
  runEngine,
  signIn,
  signInStaff,
  STAFF,
  test,
  track,
  unique,
  writes,
  type Schemas,
  type Session,
} from "./helpers";

const member = `member@${unique("follow-up")}`;
test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  await invite(await signIn(page, OPERATOR), browser, baseURL, member);
  await page.close();
});

const APPROVE = /\/approve$/;
const recipientOf = (lead: Schemas["LeadOut"]) => {
  const message = lead.messages[0]!;
  const contact = lead.contacts.find((c) => c.id === message.contact_id) ?? lead.contacts[0]!;
  const email = contact.emails.find((e) => e.is_primary) ?? contact.emails[0]!;
  return { contact, email: email.email! };
};

// ------------------------------------------------------------------ 1. who it goes to

for (const [size, viewport] of [["desktop", { width: 1440, height: 900 }], ["phone", { width: 390, height: 844 }]] as const) {
  test(`To approve (${size}) shows the recipient's address before anything is approved`, { tag: ["@review"] }, async ({ page }) => {
    await page.setViewportSize(viewport);
    await track(page);
    const api = await signIn(page);
    const [draft] = await makeDrafts(api, [unique("recipient")]);
    const { contact, email } = recipientOf(await leadOf(api, draft!.company.id));
    expect(email).toContain(`@${draft!.company.domain}`);

    await page.goto(`/w/default/review?message=${draft!.message.id}`);
    const approve = page.getByRole("button", { name: /^Approve & save (draft )?to/ });
    await expect(approve).toBeEnabled();
    if (size === "desktop") {
      const to = page.getByRole("main").getByText(`To ${contact.full_name}${contact.title ? `, ${contact.title}` : ""}`, { exact: true });
      await expect(to).toBeVisible();
      await expect(to.locator("xpath=..")).toContainText(email);
      await expect(to).toBeInViewport();
    } else {
      // On a phone the address sits right above the approve button, both on screen together.
      const to = page.getByText(`To ${email}`, { exact: true });
      await expect(to).toBeInViewport();
      await expect(approve).toBeInViewport();
      const [line, button] = [await to.boundingBox(), await approve.boundingBox()];
      expect(button!.y - (line!.y + line!.height)).toBeLessThan(40);
    }
    expect(await writes(page, APPROVE)).toEqual([]);
  });
}

// ------------------------------------------------------------------ 3. do not contact one person

async function openLead(page: Page, api: Session, id: string) {
  await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator("main [aria-busy=true]")).toHaveCount(0);
  return api;
}

test("Do not contact for one person: says it is permanent, Cancel sends nothing, confirm sends once", { tag: ["@compliance", "@records", "@roles"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("person-dnc")]);
  const { contact } = recipientOf(await leadOf(api, draft!.company.id));
  const name = contact.full_name!;
  const suppressions = async () => (await api.read<Schemas["SuppressionOut"][]>("/api/settings/suppressions")).length;
  const before = await suppressions();
  await openLead(page, api, draft!.company.id);

  const more = page.getByRole("button", { name: `More for ${name}` });
  const dialog = page.getByRole("dialog", { name: `Never contact ${name} again?` });
  const choose = async () => {
    await more.click();
    await page.getByRole("menu", { name: `More for ${name}` }).getByRole("menuitem", { name: "Do not contact" }).click();
    await expect(dialog).toBeVisible();
  };
  await choose();
  await expect(dialog).toContainText("permanent");
  await expect(dialog).toContainText("cannot be undone");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await choose();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);

  await choose();
  const path = `/api/contacts/${contact.id}/suppress`;
  const sent = page.waitForResponse((r) => r.url().endsWith(path));
  await dialog.getByRole("button", { name: "Do not contact", exact: true }).click();
  expect((await sent).ok()).toBe(true);
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([`POST ${path}`]);
  await expect(page.getByText(`${name} is on the do-not-contact list`).first()).toBeVisible();

  expect(await suppressions()).toBe(before + 1);
  expect((await leadOf(api, draft!.company.id)).contacts.find((c) => c.id === contact.id)?.status).toBe("opted_out");
  // Done once: the menu no longer offers it.
  await more.click();
  await expect(page.getByRole("menu", { name: `More for ${name}` }).getByRole("menuitem", { name: "Do not contact" })).toHaveCount(0);
});

test("Do not contact for one person is offered to a member, and to no read-only viewer", { tag: ["@compliance", "@records", "@roles"] }, async ({ page, browser, baseURL }) => {
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("person-dnc-roles")]);
  const name = recipientOf(await leadOf(api, draft!.company.id)).contact.full_name!;

  for (const who of [member, STAFF]) {
    const other = await browser.newPage({ baseURL });
    await track(other);
    await openLead(other, await signIn(other, who), draft!.company.id);
    await expect(other.getByRole("region", { name: "People" }).getByText(name).first()).toBeVisible();
    const more = other.getByRole("button", { name: `More for ${name}` });
    if (who === STAFF) {
      await expect(more).toHaveCount(0);
    } else {
      await more.click();
      await expect(other.getByRole("menuitem", { name: "Do not contact" })).toBeVisible();
      await other.keyboard.press("Escape");
    }
    expect(await writes(other)).toEqual([]);
    await other.close();
  }
});

// ------------------------------------------------------------------ 4. skipped country rule

const WHY = "They asked us to write after the trade fair";

test("a skipped country rule is shown on the record; only an admin applies it again", { tag: ["@holds", "@records", "@roles"] }, async ({ page, browser, baseURL }) => {
  const api = await signIn(page);
  const id = await addTarget(api, unique("rule-skip"));
  await api.write(`/api/companies/${id}/policy-skip`, { from_stage: "gate", reason: WHY });

  const card = (p: Page) => p.getByRole("region", { name: "Country rule" });
  const apply = (p: Page) => card(p).getByRole("button", { name: "Apply the rule again" });
  for (const who of [STAFF, member]) {
    const other = await browser.newPage({ baseURL });
    await track(other);
    await openLead(other, await signIn(other, who), id);
    await expect(card(other).getByText('Skipped from "Fit check" on')).toBeVisible();
    await expect(card(other).getByText(`Why: ${WHY}`)).toBeVisible();
    await expect(apply(other)).toHaveCount(0);
    await expect(card(other).getByRole("button")).toHaveCount(0);
    expect(await writes(other)).toEqual([]);
    await other.close();
  }

  await track(page);
  await openLead(page, api, id);
  await expect(card(page).getByText(`Why: ${WHY}`)).toBeVisible();
  const path = `/api/companies/${id}/policy-skip`;
  const sent = page.waitForResponse((r) => r.url().endsWith(path) && r.request().method() === "DELETE");
  await apply(page).click();
  expect((await sent).ok()).toBe(true);
  expect(await writes(page)).toEqual([`DELETE ${path}`]);
  await expect(card(page).getByRole("button", { name: /^Skip the country rule for this/ })).toBeVisible();
  expect((await leadOf(api, id)).company.policy_skip_from ?? null).toBeNull();
});

// ------------------------------------------------------------------ 5. staff stop a customer's work

test("staff stop and start a customer's automatic work, asked first, with the note sent", { tag: ["@admin", "@engine", "@roles"] }, async ({ page }) => {
  const api = await signIn(page);
  const name = `Stop Check ${Date.now().toString(36)}`;
  const made = await api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name, kind: "seller" });

  await track(page);
  await signInStaff(page);
  await page.goto(`/admin/customers/${made.id}?tab=access`, { waitUntil: "networkidle" });
  const state = page.getByText("Automatic work:").locator("xpath=..");
  await expect(state).toHaveText("Automatic work: Running");

  const stop = page.getByRole("button", { name: "Stop automatic work" });
  const dialog = page.getByRole("dialog", { name: `Stop automatic work for ${name}?` });
  await stop.click();
  await expect(dialog).toContainText("Stops: research, writing, retries, automatic search and automatic approval.");
  await expect(dialog).toContainText("Only staff can start it again.");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);

  const path = `/api/admin/customers/${made.id}/engine`;
  await stop.click();
  await dialog.getByRole("textbox", { name: "Note" }).fill("Asked by their admin by phone");
  let sent = page.waitForResponse((r) => r.url().endsWith(path));
  await dialog.getByRole("button", { name: "Stop automatic work" }).click();
  let answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ running: false, note: "Asked by their admin by phone" });
  await expect(dialog).toBeHidden();
  await expect(state).toHaveText("Automatic work: Stopped by staff");

  const start = page.getByRole("button", { name: "Start automatic work" });
  const again = page.getByRole("dialog", { name: `Start automatic work for ${name}?` });
  await start.click();
  await expect(again).toContainText("run by themselves again");
  sent = page.waitForResponse((r) => r.url().endsWith(path));
  await again.getByRole("button", { name: "Start automatic work" }).click();
  answer = await sent;
  expect(answer.request().postDataJSON()).toEqual({ running: true, note: "" });
  await expect(state).toHaveText("Automatic work: Running");
  expect(await writes(page)).toEqual([`POST ${path}`, `POST ${path}`]);
});

test("a workspace admin who is not staff is offered no stop of a customer's work", { tag: ["@admin", "@engine", "@roles"] }, async ({ page }) => {
  const api = await signIn(page);
  await track(page);
  await page.goto(`/admin/customers/${api.workspace.id}?tab=access`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: /automatic work/ })).toHaveCount(0);
  expect(await writes(page)).toEqual([]);
});

// ------------------------------------------------------------------ 7. add a person and the hold

/** A lead the country rule holds until someone with consent is added (India: consent required). */
async function consentHeld(api: Session): Promise<string> {
  const id = await addTarget(api, unique("consent"), "IN");
  await runEngine(api);
  const { company } = await leadOf(api, id);
  expect([company.status, company.hold_reason], "the lead waits for consent").toEqual(["held", "consent_required"]);
  return id;
}

/** Show the record with another hold reason; the server's lead is unchanged. */
async function showHold(page: Page, id: string, reason: string) {
  await page.route(new RegExp(`/api/companies/${id}$`), async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const lead = (await response.json()) as Schemas["LeadOut"];
    lead.company.hold_reason = reason as Schemas["LeadOut"]["company"]["hold_reason"];
    return route.fulfill({ response, json: lead });
  });
}

async function fillPerson(page: Page, domain: string, consent = true) {
  const form = page.locator("#add-person");
  if (!(await form.evaluate((d: HTMLDetailsElement) => d.open))) await form.locator("summary").click();
  await form.getByRole("textbox", { name: "Full name" }).fill("Robin Sample");
  await form.getByRole("textbox", { name: "Role" }).fill("CTO");
  await form.getByRole("textbox", { name: "Email (optional)" }).fill(`robin.sample@${domain}`);
  if (consent) {
    await form.getByRole("combobox", { name: "Why you may contact them" }).selectOption("express");
    await form.getByRole("textbox", { name: "Where that came from" }).fill("They replied on 3 Dec");
  }
  return form;
}

test("adding a person with consent releases a consent hold", { tag: ["@holds", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await consentHeld(api);
  const { company } = await leadOf(api, id);
  await openLead(page, api, id);
  const form = await fillPerson(page, company.domain);
  await expect(form.getByText("Adding them also releases the hold")).toBeVisible();
  const released = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/release-hold`));
  await form.getByRole("button", { name: "Add and release hold" }).click();
  expect((await released).ok()).toBe(true);
  expect(await writes(page)).toEqual([`POST /api/companies/${id}/people`, `POST /api/companies/${id}/release-hold`]);
  await expect(page.getByText("Person added and the hold released.")).toBeVisible();
  const after = await leadOf(api, id);
  expect(after.company.status).not.toBe("held");
  expect(after.contacts.map((c) => c.full_name)).toContain("Robin Sample");
});

test("an unknown legal entity hold is released by consent too", { tag: ["@holds", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await consentHeld(api);
  await showHold(page, id, "entity_unknown");
  await openLead(page, api, id);
  const form = await fillPerson(page, (await leadOf(api, id)).company.domain);
  await expect(form.getByRole("button", { name: "Add and release hold" })).toBeVisible();
});

for (const reason of ["linkedin_contacted", "catch_all_unverified", "needs_operator", "country_unknown"]) {
  test(`adding a person with consent leaves a ${reason} hold alone`, { tag: ["@holds", "@records"] }, async ({ page }) => {
    await track(page);
    const api = await signIn(page);
    const id = await consentHeld(api);
    await showHold(page, id, reason);
    await openLead(page, api, id);
    const form = await fillPerson(page, (await leadOf(api, id)).company.domain);
    await expect(form.getByText("Adding them also releases the hold")).toHaveCount(0);
    await expect(form.getByRole("button", { name: "Add and release hold" })).toHaveCount(0);
    if (reason !== "linkedin_contacted") return; // one add is enough to see what is sent
    const added = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/people`));
    await form.getByRole("button", { name: "Add person", exact: true }).click();
    expect((await added).ok()).toBe(true);
    await expect(page.getByText("Person added.", { exact: true })).toBeVisible();
    expect(await writes(page)).toEqual([`POST /api/companies/${id}/people`]);
    expect((await leadOf(api, id)).company.status).toBe("held");
  });
}

test("a refused release keeps the person, clears the form and says the lead stays held", { tag: ["@holds", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await consentHeld(api);
  await page.route(`**/api/companies/${id}/release-hold`, (route) =>
    route.fulfill({ status: 409, json: { detail: "The country rule still holds this lead." } }),
  );
  await openLead(page, api, id);
  const form = await fillPerson(page, (await leadOf(api, id)).company.domain);
  await form.getByRole("button", { name: "Add and release hold" }).click();
  await expect(form.getByRole("status")).toHaveText(/The person is saved\. The hold was not released: this \w+ stays on hold\./);
  await expect(form.getByRole("textbox", { name: "Full name" })).toHaveValue("");
  await expect(form.getByRole("textbox", { name: "Email (optional)" })).toHaveValue("");
  await expect(page.getByText(/^Person added\. This \w+ stays on hold\.$/)).toBeVisible();
  expect(await writes(page)).toEqual([`POST /api/companies/${id}/people`, `POST /api/companies/${id}/release-hold`]);
  const after = await leadOf(api, id);
  expect(after.company.status).toBe("held");
  expect(after.contacts.map((c) => c.full_name)).toContain("Robin Sample");
});
