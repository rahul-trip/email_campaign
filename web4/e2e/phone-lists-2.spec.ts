/**
 * LinkedIn and Jobs on a phone (390x844): one row of controls, one row of tabs, filters and sort in
 * bottom sheets, chips for what is on. Desktop is untouched (the other specs run at desktop size).
 * The lists are answered by page.route stand-ins that apply the link's params, so a change of
 * filter shows in both the request and the rows.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test } from "./helpers";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

const noSideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

/** How much of the screen the controls take: from the page title to the top of `selector`. */
async function controlsShare(page: Page, selector: string) {
  const title = await box(page, "main h1");
  return ((await box(page, selector)).y - title.y) / 844;
}

async function box(page: Page, selector: string) {
  const b = await page.locator(selector).first().boundingBox();
  expect(b, selector).toBeTruthy();
  return b!;
}

type Fake = { id: string; name: string; country: string; fit: number; hot: boolean; email: boolean; state: string };
const FAKES: Fake[] = [
  { id: "c1", name: "Alpha", country: "US", fit: 92, hot: true, email: true, state: "drafted" },
  { id: "c2", name: "Beta", country: "US", fit: 71, hot: false, email: false, state: "drafted" },
  { id: "c3", name: "Gamma", country: "GB", fit: 64, hot: false, email: true, state: "drafted" },
  { id: "c4", name: "Delta", country: "GB", fit: 88, hot: true, email: true, state: "sent" },
];

const rowOf = (c: Fake) => ({
  company_name: `${c.name} Labs`,
  company_status: c.email ? "ready" : "failed",
  failure_kind: c.email ? null : "no_email",
  country_code: c.country,
  domain: `${c.name.toLowerCase()}.example`,
  fit_score: c.fit,
  fit_reason: "Builds what you do",
  hot: c.hot,
  person: `Person ${c.name}`,
  title: "Head of Engineering",
  profile: `https://www.linkedin.com/in/${c.name.toLowerCase()}`,
  item: { company_id: c.id, contact_id: `p-${c.id}`, created_at: "2026-12-01T10:00:00Z", edited: false, id: `m-${c.id}`, issues: [], message: "Hello there", note: "Hi, a short note", sent_at: null, state: c.state },
});

/** /api/linkedin answers from FAKES, narrowed by the params; every request is kept. */
async function fakeLinkedIn(page: Page, only: Fake[] = FAKES) {
  const asked: URL[] = [];
  await page.route("**/api/linkedin?**", (route) => {
    const u = new URL(route.request().url());
    asked.push(u);
    const p = u.searchParams;
    let rows = only.filter((c) => c.state === (p.get("state") ?? "drafted"));
    if (p.get("hot")) rows = rows.filter((c) => c.hot);
    if (p.get("min_fit")) rows = rows.filter((c) => c.fit >= Number(p.get("min_fit")));
    if (p.get("country")) rows = rows.filter((c) => c.country === p.get("country"));
    if (p.get("no_email")) rows = rows.filter((c) => c.email === (p.get("no_email") === "false"));
    if (p.get("q")) rows = rows.filter((c) => c.name.toLowerCase().includes(p.get("q")!.toLowerCase()));
    return route.fulfill({ json: { items: rows.map(rowOf), total: rows.length } });
  });
  return asked;
}

test("LinkedIn on a phone: compact controls with and without messages, one tab row", async ({ page }) => {
  await signIn(page);
  await fakeLinkedIn(page, []);
  await page.goto("/w/default/linkedin");
  await expect(page.getByText("No LinkedIn messages yet")).toBeVisible();
  expect(await controlsShare(page, "main .card")).toBeLessThan(0.35);
  const tabs = page.getByRole("tab");
  const rects = await tabs.evaluateAll((els) => els.map((e) => e.getBoundingClientRect()));
  expect(new Set(rects.map((r) => Math.round(r.y))).size).toBe(1);
  for (const r of rects) expect(r.height).toBeGreaterThanOrEqual(32);
  // Nothing in Skipped: no tab for it. Nothing filters: no chips.
  await expect(page.getByRole("tab", { name: /^Skipped/ })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: /^Drafted/ })).toBeVisible();
  await expect(page.getByRole("group", { name: "Filters on" })).toHaveCount(0);
  expect(await noSideways(page)).toBe(true);
});

test("LinkedIn on a phone: sheets, params, chips, zero results", async ({ page }) => {
  await signIn(page);
  const asked = await fakeLinkedIn(page);
  await page.goto("/w/default/linkedin");
  const first = page.getByRole("button", { name: /^Person Alpha/ });
  await expect(first).toBeVisible();
  expect(((await first.boundingBox())!.y - (await box(page, "main h1")).y) / 844).toBeLessThan(0.45);
  expect(await noSideways(page)).toBe(true);

  const filters = page.getByRole("button", { name: "Filters", exact: true });
  const sort = page.getByRole("button", { name: /^Sort:/ });
  for (const b of [filters, sort]) {
    const r = (await b.boundingBox())!;
    expect(r.width).toBeGreaterThanOrEqual(44);
    expect(r.height).toBeGreaterThanOrEqual(44);
  }

  // The sheet traps focus; Escape closes it and focus goes back to its button.
  await filters.click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await expect(sheet).toBeVisible();
  for (let i = 0; i < 20; i++) {
    await page.keyboard.press("Tab");
    expect(await sheet.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(filters).toBeFocused();

  // A switch writes the link and the request; the chip and the badge appear.
  await filters.click();
  await sheet.getByRole("switch", { name: "Hot" }).click();
  await expect(page).toHaveURL(/hot=true/);
  await expect.poll(() => asked.at(-1)?.searchParams.get("hot")).toBe("true");
  await expect(sheet.getByRole("button", { name: "Show 1 message" })).toBeVisible();
  for (const b of await sheet.getByRole("button").all()) expect((await b.boundingBox())!.height).toBeGreaterThanOrEqual(40);
  await sheet.getByRole("radio", { name: "80+" }).click();
  await expect.poll(() => asked.at(-1)?.searchParams.get("min_fit")).toBe("80");
  await sheet.getByRole("button", { name: /^Show / }).click();
  await expect(page.getByRole("button", { name: "Filters, 2 on" })).toBeVisible();
  const chip = page.getByRole("button", { name: /^Remove filter Hot/ });
  expect((await chip.boundingBox())!.height).toBeGreaterThanOrEqual(32);
  await chip.click();
  await expect(page).not.toHaveURL(/hot=/);

  // Clear all inside the sheet.
  await page.getByRole("button", { name: /^Filters, 1 on/ }).click();
  await sheet.getByRole("button", { name: "Clear all" }).click();
  await expect(page).not.toHaveURL(/fit=/);
  await sheet.getByRole("button", { name: /^Show / }).click();
  await expect(page.getByRole("group", { name: "Filters on" })).toHaveCount(0);

  // Sort: a key, then the other direction.
  await sort.click();
  const sortSheet = page.getByRole("dialog", { name: "Sort" });
  await sortSheet.getByRole("radio", { name: "Name" }).click();
  await expect(page).toHaveURL(/sort=company/);
  await sortSheet.getByRole("radio", { name: "Z to A" }).click();
  await expect(page).toHaveURL(/dir=desc/);
  await expect.poll(() => asked.at(-1)?.searchParams.get("direction")).toBe("desc");
  await sortSheet.getByRole("radio", { name: "A to Z" }).click();
  await expect(page).not.toHaveURL(/dir=/);
  await page.keyboard.press("Escape");
  await expect(sortSheet).toBeHidden();

  // Zero results sit directly under the controls, with a way out.
  await page.goto("/w/default/linkedin?country=GB&hot=true&fit=90");
  await expect(page.getByText(/No messages match all 3 filters/)).toBeVisible();
  expect(await controlsShare(page, "main .card")).toBeLessThan(0.45);
  await page.getByRole("button", { name: /^Remove filter Score/ }).click();
  await expect(page).not.toHaveURL(/fit=/);
  expect(await noSideways(page)).toBe(true);
});

test("LinkedIn on a phone: the state tab changes the list", async ({ page }) => {
  await signIn(page);
  const asked = await fakeLinkedIn(page);
  await page.goto("/w/default/linkedin");
  await page.getByRole("tab", { name: /^Sent/ }).click();
  await expect(page).toHaveURL(/state=sent/);
  await expect.poll(() => asked.at(-1)?.searchParams.get("state")).toBe("sent");
  await expect(page.getByRole("button", { name: /^Person Delta/ })).toBeVisible();
});

const ROLE = (n: number, remote: "yes" | "no", closeness: "close" | "related") => ({
  closeness,
  company_id: null,
  company_name: `Role Co ${n}`,
  domain: `role${n}.example`,
  place: "Remote, US",
  published: "2026-12-01",
  remote,
  source: "board",
  team: "Engineering",
  title: `Engineer ${n}`,
  url: `https://role${n}.example/jobs/1`,
  contact: "none",
});
const ROLES = [ROLE(1, "yes", "close"), ROLE(2, "no", "close"), ROLE(3, "yes", "related")];

async function fakeRoles(page: Page, all = ROLES) {
  const asked: URL[] = [];
  await page.route("**/api/roles?**", (route) => {
    const u = new URL(route.request().url());
    asked.push(u);
    const p = u.searchParams;
    let items = all;
    if (p.get("closeness") && p.get("closeness") !== "all") items = items.filter((r) => r.closeness === p.get("closeness"));
    if (p.get("remote")) items = items.filter((r) => r.remote === p.get("remote"));
    return route.fulfill({
      json: { close: all.filter((r) => r.closeness === "close").length, related: all.filter((r) => r.closeness === "related").length, companies: 3, items, total: items.length, read_at: null, yc_jobs: [] },
    });
  });
  return asked;
}

test("Jobs on a phone: compact controls with and without roles, tabs, sheet, chips", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  const asked = await fakeRoles(page);
  await page.goto("/w/default/jobs");
  await expect(page.getByText("Engineer 1")).toBeVisible();
  expect(await controlsShare(page, "main ul > li")).toBeLessThan(0.45);
  expect(await noSideways(page)).toBe(true);
  // One row of tabs; no sort button (the page has no sort).
  const tabs = page.getByRole("tab");
  const rects = await tabs.evaluateAll((els) => els.map((e) => e.getBoundingClientRect()));
  expect(rects.length).toBe(3);
  expect(new Set(rects.map((r) => Math.round(r.y))).size).toBe(1);
  await expect(page.getByRole("button", { name: /^Sort:/ })).toHaveCount(0);
  await page.getByRole("tab", { name: /^Related/ }).click();
  await expect(page).toHaveURL(/closeness=related/);
  await expect.poll(() => asked.at(-1)?.searchParams.get("closeness")).toBe("related");
  await page.getByRole("tab", { name: /^All/ }).click();

  const filters = page.getByRole("button", { name: "Filters", exact: true });
  const r = (await filters.boundingBox())!;
  expect(r.width).toBeGreaterThanOrEqual(44);
  expect(r.height).toBeGreaterThanOrEqual(44);
  await filters.click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab");
    expect(await sheet.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(filters).toBeFocused();

  await filters.click();
  await sheet.getByLabel("Where").selectOption("no");
  await expect(page).toHaveURL(/remote=no/);
  await expect.poll(() => asked.at(-1)?.searchParams.get("remote")).toBe("no");
  await expect(sheet.getByRole("button", { name: "Show 1 role" })).toBeVisible();
  await sheet.getByRole("button", { name: /^Show / }).click();
  await expect(page.getByRole("button", { name: "Filters, 1 on" })).toBeVisible();
  const chip = page.getByRole("button", { name: "Remove filter Where: On site" });
  expect((await chip.boundingBox())!.height).toBeGreaterThanOrEqual(32);
  await chip.click();
  await expect(page).not.toHaveURL(/remote=/);

  // Zero results: the message sits right under the controls.
  await page.goto("/w/default/jobs?posted=7&closeness=related&remote=no");
  await expect(page.getByText("No roles match")).toBeVisible();
  expect(await controlsShare(page, "main .card")).toBeLessThan(0.45);
  await page.getByRole("button", { name: "Show all roles" }).click();
  await expect(page).not.toHaveURL(/remote=/);
});

test("Jobs on a phone: with no roles at all the controls stay under 35%", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  await fakeRoles(page, []);
  await page.goto("/w/default/jobs");
  await expect(page.getByText("No open roles found yet")).toBeVisible();
  expect(await controlsShare(page, "main .card")).toBeLessThan(0.35);
  await expect(page.getByRole("tab", { name: /^Close match/ })).toHaveCount(0);
  expect(await noSideways(page)).toBe(true);
});
