/**
 * Safety 5: what a role may not do, the app does not offer. Real server: a superadmin looking into
 * the workspace (read only), and a member invited for this run, with the admin as the control that
 * each control looked for really exists.
 */
import type { Locator, Page } from "@playwright/test";
import { addTarget, expect, makeDrafts, OPERATOR, PASSWORD, runEngine, signIn, signInStaff, STAFF, test, track, unique, writes, type Schemas } from "./helpers";

let lead = "";
let run = "";
let skipped = ""; // a lead whose country rule was skipped
let rows: Schemas["CompanyPage"]["items"] = []; // two real rows, shown as failed at two steps
const member = `member@${unique("member")}`;

test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  const api = await signIn(page, OPERATOR);
  await api.write("/api/targets", { website: unique("held"), country: "IN" }); // consent required: held
  const [draft] = await makeDrafts(api, [unique("roles")]);
  lead = draft!.company.id;
  run = await runEngine(api, { mode: "discovery", discover: 2 });
  skipped = await addTarget(api, unique("rule-skipped"));
  await api.write(`/api/companies/${skipped}/policy-skip`, { from_stage: "gate", reason: "They asked us to write" });
  rows = (await api.read<{ items: Schemas["CompanyPage"]["items"] }>("/api/companies?include=summary&limit=2")).items;
  expect(rows).toHaveLength(2);

  await api.write("/api/team/invitations", { email: member, role: "member" });
  const sent = (await (await page.request.get("/e2e/outbox")).json()) as { to: string; text: string }[];
  const token = sent.filter((m) => m.to === member).at(-1)?.text.match(/\/invite\/([\w-]+)/)?.[1];
  expect(token, "the invitation link").toBeTruthy();
  const joiner = await browser.newPage({ baseURL }); // accepting signs that browser in
  const accepted = await joiner.request.post(`/api/auth/invitations/${token}/accept`, {
    data: { name: "Mia", password: PASSWORD, accept_terms: true },
    headers: { "X-Requested-With": "outbound" },
  });
  expect(accepted.ok(), await accepted.text()).toBeTruthy();
  await joiner.close();
  await page.close();
});

/** Open a page and wait for what it reads to arrive. */
async function open(page: Page, path: string) {
  await page.goto(`/w/default${path}`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeAttached();
  await expect(page.locator("main [aria-busy=true]")).toHaveCount(0);
}

// ------------------------------------------------------------------ read-only viewer

/** The first words of a control that changes something. "Skip" alone only reorders this browser's queue. */
const CHANGES =
  /^(approve|archive|restore|delete|do not contact|erase|add\b|save|confirm|start|stop|run\b|invite|send|remove|connect|disconnect|upload|release|research|find|edit|new\b|make|turn|switch|rewrite|write it|not a fit|resume|pause|cancel|reject|skip the|mark|import|request|ask for|create|try .* again|try again|apply|reveal|rule out|check now)/i;

/** The enabled controls on the page that would change something, by their names. */
async function liveControls(page: Page): Promise<string[]> {
  return page.locator("main").evaluate(
    (main, source) => {
      const changes = new RegExp(source, "i");
      const found: string[] = [];
      for (const el of main.querySelectorAll<HTMLElement>("button, input[type=submit], input[type=file], [role=switch]")) {
        if (el.matches(":disabled") || el.getAttribute("aria-disabled") === "true") continue;
        if (el.closest("nav")) continue; // a queue row only chooses which item is shown
        const file = el instanceof HTMLInputElement && el.type === "file";
        if (!file && !el.checkVisibility()) continue;
        const name = (el.getAttribute("aria-label") || el.textContent || (el as HTMLInputElement).value || "").trim().replace(/\s+/g, " ");
        // Tabs and counted filter pills ("Archived 0", "Approve 4") only choose what is shown.
        if (el.getAttribute("role") === "tab" || (el.hasAttribute("aria-pressed") && /\d$/.test(name))) continue;
        if (file || el.getAttribute("role") === "switch" || changes.test(name)) found.push(name || "(file)");
      }
      return found;
    },
    CHANGES.source,
  );
}

const VIEWER_PATHS = [
  "/",
  "/review",
  "/attention",
  "/leads",
  "/leads/$lead",
  "/leads/$skipped",
  "/targets",
  "/runs",
  "/runs/$run",
  "/campaigns",
  "/linkedin",
  "/triage",
  "/reports",
  "/compliance",
  "/compliance?view=policies",
  "/settings?tab=setup",
  "/settings?tab=sender",
  "/settings?tab=mailboxes",
  "/settings?tab=limits",
  "/settings?tab=team",
  "/settings?tab=plan",
];

for (const path of VIEWER_PATHS) {
  test(`a read-only viewer is offered no change on ${path}`, { tag: ["@roles"] }, async ({ page }) => {
    await track(page);
    await signIn(page, STAFF);
    const sent: string[] = [];
    page.on("request", (r) => {
      if (r.url().includes("/api/") && r.method() !== "GET") sent.push(`${r.method()} ${r.url()}`);
    });
    if (path === "/runs/$run") {
      // A company the search left out, which a person with the right could add anyway.
      await page.route(`**/api/runs/${run}/candidates`, (route) =>
        route.fulfill({
          json: [{ id: "c1", run_id: run, name: "Left Out Co", domain: "left-out.example", sources: ["yc"], source_urls: [], description: "", evidence: "", screen_score: 20, rank_score: 20, verdict: "rejected", reason: "Not a fit.", company_id: null }],
        }),
      );
    }
    await open(page, path.replace("$lead", lead).replace("$skipped", skipped).replace("$run", run));
    if (path === "/review") {
      await expect(page.getByText("You are viewing this workspace read-only.")).toBeVisible();
      await expect(page.getByRole("button", { name: /^Approve/ }).first()).toBeDisabled(); // the panel has settled
      await page.keyboard.press("a");
      expect(await writes(page)).toEqual([]);
    }
    // The Records page header's "Add accounts" / "Add a company" link is not offered to a viewer.
    if (path === "/leads") {
      await expect(page.getByRole("main").getByRole("link", { name: /^Add (accounts|a company|companies)$/ })).toHaveCount(0);
    }
    expect(await liveControls(page)).toEqual([]);
    // The top bar's "Add accounts" / "Add companies" link is not offered to a viewer.
    await expect(page.getByRole("banner").getByRole("link", { name: /^Add (accounts|companies)$/ })).toHaveCount(0);
    expect(sent).toEqual([]);
  });
}

/** Show `rows` as failed, one at research and one at writing, so "Try again by step" has something to offer. */
async function failedAtTwoSteps(page: Page) {
  const failed = rows.map((r, i) => ({ ...r, status: "failed", failed_stage: i ? "copy" : "research", failure_kind: "error", hold_reason: null }));
  await page.route(/\/api\/companies\?.*bucket=decision/, async (route) => {
    const response = await route.fetch();
    const body = (await response.json()) as { items: unknown[]; total: number };
    return route.fulfill({ response, json: { ...body, items: failed, total: failed.length } });
  });
}
const byStep = (page: Page) => page.getByRole("main").getByText("Try again by step:");

test("a read-only viewer is offered no Try again by step on failed leads", { tag: ["@roles", "@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page, STAFF);
  await failedAtTwoSteps(page);
  await open(page, "/attention?tab=failed");
  await expect(page.getByRole("tab", { name: /^Failed · 2/ })).toBeVisible();
  await expect(byStep(page)).toHaveCount(0);
  expect(await liveControls(page)).toEqual([]);
  expect(await writes(page)).toEqual([]);
});

test("a read-only viewer who selects leads is offered no Archive, Try again or Find more people", { tag: ["@roles", "@records"] }, async ({ page }) => {
  await track(page);
  await signIn(page, STAFF);
  await open(page, "/leads");
  await page.getByRole("main").getByRole("checkbox").nth(1).check();
  const bar = page.getByRole("region", { name: "Selected" });
  await expect(bar).toBeVisible();
  await expect(bar.getByRole("button", { name: /^(Archive|Try again|Find more people)/ })).toHaveCount(0);
  expect(await liveControls(page)).toEqual([]);
  expect(await writes(page)).toEqual([]);
});

test("a read-only viewer sees the skipped country rule but is offered no change to it", { tag: ["@roles", "@holds"] }, async ({ page }) => {
  await track(page);
  await signIn(page, STAFF);
  await open(page, `/leads/${skipped}`);
  const card = page.getByRole("region", { name: "Country rule" });
  await expect(card.getByText(/^Skipped from/)).toBeVisible();
  await expect(card.getByRole("button")).toHaveCount(0);
});

// ------------------------------------------------------------------ member

type AdminOnly = { what: string; path: () => string; control: (page: Page) => Locator };
const main = (page: Page) => page.getByRole("main");
const ADMIN_ONLY: AdminOnly[] = [
  { what: "deleting a lead", path: () => `/leads/${lead}`, control: (p) => main(p).getByRole("button", { name: /^Delete this / }) },
  { what: "erasing a person", path: () => "/compliance", control: (p) => main(p).getByRole("button", { name: "Erase this person" }) },
  { what: "stopping the engine", path: () => "/runs", control: (p) => main(p).getByRole("button", { name: /(Stop|Start) the engine/ }) },
  { what: "switching automatic searches", path: () => "/runs", control: (p) => main(p).getByRole("switch", { name: "Automatic searches" }) },
  { what: "editing a country rule", path: () => "/compliance?view=policies", control: (p) => main(p).getByRole("button", { name: /^(Add a country|Edit |Switch off)/ }) },
  { what: "skipping a country rule", path: () => "/attention", control: (p) => main(p).getByRole("button", { name: /^Skip the country rule/ }) },
  { what: "skipping the country rule on a record", path: () => `/leads/${lead}`, control: (p) => main(p).getByRole("button", { name: /^Skip the country rule for this/ }) },
  { what: "applying a skipped country rule again", path: () => `/leads/${skipped}`, control: (p) => main(p).getByRole("button", { name: "Apply the rule again" }) },
  { what: "saving the sender profile", path: () => "/settings?tab=sender", control: (p) => main(p).getByRole("button", { name: "Confirm and save" }) },
  { what: "saving sending limits", path: () => "/settings?tab=limits", control: (p) => main(p).getByRole("button", { name: "Save limits" }) },
  { what: "inviting people", path: () => "/settings?tab=team", control: (p) => main(p).getByRole("button", { name: "Send invitation" }) },
  { what: "making a webhook secret", path: () => "/settings?tab=webhook", control: (p) => main(p).getByRole("button", { name: /(Turn the webhook on|Make a new secret)/ }) },
  { what: "making an API token", path: () => "/settings?tab=tokens", control: (p) => main(p).getByRole("button", { name: "Make a token" }) },
];

for (const { what, path, control } of ADMIN_ONLY) {
  test(`${what} is offered to an admin and not to a member`, { tag: ["@roles"] }, async ({ page, browser, baseURL }) => {
    await track(page);
    await signIn(page, OPERATOR);
    await open(page, path());
    // Some start disabled until a field is filled: offered means it is on the page.
    await expect(control(page).first(), "the admin's control").toBeVisible();

    const other = await browser.newPage({ baseURL });
    await track(other);
    await signIn(other, member);
    await open(other, path());
    const found = control(other);
    for (let i = 0; i < (await found.count()); i++) await expect(found.nth(i)).toBeDisabled();
    await other.close();
  });
}

// ------------------------------------------------------------------ what a member may do

/** The work a member does: offered to them as to an admin. */
const MEMBER_MAY: { what: string; path: string; prepare?: (page: Page) => Promise<void>; control: (page: Page) => Locator }[] = [
  { what: "Try again by step", path: "/attention?tab=failed", prepare: failedAtTwoSteps, control: (p) => main(p).getByRole("button", { name: /^Research \(1\)$/ }) },
  {
    what: "Find more people for selected leads",
    path: "/leads",
    prepare: async (p) => {
      await main(p).getByRole("checkbox").nth(1).check();
    },
    control: (p) => p.getByRole("region", { name: "Selected" }).getByRole("button", { name: /^Find more people/ }),
  },
  { what: "Find more people by role on a lead", path: `/leads/$lead`, control: (p) => main(p).getByText("Find more people by role") },
];

for (const { what, path, prepare, control } of MEMBER_MAY) {
  test(`${what} is offered to a member`, { tag: ["@roles"] }, async ({ page }) => {
    await track(page);
    await signIn(page, member);
    const at = path.replace("$lead", lead);
    if (prepare && at.startsWith("/attention")) await prepare(page);
    await open(page, at);
    if (prepare && !at.startsWith("/attention")) await prepare(page);
    await expect(control(page).first()).toBeVisible();
    expect(await writes(page)).toEqual([]);
  });
}

test("Try again by step asks first and retries only that step's leads", { tag: ["@roles"] }, async ({ page }) => {
  await track(page);
  await signIn(page, member);
  await failedAtTwoSteps(page);
  const bodies: unknown[] = [];
  await page.route("**/api/companies/retry", (route) => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({ json: { retried: 1, skipped: 0 } });
  });
  await open(page, "/attention?tab=failed");
  await expect(byStep(page)).toBeVisible();
  await main(page).getByRole("button", { name: "Writing (1)" }).click();
  const dialog = page.getByRole("dialog", { name: /^Try 1 \w+ at writing again\?$/ });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await writes(page)).toEqual([]);
  await main(page).getByRole("button", { name: "Writing (1)" }).click();
  await dialog.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => bodies.length).toBe(1);
  expect(bodies).toEqual([{ company_ids: [rows[1]!.id] }]);
});

// ------------------------------------------------------------------ the admin console: staff only

test("a workspace admin who is not staff is offered nothing in the admin console", { tag: ["@roles", "@admin"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page, OPERATOR);
  for (const path of ["/admin/vendors", `/admin/customers/${api.workspace.id}`]) {
    await page.goto(path, { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("button", { name: /^(Reveal|Stop automatic work|Start automatic work)$/ })).toHaveCount(0);
  }
  expect(await writes(page)).toEqual([]);
});

test("staff reveal a vendor key only when asked, and once", { tag: ["@roles", "@admin"] }, async ({ page }) => {
  await track(page);
  await signInStaff(page);
  let revealed = 0;
  let vendorGroup = "";
  await page.route("**/api/admin/vendors", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = (await response.json()) as Schemas["VendorsOut"];
    const first = body.vendors[0]!;
    first.keys = [{ slot: 1, key: "sk-…abcd", set_at: new Date().toISOString(), set_by: null, state: "ok", version: 1, can_roll_back: false }];
    first.source = "database" as Schemas["VendorOut"]["source"];
    vendorGroup = first.role;
    return route.fulfill({ response, json: body });
  });
  await page.route(/\/api\/admin\/vendors\/[^/]+\/reveal/, (route) => {
    revealed += 1;
    return route.fulfill({ json: { key: "a stand-in, not a key" } });
  });
  await page.goto("/admin/vendors", { waitUntil: "networkidle" });
  await expect(page.getByRole("button", { name: new RegExp(`^${vendorGroup}`) })).toHaveAttribute("aria-expanded", "true"); // a group with keys opens by itself
  const reveal = page.getByRole("button", { name: "Reveal" }).first();
  await expect(reveal).toBeVisible();
  expect(revealed).toBe(0);
  await reveal.click();
  const dialog = page.getByRole("dialog");
  expect(revealed).toBe(0);
  await dialog.getByRole("textbox").fill("reveal");
  await dialog.getByRole("button", { name: "Show the key" }).click();
  await expect(dialog.getByText("This view is recorded in the audit log.")).toBeVisible();
  await expect(dialog.getByText("a stand-in, not a key")).toBeVisible();
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(dialog).toBeHidden();
  expect(revealed).toBe(1);
  expect(await writes(page, /reveal/)).toHaveLength(1);
});

test("a member who adds a lead is offered Start now, which starts one run of what is here", { tag: ["@roles"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page, member);
  await open(page, "/targets");
  await main(page).getByRole("textbox", { name: /website, work email or LinkedIn profile$/ }).fill(unique("start-now"));
  await main(page).getByRole("button", { name: /^Add / }).click();
  const start = main(page).getByRole("button", { name: "Process what I added" });
  await expect(start).toBeVisible();
  const sent = page.waitForResponse((r) => r.url().endsWith("/api/runs") && r.request().method() === "POST");
  await start.click();
  const answer = await sent;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toEqual({ mode: "manual" });
  await expect(main(page).getByRole("link", { name: "Follow it" })).toBeVisible();
  expect(await writes(page, /\/api\/runs$/)).toEqual(["POST /api/runs"]);
  // Let the run finish before the next test starts one of its own.
  const { id } = (await answer.json()) as Schemas["RunOut"];
  await expect.poll(async () => (await api.read<Schemas["RunOut"]>(`/api/runs/${id}`)).status, { timeout: 30_000 }).toMatch(/succeeded|failed|cancelled/);
});
