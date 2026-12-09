/**
 * Live fixes 15: the quick-answer chips show with no kept draft, and the LinkedIn tab counts agree
 * with the menu badge whatever the filters are (route mocks for both).
 */
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

test("the profile page shows quick-answer chips with no draft kept", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.route("**/api/setup/suggestions", (route) => route.fulfill({ status: 204, body: "" }));
  // The e2e workspace is a seller on the server (`asJobSeeker` only changes what the app is told), so the
  // route is a mock here; the server's own answer is covered by tests/api/test_setup_suggestions.py.
  await page.route("**/api/setup/quick-answers", (route) =>
    route.fulfill({ json: { track: "corporate", answers: { years: [{ value: 5, label: "5 years" }, { value: 8, label: "8 years" }], kind: [], avoid: [] } } }),
  );
  await page.goto("/w/default/settings?tab=sender");
  const years = page.getByRole("spinbutton", { name: "Years of experience" });
  await years.fill("");
  const chips = page.getByRole("group", { name: "Years of experience: quick answers" });
  await expect(chips).toBeVisible();
  await expect(chips.getByRole("button").first()).toBeVisible();
});

test("the Drafted tab counts what the menu badge counts, even with a filter in the link", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.route("**/api/linkedin?**", (route) => {
    const url = new URL(route.request().url());
    const filtered = url.searchParams.has("hot") || url.searchParams.has("min_fit") || url.searchParams.has("country");
    const state = url.searchParams.get("state") ?? "drafted";
    const total = state === "drafted" ? (filtered ? 0 : 35) : 0;
    return route.fulfill({ json: { items: [], total } });
  });
  await page.goto("/w/default/linkedin?hot=true");
  await expect(page.getByRole("radio", { name: /Drafted 35/ }).or(page.getByRole("tab", { name: /Drafted 35/ })).or(page.getByText("Drafted 35"))).toBeVisible();
});
