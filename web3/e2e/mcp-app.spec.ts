/**
 * Outbound's MCP App (outbound/api/mcp/app.html) inside a stand-in chat app.
 *
 * The page below plays the host's side of MCP Apps (spec 2026-01-26): it loads the app in a
 * sandboxed iframe as Claude or ChatGPT would, answers ui/initialize, sends the tool's input and
 * result, serves tools/call for paging, and records everything the app asks for (open-link,
 * message, size-changed). No server is involved.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";

const APP = readFileSync(fileURLToPath(new URL("../../outbound/api/mcp/app.html", import.meta.url)), "utf8");

type Sent = { method: string; params?: Record<string, unknown> };

const HOST = `<!doctype html><html><body style="margin:0"><iframe id="app" sandbox="allow-scripts" style="width:640px;height:900px;border:0"></iframe>
<script>
  window.sent = [];
  window.start = (html, toolName, args, result, pages, capabilities) => {
    const frame = document.getElementById("app");
    window.addEventListener("message", (event) => {
      if (event.source !== frame.contentWindow) return;
      const m = event.data;
      window.sent.push({ method: m.method, params: m.params });
      const reply = (result) => frame.contentWindow.postMessage({ jsonrpc: "2.0", id: m.id, result }, "*");
      if (m.method === "ui/initialize") {
        reply({ protocolVersion: "2026-01-26", hostCapabilities: capabilities, hostInfo: { name: "stand-in", version: "1" },
                hostContext: { toolInfo: { tool: { name: toolName } }, theme: "dark", styles: { variables: { "--color-text-primary": "rgb(1, 2, 3)" } } } });
      } else if (m.method === "ui/notifications/initialized") {
        frame.contentWindow.postMessage({ jsonrpc: "2.0", method: "ui/notifications/tool-input", params: { arguments: args } }, "*");
        frame.contentWindow.postMessage({ jsonrpc: "2.0", method: "ui/notifications/tool-result", params: result }, "*");
      } else if (m.method === "tools/call") {
        reply({ content: [], structuredContent: pages[m.params.arguments.offset] });
      } else if (m.id !== undefined) {
        reply({});
      }
    });
    frame.srcdoc = html;
  };
</script></body></html>`;

async function open(page: Page, tool: string, structured: unknown, opts: { args?: object; pages?: Record<number, unknown>; capabilities?: object; isError?: boolean; text?: string } = {}) {
  await page.setContent(HOST);
  const result = opts.isError ? { isError: true, content: [{ type: "text", text: opts.text }] } : { content: [{ type: "text", text: "{}" }], structuredContent: structured };
  await page.evaluate(
    ([html, name, args, res, pages, caps]) => (window as unknown as { start: (...a: unknown[]) => void }).start(html, name, args, res, pages, caps),
    [APP, tool, opts.args ?? {}, result, opts.pages ?? {}, opts.capabilities ?? { serverTools: {}, openLinks: {} }] as const,
  );
  return page.frameLocator("#app");
}

const sent = (page: Page) => page.evaluate(() => (window as unknown as { sent: Sent[] }).sent);
/** postMessage is asynchronous: wait for the app's message to reach the host. */
const expectSent = (page: Page, message: Sent) => expect.poll(() => sent(page)).toContainEqual(message);

const LEAD = (n: number, extra: object = {}) => ({
  id: `c${n}`, domain: `company-${n}.com`, name: `Company ${n}`, status: "copy_ready", fit_score: 70 + n, country_code: "GB",
  summary: { contact_name: `Person ${n}`, contact_title: "CTO" }, web_url: `https://app.example/w/acme/leads/c${n}`, ...extra,
});

test("the app shakes hands as the spec says and fits its frame", async ({ page }) => {
  const app = await open(page, "outbound_get_overview", { status: { buckets: {}, waiting_for_review: 0 }, engine: { running: true } });
  await expect(app.getByText("Engine running")).toBeVisible();
  const log = await sent(page);
  const init = log.find((m) => m.method === "ui/initialize");
  expect(init?.params).toMatchObject({ protocolVersion: "2026-01-26", appInfo: { name: "Outbound" }, appCapabilities: { availableDisplayModes: ["inline"] } });
  expect(log.map((m) => m.method)).toContain("ui/notifications/initialized");
  await expect.poll(async () => (await sent(page)).some((m) => m.method === "ui/notifications/size-changed")).toBe(true);
});

test("the overview shows the counts, the engine and the way into the web app", async ({ page }) => {
  const app = await open(page, "outbound_get_overview", {
    workspace: { slug: "acme", name: "Acme Ltd" },
    status: { waiting_for_review: 7, waiting_hot: 2, buckets: { ready: 9, working: 4, decision: 3, screened_out: 11 } },
    setup: { items: [{ title: "Connect a mailbox", status: "missing" }, { title: "Sender profile", status: "ok" }] },
    auto_discovery: { reason: "review_full" },
    engine: { running: false, stopped_by: "workspace" },
    web_url: "https://app.example/w/acme/",
  });
  await expect(app.getByRole("heading", { name: "Acme Ltd" })).toBeVisible();
  await expect(app.getByText("emails to approve (2 hot)")).toBeVisible();
  await expect(app.getByText("Engine stopped", { exact: true })).toBeVisible();
  await expect(app.getByText("Connect a mailbox")).toBeVisible();
  await expect(app.getByText("Sender profile")).toHaveCount(0);
  await expect(app.getByText("Not searching by itself now: review full.")).toBeVisible();
  await app.getByRole("button", { name: "Open in Outbound" }).click();
  await app.getByRole("button", { name: "Show emails to approve" }).click();
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/" } });
  await expectSent(page, { method: "ui/message", params: { role: "user", content: { type: "text", text: "Show me the emails waiting for approval in Review." } } });
});

test("a list of leads pages through the same tool", async ({ page }) => {
  const first = { items: [LEAD(1), LEAD(2)], total: 3, offset: 0, limit: 2, next_offset: 2 };
  const second = { items: [LEAD(3, { status: "failed", failure_kind: "no_email", last_error: "no address could be proven" })], total: 3, offset: 2, limit: 2, next_offset: null };
  const app = await open(page, "outbound_search_leads", first, { args: { hot: true, limit: 2 }, pages: { 2: second } });
  await expect(app.getByText("1–2 of 3")).toBeVisible();
  await expect(app.getByText("Company 1")).toBeVisible();
  await expect(app.getByText("Ready to approve").first()).toBeVisible();
  await app.getByRole("button", { name: "Next" }).click();
  await expect(app.getByText("3–3 of 3")).toBeVisible();
  await expect(app.getByText("no email: no address could be proven")).toBeVisible();
  await expect(app.getByRole("button", { name: "Next" })).toHaveCount(0);
  const call = (await sent(page)).find((m) => m.method === "tools/call");
  expect(call?.params).toEqual({ name: "outbound_search_leads", arguments: { hot: true, limit: 2, offset: 2 } });
  await app.getByRole("button", { name: "Ask about it" }).click();
  await expectSent(page, { method: "ui/message", params: { role: "user", content: { type: "text", text: "Tell me about Company 3 (company_id c3)." } } });
});

test("without the host's tools or links the app shows the data and no dead buttons", async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(1)], total: 5, offset: 0, limit: 1, next_offset: 1 }, { capabilities: {} });
  await expect(app.getByText("Company 1")).toBeVisible();
  await expect(app.getByRole("button", { name: "Next" })).toHaveCount(0);
  await expect(app.getByRole("button", { name: "Open" })).toHaveCount(0);
});

test("one lead shows its people, their addresses, emails and LinkedIn messages", async ({ page }) => {
  const app = await open(page, "outbound_get_lead", {
    lead: {
      company: { id: "c1", name: "Lumen Labs", domain: "lumenlabs.com", status: "held", hold_reason: "catch_all_unverified", fit_score: 88, fit_reason: "Series A fintech hiring sales." },
      contacts: [{ full_name: "Ada Park", title: "CEO", emails: [{ status: "valid" }] }, { full_name: "Ben Ito", title: "CTO", emails: [{ status: "catch_all_unverified" }] }],
      messages: [{ subject: "Quick idea for Lumen", state: "generated" }],
    },
    linkedin: [{ note: "Hi Ada, saw your raise", state: "drafted" }],
    web_url: "https://app.example/w/acme/leads/c1",
  });
  await expect(app.getByRole("heading", { name: "Lumen Labs" })).toBeVisible();
  await expect(app.getByText("🔥 Fit 88")).toBeVisible();
  await expect(app.getByText("Held: catch all unverified")).toBeVisible();
  await expect(app.getByText("Ada Park")).toBeVisible();
  await expect(app.getByText("valid", { exact: true })).toBeVisible();
  await expect(app.getByText("Quick idea for Lumen")).toBeVisible();
  await expect(app.getByText("Hi Ada, saw your raise")).toBeVisible();
});

test("emails waiting for review show who they are to and open in Review", async ({ page }) => {
  const item = { message: { id: "m1", subject: "A thought on hiring", generated_body: "Hi Ada,\nLong body line\n".repeat(10) }, company: { name: "Lumen Labs", fit_score: 91 }, contact: { full_name: "Ada Park", title: "CEO" }, flagged: true, web_url: "https://app.example/w/acme/review?message=m1" };
  const app = await open(page, "outbound_list_review_queue", { items: [item], total: 1, offset: 0, limit: 25, next_offset: null });
  await expect(app.getByText("A thought on hiring")).toBeVisible();
  await expect(app.getByText("Check", { exact: true })).toBeVisible();
  await app.getByRole("button", { name: "Show all" }).click();
  await expect(app.getByRole("button", { name: "Show less" })).toBeVisible();
  await app.getByRole("button", { name: "Open in Review" }).click();
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/review?message=m1" } });
});

test("text from the web is shown as text, never run as HTML", async ({ page }) => {
  const evil = '<img src=x onerror="parent.postMessage({jsonrpc:\'2.0\',method:\'pwned\'},\'*\')">';
  const app = await open(page, "outbound_get_lead", { lead: { company: { id: "c1", name: evil, domain: "x.com", status: "new", fit_reason: evil }, contacts: [], messages: [] }, linkedin: [] });
  await expect(app.getByRole("heading", { name: evil })).toBeVisible();
  await expect(app.locator("img")).toHaveCount(0);
  expect((await sent(page)).some((m) => m.method === "pwned")).toBe(false);
});

test("a refusal from the server is shown plainly", async ({ page }) => {
  const app = await open(page, "outbound_get_lead", null, { isError: true, text: "That does not exist in this workspace." });
  await expect(app.getByText("That does not exist in this workspace.")).toBeVisible();
});
