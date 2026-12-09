/**
 * Live fixes 16: quick-answer chips on Settings with no draft kept, a flagged note offers Rewrite
 * and a note says what its flag is, and a note being rewritten stays in the list.
 * Route mocks only; the fake vendors cannot make these cases.
 */
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, type ReviewItem } from "./helpers";

test("quick-answer chips show on Settings profile from the quick-answers route", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.route("**/api/setup/suggestions", (route) => route.fulfill({ status: 204 }));
  await page.route("**/api/setup/quick-answers", (route) =>
    route.fulfill({ json: { track: "corporate", answers: { years: [{ value: "9", label: "9 years" }], kind: [], avoid: [] } } }),
  );
  await page.goto("/w/default/settings?tab=sender");
  const years = page.getByRole("spinbutton", { name: "Years of experience" });
  await page.getByRole("group", { name: "Years of experience: quick answers" }).getByRole("button", { name: "9 years" }).click();
  await expect(years).toHaveValue("9");
});

test("a flagged note offers Rewrite and a rewritten note stays listed as Rewriting", { tag: ["@review"] }, async ({ browser, baseURL, page }) => {
  const api = await browser.newPage({ baseURL });
  const [template] = (await makeDrafts(await signIn(api), [unique("lf16")])) as [ReviewItem];
  await api.close();
  const item = standIn(template, 1, { flagged: true });
  item.message.lint_report = { flagged: true, issues: [{ rule: "writer_old", message: "Written under older writing rules. Rewrite this note." }] };
  const other = standIn(template, 2);
  let sent = false;
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await serveQueue(page, [item, other]);
  await page.route(/\/api\/review\/[^/]+\/rewrite$/, (route) => {
    sent = true;
    return route.fulfill({ json: {} });
  });
  // As the real server: once sent back, the note is no longer in the queue.
  await page.route(/\/api\/review(\?.*)?$/, (route) => route.fulfill({ json: sent ? [other] : [item, other] }));
  await page.goto("/w/default/review?message=stand-in-1");
  await expect(page.getByText("Written under older writing rules").first()).toBeVisible();
  await page.getByRole("button", { name: "Rewrite this note" }).first().click();
  await expect(page.getByTestId("rewriting")).toBeVisible();
});
