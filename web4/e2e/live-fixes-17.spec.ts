/**
 * Live fixes 17: a note sent back to be written again stays in the list in place, saying it is
 * being rewritten, until the new draft (or the earlier note, restored when the rewrite did not
 * finish) arrives; the selection follows it. Route mocks only (the fake vendors never fail a rewrite).
 */
import { expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, type ReviewItem } from "./helpers";

test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("a rewrite stays in place as Rewriting until the earlier note comes back", { tag: ["@review"] }, async ({ page }) => {
  test.setTimeout(90_000);
  await track(page);
  const api = await signIn(page);
  const [template] = await makeDrafts(api, [unique("rewrite-me")]);
  const first: ReviewItem = standIn(template!, 1, { flagged: true });
  first.message.lint_report = { word_count: 60, reading_grade: 6, issues: [{ rule: "stock_phrase", message: "It repeats a stock line." }] };
  const back: ReviewItem = standIn(template!, 2);
  back.company.id = first.company.id;
  back.company.name = first.company.name;
  back.company.fit_score = first.company.fit_score;
  back.message.lint_report = {
    word_count: 60,
    reading_grade: 6,
    issues: [{ rule: "rewrite_unfinished", message: "The rewrite did not finish; your earlier note is kept" }],
  };
  back.flagged = true;
  await serveQueue(page, [first]);
  let rewritten = false;
  let polls = 0;
  await page.route(/\/api\/review(\?.*)?$/, (route) => {
    if (!rewritten) return route.fulfill({ json: [first] });
    polls += 1;
    return route.fulfill({ json: polls < 2 ? [] : [back] });
  });
  // The panel reads the selected note's own detail: serve the restored note's too.
  await page.route(/\/api\/review\/stand-in-2$/, (route) => route.fulfill({ json: { item: back, notes: [], history: [] } }));
  await page.route(/\/api\/review\/stand-in-1\/rewrite$/, (route) => {
    rewritten = true;
    return route.fulfill({ json: first.company });
  });

  await page.goto(`/w/default/review?message=${first.message.id}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /^Rewrite this / }).first().click();
  const note = page.getByTestId("rewriting");
  await expect(note).toContainText("Rewriting this note. This takes about two minutes.");

  // The earlier note comes back, flagged, and is the selected one.
  await expect(page.getByText("The rewrite did not finish; your earlier note is kept").first()).toBeVisible({ timeout: 40_000 });
  await expect(page).toHaveURL(/message=stand-in-2/);
});

test("a rewrite still in flight is shown as Rewriting after a reload", { tag: ["@review"] }, async ({ page }) => {
  test.setTimeout(90_000);
  await track(page);
  const api = await signIn(page);
  const [template] = await makeDrafts(api, [unique("rewrite-reload")]);
  const first: ReviewItem = standIn(template!, 1);
  const fresh: ReviewItem = standIn(template!, 2);
  fresh.company.id = first.company.id;
  fresh.company.name = first.company.name;
  let arrived = false;
  let queueServedFresh = false;
  // The server says the note is being rewritten; the queue has nothing for it yet. The real server
  // drops the note from the rewriting list only once its new draft is in the queue, and the page polls
  // the two lists separately, so the mock does the same: "rewriting" ends only after the queue showed the new draft.
  await page.route(/\/api\/review(\?.*)?$/, (route) => {
    if (arrived) queueServedFresh = true;
    return route.fulfill({ json: arrived ? [fresh] : [] });
  });
  await page.route(/\/api\/review\/rewriting$/, (route) => route.fulfill({ json: queueServedFresh ? [] : [first] }));
  await page.route(/\/api\/review\/stand-in-2$/, (route) => route.fulfill({ json: { item: fresh, notes: [], history: [] } }));

  await page.goto(`/w/default/review?message=${first.message.id}`, { waitUntil: "networkidle" });
  await expect(page.getByTestId("rewriting")).toContainText("Rewriting this note.");
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByTestId("rewriting")).toContainText("Rewriting this note.");

  // The new draft arrives: it takes the note's place and is the selected one.
  arrived = true;
  await expect(page.getByTestId("rewriting")).toHaveCount(0, { timeout: 40_000 });
  await expect(page).toHaveURL(/message=stand-in-2/);
});
