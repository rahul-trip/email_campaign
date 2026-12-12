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
import { expect, test, type Locator, type Page } from "@playwright/test";

const APP = readFileSync(fileURLToPath(new URL("../../outbound/api/mcp/app.html", import.meta.url)), "utf8");

const HOST_URL = "http://chat-app.test/";

type Sent = { method: string; params?: Record<string, unknown> };

const HOST = `<!doctype html><html><body style="margin:0"><iframe id="app" sandbox="allow-scripts" style="width:640px;height:900px;border:0"></iframe>
<script>
  window.sent = [];
  window.start = (html, toolName, args, result, pages, capabilities, replies) => {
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
        reply(replies[m.params.name] || { content: [], structuredContent: pages[m.params.arguments.offset] });
      } else if (m.id !== undefined) {
        reply(replies[m.method] || {});
      }
    });
    frame.srcdoc = html;
  };
</script></body></html>`;

async function open(page: Page, tool: string, structured: unknown, opts: { args?: object; pages?: Record<number, unknown>; capabilities?: object; isError?: boolean; text?: string; replies?: Record<string, unknown> } = {}) {
  // From a (stubbed) web address, as a real chat app is: Chrome 158 itself crashes on a sandboxed
  // srcdoc frame inside an about:blank page, which is what page.setContent makes.
  await page.route(HOST_URL, (route) => route.fulfill({ contentType: "text/html", body: HOST }));
  await page.goto(HOST_URL);
  const result = opts.isError ? { isError: true, content: [{ type: "text", text: opts.text }] } : { content: [{ type: "text", text: "{}" }], structuredContent: structured };
  await page.evaluate(
    ([html, name, args, res, pages, caps, replies]) => (window as unknown as { start: (...a: unknown[]) => void }).start(html, name, args, res, pages, caps, replies),
    [APP, tool, opts.args ?? {}, result, opts.pages ?? {}, opts.capabilities ?? { serverTools: {}, openLinks: {} }, opts.replies ?? {}] as const,
  );
  return page.frameLocator("#app");
}

/**
 * Press a button inside the card. Playwright's own click is a real pointer event, and a real
 * pointer event has to be routed by the browser process to the right frame. Real Chrome (CI runs
 * it, `PLAYWRIGHT_CHANNEL=chrome`) puts a sandboxed frame without allow-same-origin in its own
 * process, and there a click can be lost between the browser's idea of where the frame is and the
 * renderer's; the card then never hears it (the flake: a chip or "Mark sent" press that never
 * reaches the host). What these tests check is what the card does when its button is pressed, so
 * wait until the button is there and enabled, then fire the click inside the card's own page.
 */
async function press(button: Locator) {
  await expect(button).toBeVisible();
  await expect(button).toBeEnabled();
  await button.dispatchEvent("click");
}

const sent = (page: Page) => page.evaluate(() => (window as unknown as { sent: Sent[] }).sent);
/** postMessage is asynchronous: wait for the app's message to reach the host. */
const expectSent = (page: Page, message: Sent) => expect.poll(() => sent(page)).toContainEqual(message);

// A lead row as outbound/api/mcp/present.py::lead_row words it.
const LEAD = (n: number, extra: object = {}) => ({
  n, id: `c${n}`, domain: `company-${n}.com`, name: `Company ${n}`, bucket: "Ready for you", state: "Email ready to approve", fit_score: 70 + n, country: "GB",
  contact: `Person ${n}, CTO`, email: "Proven", web_url: `https://app.example/w/acme/leads/c${n}`, ...extra,
});

test("the app shakes hands as the spec says and fits its frame", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_overview", { leads: {}, emails_to_approve: 0, engine: { running: true } });
  await expect(app.getByRole("heading", { name: "Your workspace" })).toBeVisible();
  await expect(app.getByRole("note")).toHaveCount(0);  // a running engine needs no line
  const log = await sent(page);
  const init = log.find((m) => m.method === "ui/initialize");
  expect(init?.params).toMatchObject({ protocolVersion: "2026-01-26", appInfo: { name: "Outbound" }, appCapabilities: { availableDisplayModes: ["inline"] } });
  expect(log.map((m) => m.method)).toContain("ui/notifications/initialized");
  await expect.poll(async () => (await sent(page)).some((m) => m.method === "ui/notifications/size-changed")).toBe(true);
});

test("the overview shows the counts, the engine and the way into the web app", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_overview", {
    workspace: { slug: "acme", name: "Acme Ltd" },
    leads: { "Ready for you": 9, "The engine is on it": 4, "Needs a decision": 3, "Screened out": 11 },
    held: { "Address not proven": 2 },
    emails_to_approve: 7, emails_to_approve_hot: 2,
    setup_needed: ["Connect a mailbox"],
    discovery: { paused_because: "Review is full; discovery waits until some emails are approved or rejected." },
    engine: { running: false, stopped: "The engine is stopped by an admin of this workspace, so nothing new is found or written. Searches you start yourself still run." },
    blockers: ["No mailbox is connected: approved emails wait and nothing reaches anyone until one is (Settings → Mailboxes)."],
    web_url: "https://app.example/w/acme/",
  });
  await expect(app.getByRole("alert")).toContainText("No mailbox is connected");
  await expect(app.getByRole("heading", { name: "Acme Ltd" })).toBeVisible();
  await expect(app.getByText("emails to approve (2 hot)")).toBeVisible();
  await expect(app.getByRole("note")).toContainText("The engine is stopped by an admin of this workspace");
  await expect(app.getByText("needs a decision", { exact: true })).toBeVisible();
  await expect(app.getByText("2 · Address not proven")).toBeVisible();
  await expect(app.getByText("Connect a mailbox")).toBeVisible();
  await expect(app.getByText("Not searching by itself now: Review is full", { exact: false })).toBeVisible();
  await press(app.getByRole("button", { name: "Open in Outbound" }));
  await press(app.getByRole("button", { name: "Show emails to approve" }));
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/" } });
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Show me the emails waiting for approval in Review." }] } });
});

test("a list of leads pages through the same tool", { tag: ["@mcp"] }, async ({ page }) => {
  const first = { items: [LEAD(1), LEAD(2)], total: 3, offset: 0, limit: 2, next_offset: 2 };
  const second = { items: [LEAD(3, { state: "Stopped at research", why: "A data provider's usage limit was reached, so this step could not run.", next_step: "Retry it once the provider's limit resets.", tries: "5 of 5" })], total: 3, offset: 2, limit: 2, next_offset: null };
  const app = await open(page, "outbound_search_leads", first, { args: { hot: true, limit: 2 }, pages: { 2: second } });
  await expect(app.getByText("1–2 of 3")).toBeVisible();
  await expect(app.getByText("Company 1")).toBeVisible();
  await expect(app.getByText("Email ready to approve").first()).toBeVisible();
  await expect(app.getByText("Person 1, CTO · email proven")).toBeVisible();
  await press(app.getByRole("button", { name: "Next" }));
  await expect(app.getByText("3–3 of 3")).toBeVisible();
  await expect(app.getByText("Stopped at research")).toBeVisible();
  await expect(app.getByText("A data provider's usage limit was reached, so this step could not run.")).toBeVisible();
  await expect(app.getByText("Retry it once the provider's limit resets. (5 of 5 tries)", { exact: false })).toBeVisible();
  await expect(app.getByRole("button", { name: "Next" })).toHaveCount(0);
  const call = (await sent(page)).find((m) => m.method === "tools/call");
  expect(call?.params).toEqual({ name: "outbound_search_leads", arguments: { hot: true, limit: 2, offset: 2 } });
  await press(app.getByRole("button", { name: "Ask about it" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Tell me about Company 3 (company_id c3)." }] } });
});

test("without the host's tools or links the app shows the data and no dead buttons", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(1)], total: 5, offset: 0, limit: 1, next_offset: 1 }, { capabilities: {} });
  await expect(app.getByText("Company 1")).toBeVisible();
  await expect(app.getByRole("button", { name: "Next" })).toHaveCount(0);
  await expect(app.getByRole("button", { name: "Open" })).toHaveCount(0);
});

test("one lead shows its people, their addresses, emails and LinkedIn messages", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_lead", {
    id: "c1", name: "Lumen Labs", domain: "lumenlabs.com", state: "Held: Address not proven",
    why: "The address could not be proven.", next_step: "Use Find email again on the lead page.", fit_score: 88, fit_reason: "Series A fintech hiring sales.",
    what_they_do: "Payments for small shops.", fit_checks: [{ check: "Raised a Series A", kind: "must-have", result: "met", evidence: "Announced in May" }],
    people: [{ name: "Ada Park", title: "CEO", email_state: "Proven" }, { name: "Ben Ito", title: "CTO", email_state: "Not proven" }],
    emails: [{ message_id: "m1", subject: "Quick idea for Lumen", state: "Waiting for approval", preview: "Hi Ada…" }],
    linkedin: [{ linkedin_id: "l1", note: "Hi Ada, saw your raise", state: "drafted" }],
    web_url: "https://app.example/w/acme/leads/c1",
  });
  await expect(app.getByRole("heading", { name: "Lumen Labs" })).toBeVisible();
  await expect(app.getByText("🔥 Fit 88")).toBeVisible();
  await expect(app.getByText("Held: Address not proven")).toBeVisible();
  await expect(app.getByText("Use Find email again on the lead page.")).toBeVisible();
  await expect(app.getByText("Raised a Series A")).toBeVisible();
  await expect(app.getByText("Ada Park")).toBeVisible();
  await expect(app.getByText("Email proven", { exact: true })).toBeVisible();
  await expect(app.getByText("Quick idea for Lumen")).toBeVisible();
  await expect(app.getByText("Hi Ada, saw your raise")).toBeVisible();
});

test("emails waiting for review show who they are to and open in Review", { tag: ["@mcp"] }, async ({ page }) => {
  const item = { message_id: "m1", company_id: "c1", company: "Lumen Labs", to: "Ada Park, CEO", subject: "A thought on hiring", preview: "Hi Ada, a short preview of the email…", fit_score: 91, check_this: "The checker flagged something; read it before approving.", web_url: "https://app.example/w/acme/review?message=m1" };
  const app = await open(page, "outbound_list_review_queue", { items: [item], total: 1, offset: 0, limit: 25, next_offset: null });
  await expect(app.getByText("A thought on hiring")).toBeVisible();
  await expect(app.getByText("Check", { exact: true })).toBeVisible();
  await expect(app.getByText("Hi Ada, a short preview of the email…")).toBeVisible();
  await press(app.getByRole("button", { name: "Read it all" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Show me the whole email to Ada Park, CEO at Lumen Labs (message_id m1)." }] } });
  await press(app.getByRole("button", { name: "Open in Review" }));
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/review?message=m1" } });
});

test("text from the web is shown as text, never run as HTML", { tag: ["@mcp"] }, async ({ page }) => {
  const evil = '<img src=x onerror="parent.postMessage({jsonrpc:\'2.0\',method:\'pwned\'},\'*\')">';
  const app = await open(page, "outbound_get_lead", { id: "c1", name: evil, domain: "x.com", state: "New", fit_reason: evil, people: [] });
  await expect(app.getByRole("heading", { name: evil })).toBeVisible();
  await expect(app.locator("img")).toHaveCount(0);
  expect((await sent(page)).some((m) => m.method === "pwned")).toBe(false);
});

test("a refusal from the server is shown plainly", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_lead", null, { isError: true, text: "That does not exist in this workspace." });
  await expect(app.getByText("That does not exist in this workspace.")).toBeVisible();
});

test("LinkedIn messages show who they are for, and Mark sent records it through the host", { tag: ["@mcp"] }, async ({ page }) => {
  const row = (id: string, state: string) => ({ linkedin_id: id, company_id: "c1", note: "Hi Ada, saw your raise", message_preview: "Longer follow-up message", state, person: "Ada Park", title: "CEO", company: "Lumen Labs", profile: "https://www.linkedin.com/in/ada", fit_score: 85, web_url: "https://app.example/w/acme/leads/c1" });
  const app = await open(page, "outbound_list_linkedin_messages", { items: [row("l1", "drafted")], total: 1, offset: 0, limit: 25, next_offset: null }, {
    args: { workspace: "acme" },
    replies: { outbound_mark_linkedin_sent: { content: [], structuredContent: { item: { id: "l1", state: "sent" }, email_held: true } } },
  });
  await expect(app.getByText("To send")).toBeVisible();
  await expect(app.getByText("Hi Ada, saw your raise")).toBeVisible();
  await press(app.getByRole("button", { name: "Mark sent" }));
  await expect(app.getByText("Marked sent. The email to this company now waits.")).toBeVisible();
  await expect(app.getByText("Sent", { exact: true })).toBeVisible();
  await expect(app.getByRole("button", { name: "Mark sent" })).toHaveCount(0);
  await expectSent(page, { method: "tools/call", params: { name: "outbound_mark_linkedin_sent", arguments: { linkedin_id: "l1", workspace: "acme" } } });
  await press(app.getByRole("button", { name: "LinkedIn profile" }));
  await expectSent(page, { method: "ui/open-link", params: { url: "https://www.linkedin.com/in/ada" } });
});

test("a refused Mark sent says why and can be tried again", { tag: ["@mcp"] }, async ({ page }) => {
  const item = { linkedin_id: "l1", company_id: "c1", note: "n", message_preview: "m", state: "drafted", person: "Ada", company: "x.com" };
  const app = await open(page, "outbound_list_linkedin_messages", { items: [item], total: 1, offset: 0, limit: 25, next_offset: null }, {
    replies: { outbound_mark_linkedin_sent: { isError: true, content: [{ type: "text", text: "This connection is read-only, so it cannot change anything." }] } },
  });
  await press(app.getByRole("button", { name: "Mark sent" }));
  await expect(app.getByText("This connection is read-only, so it cannot change anything.")).toBeVisible();
  await expect(app.getByRole("button", { name: "Mark sent" })).toBeEnabled();
});

test("runs list and one run show what happened and what it spent", { tag: ["@mcp"] }, async ({ page }) => {
  const runsApp = await open(page, "outbound_list_runs", { items: [{ id: "r1", what: "Discovery and pipeline run", campaign: "UK fintech", status: "finished, but every lead stopped", outcome: "10 new leads found; 10 stopped.", ai_credits: 2.5, started_at: "2026-12-01T09:00:00Z", web_url: "https://app.example/w/acme/runs/r1" }], total: 1, offset: 0, limit: 25, next_offset: null });
  await expect(runsApp.getByText("Discovery and pipeline run", { exact: true })).toBeVisible();
  await expect(runsApp.getByText("2.5 AI credits")).toBeVisible();
  await expect(runsApp.getByText("10 new leads found; 10 stopped.")).toBeVisible();
  await expect(runsApp.getByText("finished, but every lead stopped")).toBeVisible();
  const runApp = await open(page, "outbound_get_run", {
    run: { id: "r1", what: "Pipeline run", status: "finished", outcome: "3 researched.", ai_credits: 1.2, started_at: "2026-12-01T09:00:00Z" },
    leads: [{ company_id: "c1", company: "Lumen Labs", now: "Stopped", outcome: "stopped", steps: [{ at: "2026-12-01T09:01:00Z", what: "Stopped: A website or data provider did not answer in time.", times: 2 }] }], leads_total: 14,
  });
  await expect(runApp.getByText("Leads (14)")).toBeVisible();
  await expect(runApp.getByText("Stopped: A website or data provider did not answer in time. (2 times)")).toBeVisible();
  await expect(runApp.locator("main")).not.toContainText("hunter");
  await press(runApp.getByRole("button", { name: "Show all its leads" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "List every lead the run r1 moved, held or failed." }] } });
});

test("credits show what is used, what is left and what waits", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_usage", {
    credits: { used: 1576, left: 524, allowance: 2100, renews: "2026-12-31T00:00:00Z" }, plan: "Starter", waiting_for_credits: { research: 3 },
    usage: { plan_name: "Starter", period_end: "2026-12-31T00:00:00Z", access: "full", credits: { monthly: 2000, granted: 100, allowance: 2100, used_milli: 1575500, remaining_milli: 524500 }, waiting_leads: { research: 3, email: 0 } },
    waiting_targets: [{ id: "t1" }, { id: "t2" }],
    web_url: "https://app.example/w/acme/settings?tab=plan",
  });
  await expect(app.getByText("1,576")).toBeVisible();
  await expect(app.getByText("524", { exact: true })).toBeVisible();
  await expect(app.getByText("allowance (100 granted)")).toBeVisible();
  await expect(app.getByText("3 leads at research")).toBeVisible();
  await expect(app.getByText("2 imported targets")).toBeVisible();
});

test("each report draws its own card", { tag: ["@mcp"] }, async ({ page }) => {
  let app = await open(page, "outbound_get_report", { report: "funnel", days: 30, companies_found: 120, judged_against_the_brief: 100, became_leads: 18, became_leads_share: "15%", screening: { "Added as a lead": 18, "Does not fit the brief": 70 }, where_the_leads_are_now: { "Stopped at research": 5 } });
  await expect(app.getByText("15% of the companies found became leads", { exact: false })).toBeVisible();
  await expect(app.getByText("Does not fit the brief")).toBeVisible();
  app = await open(page, "outbound_get_report", { report: "cost", unit: "AI credits", total: 611.1, per_lead: 5.9, leads: 104 });
  await expect(app.getByText("AI credits used")).toBeVisible();
  app = await open(page, "outbound_get_report", { report: "fit", campaign: "UK fintech", min_fit_score: 60, scored: 30, unscored: 2, bands: [{ start: 50, count: 4 }, { start: 90, count: 9 }] });
  await expect(app.getByText("UK fintech · 30 scored, minimum 60")).toBeVisible();
  await expect(app.locator(".chart i")).toHaveCount(2);
  app = await open(page, "outbound_get_report", { report: "daily", review_streak: 3, days: [{ day: "2026-11-30", leads: 4, approved: 2, sent: 1 }] });
  await expect(app.getByText("review streak 3 days", { exact: false })).toBeVisible();
  for (const report of ["funnel", "cost", "quality"]) {
    app = await open(page, "outbound_get_report", { report, days: 30, screening: { "Added as a lead": 1 }, where_the_leads_are_now: { "Waiting to start": 1 }, held: { "Country unknown": 2 } });
    await expect(app.locator("main")).not.toContainText("[object"); // nested parts render as parts, never as text
  }
});

test("the briefing is calm: tiles, three rows a section, See all, empty sections hidden", { tag: ["@mcp"] }, async ({ page }) => {
  const review = (n: number) => ({ message_id: `m${n}`, subject: `Idea ${n}`, company: `Company ${n}`, fit_score: 80 + n, to: `Person ${n}` });
  const app = await open(page, "outbound_get_briefing", {
    workspace: { name: "Acme Ltd" },
    counts: { to_approve: 5, to_approve_hot: 2, linkedin_to_send: 0, need_a_decision: 32, leads: {} },
    review: [1, 2, 3, 4, 5].map(review), linkedin: [],
    decisions: [{ id: "c9", name: "Stuck Co", state: "Held: Country unknown", fit_score: 70 }],
    decisions_by_reason: [
      { state: "Stopped at research", why: "A data provider's usage limit was reached, so this step could not run.", next_step: "Retry it once the provider's limit resets.", count: 31, examples: ["Greptile", "MindFort", "Autosana"] },
      { state: "Held: Country unknown", why: "The country could not be worked out.", next_step: "Set the country on the lead page.", count: 1, examples: ["Stuck Co"] },
    ],
    engine: { running: true }, setup_needed: ["Connect a mailbox"], credits: { used: 298, left: 2, allowance: 300, renews: "2026-12-27T00:00:00Z" },
    links: { home: "https://app.example/w/acme/", review: "https://app.example/w/acme/review", failed_leads: "https://app.example/w/acme/attention" },
  });
  await expect(app.getByText("to approve (2 hot)")).toBeVisible();
  await expect(app.getByText("AI credits left")).toBeVisible();
  await expect(app.getByText("Emails to approve (5)")).toBeVisible();
  await expect(app.getByText("Person 3")).toBeVisible();
  await expect(app.getByText("Person 4")).toHaveCount(0);
  await expect(app.getByText("LinkedIn to send (")).toHaveCount(0);
  await expect(app.getByText("31 · Stopped at research")).toBeVisible();
  await expect(app.getByText("Greptile, MindFort, Autosana and 28 more")).toBeVisible();
  await expect(app.getByText("Retry it once the provider's limit resets.")).toBeVisible();
  await expect(app.getByText("Connect a mailbox")).toBeVisible();
  await expect(app.locator("main")).not.toContainText("[object");
  await press(app.getByRole("button", { name: "See all 5" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Show me all the emails waiting for approval." }] } });
  await press(app.getByRole("button", { name: "Open in Outbound" }).nth(1));
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/review" } });
});

test("a question the chat app will not take is shown to type, never lost", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_overview", { leads: {}, emails_to_approve: 3, engine: { running: true } },
    { replies: { "ui/message": { isError: true } } });
  await press(app.getByRole("button", { name: "Show emails to approve" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Show me the emails waiting for approval in Review." }] } });
  await expect(app.getByRole("status")).toContainText("Type it in the chat: Show me the emails waiting for approval in Review.");
});

test("a company's name opens it in the chat", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(2)], total: 1, offset: 0, limit: 10, showing: "1 of 1" });
  await press(app.getByRole("button", { name: "Company 2", exact: true }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Tell me about Company 2 (company_id c2)." }] } });
});

test("a list says where its page sits", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(1)], total: 37, offset: 0, limit: 10, next_offset: 10, showing: "1 to 10 of 37" });
  await expect(app.getByText("1 to 10 of 37")).toBeVisible();
});

test("a stopped lead reads as an outcome, never as an engine error", { tag: ["@mcp"] }, async ({ page }) => {
  const stopped = LEAD(1, { state: "Stopped at finding the email address", why: "No valid email found for 2 contact(s).", next_step: "Use Find email again on the lead page, or add a person you know.", tries: "5 of 5" });
  let app = await open(page, "outbound_search_leads", { items: [stopped], total: 1, offset: 0, limit: 10, next_offset: null });
  await expect(app.getByText("Stopped at finding the email address")).toBeVisible();
  for (const raw of ["BudgetExceeded", "StageFailure", "tavily", "[object"]) await expect(app.locator("main")).not.toContainText(raw);
  app = await open(page, "outbound_get_lead", { ...stopped, people: [], fit_checks: [] });
  await expect(app.getByText("No valid email found for 2 contact(s).")).toBeVisible();
  for (const raw of ["BudgetExceeded", "StageFailure", "tavily", "[object"]) await expect(app.locator("main")).not.toContainText(raw);
});

test("suggested follow-up questions are chips that ask the chat", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_get_briefing", {
    workspace: { name: "Acme Ltd" }, counts: { to_approve: 2, linkedin_to_send: 0, need_a_decision: 0 }, review: [], linkedin: [], decisions: [],
    blockers: ["No mailbox is connected: approved emails wait and nothing reaches anyone until one is (Settings → Mailboxes)."],
    engine: { running: true }, credits: { left: 0, allowance: 300 }, links: {},
    follow_ups: ["Show me the hot emails waiting for approval", "Why did Greptile stop?"],
  });
  const chips = app.getByRole("group", { name: "Suggested questions" }).getByRole("button");
  await expect(chips).toHaveCount(2);
  await expect(app.getByRole("alert")).toContainText("approved emails wait");
  await press(app.getByRole("button", { name: "Why did Greptile stop?" }));
  await expectSent(page, { method: "ui/message", params: { role: "user", content: [{ type: "text", text: "Why did Greptile stop?" }] } });
});

test("a card with no follow-ups shows no suggestion row", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(1)], total: 1, offset: 0, limit: 10, next_offset: null });
  await expect(app.getByText("Company 1")).toBeVisible();
  await expect(app.getByRole("group", { name: "Suggested questions" })).toHaveCount(0);
});

test("LinkedIn rows warn of an email waiting and count the others at the company", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_list_linkedin_messages", {
    items: [{ linkedin_id: "l1", company_id: "c1", note: "Hi Ada", state: "drafted", person: "Ada Park", company: "Lumen Labs", email_waiting: true, others_here: 2 }],
    total: 1, offset: 0, limit: 10, next_offset: null, follow_ups: ["Which of these also have an email waiting?"],
  });
  await expect(app.getByText("Email waiting", { exact: true })).toBeVisible();
  await expect(app.getByText("+2 more here")).toBeVisible();
  await expect(app.getByRole("button", { name: "Which of these also have an email waiting?" })).toBeVisible();
});

test("a lead a retry cannot fix says so", { tag: ["@mcp"] }, async ({ page }) => {
  const app = await open(page, "outbound_search_leads", { items: [LEAD(1, { state: "No decision-maker found", why: "No decision-maker could be found.", next_step: "Add a person you know on the lead page.", retry_helps: false })], total: 1, offset: 0, limit: 10, next_offset: null });
  await expect(app.getByText("A retry alone won't help")).toBeVisible();
});

test("hot-lead triage counts each next action and opens where it is done", { tag: ["@mcp"] }, async ({ page }) => {
  const rows = [
    { n: 1, id: "c1", name: "Zep AI", fit_score: 100, action: "Approve the email", why: "“A thought” waits in Review.", contact: "Ian Smith", email: "Proven", email_waiting: true, message_id: "m1", do_it_at: "https://app.example/w/acme/review?message=m1", lead_url: "https://app.example/w/acme/leads/c1" },
    { n: 2, id: "c2", name: "Hatchet", fit_score: 97, action: "Send the LinkedIn message", why: "A note to Alex is ready to paste.", linkedin_ready: true, linkedin_to: "Alex", linkedin_id: "l2", do_it_at: "https://app.example/w/acme/leads/c2", lead_url: "https://app.example/w/acme/leads/c2" },
    { n: 3, id: "c3", name: "maritime", fit_score: 83, action: "Add a person", why: "The people found could not be confirmed.", do_it_at: "https://app.example/w/acme/leads/c3", lead_url: "https://app.example/w/acme/leads/c3" },
  ];
  const app = await open(page, "outbound_triage_hot_leads", {
    items: rows, total: 3, offset: 0, limit: 10, next_offset: null,
    counts: { "Approve the email": 1, "Send the LinkedIn message": 1, "Add a person": 1 },
    follow_ups: ["Why did maritime stop?"],
  });
  await expect(app.getByText("Approve the email 1", { exact: true })).toBeVisible();
  await expect(app.getByText("Send the LinkedIn message 1", { exact: true })).toBeVisible();
  await expect(app.getByText("Zep AI")).toBeVisible();
  await expect(app.getByText("The people found could not be confirmed.")).toBeVisible();
  await expect(app.getByRole("button", { name: "Why did maritime stop?" })).toBeVisible();
  await press(app.getByRole("button", { name: "Approve the email" }));
  await expectSent(page, { method: "ui/open-link", params: { url: "https://app.example/w/acme/review?message=m1" } });
});
