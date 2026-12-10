// Full web4 browser pass: every route, both modes, light/dark, 1440 and 390 wide, plus key flows. CI's browser check.
// Against the Python server (as CI): build web4, `uv run python -m scripts.e2e_server`, `sh web4/scripts/seed-e2e.sh`, wait 30 s, then
// `WEB4_URL=http://127.0.0.1:8765 node scripts/browser-pass.mjs` from web4/. Without WEB4_URL it drives the dev server on :5176.
// Uses the machine's own Chrome. Read-only except the flows marked WRITE (they change only the fake server's invented data).
// STATES=1 (after seed-e2e-states.sh): the full state matrix, shots/<flow>/<scenario>-<account>-<scheme>-<width>.png, a contact sheet index.html per flow.
// FLOWS=a,b (CI shards the crawl): only these parts run. Without STATES the parts are P-<scheme>-<width> (the routes, signed-in; P-light-1440 also the signed-out pages) and F-flows (the write flows); with STATES the flows F0-shell..F5-settings, F6-public and F7-admin. Unset: all.
// Output: test-results/browser-pass/{report.json, shots/*.png} under web4/. Exits 1 when a page has a problem or a flow fails.
import { chromium } from "@playwright/test";
import { writeFileSync, mkdirSync, readdirSync, existsSync, symlinkSync, unlinkSync } from "node:fs";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const B = process.env.WEB4_URL ?? "http://127.0.0.1:5176";
const API = process.env.API_URL ?? "http://127.0.0.1:8765";
const RESULTS = fileURLToPath(new URL("../test-results/browser-pass/", import.meta.url));
// STATES=1 writes into a new runs/<timestamp>/shots (RUN_DIR=<name> resumes one: files that exist are skipped) and never deletes anything.
const stamp = process.env.RUN_DIR ?? new Date().toISOString().replace(/[-:]/g, "").replace("T", "-").slice(0, 15);
const OUT = process.env.STATES === "1" ? `${RESULTS}runs/${stamp}/shots` : RESULTS + "shots";
const BACKUP = process.env.SHOTS_BACKUP; // e.g. a scratchpad folder: each finished flow is rsynced to $BACKUP/<flow>/
mkdirSync(OUT, { recursive: true });
if (process.env.STATES === "1") { const link = `${RESULTS}runs/latest`; try { unlinkSync(link); } catch {} symlinkSync(stamp, link); }
const ROUTES = ["/", "/review", "/attention", "/leads", "/leads?tab=archived", "/targets", "/runs", "/campaigns", "/linkedin", "/triage", "/jobs", "/reports", "/compliance", "/compliance?view=policies",
  "/settings?tab=setup", "/settings?tab=sender", "/settings?tab=mailboxes", "/settings?tab=limits", "/settings?tab=team", "/settings?tab=plan", "/settings?tab=chat", "/settings?tab=me", "/settings?tab=security", "/onboarding", "/no-such-page"];
const PUBLIC = ["/sign-in", "/forgot-password", "/sign-in-link?token=bad", "/workspaces", "/workspaces/new", "/workspaces/join", "/help/chat-apps", "/admin"];
const STATES = process.env.STATES === "1";
const PASSWORD = "E2e-password-1234567!";
const ACCOUNTS = { operator: "operator@e2e.example", member: "member@e2e.example", viewer: "staff@e2e.example" };
const ONLY = process.env.FLOWS ? process.env.FLOWS.split(",").map((x) => x.trim()).filter(Boolean) : null;
const want = (part) => !ONLY || ONLY.includes(part);
const report = { pages: [], flows: [], interactions: [], ratios: [] };
const b = await chromium.launch({ channel: "chrome" });
async function session(scheme, width, account = "operator", extra = {}) {
  const ctx = await b.newContext({ viewport: { width, height: width < 700 ? 844 : 900 }, colorScheme: scheme, ...extra });
  const page = await ctx.newPage();
  await page.goto(B + "/sign-in");
  await page.getByLabel("Work or personal email").fill(ACCOUNTS[account]);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForLoadState("networkidle").catch(() => {}); await page.waitForTimeout(600);
  // The guided tour opens once per browser and covers the page: mark it seen for this account.
  await page.addInitScript(() => { const orig = Storage.prototype.getItem; Storage.prototype.getItem = function (k) { return typeof k === "string" && k.startsWith("outbound.web4.tour.") ? "done" : orig.call(this, k); }; });
  return { ctx, page };
}
async function check(page, url, name, shot = `${OUT}/${name}.png`) {
  if (STATES && existsSync(shot)) return false; // resume: keep what is there
  const errs = [];
  const onErr = (e) => errs.push("CRASH " + String(e).slice(0, 160));
  // A company logo the icon service does not have is a 404 the page handles (it shows the initial):
  // the fake server's invented domains have none, so those are not errors.
  const onCon = (m) => {
    if (m.type() !== "error") return;
    if ((m.location()?.url ?? "").includes("icons.duckduckgo.com")) return;
    errs.push("console " + m.text().slice(0, 160));
  };
  const onRes = (r) => r.status() >= 400 && r.url().includes("/api/") && !/auth\/me|sign-in-link\/use/.test(r.url()) && errs.push(`${r.status()} ${r.request().method()} ${r.url().replace(/^https?:\/\/[^/]+/, "")}`);
  page.on("pageerror", onErr); page.on("console", onCon); page.on("response", onRes);
  await page.goto(B + url); await page.waitForLoadState("networkidle").catch(() => {}); if (STATES) await page.locator("main, h1").first().waitFor({ timeout: 3000 }).catch(() => {}); else await page.waitForTimeout(2200);
  const m = await page.evaluate(() => {
    const over = document.documentElement.scrollWidth - innerWidth;
    const small = [...document.querySelectorAll("body *")].filter((e) => e.childNodes.length && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12 && e.offsetParent).length;
    const tiny = [...document.querySelectorAll("button, a[href], [role=button], input, select")].filter((e) => { const r = e.getBoundingClientRect(); return e.offsetParent && r.width > 0 && (r.width < 24 || r.height < 24); }).length;
    const h1 = document.querySelector("h1")?.textContent?.trim() ?? "(no h1)";
    const notBuilt = document.body.innerText.includes("Not built in web4 yet");
    // Controls-height ratio: from the top of <main> to the first list, card or empty state, over the viewport height.
    const main = document.querySelector("main");
    const first = main && main.querySelector("table, [role=list], [role=listitem], [role=row], article, ul > li, [data-testid*=empty], [class*=empty], [class*=card]");
    const ratio = main && first ? Math.round(((first.getBoundingClientRect().top - main.getBoundingClientRect().top) / innerHeight) * 100) / 100 : null;
    const openDetails = document.querySelectorAll("main details[open]").length;
    return { over, small, tiny, h1, notBuilt, ratio, openDetails };
  });
  if (STATES && page.viewportSize().width < 700) {
    await page.screenshot({ path: shot }); // what a phone shows first
    const hidden = await page.evaluate(() => { const els = [...document.querySelectorAll("body *")].filter((e) => { const c = getComputedStyle(e); const r = e.getBoundingClientRect(); return (c.position === "fixed" || c.position === "sticky") && r.bottom >= innerHeight - 2 && r.width >= innerWidth * 0.5 && r.height < 200; }); els.forEach((e) => { e.dataset.hid = e.style.display; e.style.display = "none"; }); return els.length; });
    await page.screenshot({ path: shot.replace(/-390\.png$/, "-full-390.png"), fullPage: true });
    if (hidden) await page.evaluate(() => document.querySelectorAll("[data-hid]").forEach((e) => { e.style.display = e.dataset.hid; delete e.dataset.hid; }));
  } else await page.screenshot({ path: shot, fullPage: true });
  page.off("pageerror", onErr); page.off("console", onCon); page.off("response", onRes);
  report.pages.push({ name, url, ...m, errs: [...new Set(errs)] });
  return true;
}
for (const scheme of ["light", "dark"]) for (const width of STATES ? [] : [1440, 390]) {
  if (!want(`P-${scheme}-${width}`)) continue;
  const { ctx, page } = await session(scheme, width);
  for (const ws of ["default", "alex-job-search"]) for (const r of ROUTES) await check(page, `/w/${ws}${r}`, `${scheme}-${width}-${ws === "default" ? "cs" : "js"}${r.replace(/[/?=]/g, "_")}`);
  if (scheme === "light" && width === 1440) for (const p of PUBLIC) await check(page, p, `pub${p.replace(/[/?=]/g, "_")}`);
  await ctx.close();
}

// ---- STATES=1: every page in every state. Scenario = a workspace (by slug); account = who looks at it.
const slugify = (r) => r.replace(/^\//, "").replace(/[/?=&$]/g, "_") || "home";
const SC = { cs: "default", js: "alex-job-search", empty: "cs-empty", jsempty: "js-empty", noresults: "cs-noresults", stopped: "cs-stopped", nomailbox: "cs-nomailbox", held: "cs-held", running: "cs-running", many: "cs-many" };
const ALL = Object.keys(SC), CORE = ["cs", "js", "empty", "jsempty", "held", "many"], FIND = ["cs", "js", "empty", "noresults", "running", "stopped"], REC = ["cs", "js", "empty", "many", "noresults"];
const SCEN = process.env.SCENARIOS ? process.env.SCENARIOS.split(",") : null; // slugs: only these workspaces are shot
const FIX = ["noresults", "nomailbox", "held", "running", "many", "js", "empty"];
const WHO = ["operator"], ROLES = ["operator", "member", "viewer"];
const SETTINGS = ["setup", "sender", "mailboxes", "limits", "team", "plan", "chat", "me", "security"].map((t) => `/settings?tab=${t}`);
const MATRIX = [
  { flow: "F0-shell", route: "/", scenarios: ALL, accounts: WHO },
  { flow: "F0-shell", route: "/", scenarios: ["cs"], accounts: ["member", "viewer"] },
  ...["/review", "/linkedin", "/attention", "/triage"].map((route) => ({ flow: "F1-daily", route, scenarios: [...new Set([...CORE, ...FIX])], accounts: WHO })),
  ...["/review", "/linkedin", "/attention", "/triage"].map((route) => ({ flow: "F1-daily", route, scenarios: ["cs"], accounts: ["member", "viewer"] })),
  ...["/runs", "/campaigns", "/targets", "/jobs"].map((route) => ({ flow: "F2-find", route, scenarios: [...new Set([...FIND, ...FIX])], accounts: WHO })),
  ...["/runs", "/campaigns", "/targets"].map((route) => ({ flow: "F2-find", route, scenarios: ["cs"], accounts: ["member", "viewer"] })),
  { flow: "F2-find", route: "/runs/$run", scenarios: ["cs", "noresults", "running", "held", "js"], accounts: WHO, deep: "run" },
  ...["/leads", "/leads?tab=archived", "/reports"].map((route) => ({ flow: "F3-records", route, scenarios: [...new Set([...REC, ...FIX])], accounts: WHO })),
  ...["/leads", "/reports"].map((route) => ({ flow: "F3-records", route, scenarios: ["cs"], accounts: ["member", "viewer"] })),
  { flow: "F3-records", route: "/leads/$lead", scenarios: ["cs", "js", "held"], accounts: ROLES.slice(0, 1), deep: "lead" },
  { flow: "F3-records", route: "/leads/$lead", scenarios: ["cs"], accounts: ["viewer"], deep: "lead" },
  ...[1, 2, 3, 4, 5].map((n) => ({ flow: "F4-setup", route: `/onboarding?step=${n}`, scenarios: ["cs", "js", "empty", "jsempty"], accounts: WHO })),
  ...["/workspaces", "/workspaces/new", "/workspaces/join"].map((route) => ({ flow: "F4-setup", route, scenarios: [null], accounts: ["operator", "member"] })),
  ...SETTINGS.map((route) => ({ flow: "F5-settings", route, scenarios: ["cs", "js", "held"], accounts: WHO })),
  ...SETTINGS.map((route) => ({ flow: "F5-settings", route, scenarios: ["held", "js"], accounts: ["member"] })),
  ...["/", "/review", "/leads"].map((route) => ({ flow: "F5-settings", route, scenarios: ["held", "js"], accounts: ["member"] })),
  ...SETTINGS.map((route) => ({ flow: "F5-settings", route, scenarios: ["cs"], accounts: ["member", "viewer"] })),
  ...["/compliance", "/compliance?view=policies"].map((route) => ({ flow: "F5-settings", route, scenarios: ["cs", "held", "js"], accounts: ROLES })),
];
const SCHEMES = ["light", "dark"], WIDTHS = [1440, 390];
const shotPath = (flow, scenario, account, scheme, width) => { mkdirSync(`${OUT}/${flow}`, { recursive: true }); return `${OUT}/${flow}/${scenario}-${account}-${scheme}-${width}.png`; };
async function wsIds(page) { // slug -> id
  const me = await (await page.request.get(B + "/api/auth/me")).json();
  return Object.fromEntries(me.workspaces.map((w) => [w.slug, w.id]));
}
async function api(page, ws, path) {
  const r = await page.request.get(B + path, { headers: ws ? { "X-Workspace-Id": ws } : {} });
  return r.ok() ? r.json() : null;
}
const rowsOf = (d) => (Array.isArray(d) ? d : d?.items ?? d?.runs ?? d?.rows ?? []);
async function resolveDeep(page, ids, kind, slug) {
  const ws = ids[slug]; if (!ws) return [];
  if (kind === "run") return rowsOf(await api(page, ws, "/api/runs")).slice(0, 1).map((r) => r.id);
  return rowsOf(await api(page, ws, "/api/companies?limit=2")).slice(0, 2).map((r) => r.id);
}

// Seed guard (STATES): every scenario that should hold accounts must, or the flows are marked SEED FAILED and nothing is shot.
const NONEMPTY = { default: 4, "alex-job-search": 2, "cs-noresults": 1, "cs-stopped": 1, "cs-nomailbox": 0, "cs-held": 1, "cs-running": 1, "cs-many": 250 };
const SEEDLINES = [];
if (STATES) {
  const pre = await session("light", 1440, "operator"); const pids = await wsIds(pre.page); const bad = [];
  for (const [slug, min] of Object.entries(NONEMPTY)) {
    const d = await api(pre.page, pids[slug], "/api/companies?limit=1"); const n = d?.total ?? rowsOf(d).length;
    const st = await api(pre.page, pids[slug], "/api/status"); const ready = st?.waiting_for_review ?? 0;
    SEEDLINES.push(`accounts ${slug} ${n} waiting-drafts ${ready}`); if (["default", "alex-job-search"].includes(slug) && ready < 1) bad.push(`${slug}: no drafts waiting`); if (!pids[slug] || n < min) bad.push(`${slug}: ${n} < ${min}`);
  }
  await pre.ctx.close();
  if (bad.length) {
    for (const f of ["F0-shell", "F1-daily", "F2-find", "F3-records", "F4-setup", "F5-settings", "F6-public", "F7-admin"]) { mkdirSync(`${OUT}/${f}`, { recursive: true }); writeFileSync(`${OUT}/${f}/DONE.txt`, `SEED FAILED\n${bad.join("\n")}\n`); }
    console.log("SEED FAILED: " + bad.join("; ")); await b.close(); process.exit(2);
  }
}
let OPIDS = {};
if (STATES) {
  const finish = (flow) => {
    const files = readdirSync(`${OUT}/${flow}`).filter((f) => f.endsWith(".png")).sort();
    writeFileSync(`${OUT}/${flow}/index.html`, `<!doctype html><meta charset=utf-8><title>${flow}</title><style>body{font:13px system-ui;margin:12px;background:#eee}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}figure{margin:0;background:#fff;padding:6px}img{width:100%;max-height:380px;object-fit:cover;object-position:top;display:block}figcaption{word-break:break-all;font-size:11px}</style><h1>${flow} (${files.length})</h1><div class=g>${files.map((f) => `<figure><a href="${f}"><img loading=lazy src="${f}"></a><figcaption>${f.replace(".png", "")}</figcaption></figure>`).join("")}</div>`);
    const lines = report.ratios.filter((r) => r.page.startsWith(flow)).map((r) => `${r.page.slice(flow.length + 1)} ${r.scenario} ${r.account} ${r.scheme}: ${r.ratio}`);
    writeFileSync(`${OUT}/${flow}/DONE.txt`, `${files.length}\n${SEEDLINES.join("\n")}\n${lines.join("\n")}\n`);
    if (BACKUP) { mkdirSync(`${BACKUP}/${flow}`, { recursive: true }); execSync(`rsync -a "${OUT}/${flow}/" "${BACKUP}/${flow}/"`); }
  };
  const runInteractions = async () => {
  // Interaction shots (default workspace; each is a try: a missing control is recorded, not fatal).
  for (const scheme of SCHEMES) for (const width of WIDTHS) {
    const { ctx, page } = await session(scheme, width, "operator");
    const snap = async (what) => { mkdirSync(`${OUT}/F0-shell`, { recursive: true }); await page.screenshot({ path: shotPath("F0-shell", `ix-${what}`, "operator", scheme, width) }); };
    const ix = async (what, fn) => { try { await fn(); report.interactions.push({ name: `${what} ${scheme} ${width}`, ok: true }); } catch (e) { report.interactions.push({ name: `${what} ${scheme} ${width}`, ok: false, note: String(e).slice(0, 160) }); } };
    const settle = () => page.waitForLoadState("networkidle").catch(() => {});
    const go = async (r) => { await page.goto(B + `/w/default${r}`); await settle(); };
    if (width === 390) {
      await ix("filters-sheet", async () => { await go("/leads"); await page.getByRole("button", { name: /^Filters/ }).first().click({ timeout: 4000 }); await page.getByRole("dialog").first().waitFor({ timeout: 4000 }); await snap("filters-sheet"); await page.keyboard.press("Escape"); });
      await ix("sort-sheet", async () => { await go("/leads"); await page.getByRole("button", { name: /^Sort/ }).first().click({ timeout: 4000 }); await page.getByRole("dialog").first().waitFor({ timeout: 4000 }); await snap("sort-sheet"); await page.keyboard.press("Escape"); });
      await ix("more-popover", async () => { await go("/"); await page.getByRole("button", { name: /^More/ }).first().click({ timeout: 4000 }); await page.waitForTimeout(300); await snap("more-popover"); await page.keyboard.press("Escape"); });
    }
    await ix("bell", async () => { await go("/"); await page.getByRole("button", { name: /otification/ }).first().click({ timeout: 4000 }); await page.getByText("Notifications").first().waitFor({ timeout: 4000 }); await snap("bell"); await page.keyboard.press("Escape"); });
    await ix("palette", async () => { await go("/"); await page.keyboard.press("Meta+k"); await page.getByRole("dialog").first().waitFor({ timeout: 4000 }); await snap("palette"); await page.keyboard.press("Escape"); });
    await ix("confirm-dialog", async () => {
      const id = rowsOf(await api(page, (await wsIds(page)).default, "/api/companies?limit=1"))[0]?.id; if (!id) throw new Error("no lead");
      await go(`/leads/${id}`); await page.getByRole("button", { name: /^(Delete|Erase|Do not contact|Remove)/ }).first().click({ timeout: 4000 });
      await page.getByRole("dialog").first().waitFor({ timeout: 4000 }); await snap("confirm-dialog"); await page.keyboard.press("Escape");
    });
    await ix("toast-undo", async () => {
      await go("/leads?tab=all"); await page.getByRole("button", { name: /^Archive/ }).first().click({ timeout: 4000 });
      await page.getByRole("button", { name: "Undo" }).waitFor({ timeout: 4000 }); await snap("toast-undo");
      await Promise.all([page.waitForResponse((r) => r.request().method() !== "GET", { timeout: 4000 }).catch(() => {}), page.getByRole("button", { name: "Undo" }).click()]); await settle();
    });
    await ix("tooltip-on-focus", async () => {
      await go("/"); for (let i = 0; i < 6; i++) { await page.keyboard.press("Tab"); if (await page.locator("[role=tooltip]").count()) break; }
      await page.locator("[role=tooltip]").first().waitFor({ timeout: 3000 }); await snap("tooltip");
    });
    await ctx.close();
  }
  };
  const runReduced = async () => {
  // Reduced motion: one page; count animations still running.
  { const { ctx, page } = await session("light", 1440, "operator", { reducedMotion: "reduce" });
    await check(page, "/w/default/", "F0-shell/reduced-motion", shotPath("F0-shell", "reduced-motion", "operator", "light", 1440));
    const running = await page.evaluate(() => document.getAnimations().filter((a) => a.playState === "running" && !(a.effect?.getTiming().iterations === Infinity && false)).map((a) => a.animationName || a.effect?.target?.className?.toString().slice(0, 40) || "?"));
    report.interactions.push({ name: "reduced-motion animations running", ok: running.length === 0, note: running.slice(0, 8).join(", ") });
    await ctx.close(); }
  };
  for (const FLOW of ["F0-shell", "F1-daily", "F2-find", "F3-records", "F4-setup", "F5-settings"]) {
  if (!want(FLOW)) continue;
  for (const scheme of SCHEMES) for (const width of WIDTHS) for (const account of ROLES) {
    const jobs = MATRIX.filter((m) => m.flow === FLOW && m.accounts.includes(account) && (!SCEN || m.scenarios.some((x) => x && SCEN.includes(SC[x])))); if (!jobs.length) continue;
    let { ctx, page } = await session(scheme, width, account);
    if (account === "operator") OPIDS = await wsIds(page);
    const ids = OPIDS; // the viewer (staff) belongs to none: it opens the operator's workspaces read-only
    for (const m of jobs) for (const sc of m.scenarios) {
      const slug = sc === null ? null : SC[sc];
      if (SCEN && !SCEN.includes(slug)) continue;
      if (slug && !ids[slug] && account !== "viewer") { report.interactions.push({ name: `${m.flow} ${m.route} ${sc}`, ok: false, note: `no workspace ${slug} for ${account}` }); continue; }
      const targets = m.deep ? (await resolveDeep(page, ids, m.deep, slug)).map((id, i) => [m.route.replace(/\$\w+/, id), `${slugify(m.route.replace(/\$\w+/, ""))}${i + 1}`]) : [[m.route, slugify(m.route)]];
      for (const [route, nm] of targets) {
        if (slug === "cs-running" && ["/", "/runs"].includes(route)) await page.request.post(B + "/api/runs", { data: { mode: "manual" }, headers: { "X-Requested-With": "outbound", "X-Workspace-Id": ids[slug] } }).catch(() => {});
        const url = slug ? `/w/${slug}${route}` : route;
        const label = `${slug ?? "account"}__${nm}`;
        let shot;
        try { shot = await check(page, url, `${m.flow}/${label}-${account}-${scheme}-${width}`, shotPath(m.flow, label, account, scheme, width)); }
        catch (e) { // one page failing must not end the pass: note it, and open a fresh browser context if this one was closed
          report.interactions.push({ name: `${m.flow} ${url} ${account} ${scheme} ${width}`, ok: false, note: String(e).slice(0, 160) });
          if (page.isClosed()) { try { await ctx.close(); } catch {} ({ ctx, page } = await session(scheme, width, account)); }
          continue;
        }
        if (!shot) continue;
        const last = report.pages.at(-1); last.flow = m.flow; last.account = account; last.scheme = scheme; last.width = width; last.slug = slug;
        if (width === 390 && last.ratio !== null) report.ratios.push({ page: `${m.flow} ${route}`, scenario: slug ?? "-", account, scheme, ratio: last.ratio });
      }
    }
    await ctx.close();
  }
    if (FLOW === "F0-shell" && !SCEN) { await runInteractions(); await runReduced(); }
    finish(FLOW);
  }
  const runPublic = async (which) => {
  // Signed-out pages (F6) and the admin console (F7).
  for (const scheme of SCHEMES) for (const width of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width, height: width < 700 ? 844 : 900 }, colorScheme: scheme }); const page = await ctx.newPage();
    for (const p of PUBLIC.filter((x) => !["/workspaces", "/workspaces/new", "/workspaces/join", "/admin"].includes(x)).concat(["/", "/sign-in?next=%2Fw%2Fdefault%2F", "/no-such-page", "/remove-my-data", "/reset-password?token=bad", "/connect?client_id=demo-app&redirect_uri=https%3A%2F%2Fexample.com%2Fcb&response_type=code&state=x&code_challenge=abc&code_challenge_method=S256"])) {
      const label = slugify(p); if (!(await check(page, p, `F6-public/${label}-signedout-${scheme}-${width}`, shotPath("F6-public", label, "signedout", scheme, width)))) continue;
      Object.assign(report.pages.at(-1), { flow: "F6-public", account: "signedout", scheme, width });
    }
    { // the dead email-link page: press its button and shoot the error that follows
      const f = shotPath("F6-public", "sign-in-link_token_bad-pressed", "signedout", scheme, width);
      if (!existsSync(f)) { try { await page.goto(B + "/sign-in-link?token=bad"); const btn = page.getByRole("button", { name: /sign me in|continue|sign in/i }).first();
        await Promise.all([page.waitForResponse((r) => r.url().includes("sign-in-link/use"), { timeout: 5000 }).catch(() => {}), btn.click({ timeout: 4000 })]); await page.locator("[role=alert], main").first().waitFor({ timeout: 3000 }).catch(() => {});
        await page.screenshot({ path: f, fullPage: width > 700 }); } catch (e) { report.interactions.push({ name: `dead-link pressed ${scheme} ${width}`, ok: false, note: String(e).slice(0, 140) }); } }
    }
    await ctx.close();
    const s = await session(scheme, width, "viewer");
    await s.page.goto(B + "/admin"); await s.page.waitForLoadState("networkidle").catch(() => {});
    const links = [...new Set(await s.page.$$eval("a[href^='/admin']", (as) => as.map((a) => a.getAttribute("href"))))];
    for (const p of ["/admin", ...links.filter((l) => l !== "/admin")]) {
      const label = slugify(p); if (!(await check(s.page, p, `F7-admin/${label}-staff-${scheme}-${width}`, shotPath("F7-admin", label, "staff", scheme, width)))) continue;
      Object.assign(report.pages.at(-1), { flow: "F7-admin", account: "staff", scheme, width });
    }
    await s.ctx.close();
  }
  };
  if (!SCEN && (want("F6-public") || want("F7-admin"))) { await runPublic(); finish("F6-public"); finish("F7-admin"); }
}
// Flows (light, 1440). WRITE flows change only invented test data on the fake server.
const doFlows = want("F-flows");
const { page } = doFlows ? await session("light", 1440) : {};
const flow = async (name, fn) => { if (!doFlows) return; try { report.flows.push({ name, ok: true, note: await fn() }); } catch (e) { report.flows.push({ name, ok: false, note: String(e).slice(0, 300) }); } };
await flow("archive + undo (WRITE)", async () => {
  await page.goto(B + "/w/default/leads?tab=all"); await page.waitForTimeout(2000);
  const before = await page.getByRole("button", { name: /^Archive/ }).count();
  await page.getByRole("button", { name: /^Archive/ }).first().click(); await page.waitForTimeout(1500);
  const after = await page.getByRole("button", { name: /^Archive/ }).count();
  await page.getByRole("button", { name: "Undo" }).click(); await page.waitForTimeout(1500);
  const restored = await page.getByRole("button", { name: /^Archive/ }).count();
  if (!(after === before - 1 && restored === before)) throw new Error(`counts ${before} ${after} ${restored}`);
  return `archive buttons ${before}->${after}->${restored}`;
});
await flow("command palette opens and finds Scoreboard", async () => {
  await page.goto(B + "/w/default/"); await page.waitForTimeout(1500);
  await page.keyboard.press("Meta+k"); await page.waitForTimeout(500);
  await page.keyboard.type("Scoreboard"); await page.waitForTimeout(400); await page.keyboard.press("Enter"); await page.waitForTimeout(1500);
  const h1 = await page.locator("h1").first().innerText(); if (h1 !== "Scoreboard") throw new Error("landed on " + h1); return "ok";
});
await flow("bell opens with notices", async () => {
  await page.goto(B + "/w/default/"); await page.waitForTimeout(1500);
  await page.getByRole("button", { name: /otification/ }).first().click(); await page.waitForTimeout(600);
  return (await page.locator("body").innerText()).includes("Notifications") ? "ok" : (() => { throw new Error("no panel"); })();
});
await flow("review: open first draft", async () => {
  await page.goto(B + "/w/default/review"); await page.waitForTimeout(2500);
  return (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 160);
});
await flow("job workspace shows the gate", async () => {
  await page.goto(B + "/w/alex-job-search/"); await page.waitForTimeout(2500);
  const t = await page.locator("main").innerText(); if (!t.includes("What are you looking for?")) throw new Error(t.slice(0, 160)); return "gate shown";
});
await flow("email sign-in link end to end (WRITE: signs in)", async () => {
  const p2 = await (await b.newContext()).newPage();
  await p2.goto(B + "/sign-in?next=%2Fw%2Fdefault%2Fleads");
  await p2.getByLabel("Work or personal email").fill("operator@e2e.example");
  await p2.getByRole("button", { name: "Email a sign-in link instead" }).click(); await p2.waitForTimeout(1500);
  const mail = await (await fetch(API + "/e2e/outbox")).json();
  const last = mail.filter((m) => m.text.includes("/sign-in-link?token=")).pop(); if (!last) throw new Error("no mail");
  await p2.goto(B + "/sign-in-link?token=" + last.text.match(/sign-in-link\?token=([^\s"<>]+)/)[1]); await p2.waitForTimeout(1200);
  await p2.getByRole("button", { name: "Sign me in" }).click(); await p2.waitForTimeout(2500);
  if (!p2.url().includes("/w/default/leads")) throw new Error("landed " + p2.url()); return "signed in, landed on next";
});
writeFileSync(RESULTS + "report.json", JSON.stringify(report, null, 1));
for (const i of report.interactions.filter((x) => !x.ok)) console.log(`INTERACTION ${i.name}: ${i.note ?? ""}`);
const bad = report.pages.filter((p) => p.errs.length || p.over > 0 || p.notBuilt || p.h1 === "(no h1)");
const failed = report.flows.filter((f) => !f.ok);
for (const p of bad) console.log(`PAGE ${p.name} ${p.url}: h1 "${p.h1}", overflow ${p.over}, notBuilt ${p.notBuilt}, ${p.errs.join(" | ")}`);
for (const f of failed) console.log(`FLOW ${f.name}: ${f.note}`);
console.log(`pages ${report.pages.length}, with problems ${bad.length}; flows ok ${report.flows.length - failed.length}/${report.flows.length}`);
await b.close();
if (bad.length || failed.length) process.exitCode = 1;
