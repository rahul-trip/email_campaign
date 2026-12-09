/**
 * List filters kept in the link: the Jobs page's quick chips and Filters menu (a job seeker's
 * workspace, roles served by a stand-in that reads the same query), and the To approve queue's
 * narrowing chips. A reload keeps them, Clear all takes them off, and a phone never scrolls sideways.
 */
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, type ReviewItem } from "./helpers";

test("Jobs: chips and the menu write the link, the rows follow, a reload keeps them", async ({ page }) => {
  await signIn(page);
  await asJobSeeker(page);
  const asked: string[] = [];
  await page.route(/\/api\/roles\?/, (route) => {
    const url = new URL(route.request().url());
    asked.push(url.search);
    const remote = url.searchParams.get("remote");
    const item = (title: string, r: string) => ({
      company_id: null,
      company_name: "Acme",
      domain: "acme.example",
      title,
      place: "Delhi",
      remote: r,
      team: "",
      published: "",
      url: `https://jobs.example/${title}`,
      source: "board",
      closeness: "close",
      contact: "none",
      why: "",
    });
    const all = [item("Backend Engineer", "yes"), item("Onsite Engineer", "no")];
    const items = remote ? all.filter((i) => i.remote === remote) : all;
    return route.fulfill({
      json: {
        items,
        total: items.length,
        close: 2,
        related: 0,
        companies: 1,
        read_at: null,
        yc_jobs: [],
      },
    });
  });
  await page.goto("/w/default/jobs");
  await expect(page.getByText("Onsite Engineer")).toBeVisible();
  await page.getByRole("button", { name: "Remote", exact: true }).click();
  await expect(page).toHaveURL(/remote=yes/);
  await expect(page.getByText("Onsite Engineer")).toBeHidden();
  await page.reload();
  await expect(page.getByRole("button", { name: "Remote", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(page).not.toHaveURL(/remote=/);
  await page.getByRole("button", { name: /^Filters/ }).click();
  await page.getByRole("dialog", { name: "Filters" }).getByRole("button", { name: "On site" }).click();
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/remote=no/);
  await expect(page.getByText("Backend Engineer")).toBeHidden();
  expect(asked.some((q) => q.includes("remote=no"))).toBeTruthy();
  await page.setViewportSize({ width: 390, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
});

test("To approve: Flagged and Hot narrow the queue and say when they hide everything", async ({ page }) => {
  const api = await signIn(page);
  await track(page);
  const [template] = await makeDrafts(api, [unique("filters")]);
  const items: ReviewItem[] = [standIn(template!, 1, { flagged: true }), standIn(template!, 2), standIn(template!, 3)];
  items.forEach((i) => Object.assign(i.company, { hot: false }));
  await serveQueue(page, items);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/w/default/review");
  const queue = page.getByRole("navigation", { name: /to approve/i });
  await queue.getByRole("button", { name: /^Flagged/ }).click();
  await expect(page).toHaveURL(/only=flagged/);
  await expect(queue.getByText("Stand-in 1")).toBeVisible();
  await expect(queue.getByText("Stand-in 2")).toBeHidden();
  await page.reload();
  await expect(queue.getByRole("button", { name: /^Flagged/ })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/w/default/review?only=hot");
  await expect(page.getByText("The filter hides all 3 waiting.")).toBeVisible();
  await page.getByRole("button", { name: "Show all 3" }).click();
  await expect(page).not.toHaveURL(/only=/);
});

const fits = (page: import("@playwright/test").Page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

test("Records: Added this week and the menu write the link; a phone does not scroll sideways", async ({ page }) => {
  const api = await signIn(page);
  await track(page);
  await makeDrafts(api, [unique("added")]);
  await page.goto("/w/default/leads");
  await page.getByRole("button", { name: "Added this week" }).click();
  await expect(page).toHaveURL(/added=7/);
  await page.reload();
  await expect(page.getByRole("button", { name: "Added this week" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: /^Filters/ }).click();
  await page.getByRole("dialog", { name: "Filters" }).getByRole("button", { name: "This month" }).click();
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/added=30/);
  await page.setViewportSize({ width: 390, height: 800 });
  expect(await fits(page)).toBeTruthy();
});

test("To approve on a phone: the chips are there and nothing scrolls sideways", async ({ page }) => {
  const api = await signIn(page);
  await track(page);
  const [template] = await makeDrafts(api, [unique("phone")]);
  await serveQueue(page, [standIn(template!, 1, { flagged: true }), standIn(template!, 2)]);
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/w/default/review");
  await page.getByRole("button", { name: /^Flagged/ }).click();
  await expect(page).toHaveURL(/only=flagged/);
  expect(await fits(page)).toBeTruthy();
});

test("Menu: LinkedIn messages sits right under To approve, and the badges are read out", async ({ page }) => {
  await signIn(page);
  await page.route(/\/api\/linkedin\?/, (route) =>
    route.fulfill({ json: { items: [], total: 120, showing: 0, offset: 0, limit: 1, next_offset: null, truncated: false, note: null } }),
  );
  await page.goto("/w/default");
  await expect(page.getByRole("link", { name: /^To approve/ }).first()).toBeVisible();
  const names = await page.getByRole("navigation", { name: "Main" }).first().getByRole("link").allInnerTexts();
  const labels = names.map((n) => n.trim());
  const at = labels.findIndex((n) => n.startsWith("To approve"));
  expect(labels[at + 1]).toMatch(/^LinkedIn messages/);
  await expect(page.getByRole("link", { name: /LinkedIn messages/ }).first()).toContainText("99+");
  await expect(page.getByRole("link", { name: /LinkedIn messages/ }).first()).toContainText("120 LinkedIn messages waiting");
});
