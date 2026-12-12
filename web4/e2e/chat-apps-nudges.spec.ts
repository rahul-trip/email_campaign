/**
 * The suggestions to connect a chat app: the card on Your desk, the line on Network, the "New"
 * labels, and Settings → Chat apps once an app is connected. The chat apps answer and the click
 * count are page.route stand-ins, so no app is ever really connected and nothing is recorded.
 */
import type { Page } from "@playwright/test";
import { expect, signIn, test, track, writes } from "./helpers";

type Mcp = { enabled: boolean; oauth: boolean; url: string; apps: object[]; tokens: object[] };
const NONE: Mcp = { enabled: true, oauth: true, url: "https://outbound.example/mcp", apps: [], tokens: [] };
const app = (name: string, connected_at: string) => ({ client_id: `c-${name}`, name, read_only: false, connected_at, last_used_at: null });

async function serveMcp(page: Page, answer: Mcp) {
  await page.route("**/api/integrations/mcp", (r) => (r.request().method() === "GET" ? r.fulfill({ json: answer }) : r.fallback()));
  await page.route("**/api/activity/nudge", (r) => r.fulfill({ status: 204 }));
}

const row = (id: string) => ({
  company_name: "Northwind Freight",
  company_status: "ready",
  failure_kind: null,
  country_code: "US",
  domain: "northwind.example",
  fit_score: 86,
  fit_reason: "Builds what you do",
  hot: true,
  person: "Person One",
  title: "Head of Operations",
  profile: "https://www.linkedin.com/in/example",
  item: { company_id: id, contact_id: `p-${id}`, created_at: "2026-12-01T10:00:00Z", edited: false, id: `m-${id}`, issues: [], message: "Hello there", note: "Hi, a short note", sent_at: null, state: "drafted" },
});
const serveLinkedIn = (page: Page, rows: object[]) => page.route("**/api/linkedin?**", (r) => r.fulfill({ json: { items: rows, total: rows.length } }));

test("Your desk: the card links to Chat apps, counts the click, and Not now hides it for good", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveMcp(page, NONE);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  const card = page.getByTestId("chat-apps-nudge");
  await expect(card).toBeVisible();
  await expect(card.getByRole("heading", { name: "Ask about your companies from a chat app" })).toBeVisible();
  await expect(card).toContainText("“What needs me today?”");
  await expect(card).toContainText("For workspace admins. Read-only mode available.");
  await expect(card.getByRole("link", { name: "Connect a chat app" })).toHaveAttribute("href", /\/settings\?tab=chat/);
  await card.getByRole("button", { name: "Not now" }).click();
  await expect(card).toHaveCount(0);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("chat-apps-nudge")).toHaveCount(0);
});

test("Your desk: the card's link records a desk_card click", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveMcp(page, NONE);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByTestId("chat-apps-nudge").getByRole("link", { name: "Connect a chat app" }).click();
  await expect(page).toHaveURL(/tab=chat/);
  expect(await writes(page, /\/api\/activity\/nudge/)).toEqual(["POST /api/activity/nudge"]);
});

test("no suggestion once an app is connected, or while chat apps are off", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveMcp(page, { ...NONE, apps: [app("Claude", "2026-12-10T10:00:00Z")] });
  await serveLinkedIn(page, [row("c1")]);
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByTestId("chat-apps-nudge")).toHaveCount(0);
  await page.goto("/w/default/linkedin", { waitUntil: "networkidle" });
  await expect(page.getByTestId("network-chat-hint")).toHaveCount(0);
});

test("Network: one line beside the messages, none on an empty list, dismissed for good", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveMcp(page, NONE);
  await serveLinkedIn(page, []);
  await page.goto("/w/default/linkedin", { waitUntil: "networkidle" });
  await expect(page.getByText("No LinkedIn messages yet")).toBeVisible();
  await expect(page.getByTestId("network-chat-hint")).toHaveCount(0);
  await page.unroute("**/api/linkedin?**");
  await serveLinkedIn(page, [row("c1")]);
  await page.reload({ waitUntil: "networkidle" });
  const hint = page.getByTestId("network-chat-hint");
  await expect(hint).toContainText("Ask Claude: “Which hot leads should I message today?”");
  await expect(hint.getByRole("link", { name: "Connect a chat app" })).toHaveAttribute("href", /\/settings\?tab=chat/);
  await hint.getByRole("button", { name: "Dismiss the chat app suggestion" }).click();
  await expect(hint).toHaveCount(0);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("network-chat-hint")).toHaveCount(0);
});

test("Chat apps, just connected: the newest app is named and its questions copy", async ({ page }) => {
  await track(page);
  await signIn(page);
  await serveMcp(page, { ...NONE, apps: [app("ChatGPT", "2026-12-01T10:00:00Z"), app("Claude", "2026-12-10T10:00:00Z")] });
  await page.goto("/w/default/settings?tab=chat", { waitUntil: "networkidle" });
  await expect(page.getByText("Claude is connected")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Try these in Claude" })).toBeVisible();
  const copy = page.getByRole("button", { name: "Copy: What needs me today?" });
  await copy.click();
  await expect(copy).toContainText("Copied");
  await expect(page.getByRole("button", { name: /^Copy: Why did Northwind Freight stop/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Connected apps" })).toBeVisible();
});

test("the New labels show until the person opens Chat apps", async ({ page }) => {
  test.skip(Date.now() >= Date.parse("2026-12-25T00:00:00Z"), "the New labels have retired");
  await track(page);
  await signIn(page);
  await serveMcp(page, NONE);
  await page.goto("/w/default/settings?tab=sender", { waitUntil: "networkidle" });
  const nav = page.getByRole("navigation", { name: "Settings sections" });
  const tab = nav.getByRole("link", { name: /Chat apps/ });
  await expect(tab).toContainText("New");
  await page.getByRole("button", { name: /^Account:/ }).click();
  await expect(page.getByRole("menuitem", { name: /Connect a chat app/ })).toContainText("New");
  await page.keyboard.press("Escape");
  await tab.click();
  await expect(page).toHaveURL(/tab=chat/);
  await expect(nav.getByRole("link", { name: /Chat apps/ })).not.toContainText("New");
  expect(await writes(page, /\/api\/activity\/nudge/)).toEqual(["POST /api/activity/nudge"]);
});
