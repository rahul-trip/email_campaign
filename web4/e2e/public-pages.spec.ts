/**
 * TEST-GAPS 9: the pages people reach from an email, signed out. A reset link works once; a dead
 * invitation or reset link says so and changes nothing. Real server (its outbox gives the links).
 */
import { expect, invite, PASSWORD, signIn, test, track, unique, writes } from "./helpers";

const WRITE = { "X-Requested-With": "outbound" };

test("a reset link sets a new password once, signs in, and then cannot be used again", { tag: ["@public"] }, async ({ page, browser, baseURL }) => {
  const person = `reset@${unique("reset")}`;
  const admin = await browser.newPage({ baseURL });
  await invite(await signIn(admin), browser, baseURL, person);
  await admin.close();

  await track(page);
  await page.goto("/forgot-password");
  await page.getByRole("textbox", { name: "Email" }).fill(person);
  await page.getByRole("button", { name: "Email me a reset link" }).click();
  await expect(page.getByText("Check your email")).toBeVisible();
  const sent = (await (await page.request.get("/e2e/outbox")).json()) as { to: string; text: string }[];
  const link = sent.filter((m) => m.to === person).at(-1)?.text.match(/https?:\/\/\S+\/reset-password\?token=[\w-]+/)?.[0];
  expect(link, "the reset link").toBeTruthy();
  const path = new URL(link!).pathname + new URL(link!).search;

  await page.goto(path);
  await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
  const save = page.getByRole("button", { name: "Save and sign in" });
  const fresh = `${PASSWORD}-new`;
  await page.getByLabel("New password", { exact: true }).fill("abcdefgh");
  await expect(save).toBeDisabled();
  await expect(page.getByText("An uppercase letter (not yet)")).toBeAttached();
  await expect(page.getByText("A lowercase letter (done)")).toBeAttached();
  await page.getByLabel("New password", { exact: true }).fill(fresh);
  await page.getByLabel("New password again", { exact: true }).fill(`${fresh}x`);
  await expect(page.getByText("The two passwords differ.")).toBeVisible();
  await expect(save).toBeDisabled();
  expect(await writes(page, /password\/reset/)).toEqual([]);

  await page.getByLabel("New password again", { exact: true }).fill(fresh);
  const answer = page.waitForResponse((r) => r.url().endsWith("/api/auth/password/reset"));
  await save.click();
  expect((await answer).ok()).toBe(true);
  await expect(page).not.toHaveURL(/reset-password|sign-in/);
  // Let the page's own post-sign-in navigation and requests finish, or the next goto cancels them (ERR_ABORTED).
  await page.waitForLoadState("networkidle");

  // The new password works and the old one does not.
  const login = (password: string) => page.request.post("/api/auth/login", { data: { email: person, password }, headers: WRITE });
  expect((await login(fresh)).ok()).toBe(true);
  expect((await login(PASSWORD)).ok()).toBe(false);

  // A second use of the same link: the page checks it on load and shows the dead-link card at once,
  // with no form to fill in first.
  await page.context().clearCookies();
  await page.goto(path);
  await expect(page.getByRole("heading", { name: "This link cannot be used" })).toBeVisible();
  await expect(page.getByLabel("New password", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Email me a new reset link" })).toBeVisible();
  expect((await login(fresh)).ok()).toBe(true);
  await page.goto("/reset-password?token=made-up-token-not-real");
  await expect(page.getByRole("link", { name: "Email me a new reset link" })).toBeVisible();
});

test("a reset link with no code asks for a new one and sends nothing", { tag: ["@public"] }, async ({ page }) => {
  await track(page);
  await page.goto("/reset-password");
  await expect(page.getByText("The reset link is missing its code")).toBeVisible();
  await expect(page.getByRole("link", { name: "Ask for a new link" })).toBeVisible();
  expect(await writes(page)).toEqual([]);
});

test("a made-up invitation link cannot be used", { tag: ["@public"] }, async ({ page }) => {
  await track(page);
  await page.goto(`/invite/not-a-real-invitation-${Date.now()}`);
  await expect(page.getByRole("heading", { name: "This invitation cannot be used" })).toBeVisible();
  expect(await writes(page)).toEqual([]);
});
