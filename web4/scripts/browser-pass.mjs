// Full web4 browser pass: every route, both modes, light/dark, 1440 and 390 wide, plus key flows. CI's browser check.
// Against the Python server (as CI): build web4, `uv run python -m scripts.e2e_server`, `sh web4/scripts/seed-e2e.sh`, wait 30 s, then
// `WEB4_URL=http://127.0.0.1:8765 node scripts/browser-pass.mjs` from web4/. Without WEB4_URL it drives the dev server on :5176.
// Uses the machine's own Chrome. Read-only except the flows marked WRITE (they change only the fake server's invented data).
// Output: test-results/browser-pass/{report.json, shots/*.png} under web4/. Exits 1 when a page has a problem or a flow fails.
import { chromium } from "@playwright/test";
import { writeFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
const B = process.env.WEB4_URL ?? "http://127.0.0.1:5176";
const API = process.env.API_URL ?? "http://127.0.0.1:8765";
const RESULTS = fileURLToPath(new URL("../test-results/browser-pass/", import.meta.url));
const OUT = RESULTS + "shots";
mkdirSync(OUT, { recursive: true });
const ROUTES = ["/", "/review", "/attention", "/leads", "/leads?tab=archived", "/targets", "/runs", "/campaigns", "/linkedin", "/triage", "/jobs", "/reports", "/compliance", "/compliance?view=policies",
  "/settings?tab=setup", "/settings?tab=sender", "/settings?tab=mailboxes", "/settings?tab=limits", "/settings?tab=team", "/settings?tab=plan", "/settings?tab=chat", "/settings?tab=me", "/settings?tab=security", "/onboarding", "/no-such-page"];
const PUBLIC = ["/sign-in", "/forgot-password", "/sign-in-link?token=bad", "/workspaces", "/workspaces/new", "/workspaces/join", "/help/chat-apps", "/admin"];
const report = { pages: [], flows: [] };
const b = await chromium.launch({ channel: "chrome" });
async function session(scheme, width) {
  const ctx = await b.newContext({ viewport: { width, height: 900 }, colorScheme: scheme });
  const page = await ctx.newPage();
  await page.goto(B + "/sign-in");
  await page.getByLabel("Work or personal email").fill("operator@e2e.example");
  await page.getByLabel("Password", { exact: true }).fill("E2e-password-1234567!");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForTimeout(2500);
  // The guided tour opens once per browser and covers the page: mark it seen for this account.
  await page.addInitScript(() => { const orig = Storage.prototype.getItem; Storage.prototype.getItem = function (k) { return typeof k === "string" && k.startsWith("outbound.web4.tour.") ? "done" : orig.call(this, k); }; });
  return { ctx, page };
}
async function check(page, url, name) {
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
  await page.goto(B + url); await page.waitForTimeout(2200);
  const m = await page.evaluate(() => {
    const over = document.documentElement.scrollWidth - innerWidth;
    const small = [...document.querySelectorAll("body *")].filter((e) => e.childNodes.length && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12 && e.offsetParent).length;
    const tiny = [...document.querySelectorAll("button, a[href], [role=button], input, select")].filter((e) => { const r = e.getBoundingClientRect(); return e.offsetParent && r.width > 0 && (r.width < 24 || r.height < 24); }).length;
    const h1 = document.querySelector("h1")?.textContent?.trim() ?? "(no h1)";
    const notBuilt = document.body.innerText.includes("Not built in web4 yet");
    return { over, small, tiny, h1, notBuilt };
  });
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
  page.off("pageerror", onErr); page.off("console", onCon); page.off("response", onRes);
  report.pages.push({ name, url, ...m, errs: [...new Set(errs)] });
}
for (const scheme of ["light", "dark"]) for (const width of [1440, 390]) {
  const { ctx, page } = await session(scheme, width);
  for (const ws of ["default", "alex-job-search"]) for (const r of ROUTES) await check(page, `/w/${ws}${r}`, `${scheme}-${width}-${ws === "default" ? "cs" : "js"}${r.replace(/[/?=]/g, "_")}`);
  if (scheme === "light" && width === 1440) for (const p of PUBLIC) await check(page, p, `pub${p.replace(/[/?=]/g, "_")}`);
  await ctx.close();
}
// Flows (light, 1440). WRITE flows change only invented test data on the fake server.
const { page } = await session("light", 1440);
const flow = async (name, fn) => { try { report.flows.push({ name, ok: true, note: await fn() }); } catch (e) { report.flows.push({ name, ok: false, note: String(e).slice(0, 300) }); } };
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
const bad = report.pages.filter((p) => p.errs.length || p.over > 0 || p.notBuilt || p.h1 === "(no h1)");
const failed = report.flows.filter((f) => !f.ok);
for (const p of bad) console.log(`PAGE ${p.name} ${p.url}: h1 "${p.h1}", overflow ${p.over}, notBuilt ${p.notBuilt}, ${p.errs.join(" | ")}`);
for (const f of failed) console.log(`FLOW ${f.name}: ${f.note}`);
console.log(`pages ${report.pages.length}, with problems ${bad.length}; flows ok ${report.flows.length - failed.length}/${report.flows.length}`);
await b.close();
if (bad.length || failed.length) process.exitCode = 1;
