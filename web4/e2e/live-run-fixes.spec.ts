// E2E specs for fixes found on a live run: the guided tour only on Today, one name per pipeline step.
import { expect, makeDrafts, quietIcons, signIn, test, track, unique } from "./helpers";

test("the guided tour never covers a page other than Today", async ({ page }) => {
  await quietIcons(page);
  await signIn(page);
  await page.goto("/w/default/settings", { waitUntil: "networkidle" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(1200); // the tour waits 600ms for the menu before it opens
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("link", { name: "Your desk" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("each pipeline step has one clean name", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("stepper")]);
  await page.goto(`/w/default/leads/${draft!.company.id}`, { waitUntil: "networkidle" });
  const steps = page.getByRole("list", { name: "Where this stands" }).getByRole("button");
  await expect(steps.first()).toHaveAccessibleName(/^Step 1, .+: .+$/);
  await expect(steps.first()).not.toHaveAccessibleName(/Journey/);
});

test("To approve fits a phone with a long sender address, and Approve stays above the menu", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  await makeDrafts(api, [unique("narrow")]);
  const address = "firstname.middlename.lastnamesurname@longpersonaldomain.example";
  await page.route("**/api/mailboxes", (r) => r.fulfill({ json: [{ id: "m1", address, status: "active", is_default: true, provider: "imap" }] }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/w/default/review", { waitUntil: "networkidle" });
  const approve = page.getByRole("button", { name: new RegExp(address) });
  await expect(approve).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const menu = await page.getByRole("navigation", { name: "Tabs" }).boundingBox();
  const button = await approve.boundingBox();
  expect(button!.y + button!.height).toBeLessThanOrEqual(menu!.y);
});

test("Needs you lists an address being checked, as the header counts it", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("checking")]);
  const row = { ...draft!.company, name: "Checking Co", status: "held", hold_reason: "catch_all_resolving" };
  await page.route(/\/api\/companies\?.*hold_reason=catch_all_resolving/, (r) => r.fulfill({ json: { items: [row], total: 1 } }));
  // Nothing else waits, so only the checked address can fill the card.
  await page.route(/\/api\/companies\?bucket=decision/, (r) => r.fulfill({ json: { items: [], total: 0 } }));
  await page.goto("/w/default/", { waitUntil: "networkidle" });
  await expect(page.getByRole("link", { name: "Open Checking Co" })).toBeVisible();
  await expect(page.getByText("Nothing is waiting for you. Everything")).toHaveCount(0);
});

test("a plan note without a next step survives a reload; the palette lists each page once", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [draft] = await makeDrafts(api, [unique("plan")]);
  await page.goto(`/w/default/leads/${draft!.company.id}`, { waitUntil: "networkidle" });
  const note = page.getByRole("textbox", { name: "Your plan" });
  await note.fill("Call after their launch");
  await page.reload({ waitUntil: "networkidle" });
  await expect(note).toHaveValue("Call after their launch");
  await expect(page.getByText("Choose a next step to save it.")).toBeVisible();
  await page.keyboard.press("ControlOrMeta+k");
  const palette = page.getByRole("dialog", { name: "Command palette" });
  await expect(palette.getByRole("option", { name: "Scoreboard" })).toHaveCount(1);
});

test("automatic searching says one thing while setup is unfinished", async ({ page }) => {
  await track(page);
  await signIn(page);
  await page.route("**/api/runs/auto-discovery", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), reason: "setup_not_done", next_search: new Date(Date.now() + 3_600_000).toISOString() } });
  });
  await page.goto("/w/default/runs", { waitUntil: "networkidle" });
  await expect(page.getByText("Waiting until setup is finished.")).toBeVisible();
  await expect(page.getByText(/next search/i)).toHaveCount(0);
});
