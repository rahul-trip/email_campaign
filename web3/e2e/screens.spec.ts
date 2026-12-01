import { createHash, randomBytes } from "node:crypto";
import { addTarget, expect, signIn, test, unique } from "./helpers";

/** The "default" workspace's id, for API calls the page makes with X-Workspace-Id. */
async function workspaceId(page: import("@playwright/test").Page): Promise<string> {
  const me = await (await page.request.get("/api/auth/me")).json();
  return me.workspaces.find((w: { slug: string }) => w.slug === "default").id;
}

test("add leads: check only saves nothing; upload is previewed before import", async ({ page }) => {
  await signIn(page);
  await page.goto("/targets");
  await page.getByLabel("Website or domain").fill(unique("check-only"));
  await page.getByText("Check only, do not save").click();
  await page.getByRole("button", { name: "Check" }).click();
  await expect(page.getByText("Preview only: nothing has been saved.")).toBeVisible();

  await page.getByRole("tab", { name: "Upload a file" }).click();
  const csv = `Website,Country\n${unique("upload-a")},US\n${unique("upload-b")},US\n`;
  await page.getByLabel("Targets file").setInputFiles({ name: "targets.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await expect(page.getByRole("button", { name: "2. Import" })).toBeDisabled();
  await page.getByRole("button", { name: "1. Preview" }).click();
  await expect(page.getByText("Preview only: nothing has been saved.")).toBeVisible();
  await page.getByRole("button", { name: "2. Import" }).click();
  await expect(page.getByText("Imported. The accepted rows are researched within 15 minutes")).toBeVisible();
  await page.getByRole("button", { name: "Start now" }).click();
  await expect(page.getByRole("link", { name: "Follow it" })).toBeVisible();
});

test("a company added by name waits for its website, and confirming it adds the lead", async ({ page }) => {
  await signIn(page);
  const name = `Harbor Light ${Date.now()}`;
  await addTarget(page, { company: name });
  await page.goto("/attention");
  // Show only the websites to confirm: that section is then the first, so it starts open whatever else is waiting.
  await page.getByRole("tab", { name: /^Websites to confirm/ }).click();
  const row = page.getByRole("listitem").filter({ hasText: name });
  const website = unique("harborlight");
  await row.getByLabel("Website for this row").fill(website);
  await row.getByRole("button", { name: "Use this website" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: name })).toHaveCount(0);
  await page.goto(`/leads?q=${website}`);
  await expect(page.getByRole("row").filter({ hasText: website })).toHaveCount(1);
});

test("the header search opens the filtered leads list", async ({ page }) => {
  await signIn(page);
  const domain = unique("findable");
  await addTarget(page, { website: domain, country: "US" });
  // ⌘K opens the palette; its last lead line opens the filtered list.
  await page.keyboard.press("ControlOrMeta+k");
  await page.getByRole("combobox", { name: "Search" }).fill(domain);
  await page.getByRole("option", { name: new RegExp(`Show every lead matching`) }).click();
  await expect(page).toHaveURL(new RegExp(`q=${domain}`));
  await expect(page.getByRole("link", { name: domain }).first()).toBeVisible();
  await expect(page.getByText("1 matching company")).toBeVisible();
});

test("settings: a blank budget means no limit; the profile is confirmed", async ({ page }) => {
  await signIn(page);
  await page.goto("/settings");
  await expect(page.getByText("Setup check").first()).toBeVisible();
  await page.getByRole("tab", { name: "Limits and budget" }).click();
  const budget = page.getByLabel(/Budget per lead/);
  await budget.fill("");
  await page.getByRole("button", { name: "Save limits" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await page.getByRole("tab", { name: "Limits and budget" }).click();
  await expect(budget).toHaveValue("");
  await budget.fill("50");
  await page.getByRole("button", { name: "Save limits" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  await page.getByRole("tab", { name: "Sender profile" }).click();
  await expect(page.getByText("Legal footer")).toBeVisible();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Saved and confirmed.")).toBeVisible();
});

test("policies and privacy: a rule change saves a new version; do-not-contact and forget ask first", async ({ page }) => {
  await signIn(page);
  await page.goto("/compliance");
  const row = page.getByRole("row").filter({ has: page.getByLabel("Rule for SE") });
  const before = Number((await row.getByText(/^version \d+$/).textContent())?.replace("version ", ""));
  await page.getByLabel("Rule for SE").selectOption("consent_required");
  await row.getByRole("button", { name: "Save" }).click();
  await expect(row.getByText(`version ${before + 1}`)).toBeVisible();

  await page.getByRole("tab", { name: /Do not contact/ }).click();
  await page.getByRole("textbox", { name: "Address", exact: true }).fill(`nobody-${Date.now()}@spam-test.com`);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Add to the list" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  await page.getByRole("tab", { name: /Forget a person/ }).click();
  await page.getByLabel("Email address").fill(`gone-${Date.now()}@example-test.com`);
  await page.getByRole("button", { name: "Forget this address…" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Forget permanently" }).click();
  await expect(page.getByText(/now on the do-not-contact list/)).toBeVisible();
});

test("campaigns save", async ({ page }) => {
  await signIn(page);
  await page.goto("/campaigns");
  await page.getByRole("button", { name: "Save campaign" }).first().click();
  await expect(page.getByText("Campaign saved.")).toBeVisible();
});

test("a mailbox is managed from Settings, and the old address lands there", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/mailboxes");
  await expect(page).toHaveURL(/settings\?tab=mailboxes/);
  const card = page.locator("section").filter({ hasText: "sam@quantra-e2e.example" });
  await expect(card.getByText("Default")).toBeVisible();
  await card.getByRole("button", { name: "Pause" }).click();
  await expect(card.getByText("Paused")).toBeVisible();
  await card.getByRole("button", { name: "Resume" }).click();
  await card.getByRole("button", { name: "Who signs" }).click();
  await page.getByLabel("Name").fill("Pat Kim");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(card.getByText("signs as Pat Kim")).toBeVisible();
});

test("connecting an IMAP server on our own network is refused", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/settings?tab=mailboxes");
  await page.getByRole("button", { name: "Any other (IMAP)" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email address", { exact: true }).fill("someone@example.com");
  await dialog.getByLabel("IMAP server", { exact: true }).fill("localhost");
  await dialog.getByLabel("App password", { exact: true }).fill("not-a-real-password");
  await dialog.getByRole("button", { name: "Test and connect" }).click();
  await expect(dialog.getByRole("alert")).toContainText("private or reserved");
});

test("every screen opens without errors, on a laptop and a phone", async ({ page }) => {
  await signIn(page);
  await addTarget(page, { website: unique("smoke"), country: "US" });
  const screens = ["/", "/review", "/attention", "/linkedin", "/leads", "/targets", "/runs", "/reports", "/campaigns", "/settings?tab=mailboxes", "/compliance", "/settings", "/settings?tab=team", "/settings?tab=account"];
  const routes = ["/sign-in", "/forgot-password", ...screens.map((route) => `/w/default${route}`)];
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const route of routes) {
      await page.goto(route);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow, `${route} at ${width}px scrolls sideways`).toBeLessThanOrEqual(1);
    }
  }
  // On a phone the menu opens from the button.
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.getByRole("navigation", { name: "Main" })).toBeInViewport();
});

test("an unknown address shows the not-found page", async ({ page }) => {
  await signIn(page);
  await page.goto("/no-such-page");
  await expect(page.getByText("This page does not exist")).toBeVisible();
});

test("country rules can be switched off for the workspace, with a banner, and back on", async ({ page }) => {
  await signIn(page);
  await page.goto("/compliance");
  await page.getByRole("button", { name: "Switch country rules off…" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Switch off" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Country rules are switched off" })).toBeVisible();
  await page.goto("/leads");
  await expect(page.getByRole("alert").filter({ hasText: "Country rules are switched off" })).toBeVisible();
  await page.goto("/compliance");
  await page.getByRole("button", { name: "Switch country rules back on" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Country rules are switched off" })).toHaveCount(0);
});

test("an admin turns the intake webhook on and sees the secret once", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/settings?tab=integrations");
  await expect(page.getByText("/api/intake/webhook/").first()).toBeVisible();
  await page.getByRole("button", { name: "Turn the webhook on" }).click();
  await expect(page.getByText("whsec_")).toBeVisible();
  await page.reload();
  await expect(page.getByText("whsec_")).toHaveCount(0);
  await expect(page.getByText("A secret is set.")).toBeVisible();
});

test("an admin makes a token for a chat app, sees it once, and revokes it", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/settings?tab=integrations");
  await expect(page.getByText("Chat apps (MCP)")).toBeVisible();
  await expect(page.getByText(/\/mcp$/).first()).toBeVisible();
  const name = unique("laptop");
  await page.getByLabel("Name").fill(name);
  await page.getByRole("button", { name: "Make a token" }).click();
  await expect(page.getByText("Your token. Copy it now: it is not shown again.")).toBeVisible();
  await expect(page.getByLabel("Claude Code command", { exact: true })).toContainText("claude mcp add --transport http outbound");
  await page.reload();
  await expect(page.getByText("Your token. Copy it now")).toHaveCount(0);
  const row = page.getByRole("row", { name: new RegExp(name) });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Read and act");
  const reader = unique("reader");
  await page.getByLabel("Name").fill(reader);
  await page.getByRole("checkbox", { name: "Read only" }).check();
  await page.getByRole("button", { name: "Make a token" }).click();
  await expect(page.getByRole("row", { name: new RegExp(reader) })).toContainText("Read only");
  await row.getByRole("button", { name: "Revoke" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
  await expect(page.getByRole("row", { name: new RegExp(name) })).toHaveCount(0);
});

test("a chat app asks to connect; the admin approves it and later disconnects it", async ({ page }) => {
  await signIn(page);
  const name = unique("Chat");
  const redirect = "https://chat.example/callback";
  const registered = await page.request.post("/register", {
    data: { client_name: name, redirect_uris: [redirect], token_endpoint_auth_method: "none", grant_types: ["authorization_code", "refresh_token"], response_types: ["code"] },
  });
  expect(registered.status()).toBe(201);
  const { client_id } = await registered.json();
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  const query = new URLSearchParams({ response_type: "code", client_id, redirect_uri: redirect, code_challenge: challenge, code_challenge_method: "S256", state: "e2e" });
  const authorized = await page.request.get(`/authorize?${query}`, { maxRedirects: 0 });
  expect(authorized.status()).toBe(302);
  const consent = new URL(authorized.headers()["location"]!);
  expect(consent.pathname).toBe("/connect");

  await page.route("https://chat.example/**", (route) => route.fulfill({ contentType: "text/html", body: "<p>Back in the chat app</p>" }));
  await page.goto(consent.pathname + consent.search);
  await expect(page.getByRole("heading", { name: `Connect ${name}?` })).toBeVisible();
  await expect(page.getByText("chat.example", { exact: true })).toBeVisible();
  await expect(page.getByTestId("connect-app").getByRole("listitem").filter({ hasText: "default" })).toBeVisible();
  await expect(page.getByTestId("connect-app").getByText("Approve or send an email")).toBeVisible();
  await page.getByRole("radio", { name: /Read only/ }).check();
  await expect(page.getByTestId("connect-app").locator("li", { hasText: "Add companies" })).toHaveClass(/line-through/);
  await page.getByRole("button", { name: "Approve" }).click();
  await page.waitForURL(/^https:\/\/chat\.example\/callback\?/);
  const back = new URL(page.url());
  expect(back.searchParams.get("state")).toBe("e2e");

  const tokens = await page.request.post("/token", {
    form: { grant_type: "authorization_code", code: back.searchParams.get("code")!, redirect_uri: redirect, client_id, code_verifier: verifier },
  });
  expect(tokens.status()).toBe(200);

  await page.goto("/w/default/settings?tab=integrations");
  const app = page.getByRole("listitem").filter({ hasText: name });
  await expect(app).toBeVisible();
  await expect(app).toContainText("Read only");
  await app.getByRole("button", { name: "Disconnect" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: name })).toHaveCount(0);
});

test("an admin stops the engine, everyone is told, and a run can still be started", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/runs");
  await page.getByTestId("engine-stop").click();
  await page.getByRole("dialog").getByRole("button", { name: "Stop the engine" }).click();
  await expect(page.getByText("The engine is stopped", { exact: true })).toBeVisible();
  await expect(page.getByText("Automatic discovery waits: the engine is stopped.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start a run now" })).toBeEnabled();
  await page.goto("/w/default/");
  await expect(page.getByText("The engine is stopped", { exact: true })).toBeVisible();
  await page.goto("/w/default/runs");
  await page.getByTestId("engine-start").click();
  await expect(page.getByText("The engine is stopped", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("engine-stop")).toBeVisible();
});

test("the setup guide gives each chat app its steps and the live check sees a connection", async ({ page }) => {
  await signIn(page);
  await page.goto("/w/default/settings?tab=integrations");
  const guide = page.getByTestId("connect-guide");
  await expect(guide.getByText("Add custom connector")).toBeVisible();
  await guide.getByRole("radio", { name: "VS Code" }).click();
  const vscode = await guide.getByRole("link", { name: "Add to VS Code" }).getAttribute("href");
  expect(JSON.parse(decodeURIComponent(vscode!.replace("vscode:mcp/install?", "")))).toMatchObject({ name: "outbound", type: "http" });
  await guide.getByRole("radio", { name: "Cursor" }).click();
  const cursor = new URL((await guide.getByRole("link", { name: "Add to Cursor" }).getAttribute("href"))!);
  expect(JSON.parse(atob(cursor.searchParams.get("config")!)).url).toMatch(/\/mcp$/);
  await guide.getByRole("radio", { name: "Claude Code" }).click();
  await expect(guide.getByText(/claude mcp add --transport http outbound .*\/mcp/)).toBeVisible();
  await guide.getByRole("radio", { name: "Gemini", exact: true }).click();
  await expect(guide.getByText("Add a custom app")).toBeVisible();
  await expect(guide.getByText(/18 or over in the US/)).toBeVisible();
  await guide.getByRole("radio", { name: "Gemini CLI" }).click();
  await expect(guide.getByText(/gemini mcp add --transport http outbound .*\/mcp/)).toBeVisible();
  await expect(guide.getByText("/mcp auth outbound")).toBeVisible();
  expect(JSON.parse((await guide.locator("pre").first().textContent())!).mcpServers.outbound.serverUrl).toMatch(/\/mcp$/);

  await page.getByTestId("mcp-watch").click();
  await expect(page.getByText("Waiting for your chat app…")).toBeVisible();
  const name = unique("Live check");
  const made = await page.request.post("/api/integrations/mcp/tokens", { data: { name }, headers: { "X-Requested-With": "outbound", "X-Workspace-Id": await workspaceId(page) } });
  expect(made.status()).toBe(201);
  const { token, item } = await made.json();
  // A chat app on the 2026-07-28 protocol: no session, the version and method in headers.
  const meta = { "io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientInfo": { name: "e2e", version: "1" }, "io.modelcontextprotocol/clientCapabilities": {} };
  const used = await page.request.post("/mcp", { data: { jsonrpc: "2.0", id: 1, method: "tools/list", params: { _meta: meta } }, headers: { Authorization: `Bearer ${token}`, Accept: "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/list" } });
  expect(used.status()).toBe(200);
  await expect(page.getByText(`Connected: ${name}`)).toBeVisible({ timeout: 15_000 });
  await page.request.delete(`/api/integrations/mcp/tokens/${item.id}`, { headers: { "X-Requested-With": "outbound", "X-Workspace-Id": await workspaceId(page) } });
});

test("admins are invited to connect a chat app once, from Today and the account menu", async ({ page }) => {
  await signIn(page);
  const headers = { "X-Requested-With": "outbound", "X-Workspace-Id": await workspaceId(page) };
  const card = await (await page.request.get("/api/integrations/mcp", { headers })).json();
  for (const t of card.tokens) await page.request.delete(`/api/integrations/mcp/tokens/${t.id}`, { headers });
  for (const a of card.apps) await page.request.delete(`/api/integrations/mcp/apps/${encodeURIComponent(a.client_id)}`, { headers });
  await page.goto("/w/default/");
  const nudge = page.getByTestId("chat-apps-nudge");
  await expect(nudge).toBeVisible();
  await nudge.getByRole("link", { name: "Connect a chat app" }).click();
  await expect(page).toHaveURL(/settings\?tab=integrations/);
  await page.goto("/w/default/");
  await page.getByTestId("chat-apps-nudge").getByRole("button", { name: "Not now" }).click();
  await expect(page.getByTestId("chat-apps-nudge")).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("chat-apps-nudge")).toHaveCount(0);
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("menuitem", { name: "Connect a chat app" }).click();
  await expect(page).toHaveURL(/settings\?tab=integrations/);
});

test("anyone can read how to use Outbound from a chat app", async ({ page }) => {
  await page.goto("/help/chat-apps");
  await expect(page.getByRole("heading", { name: "Use Outbound from your chat app" })).toBeVisible();
  await expect(page.getByTestId("connect-guide")).toBeVisible();
  await expect(page.getByText("“What's waiting for me?”")).toBeVisible();
});
