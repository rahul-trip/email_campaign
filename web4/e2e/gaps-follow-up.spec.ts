/**
 * Follow-up gap coverage (TEST-GAPS 8, 10, 11, 12 + review rewrite/claim removal, DNC CSV upload,
 * job-seeker record extras, Accounts contact line, and Today auto-discovery waiting line).
 * Uses real backend routes where available and clean, scoped route mocks for states/endpoints
 * that require simulated errors, limits, or job-seeker artifacts without mutating shared defaults.
 */
import type { Page } from "@playwright/test";
import {
  addTarget,
  asJobSeeker,
  expect,
  leadOf,
  makeDrafts,
  PASSWORD,
  runEngine,
  serveQueue,
  signIn,
  signInStaff,
  standIn,
  test,
  track,
  unique,
  writes,
  type ReviewItem,
  type Schemas,
  type Session,
} from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

// Ignore any in-flight route.fetch() triggered by background query invalidations during teardown.
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

/** Create an isolated workspace for the signed-in operator so the default workspace stays untouched. */
async function createWorkspace(api: Session, stem: string, kind: "seller" | "job_seeker") {
  const name = `${stem} ${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  return api.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name, kind });
}

/** Build a proof page payload for a job-seeker company record. */
function makeProofPage(state: "draft" | "published" | "withdrawn" = "published", rowVersion = 1): Schemas["ProofPageOut"] {
  return {
    state,
    live: state === "published",
    address: "https://pages.example/p/default/proof-gap-tok",
    published_at: state === "published" ? "2026-12-01T10:00:00Z" : null,
    withdrawn_at: state === "withdrawn" ? "2026-12-07T10:00:00Z" : null,
    row_version: rowVersion,
    views: state === "published" ? 4 : 0,
    can_restore: false,
    warnings: [],
    limits: {
      noticed: 400,
      looking_for: 300,
      ask: 200,
      done: { max: 3, title: 100, text: 400, match: 200, metric: { value: 20, label: 60 }, how: { problem: 200, did: 200, tradeoff: 200 } },
      figures: { max: 4, value: 20, label: 60 },
      shared_tech: { max: 8, name: 40 },
      record: { items: 6, unit: 40, label: 60, value: 20 },
      open_roles: { max: 5, title: 100 },
      links: { max: 5, detail: 120 },
    },
    content: {
      person: "Alex Rowe",
      headline: "Backend engineer",
      company: "Proof Gap Co",
      noticed: "Original noticed text.",
      looking_for: "Backend roles.",
      ask: "Could we talk for 15 minutes?",
      done: [{ title: "Grid forecasting", text: "Cut day-ahead forecast error.", metric: { value: "20%", label: "less error" } }],
      figures: [{ value: "7", label: "years in Python" }],
      record: null,
      facts: [],
      facts_hidden: [],
      links: [],
      shared_tech: [],
      open_roles: [],
      noticed_sources: [],
      edited: [],
    },
  };
}

// ------------------------------------------------------------------ 1. Onboarding & gates (TEST-GAPS 8)

test("onboarding: reload keeps the step and locally typed draft without saving prematurely", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const ws = await createWorkspace(api, "Onboard Reload", "seller");

  await page.goto(`/w/${ws.slug}/onboarding`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1, name: "Welcome to Outbound" })).toBeVisible();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await expect(page).toHaveURL(/\/onboarding\?step=1/);
  await expect(page.getByText("Step 1 of 5")).toBeVisible();

  await page.getByLabel("Company website").fill("acme-reload.example");
  await page.getByRole("textbox", { name: "Company name" }).fill("Acme Reload");
  expect(await writes(page)).toEqual([]);

  // Reloading on step 1 keeps both the URL step and the local draft in localStorage.
  await page.reload({ waitUntil: "networkidle" });
  await expect(page).toHaveURL(/\/onboarding\?step=1/);
  await expect(page.getByLabel("Company website")).toHaveValue("acme-reload.example");
  await expect(page.getByRole("textbox", { name: "Company name" })).toHaveValue("Acme Reload");
  expect(await writes(page)).toEqual([]);

  // Confirming and continuing saves the profile and moves to step 2; reloading stays on step 2.
  await page.getByRole("checkbox", { name: /Everything here is true/ }).check();
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/settings/sender-profile") && r.request().method() === "PUT");
  await page.getByRole("button", { name: /Continue to Ideal Customer Profile/ }).click();
  expect((await saved).ok()).toBe(true);
  await expect(page).toHaveURL(/\/onboarding\?step=2/);
  await expect(page.getByText("Step 2 of 5")).toBeVisible();

  await page.reload({ waitUntil: "networkidle" });
  await expect(page).toHaveURL(/\/onboarding\?step=2/);
  await expect(page.getByText("Step 2 of 5")).toBeVisible();
});

test("customer campaign gate: template fills the form, Save campaign writes it and clears the gate", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const ws = await createWorkspace(api, "Seller Gate", "seller");

  await page.goto(`/w/${ws.slug}/`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1, name: "Create your campaign" })).toBeVisible();

  await page.getByRole("button", { name: "Use this: UK fintech finance leaders" }).click();
  await expect(page.getByRole("textbox", { name: "Campaign name" })).toHaveValue("UK fintech finance leaders");

  const saveWait = page.waitForResponse(
    (r) => /\/api\/settings\/campaigns(\/[^/]+)?$/.test(new URL(r.url()).pathname) && ["POST", "PATCH"].includes(r.request().method()),
  );
  await page.getByRole("button", { name: "Save campaign" }).click();
  const answer = await saveWait;
  expect(answer.ok()).toBe(true);
  expect(answer.request().postDataJSON()).toMatchObject({
    name: "UK fintech finance leaders",
    target_titles: ["CFO", "VP Finance", "Head of FP&A", "Finance Director"],
  });

  await expect(page.getByText("Campaign saved")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Your desk" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "Create your campaign" })).toHaveCount(0);
});

test("job campaign gate: saving search sends seeker preferences and campaign, then clears the gate", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const ws = await createWorkspace(api, "Job Gate", "job_seeker");

  // Make sources/profile/signature appear complete before campaign save, then pass through real setup after save.
  let campaignSaved = false;
  await page.route("**/api/setup", async (route) => {
    const response = await route.fetch();
    const setup = (await response.json()) as Schemas["SetupOut"];
    if (!campaignSaved) {
      setup.items = setup.items.map((item) =>
        item.key === "sources" || item.key === "profile" || item.key === "signature" ? { ...item, status: "ok" } : item,
      );
    }
    return route.fulfill({ response, json: setup });
  });

  await page.goto(`/w/${ws.slug}/`, { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1, name: "What are you looking for?" })).toBeVisible();

  await page.getByRole("button", { name: "Funded AI startups, backend, remote" }).click();

  const prefsWait = page.waitForResponse((r) => r.url().endsWith("/api/settings/seeker-preferences") && r.request().method() === "PATCH");
  const campaignWait = page.waitForResponse(
    (r) => /\/api\/settings\/campaigns(\/[^/]+)?$/.test(new URL(r.url()).pathname) && ["POST", "PATCH"].includes(r.request().method()),
  );
  await page.getByRole("button", { name: "Save my search" }).click();

  const prefsRes = await prefsWait;
  expect(prefsRes.ok()).toBe(true);
  expect(prefsRes.request().postDataJSON()).toEqual({ roles_sought: ["Backend Engineer"] });

  const campaignRes = await campaignWait;
  expect(campaignRes.ok()).toBe(true);
  campaignSaved = true;
  const campaignBody = campaignRes.request().postDataJSON() as { target_titles: string[]; icp_description: string };
  expect(campaignBody.target_titles).toEqual(["CTO", "VP Engineering", "Head of Engineering", "Founder"]);
  expect(campaignBody.icp_description).toContain("Roles I want: Backend Engineer.");

  await expect(page.getByRole("heading", { level: 1, name: "Your desk" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "What are you looking for?" })).toHaveCount(0);
});

// ------------------------------------------------------------------ 2. Proof editor & take down (TEST-GAPS 10)

/** Stateful mock for a company's proof page endpoints (`/proof-page`, `/choices`, `/withdraw`). */
async function mockProofEndpoints(page: Page, companyId: string, initialState: "draft" | "published" = "published") {
  let current = makeProofPage(initialState, 1);
  let forceConflict = false;
  const putBodies: Schemas["ProofPageEditIn"][] = [];
  let withdrawCalls = 0;

  await page.route(`**/api/companies/${companyId}/proof-page/choices`, (route) => route.fulfill({ json: { achievements: [] } }));
  await page.route(`**/api/companies/${companyId}/proof-page/withdraw`, (route) => {
    withdrawCalls += 1;
    current = { ...current, state: "withdrawn", live: false, withdrawn_at: new Date().toISOString() };
    return route.fulfill({ json: current });
  });
  await page.route(`**/api/companies/${companyId}/proof-page`, async (route) => {
    const method = route.request().method();
    if (method === "GET") return route.fulfill({ json: current });
    if (method === "PUT") {
      const body = route.request().postDataJSON() as Schemas["ProofPageEditIn"];
      putBodies.push(body);
      if (forceConflict) return route.fulfill({ status: 409, json: { detail: "Version conflict" } });
      const edited = new Set(current.content.edited ?? []);
      const nextContent = { ...current.content };
      if (typeof body.noticed === "string") {
        nextContent.noticed = body.noticed;
        edited.add("noticed");
      }
      if (typeof body.looking_for === "string") {
        nextContent.looking_for = body.looking_for;
        edited.add("looking_for");
      }
      if (typeof body.ask === "string") {
        nextContent.ask = body.ask;
        edited.add("ask");
      }
      nextContent.edited = [...edited];
      current = { ...current, row_version: current.row_version + 1, content: nextContent };
      return route.fulfill({ json: current });
    }
    return route.fallback();
  });

  return {
    setConflict: (v: boolean) => {
      forceConflict = v;
    },
    putBodies,
    getWithdrawCalls: () => withdrawCalls,
  };
}

test("proof editor: edit, save, reload keeps changes; 409 conflict keeps edits and shows conflict message", { tag: ["@proof", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("proof-edit"));
  await asJobSeeker(page);
  const mock = await mockProofEndpoints(page, id, "published");

  await page.goto(`/w/default/leads/${id}/page`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Edit What I noticed" }).click();
  const noticedField = page.getByRole("textbox", { name: "What I noticed about them" });
  await noticedField.fill("Updated Leeds expansion note.");

  await expect(page.getByText("Unsaved changes")).toBeVisible();
  const saveButton = page.getByRole("button", { name: "Save", exact: true });
  await expect(saveButton).toBeEnabled();
  await saveButton.click();

  await expect.poll(() => mock.putBodies.length).toBe(1);
  expect(mock.putBodies[0]).toEqual({ row_version: 1, noticed: "Updated Leeds expansion note." });
  await expect(page.getByText("Page saved.")).toBeVisible();
  await expect(page.getByText("Yours", { exact: true }).first()).toBeVisible();

  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByText("Updated Leeds expansion note.").first()).toBeVisible();

  // 409 conflict keeps user's typed edits and displays the conflict banner.
  mock.setConflict(true);
  await page.getByRole("button", { name: "Edit What I noticed" }).click();
  await page.getByRole("textbox", { name: "What I noticed about them" }).fill("Conflicting local edit.");
  await saveButton.click();

  await expect(page.getByText("This page changed in another tab")).toBeVisible();
  await expect(page.getByText("Nothing was saved. Load the newer page; what you changed here stays.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "What I noticed about them" })).toHaveValue("Conflicting local edit.");

  mock.setConflict(false);
  await page.getByRole("button", { name: "Load the newer page" }).click();
  await expect(page.getByText("This page changed in another tab")).toBeHidden();
  await expect(page.getByText("Loaded. What you changed here is kept. Save to use it.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "What I noticed about them" })).toHaveValue("Conflicting local edit.");
});

test("proof page take down asks for confirmation, sends withdraw, and shows taken-down state", { tag: ["@proof", "@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("proof-takedown"));
  await asJobSeeker(page);
  const mock = await mockProofEndpoints(page, id, "published");

  await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
  const section = page.locator('section[aria-labelledby="proof"]');
  await expect(section.getByText("Live", { exact: true })).toBeVisible();

  await section.getByRole("button", { name: "Take it down" }).click();
  const dialog = page.getByRole("dialog", { name: "Take this page down for good?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(mock.getWithdrawCalls()).toBe(0);

  await section.getByRole("button", { name: "Take it down" }).click();
  await dialog.getByRole("button", { name: "Take it down" }).click();
  await expect.poll(() => mock.getWithdrawCalls()).toBe(1);

  await expect(section.getByText("Taken down", { exact: true })).toBeVisible();
  await expect(section.getByText(/Its address no longer works and never will again\./)).toBeVisible();
  await expect(section.getByRole("button", { name: "Take it down" })).toHaveCount(0);
  await expect(section.getByRole("link", { name: "Edit page" })).toHaveCount(0);

  await page.goto(`/w/default/leads/${id}/page`, { waitUntil: "networkidle" });
  await expect(page.getByText("This page is taken down")).toBeVisible();
});

// ------------------------------------------------------------------ 3. Out-of-credits & Resume (TEST-GAPS 12)

test("low and zero credits banners and Plan tab waiting-for-credits breakdown", { tag: ["@credits", "@holds"] }, async ({ page }) => {
  await track(page);
  await signIn(page);

  let mode: "low" | "zero" = "low";
  await page.route("**/api/usage", async (route) => {
    const response = await route.fetch();
    const real = (await response.json()) as Schemas["UsageOut"];
    const patched: Schemas["UsageOut"] =
      mode === "low"
        ? {
            ...real,
            credits: { monthly: 100, granted: 0, allowance: 100, used_milli: 85_000, remaining_milli: 15_000 },
            waiting_leads: {},
            waiting_rows: 0,
          }
        : {
            ...real,
            credits: { monthly: 100, granted: 0, allowance: 100, used_milli: 100_000, remaining_milli: 0 },
            waiting_leads: { research: 2 },
            waiting_rows: 1,
          };
    return route.fulfill({ response, json: patched });
  });

  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByText("15 AI credits left. Searches pause when they reach zero.")).toBeVisible();

  await page.goto("/w/default/settings?tab=plan", { waitUntil: "networkidle" });
  await expect(page.getByText("15 left of 100")).toBeVisible();
  await expect(page.getByText("85% used")).toBeVisible();

  mode = "zero";
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByText("You are out of AI credits. Searches pause until credits refill; drafts already written are safe.")).toBeVisible();
  await expect(page.getByText("All used", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Waiting for credits" })).toBeVisible();
  // Plan.tsx renders workspace record noun ("accounts") rather than "leads", with stage in <strong>.
  await expect(page.locator("li").filter({ hasText: "2 companies waiting at Research" })).toBeVisible();
  await expect(page.getByText("1 you added is waiting to be added")).toBeVisible();
});

test("NeedsYou Credits tab shows waiting rows and Resume sends resume call", { tag: ["@credits", "@holds"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("credits-wait"));
  const { company } = await leadOf(api, id);
  const waitingRow = { ...company, status: "new", waiting_for_credits: true, credit_wait_step: "research" };

  await page.route("**/api/usage", async (route) => {
    const response = await route.fetch();
    const real = (await response.json()) as Schemas["UsageOut"];
    return route.fulfill({
      response,
      json: {
        ...real,
        credits: { monthly: 100, granted: 0, allowance: 100, used_milli: 100_000, remaining_milli: 0 },
        waiting_leads: { research: 1 },
        waiting_rows: 1,
      },
    });
  });
  await page.route(/\/api\/companies\?.*waiting_for_credits=true/, (route) =>
    route.fulfill({ json: { items: [waitingRow], total: 1 } }),
  );
  let resumed = 0;
  await page.route(`**/api/companies/${id}/resume`, (route) => {
    resumed += 1;
    return route.fulfill({ json: { ...company, waiting_for_credits: false } });
  });

  await page.goto("/w/default/attention?tab=credits", { waitUntil: "networkidle" });
  await expect(page.getByRole("tab", { name: "Credits · 2" })).toBeVisible();
  // NeedsYou.tsx renders "also waiting for credits." when added rows are queued.
  await expect(page.getByText(/1 you added is also waiting for credits\./)).toBeVisible();
  await expect(page.getByText("Paused before research, waiting for AI credits.")).toBeVisible();

  const card = page.locator("li").filter({ hasText: company.domain });
  await card.getByRole("button", { name: "Resume", exact: true }).click();
  await expect.poll(() => resumed).toBe(1);
  expect(await writes(page, new RegExp(`/api/companies/${id}/resume$`))).toEqual([`POST /api/companies/${id}/resume`]);
});

test("NeedsYou Resume at sends the chosen status on release-hold", { tag: ["@credits", "@holds"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const id = await addTarget(api, unique("resume-at"), "IN");
  await runEngine(api);
  const { company } = await leadOf(api, id);
  const heldNeedsOp = { ...company, status: "held", hold_reason: "needs_operator" };

  await page.route(/\/api\/companies\?.*bucket=decision/, (route) =>
    route.fulfill({ json: { items: [heldNeedsOp], total: 1 } }),
  );
  const bodies: unknown[] = [];
  await page.route(`**/api/companies/${id}/release-hold`, (route) => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({ json: { ...company, status: "contacts_found", hold_reason: null } });
  });

  await page.goto("/w/default/attention", { waitUntil: "networkidle" });
  const card = page.locator("li").filter({ hasText: company.domain });
  await expect(card.getByText("Needs check")).toBeVisible();
  // If another needs_operator lead happened to be first, open this card's Resume… drawer.
  const openBtn = card.getByRole("button", { name: "Resume…" });
  if (await openBtn.isVisible()) await openBtn.click();

  await card.getByRole("radio", { name: "Email" }).click();
  await card.getByRole("button", { name: "Resume", exact: true }).click();
  await expect.poll(() => bodies.length).toBe(1);
  expect(bodies).toEqual([{ resume_to: "contacts_found" }]);
});

// ------------------------------------------------------------------ 4. Admin gaps (TEST-GAPS 11)

test("platform-admin (non-superadmin) sees Plans read-only with Read-only badge and no edit controls", { tag: ["@admin", "@roles"] }, async ({ page, browser, baseURL }) => {
  await track(page);
  await signInStaff(page);

  // unique("admin") returns a domain, so form a valid email with @.
  const email = `padmin@${unique("admin")}`;
  const invited = await page.request.post("/api/admin/invitations", { data: { email }, headers: WRITE });
  expect(invited.ok(), await invited.text()).toBe(true);

  const outbox = (await (await page.request.get("/e2e/outbox")).json()) as { to: string; text: string }[];
  const token = outbox.filter((m) => m.to === email).at(-1)?.text.match(/\/invite\/([\w-]+)/)?.[1];
  expect(token, "platform invitation token").toBeTruthy();

  const acceptPage = await browser.newPage({ baseURL });
  const accepted = await acceptPage.request.post(`/api/auth/invitations/${token}/accept`, {
    data: { name: "Pat Admin", password: PASSWORD, accept_terms: true },
    headers: WRITE,
  });
  expect(accepted.ok(), await accepted.text()).toBe(true);
  const meRes = await acceptPage.request.get("/api/auth/me");
  const createdUser = (await meRes.json()) as Schemas["Me"];
  await acceptPage.close();

  const promoted = await page.request.put(`/api/admin/users/${createdUser.user.id}/platform-role`, {
    data: { role: "admin" },
    headers: WRITE,
  });
  expect(promoted.ok(), await promoted.text()).toBe(true);

  // Sign in as the non-superadmin platform admin and open /admin/plans.
  const login = await page.request.post("/api/auth/login", { data: { email, password: PASSWORD }, headers: WRITE });
  expect(login.ok()).toBe(true);

  await page.goto("/admin/plans", { waitUntil: "networkidle" });
  await expect(page.getByText("Read-only", { exact: true })).toBeVisible();
  await expect(page.getByText("Plans are for a superadmin")).toBeVisible();
  await expect(page.getByText(/One AI credit =/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^(New plan|Edit|Make default|Save rate)$/ })).toHaveCount(0);
  expect(await writes(page)).toEqual([]);
});

test("engine kill switch on Admin Overview requires typed confirmation", { tag: ["@admin", "@roles", "@engine"] }, async ({ page }) => {
  await track(page);
  await signInStaff(page);

  const settingsUrl = "/api/admin/settings";
  try {
    await page.goto("/admin", { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { name: "Engine: running for all workspaces" })).toBeVisible();

    const stopBtn = page.getByRole("button", { name: "Stop the engine for everyone" });
    await stopBtn.click();
    const dialog = page.getByRole("dialog", { name: "Stop the engine for everyone" });
    const confirm = dialog.getByRole("button", { name: "Stop the engine" });
    const typed = dialog.getByRole("textbox", { name: /Type “Stop the engine for everyone” to confirm/ });

    await expect(confirm).toBeDisabled();
    for (const wrong of ["stop the engine for everyone", "Stop the engine", "Stop the engine for everyone!"]) {
      await typed.fill(wrong);
      await expect(confirm).toBeDisabled();
    }
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toBeHidden();
    expect(await writes(page)).toEqual([]);

    await stopBtn.click();
    await typed.fill("Stop the engine for everyone");
    await expect(confirm).toBeEnabled();
    const stopResWait = page.waitForResponse((r) => r.url().endsWith(settingsUrl) && r.request().method() === "PATCH");
    await confirm.click();
    const stopRes = await stopResWait;
    expect(stopRes.ok()).toBe(true);
    expect(stopRes.request().postDataJSON()).toMatchObject({ kill_runs: true });

    await expect(page.getByRole("heading", { name: "Engine: stopped for everyone" })).toBeVisible();
    await expect(page.getByText("Stopped", { exact: true }).first()).toBeVisible();

    // Start it again from the same card so global state is restored.
    await page.getByRole("button", { name: "Start the engine" }).click();
    const startDialog = page.getByRole("dialog", { name: "Start the engine for everyone?" });
    const startResWait = page.waitForResponse((r) => r.url().endsWith(settingsUrl) && r.request().method() === "PATCH");
    await startDialog.getByRole("button", { name: "Start the engine" }).click();
    const startRes = await startResWait;
    expect(startRes.ok()).toBe(true);
    expect(startRes.request().postDataJSON()).toMatchObject({ kill_runs: false });
    await expect(page.getByRole("heading", { name: "Engine: running for all workspaces" })).toBeVisible();
  } finally {
    const res = await page.request.get(settingsUrl);
    if (res.ok()) {
      const s = (await res.json()) as { kill_runs?: boolean; version: number };
      if (s.kill_runs) {
        await page.request.patch(settingsUrl, { data: { version: s.version, kill_runs: false }, headers: WRITE });
      }
    }
  }
});

// ------------------------------------------------------------------ 5. Review rewrite & remove-claim

test("review Ask for changes tone chip rewrites draft and Write it again sends rewrite", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("revise-me")]);
  const id = draft!.message.id;

  await page.goto(`/w/default/review?message=${id}`, { waitUntil: "networkidle" });
  const editor = page.getByRole("textbox", { name: "Message" });
  const initialBody = await editor.inputValue();

  await page.getByText("Ask for changes").click();
  const shorterChip = page.getByRole("button", { name: "Shorter", exact: true });
  await shorterChip.click();
  await expect(shorterChip).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("textbox", { name: "Instructions for the rewrite" })).toHaveValue("Shorter.");

  const reviseWait = page.waitForResponse((r) => r.url().endsWith(`/api/review/${id}/revise`) && r.request().method() === "POST");
  await page.getByRole("button", { name: "Rewrite with these changes" }).click();
  const reviseRes = await reviseWait;
  expect(reviseRes.ok()).toBe(true);
  expect((reviseRes.request().postDataJSON() as { instructions: string; current_body: string }).instructions).toBe("Shorter.");
  expect((reviseRes.request().postDataJSON() as { current_body: string }).current_body).toContain(initialBody);
  await expect(page.getByRole("textbox", { name: "Instructions for the rewrite" })).toHaveValue("");

  const rewriteWait = page.waitForResponse((r) => r.url().endsWith(`/api/review/${id}/rewrite`) && r.request().method() === "POST");
  await page.getByRole("button", { name: "Write it again" }).click();
  expect((await rewriteWait).ok()).toBe(true);
  await expect(page.getByText(/Sent back to be written again/)).toBeVisible();
});

test("review flagged claim: Remove strips the offending sentence, preserves layout, and enables Approve", { tag: ["@review"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [template] = await makeDrafts(api, [unique("claim-tpl")]);
  await asJobSeeker(page);

  const item: ReviewItem = standIn(template!, 1, {
    flagged: true,
    proof_page: null,
  });
  item.message.generated_body =
    'Hi Jane,\n\nI saw your backend role. I led a team of 50 engineers at Acme. Would love to chat.\n\nBest,\nAlex\n\n-- \nReply "no" and I will stop.';
  item.message.lint_report = {
    word_count: 25,
    reading_grade: 6,
    issues: [{ rule: "sender_claim", message: 'It says “I led a team of 50 engineers at Acme” which is not in your profile.' }],
  };
  await serveQueue(page, [item]);

  await page.goto("/w/default/review", { waitUntil: "networkidle" });
  const approve = page.getByRole("button", { name: /^Approve & save (draft )?to/ });
  await expect(page.getByText("1 claim not in your profile")).toBeVisible();
  await expect(approve).toBeDisabled();

  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("Edited by you")).toBeVisible();
  await expect(page.getByText("You edited the text, which counts as reading this.")).toBeVisible();
  await expect(approve).toBeEnabled();

  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const note = await page.getByRole("textbox", { name: /^Note/ }).inputValue();
  expect(note).toContain("Hi Jane,");
  expect(note).toContain("I saw your backend role. Would love to chat.");
  expect(note).toContain("Best,\nAlex");
  expect(note).not.toContain("I led a team of 50 engineers at Acme");
});

// ------------------------------------------------------------------ 6. Do-not-contact CSV upload

test("Compliance CSV upload parses entries, reports invalid tokens, and submits on confirm", { tag: ["@compliance"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const domain = unique("csvdnc");
  const email = `pat.sample@${unique("csvdnc")}`;
  const before = (await api.read<Schemas["SuppressionOut"][]>("/api/settings/suppressions")).length;
  const bodies: unknown[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/settings/suppressions")) bodies.push(r.postDataJSON());
  });

  await page.goto("/w/default/compliance", { waitUntil: "networkidle" });
  const chooserWait = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Upload CSV" }).click();
  const chooser = await chooserWait;
  await chooser.setFiles({
    name: "do-not-contact.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(`email,note\n"${domain}"\n${email},badtoken\n${domain}\n`),
  });

  const dialog = page.getByRole("dialog", { name: "Never contact 2 entries?" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/Skipped, because they are not an address or a domain: email, note, badtoken\./)).toBeVisible();

  await dialog.getByRole("button", { name: "Add to Do not contact" }).click();
  await expect(page.getByText("2 added to Do not contact.")).toBeVisible();
  expect(bodies).toEqual([
    { kind: "domain", value: domain, reason: "manual" },
    { kind: "email", value: email, reason: "manual" },
  ]);
  expect((await api.read<Schemas["SuppressionOut"][]>("/api/settings/suppressions")).length).toBe(before + 2);
});

// ------------------------------------------------------------------ 7. Job-seeker record, Accounts contact line, and Today waiting line

test("job-seeker record: Open roles card and What came of it outcome saving", { tag: ["@records", "@proof"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const ws = await createWorkspace(api, "Job Record", "job_seeker");
  const wsHeaders = { ...WRITE, "X-Workspace-Id": ws.id };

  // Seed an active campaign so JobGate does not cover the record page.
  const campRes = await page.request.post("/api/settings/campaigns", {
    headers: wsHeaders,
    data: {
      name: "Seeker Search",
      target_titles: ["CTO"],
      icp_description: "Roles I want: Backend Engineer.",
      research_questions: ["Hiring?"],
      min_fit_score: 60,
      cadence_days: [0, 3, 8],
    },
  });
  expect(campRes.ok(), await campRes.text()).toBe(true);

  const domain = unique("job-record");
  const targetRes = await page.request.post("/api/targets", { headers: wsHeaders, data: { website: domain, country: "US" } });
  expect(targetRes.ok()).toBe(true);
  const listRes = await page.request.get(`/api/companies?q=${encodeURIComponent(domain)}&limit=5`, { headers: wsHeaders });
  const id = ((await listRes.json()) as { items: { id: string; domain: string }[] }).items.find((c) => c.domain === domain)!.id;

  const sampleRoles = [
    { title: "Senior Backend Engineer", place: "London", remote: "yes", url: "https://jobs.example/1", match: true },
    { title: "Office Manager", place: "London", remote: "no" },
  ];
  await page.route(`**/api/companies/${id}`, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const lead = (await response.json()) as Schemas["LeadOut"];
    lead.company.research = {
      ...(lead.company.research ?? {}),
      open_roles_board: "https://jobs.example",
      open_roles_read_at: "2026-12-07T09:00:00Z",
      open_roles: sampleRoles,
    };
    return route.fulfill({ response, json: lead });
  });
  let rolesRefreshed = 0;
  await page.route(`**/api/companies/${id}/open-roles`, (route) => {
    rolesRefreshed += 1;
    return route.fulfill({ json: {} });
  });

  // Mark setup complete so JobGate does not cover the job-seeker record page.
  await page.route("**/api/setup", async (route) => {
    const response = await route.fetch();
    const setup = (await response.json()) as Schemas["SetupOut"];
    setup.done = true;
    setup.items = setup.items.map((item) => ({ ...item, status: "ok" }));
    return route.fulfill({ response, json: setup });
  });

  await page.goto(`/w/${ws.slug}/leads/${id}`, { waitUntil: "networkidle" });

  // Open roles card
  const rolesCard = page.locator('section[aria-labelledby="open-roles"]');
  await expect(rolesCard.getByText("1 of 2 match you")).toBeVisible();
  await expect(rolesCard.getByRole("link", { name: /Senior Backend Engineer/ })).toBeVisible();
  await rolesCard.getByRole("button", { name: "Check again" }).click();
  await expect.poll(() => rolesRefreshed).toBe(1);
  await expect(page.getByText("Open roles checked again.")).toBeVisible();

  // What came of it outcome saving against the real job-seeker backend
  const outcomeCard = page.locator('section[aria-labelledby="outcome"]');
  const interview = outcomeCard.getByRole("button", { name: "Interview" });
  await interview.click();
  const putWait = page.waitForResponse((r) => r.url().endsWith(`/api/companies/${id}/outcome`) && r.request().method() === "PUT");
  await outcomeCard.getByRole("button", { name: "Save", exact: true }).click();
  const putRes = await putWait;
  expect(putRes.ok()).toBe(true);
  expect(putRes.request().postDataJSON()).toEqual({ outcome: "interview" });
  await expect(page.getByText("Saved. Reports counts it.")).toBeVisible();

  await page.reload({ waitUntil: "networkidle" });
  await expect(page.locator('section[aria-labelledby="outcome"]').getByRole("button", { name: "Interview" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

test("Accounts table shows contact name and email status line", { tag: ["@records"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const domain = unique("table-contact");
  const [draft] = await makeDrafts(api, [domain]);
  const lead = await leadOf(api, draft!.company.id);
  const contactName = lead.contacts[0]!.full_name!;

  await page.goto(`/w/default/leads?q=${encodeURIComponent(domain)}`, { waitUntil: "networkidle" });
  const row = page.getByRole("main").locator("li").filter({ hasText: domain });
  const escaped = contactName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  await expect(row.locator("p:visible", { hasText: new RegExp(`${escaped} · email `) })).toBeVisible();
});

test('Today shows "Automatic searching is waiting…" reason line when auto-discovery reports a reason', { tag: ["@today", "@engine"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  await makeDrafts(api, [unique("today-wait")]);

  await page.route("**/api/runs/auto-discovery", (route) =>
    route.fulfill({
      json: {
        campaign: "c1",
        last_search: null,
        next_search: null,
        per_day: 2,
        reason: "backlog",
        review_limit: 50,
        waiting_for_review: 0,
      } satisfies Schemas["AutoDiscoveryOut"],
    }),
  );

  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByText("Automatic searching is waiting while the companies already found are worked on.")).toBeVisible();
  await expect(page.getByRole("link", { name: /^See (searches|prospect)$/i })).toBeVisible();
});
