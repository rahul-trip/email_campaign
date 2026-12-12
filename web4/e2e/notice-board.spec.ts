/**
 * The notice board and Settings → Messages, against the real server. Each test makes its own
 * workspace, so a request is never refused as "already waiting" by another test's.
 * Staff: the people tab opens on a linked thread; a grant waits five seconds behind Undo (Undo sends
 * nothing), then sends the grant and closes the conversation; a reply is sent at once.
 * People: Messages lists the conversation with the team's answer signed "Outbound team", and
 * writing back sets it waiting again; the Plan page shows a waiting more-time request in place.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, signInStaff, test, track, writes, type Schemas } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

/** As the operator: a new workspace, and requests to the team from it. */
async function workspaceThatAsks(page: Page, stem: string, asks: object[]) {
  const api = await signIn(page);
  const name = `${stem} ${Date.now().toString(36)}`;
  const made = await api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name, kind: "seller" });
  const ids: string[] = [];
  for (const data of asks) {
    const r = await page.request.post("/api/requests", { data, headers: { ...WRITE, "X-Workspace-Id": made.id } });
    expect(r.ok(), `POST /api/requests: ${r.status()} ${await r.text()}`).toBeTruthy();
    ids.push(((await r.json()) as { id: string }).id);
  }
  return { name, slug: made.slug, ids };
}

test("the board grants behind a five-second Undo, and a reply goes at once", { tag: ["@admin", "@board"] }, async ({ page }) => {
  test.setTimeout(60_000);
  const { name, ids } = await workspaceThatAsks(page, "Board Grant", [
    { kind: "credits", credits: 700, text: "Launching next week" },
    { kind: "question", text: "Can we connect two mailboxes?" },
  ]);
  const [credits, question] = ids as [string, string];
  await track(page);
  await signInStaff(page);
  await page.goto(`/admin/board?thread=${credits}`, { waitUntil: "networkidle" });

  await expect(page.getByRole("tab", { name: /From people/ })).toHaveAttribute("aria-selected", "true");
  const list = page.getByRole("list", { name: "From people" });
  const row = list.getByRole("listitem").filter({ hasText: name }).filter({ hasText: "Asked for 700 more AI credits" });
  await expect(row).toBeVisible();
  const panel = page.getByRole("region", { name: "Selected item" });
  await expect(panel.getByRole("heading", { name })).toBeVisible();

  // Undo: the row leaves at once and comes back; nothing was sent.
  await panel.getByRole("button", { name: "Grant 700 credits" }).click();
  await expect(page.getByText(`Granted 700 credits to ${name}`)).toBeVisible();
  await expect(row).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(row).toBeVisible();
  expect(await writes(page, /\/api\/admin\/conversations\//)).toEqual([]);

  // Again, and let the toast run out: the grant is sent, then the conversation is closed.
  await page.goto(`/admin/board?thread=${credits}`, { waitUntil: "networkidle" });
  const granted = page.waitForResponse((r) => r.url().endsWith(`/api/admin/conversations/${credits}/grant-credits`));
  const closed = page.waitForResponse((r) => r.url().endsWith(`/api/admin/conversations/${credits}/done`));
  await panel.getByRole("button", { name: "Grant 700 credits" }).click();
  const answer = await granted;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ amount: 700 });
  expect((await closed).ok()).toBe(true);

  // A reply: sent at once, shown in the thread as the Outbound team.
  await page.goto(`/admin/board?thread=${question}`, { waitUntil: "networkidle" });
  await panel.getByRole("button", { name: "Thanks, we're on it" }).click();
  await expect(panel.getByRole("textbox", { name: "Reply" })).toHaveValue(/^Thanks, we're on it/);
  await panel.getByRole("textbox", { name: "Reply" }).fill("Yes: Settings, Mailboxes, Connect another.");
  const replied = page.waitForResponse((r) => r.url().endsWith(`/api/admin/conversations/${question}/reply`));
  await panel.getByRole("button", { name: "Send reply" }).click();
  expect((await replied).ok()).toBe(true);
  await expect(panel.getByText("Yes: Settings, Mailboxes, Connect another.")).toBeVisible();
  await expect(panel.getByText(/^Outbound team ·/)).toBeVisible();
});

test("Settings → Messages shows the team's answer, and writing back sets it waiting", { tag: ["@settings", "@board"] }, async ({ page }) => {
  const { slug, ids } = await workspaceThatAsks(page, "Messages Check", [{ kind: "question", text: "Where do drafts go?" }, { kind: "more_time", text: "Two more weeks, please." }]);
  const [question] = ids as [string];
  await signInStaff(page);
  const staffReply = await page.request.post(`/api/admin/conversations/${question}/reply`, { data: { body: "Into your connected mailbox." }, headers: WRITE });
  expect(staffReply.ok()).toBeTruthy();
  await signIn(page, undefined, "default");
  await track(page);

  await page.goto(`/w/${slug}/settings?tab=messages&thread=${question}`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { name: "Messages", level: 2 })).toBeVisible();
  const thread = page.getByRole("region", { name: "Asked a question" });
  await expect(thread.getByText("Into your connected mailbox.")).toBeVisible();
  await expect(thread.getByText(/^Outbound team ·/)).toBeVisible();
  await expect(thread.getByText("Answered")).toBeVisible();

  await thread.getByRole("textbox", { name: "Write back" }).fill("Thanks, found them.");
  const sent = page.waitForResponse((r) => r.url().endsWith(`/api/me/conversations/${question}/messages`));
  await thread.getByRole("button", { name: "Send" }).click();
  expect((await sent).ok()).toBe(true);
  await expect(thread.getByText("Waiting")).toBeVisible();

  // The more-time request shows where it was asked, and is not asked twice.
  await page.goto(`/w/${slug}/settings?tab=plan`, { waitUntil: "networkidle" });
  await expect(page.getByText(/You asked for more time on .* · Waiting/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask for more time" })).toHaveCount(0);
});
