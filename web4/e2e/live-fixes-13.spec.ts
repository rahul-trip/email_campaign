// Live fixes 13: a note that fails a check can be rewritten and not approved as it is; the bell does
// not claim a stale count; the onboarding top bar tag. The queue is served from memory (made-up data).
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, type ReviewItem } from "./helpers";

test("a note with a reading-grade flag offers Rewrite and cannot be approved as it is", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [template] = (await makeDrafts(api, [unique("grade")])) as [ReviewItem];
  await asJobSeeker(page);
  const item = standIn(template, 1, { flagged: true });
  item.message.lint_report = {
    flagged: true,
    reading_grade: 9.1,
    issues: [{ rule: "reading_level", message: "Reading grade is 9.1; it must be 8 or lower. Use shorter sentences and plainer words." }],
  };
  const approvals = await serveQueue(page, [item]);
  await page.goto("/w/default/review", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Stand-in 1/ }).click();
  await expect(page.getByRole("button", { name: "Rewrite this note" })).toBeVisible();
  await page.getByRole("button", { name: "Keep", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Approve/ }).first()).toBeDisabled();
  expect(approvals).toHaveLength(0);
});

test("the bell words an intro-note notice as written, not as ready", async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.route("**/api/me/notifications", (route) =>
    route.request().method() !== "GET"
      ? route.fallback()
      : route.fulfill({ json: { unread: 1, items: [{ id: "n1", kind: "drafts_ready", data: { drafts: 15, hot: 0 }, created_at: "2026-12-09T10:00:00+00:00", read: false, workspace_id: null }] } }),
  );
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Notifications/ }).click();
  await expect(page.getByText("15 intro notes written")).toBeVisible();
});
