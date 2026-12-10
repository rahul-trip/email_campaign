/**
 * Your desk (Today, Job Search): the letter, the one card of what waits, what was done, the profile
 * node and sheet, the ruler and the week. A real job-seeker workspace on the fake-vendor server; the
 * queue, the away counts, the feed and the outcomes are stood in so the figures are known (every
 * company and person here is invented). Approval sends nothing: the card says drafts only.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track, type Schemas } from "./helpers";

const item = (n: number, change: object = {}) => ({
  message: { id: `m${n}`, subject: "Hello", generated_body: "x", final_body: null, state: "pending_review", lint_report: {}, snippets: {} },
  company: { id: `c${n}`, name: ["Northwind Logistics", "Kestrel Analytics", "Harbor Health"][n - 1], domain: `example${n}.test`, fit_score: 95 - n, hot: false, status: "review" },
  contact: { id: `p${n}`, full_name: "Invented Person", title: "Head of People", emails: [] },
  flagged: false,
  skips: [],
  proof_page: null,
  reason: ["Pay band fits your floor.", "Remote-first with equity refresh.", "Series B matches your preference."][n - 1],
  best_role: { title: ["Total Rewards Lead", "Compensation Lead", "People Ops Lead"][n - 1], place: "", url: "" },
  ...change,
});

async function seekerDesk(page: Page, { flagged = false, mailbox = true }: { flagged?: boolean; mailbox?: boolean } = {}) {
  await track(page);
  const first = await signIn(page);
  const made = await first.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name: `Desk ${Date.now().toString(36)}`, kind: "job_seeker" });
  const api = await signIn(page, undefined, made.slug);
  const json = (glob: string | RegExp, body: unknown) => page.route(glob, (r) => (r.request().method() === "GET" ? r.fulfill({ json: body }) : r.continue()));
  await json(/\/api\/review\?.*slim=true/, [item(1), item(2), item(3, flagged ? { flagged: true } : {})]);
  const step = (key: string, status: string) => ({ key, status, title: key, detail: "", where: "/settings" });
  await json("**/api/setup", { done: true, reopened: false, track: "engineering", next: null, items: ["sources", "profile", "signature", "campaign"].map((k) => step(k, "ok")).concat(step("mailbox", "missing")) });
  await json("**/api/mailboxes", mailbox ? [{ id: "mb1", status: "ok", email: "invented@example.test", provider: "imap" }] : []);
  await json(/\/api\/today\/away/, { since: new Date().toISOString(), read: 12, worth_your_time: 14, written: 6, held: [{ reason: "pay band was missing", count: 2 }], paused: false });
  await json(/\/api\/activity\/feed/, [
    { at: new Date().toISOString(), action: "Held 2 notes: pay band missing", company_id: "c1", company_name: "Northwind Logistics", why_url: "/leads/c1#journey", fix: "edit" },
    { at: new Date(Date.now() - 3_600_000).toISOString(), action: "Found 14 companies matching Backend roles", company_id: "c2", company_name: "Kestrel Analytics", why_url: "/leads/c2#journey", fix: null },
  ]);
  await json(/\/api\/reports\/outcomes/, { days: 7, counts: { replied: 2, interview: 1, not_here: 0, no: 0 }, recent: [] });
  return { api, slug: made.slug, home: `/w/${made.slug}/` };
}

for (const [name, size] of [["phone", { width: 390, height: 844 }], ["desktop", { width: 1280, height: 900 }]] as const) {
  test(`the desk shows letter, waiting card, timeline, profile, ruler and week (${name})`, async ({ page }) => {
    await page.setViewportSize(size);
    const { home } = await seekerDesk(page);
    await page.goto(home, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1, name: "Your desk" })).toBeAttached();
    await expect(page.getByTestId("desk-letter")).toContainText("I read 12 companies, found 14 worth your time and wrote 6 notes.");
    await expect(page.getByTestId("desk-letter")).toContainText("2 I held back: pay band was missing.");
    const waiting = page.getByTestId("desk-waiting");
    await expect(waiting).toContainText("Northwind Logistics");
    await expect(waiting.getByRole("button", { name: "Approve the 3 that pass my checks" })).toBeVisible();
    await expect(waiting).toContainText("Nothing is sent until you do. Drafts land in your mailbox.");
    await expect(page.getByTestId("desk-did").getByRole("link", { name: "Why" }).first()).toBeVisible();
    await expect(page.getByTestId("desk-did").getByRole("link", { name: "Fix it" })).toHaveCount(1);
    await expect(page.getByTestId("desk-you")).toContainText("4 of 5 set up");
    await expect(page.getByTestId("desk-you")).not.toContainText("%");
    await expect(page.getByTestId("desk-week")).toContainText("2 replied, 1 interview");
    await expect(page.getByRole("textbox", { name: "Tell me what to do" })).toBeDisabled();
    // Only filled button in view: the approval.
    expect(await page.getByTestId("desk").locator("button.bg-primary:visible").count()).toBe(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}-${name}.png`, fullPage: true });
  });
}

test("approving the notes that pass leaves the flagged one and says why", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const { home } = await seekerDesk(page, { flagged: true });
  let ids: string[] = [];
  await page.route("**/api/review/approve-passing", (r) => {
    ids = (r.request().postDataJSON() as { ids: string[] }).ids;
    return r.fulfill({ json: { approved: ["m1", "m2"], skipped: [{ id: "m3", why: "The checker flagged this note" }] } });
  });
  await page.goto(home, { waitUntil: "networkidle" });
  const button = page.getByRole("button", { name: "Approve the 2 that pass my checks" });
  await expect(button).toBeEnabled();
  await button.click();
  const done = page.getByTestId("desk-approved");
  await expect(done).toContainText("Saved 2 as drafts in your mailbox.");
  await expect(done).toContainText("Left for you: Harbor Health · People Ops Lead. The checker flagged this note.");
  expect(ids).toEqual(["m1", "m2"]);
});

test("without a mailbox the approval is off and says why", async ({ page }) => {
  const { home } = await seekerDesk(page, { mailbox: false });
  await page.goto(home, { waitUntil: "networkidle" });
  await expect(page.getByRole("button", { name: "Approve the 3 that pass my checks" })).toBeDisabled();
  await expect(page.getByTestId("desk-waiting")).toContainText("Connect your mailbox first");
});

for (const [name, size] of [["phone", { width: 390, height: 844 }], ["desktop", { width: 1280, height: 900 }]] as const) {
  test(`the profile sheet saves as you type and keeps what was saved (${name})`, async ({ page }) => {
    await page.setViewportSize(size);
    const { home, api } = await seekerDesk(page);
    await page.goto(home, { waitUntil: "networkidle" });
    const edit = page.getByRole("button", { name: "Edit your profile" });
    await edit.click();
    const dialog = page.getByRole("dialog", { name: "Your profile" });
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText("Saved as you type");
    const saving = page.waitForRequest((r) => r.method() === "PATCH" && r.url().endsWith("/api/settings/seeker-preferences"));
    await dialog.getByLabel("Where I look for work").fill("Remote, Europe");
    await saving;
    await expect(dialog.getByRole("status").first()).toHaveText(/^Saved$/);
    await dialog.getByRole("button", { name: "Add to Roles" }).waitFor();
    await dialog.getByLabel("Roles: add").fill("Backend engineer");
    await dialog.getByLabel("Roles: add").press("Enter");
    await expect(dialog.getByRole("status").first()).toHaveText(/^Saved$/);
    // Escape closes it, and focus is back on the pencil.
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(edit).toBeFocused();
    const saved = await api.read<{ geographic_focus?: string; roles_sought?: string[] }>("/api/settings/sender-profile");
    expect(saved.geographic_focus).toBe("Remote, Europe");
    expect(saved.roles_sought).toContain("Backend engineer");
    // The saved words are on the node, which keeps one height.
    await expect(page.getByTestId("desk-you")).toContainText("Backend engineer");
  });
}

test("the ruler shows its two real positions and why Auto is not available", async ({ page }) => {
  const { home } = await seekerDesk(page);
  await page.goto(home, { waitUntil: "networkidle" });
  const ruler = page.getByTestId("desk-ruler");
  await expect(ruler.getByRole("radio", { name: "Ask first" })).toBeChecked();
  await expect(ruler.getByRole("radio", { name: "Auto for routine" })).toHaveAttribute("aria-disabled", "true");
  await expect(ruler).toContainText("only your approval publishes it");
  await expect(ruler.getByRole("radio")).toHaveCount(2);
});

test("a seller's Today is not the desk", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByTestId("desk")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Welcome" })).toBeVisible();
});
