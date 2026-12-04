import { emailedToken, expect, test } from "./helpers";
import { fillFromFound, staffLogin } from "./seeker-helpers";

const WRITE = { "X-Requested-With": "outbound" };

test("a person chooses 'looking for a job', adds what they are, confirms the profile, says what they want and starts the first search", async ({ page, browser }) => {
  test.setTimeout(150_000);
  await staffLogin(page);
  // A new person with no workspace: staff invite them to Outbound itself.
  const email = `jo-${Date.now().toString(36)}@seeker-onboard.example`;
  const invited = await page.request.post("/api/admin/invitations", { data: { email }, headers: WRITE });
  expect(invited.status()).toBe(201);
  const token = await emailedToken(page, "invite", email);

  const jo = await (await browser.newContext()).newPage();
  await jo.goto(`/invite/${token}`);
  await jo.getByLabel("Choose a password").fill("violet harbour quietly sixteen");
  await jo.getByText("I accept the Terms of Service").click();
  await jo.getByRole("button", { name: "Create my account" }).click();

  // Choosing "looking for a job" makes a job-seeker workspace; nothing says it can be changed later.
  await expect(jo.getByText("What will you use Outbound for?")).toBeVisible();
  await expect(jo.getByRole("button", { name: "Create workspace" })).toBeDisabled();
  await jo.getByRole("radio", { name: /I am looking for a job/ }).check();
  await jo.getByLabel("Your name").fill("Jo Onboard");
  await expect(jo.getByText("This cannot be changed later.")).toBeVisible();
  await jo.getByRole("button", { name: "Create workspace" }).click();
  await expect(jo).toHaveURL(/\/w\/[^/]+\/onboarding$/);
  const me = await (await jo.request.get("/api/auth/me")).json();
  await jo.evaluate((key) => localStorage.setItem(key, "done"), `outbound.tour.job_seeker.${me.user.id}`);

  // 2. About you: nothing added, nothing can go on.
  await expect(jo.getByRole("heading", { name: "About you" })).toBeVisible();
  await expect(jo.locator("[aria-current=step]").locator("visible=true")).toContainText("About you");
  const count = jo.getByRole("status").filter({ hasText: /of 4 added/ });
  const draft = jo.getByRole("button", { name: "Draft my profile" });
  await expect(count).toContainText("0 of 4 added");
  await expect(draft).toBeDisabled();

  // A document does not count towards the four.
  const documents = jo.getByRole("listitem").filter({ has: jo.getByRole("heading", { name: /Other documents/ }) });
  await documents.locator("input[type=file]").setInputFiles({ name: "cv-notes.txt", mimeType: "text/plain", buffer: Buffer.from("Jo Onboard built forecasting pipelines in Python for six years.") });
  await expect(documents).toContainText("cv-notes.txt");
  await expect(count).toContainText("0 of 4 added");
  await expect(draft).toBeDisabled();

  // One of the four is not enough: 1 of 4 cannot go on.
  await jo.getByLabel("GitHub username").fill("octocat");
  await jo.getByRole("button", { name: "Add GitHub" }).click();
  await expect(count).toContainText("1 of 4 added");
  await expect(draft).toBeDisabled();

  // Two GitHub accounts are one of the four. (The fake code host knows one user only, so the second
  // is listed with "could not find" and is not counted; the same account twice is one entry.)
  await jo.getByRole("button", { name: "Add another GitHub" }).click();
  await jo.getByLabel("GitHub username").fill("octocat-two");
  await jo.getByRole("button", { name: "Add GitHub" }).click();
  await expect(jo.getByRole("list", { name: "GitHub: added" }).getByRole("listitem")).toHaveCount(2);
  await expect(count).toContainText("1 of 4 added");
  await expect(draft).toBeDisabled();

  // Two of the four can go on.
  await jo.getByLabel("Website address").fill("https://jo-onboard.com");
  await jo.getByRole("button", { name: "Add Website" }).click();
  await expect(count).toContainText("2 of 4 added");
  await expect(draft).toBeEnabled();
  await draft.click();
  await fillFromFound(jo);

  // 3. Your profile: drafted, two parts read one at a time, then confirmed.
  await expect(jo.getByRole("heading", { name: "Your profile" })).toBeVisible();
  const confirm = jo.getByRole("checkbox", { name: "Everything here is true" });
  await expect(jo.getByRole("heading", { name: "Check: You" })).toBeVisible();
  await expect(jo.getByLabel("Name", { exact: true })).toHaveValue("Jo Onboard"); // their own name stays
  await expect(jo.getByLabel("Headline")).toHaveValue("Backend engineer"); // and the draft filled the rest
  await expect(confirm).toHaveCount(0); // the confirmation comes only after the last part
  for (const part of ["Your work"]) {
    await jo.getByRole("button", { name: "Looks right" }).click();
    await expect(jo.getByRole("heading", { name: `Check: ${part}` })).toBeVisible();
  }
  await expect(jo.getByText("2 of 2 parts read")).toBeVisible();
  await confirm.check();
  await jo.getByRole("button", { name: "Save my profile" }).click();

  // 4. What you want: a starting point fills the form; saving it makes the search.
  await expect(jo.getByRole("heading", { name: "What you want" })).toBeVisible();
  await jo.getByRole("button", { name: /Funded AI startups, backend, remote/ }).click();
  await expect(jo.getByLabel("Roles you want")).toBeVisible();
  await jo.getByRole("button", { name: "Save and continue" }).click();

  // 5. First companies: one press starts the search and the page says what it is doing.
  await expect(jo.getByRole("heading", { name: "Find your first companies" })).toBeVisible();
  await jo.getByRole("button", { name: "Start search" }).click();
  await expect(jo.getByText(/The search added|The search found|checked so far|The search starts soon/)).toBeVisible({ timeout: 60_000 });

  // The steps behind it are marked done.
  for (const step of ["About you", "Your profile", "What you want"]) {
    await expect(jo.getByRole("navigation", { name: "Setup steps" }).getByRole("button", { name: new RegExp(step) }).getByLabel("Done:").first()).toBeVisible();
  }
});
