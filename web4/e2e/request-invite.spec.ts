/**
 * The public "Request an invite" page (/request-invite): the website field only for finding
 * customers, the choice the landing link asks for, the server's refusal next to its field, a draft
 * kept in the tab, and a thank-you that never repeats the typed address. Real server.
 */
import { expect, test, unique } from "./helpers";

const DRAFT_KEY = "outbound.web4.inviteRequest.draft";

test("finding customers shows the website field, a job search does not", { tag: ["@public"] }, async ({ page }) => {
  await page.goto("/request-invite");
  await expect(page.getByRole("heading", { name: "Request an invite" })).toBeVisible();
  await expect(page.getByRole("radio", { name: /Finding customers/ })).toBeChecked();
  await expect(page.getByLabel(/Company website/)).toBeVisible();
  await expect(page.getByText("So we can see what you sell.")).toBeVisible();

  await page.getByText("A job search").click();
  await expect(page.getByRole("radio", { name: /A job search/ })).toBeChecked();
  await expect(page.getByLabel(/Company website/)).toHaveCount(0);
  await expect(page.getByLabel("Anything we should know? (optional)")).toHaveAttribute("placeholder", /roles you're after/);
});

test("?kind=job pre-selects a job search, and the landing pages pass their kind on", { tag: ["@public"] }, async ({ page }) => {
  await page.goto("/request-invite?kind=job");
  await expect(page.getByRole("radio", { name: /A job search/ })).toBeChecked();
  await expect(page.getByLabel(/Company website/)).toHaveCount(0);

  await page.goto("/welcome/customer");
  await expect(page.locator("#hero").getByRole("link", { name: "Request an invite" }).first()).toHaveAttribute("href", "/request-invite?kind=customer");
  await page.goto("/welcome/job");
  await expect(page.locator("#hero").getByRole("link", { name: "Request an invite" }).first()).toHaveAttribute("href", "/request-invite?kind=job");
});

test("a field the server refuses shows its message by that field and takes the focus", { tag: ["@public"] }, async ({ page }) => {
  await page.goto("/request-invite");
  const email = page.getByLabel("Work email");
  await email.fill("name@company"); // has an "@", so only the server can refuse it
  await page.getByLabel("Your name").fill("Avery Example");
  await page.getByRole("button", { name: "Request an invite" }).click();
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await expect(email).toHaveAttribute("aria-invalid", "true");
  await expect(email).toBeFocused();
});

test("too many tries says so calmly by the button", { tag: ["@public"] }, async ({ page }) => {
  await page.route("**/api/invite-requests", (route) =>
    route.fulfill({ status: 429, contentType: "application/json", body: JSON.stringify({ code: "too_many_attempts", detail: "Too many requests. Try again later." }) }),
  );
  await page.goto("/request-invite");
  await page.getByLabel("Work email").fill(`person@${unique("invite")}`);
  await page.getByLabel("Your name").fill("Avery Example");
  await page.getByRole("button", { name: "Request an invite" }).click();
  await expect(page.getByText("Too many tries. Please wait a little and try again.")).toBeVisible();
});

test("what was typed comes back after a reload, and a sent request thanks without the address", { tag: ["@public"] }, async ({ page }) => {
  const address = `person@${unique("invite")}`;
  await page.goto("/request-invite?kind=customer");
  await page.getByLabel("Work email").fill(address);
  await page.getByLabel("Your name").fill("Avery Example");
  await page.getByLabel(/Company website/).fill("acme-robotics.example");
  await page.getByLabel("Anything we should know? (optional)").fill("Mid-market logistics teams.");
  await expect(page.getByText("27 / 500")).toBeVisible();
  await page.getByLabel("Your name").blur();

  await page.reload();
  await expect(page.getByLabel("Work email")).toHaveValue(address);
  await expect(page.getByLabel("Your name")).toHaveValue("Avery Example");
  await expect(page.getByLabel(/Company website/)).toHaveValue("acme-robotics.example");

  await page.getByRole("button", { name: "Request an invite" }).click();
  await expect(page.getByRole("heading", { name: "Thanks, we'll email you if a place opens." })).toBeVisible();
  await expect(page.getByText("What happens next")).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to the home page" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Already have an invitation? Sign in" })).toBeVisible();
  await expect(page.locator("body")).not.toContainText(address);
  expect(await page.evaluate((key) => sessionStorage.getItem(key), DRAFT_KEY)).toBeNull();
});
