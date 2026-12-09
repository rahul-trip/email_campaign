/**
 * A corporate job seeker (here HR / Total Rewards) from résumé to LinkedIn ready: the two private
 * lists, the corporate role and place choices, and a catch-all address held for LinkedIn.
 * Real app and worker, invented vendors. Everyone and every company here is made up.
 */
import type { Page } from "@playwright/test";
import { expect, leadOf, runEngine, signIn, test, track, unique, type Schemas, type Session } from "./helpers";

const SHOTS = process.env.E2E_SHOTS;
const RESUME = [
  "Sam Sample",
  "Name: Sam Sample",
  "Headline: Total Rewards Specialist",
  "Location: Gurugram, India",
  "Years: 7",
  "Skills: Salary benchmarking, Workday",
  "Roles: Total Rewards Manager",
  "Achievement: Rebuilt salary bands for 900 roles",
  "Total Rewards Specialist - Examplecorp",
  "2021 - Present",
  "HR Executive - Sampleworks",
  "2018 - 2021",
  "Employer: Examplecorp",
  "Former: Sampleworks",
  "Private: Project Falcon = a pay review programme",
];

/** A one-page PDF holding these lines (plain ASCII, no brackets). */
function pdf(lines: string[]): Buffer {
  const text = `BT /F1 11 Tf 14 TL 50 780 Td ${lines.map((l) => `(${l}) Tj T*`).join(" ")} ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${text.length} >>\nstream\n${text}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let out = "%PDF-1.4\n";
  const at = objects.map((body, i) => {
    const offset = out.length;
    out += `${i + 1} 0 obj\n${body}\nendobj\n`;
    return offset;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${at.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, "latin1");
}

/** Nothing sticks out sideways, at desktop and phone width. */
async function fits(page: Page, name: string) {
  for (const [width, height] of [[390, 844], [1280, 900]] as const) {
    await page.setViewportSize({ width, height });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), { message: `${name} at ${width}px` }).toBeLessThanOrEqual(0);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${width}.png`, fullPage: true });
  }
}

test.use({ timezoneId: "Asia/Kolkata" });

test("corporate job seeker: private lists, corporate choices, and LinkedIn for a catch-all address", { tag: ["@onboarding"] }, async ({ page }) => {
  test.setTimeout(120_000);
  await track(page);
  const first = await signIn(page);
  const made = await first.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name: `Corporate ${Date.now().toString(36)}`, kind: "job_seeker" });
  const api: Session = await signIn(page, undefined, made.slug);
  const home = `/w/${made.slug}`;

  // ---- Step 1: the résumé, and the two lists read from it
  await page.goto(`${home}/onboarding?step=1`);
  await page.locator("#ob-resume").setInputFiles({ name: "sam-sample.pdf", mimeType: "application/pdf", buffer: pdf(RESUME) });
  const avoid = page.getByRole("group", { name: "Don't contact" });
  const secret = page.getByRole("group", { name: "Keep private" });
  await expect(avoid.getByRole("checkbox", { name: /Examplecorp/ })).toBeChecked();
  await expect(avoid.getByRole("checkbox", { name: /Sampleworks/ })).not.toBeChecked();
  await expect(secret.getByLabel("Words to use instead of Project Falcon")).toHaveValue("a pay review programme");
  await fits(page, "1-resume");

  await page.setViewportSize({ width: 390, height: 844 });
  // A ticked employer with no website is not saved, and the person is told on this step.
  await page.getByRole("button", { name: /Continue to target roles/ }).click();
  await expect(page.getByText("add the website of Examplecorp")).toBeInViewport();
  await expect(page).toHaveURL(/step=1/);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/2-refused.png` });
  await fits(page, "2-refused");
  await avoid.getByLabel("Website of Examplecorp").fill("examplecorp.com");
  await avoid.getByLabel("Company name").fill("Madeup Holdings");
  await avoid.getByLabel("Company website").fill("madeup-holdings.com");
  await avoid.getByRole("button", { name: "Add company" }).click();
  await secret.getByLabel("Word or name").fill("Heron");
  await secret.getByLabel("Write this instead").fill("an internal pay tool");
  await secret.getByRole("button", { name: "Add word" }).click();
  await page.getByRole("button", { name: /Continue to target roles/ }).click();

  // ---- Step 2: corporate roles, places and people to write to
  await expect(page.getByRole("heading", { name: "What would make a role worth it?" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Backend Engineer/ })).toHaveCount(0);
  await expect(page.getByText("Head of HR India")).toBeVisible();
  await expect(page.getByLabel("Your timezone")).toHaveValue("Asia/Kolkata");
  // Remote is never ticked for them, and no résumé junk (a company, a certificate, a skills list) is a role chip.
  await expect(page.getByRole("radiogroup", { name: "Work arrangement" }).getByRole("radio", { name: "Remote" })).not.toBeChecked();
  const chips = await page.getByRole("group", { name: "Roles you want" }).getByRole("button").allTextContents();
  for (const chip of chips) expect(chip).not.toMatch(/\b(Inc|Ltd|Pvt)\b|Belt|Management.*Management|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*$/i);
  // An older zone name is accepted and kept under its current name.
  const old = await page.request.patch("/api/settings/seeker-preferences", { headers: api.headers, data: { timezone: "Asia/Calcutta" } });
  expect(old.ok()).toBe(true);
  expect((await old.json()).timezone).toBe("Asia/Kolkata");
  // What the résumé ticks for the person: roles it holds (at most five), the city it names, a currency
  // from the browser's Asia/Kolkata zone, and the large employers first; Remote is offered, not ticked.
  const wanted = page.getByRole("group", { name: "Roles you want" }).getByRole("button", { pressed: true });
  await expect(wanted.first()).toBeVisible();
  expect(await wanted.count()).toBeLessThanOrEqual(5);
  // (The fake drafting model reads no location, so the city is ticked by hand here; the rule is unit-tested.)
  await page.getByRole("button", { name: "Delhi NCR" }).first().click();
  await expect(page.getByLabel("Salary currency")).toHaveValue("INR");
  await expect(page.getByRole("group", { name: "Company size" }).getByRole("button").first()).toContainText("Large companies");
  await expect(page.getByRole("group", { name: "Suggested deal-breakers" })).toBeVisible();
  await page.getByLabel("Notice period (optional)").selectOption("60 days");
  await page.getByLabel("Salary floor").fill("2500000");
  await expect(page.getByText("Working hours overlap")).toBeVisible();
  await expect(page.getByText("Company stage")).toHaveCount(0);
  await fits(page, "3-roles");
  await page.getByRole("button", { name: /Continue to proof/ }).click();

  // ---- Step 3: confirm, which saves the profile and writes the search
  await page.getByRole("checkbox", { name: /Everything here is true/ }).check();
  await expect(page.getByText("what your team is building")).toHaveCount(0);
  await fits(page, "4-proof");
  await page.getByRole("button", { name: /Show me matching companies/ }).click();
  await expect(page).toHaveURL(/step=4/);
  await fits(page, "5-step4");

  // ---- Settings: the lists were saved, and an edit stays after a reload
  await page.goto(`${home}/settings?tab=sender`);
  await expect(page.getByLabel("Your timezone")).toHaveValue("Asia/Kolkata");
  await expect(avoid.getByRole("checkbox", { name: /Examplecorp/ })).toBeChecked();
  await expect(avoid.getByRole("checkbox", { name: /Madeup Holdings/ })).toBeChecked();
  await expect(secret.getByLabel("Words to use instead of Heron")).toHaveValue("an internal pay tool");
  await avoid.getByRole("checkbox", { name: /Sampleworks/ }).check();
  await avoid.getByLabel("Website of Sampleworks").fill("sampleworks.com");
  await secret.getByLabel("Words to use instead of Heron").fill("an internal pay system");
  await page.getByRole("checkbox", { name: /Everything here is true/ }).check();
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/settings/sender-profile") && r.request().method() !== "GET");
  await page.getByRole("button", { name: "Confirm and save" }).click();
  expect((await saved).ok()).toBe(true);
  await page.reload();
  await expect(avoid.getByRole("checkbox", { name: /Sampleworks/ })).toBeChecked();
  await expect(secret.getByLabel("Words to use instead of Heron")).toHaveValue("an internal pay system");
  await fits(page, "6-settings");

  // ---- A catch-all company: its person is for LinkedIn, and the address can be looked for again
  const site = `catchall-${unique("corp")}`;
  await api.write("/api/targets", { website: site, country: "US" });
  await runEngine(api);
  // The invented team page names engineers; the person adds the one an HR seeker writes to.
  const lead = (await api.read<{ items: { id: string; domain: string }[] }>(`/api/companies?q=${site}`)).items[0];
  await api.write(`/api/companies/${lead.id}/people`, { full_name: "Robin Madeup", title: "Head of Talent Acquisition" });
  await api.write(`/api/companies/${lead.id}/retry`);
  await runEngine(api);
  const held = await leadOf(api, lead.id);
  expect(held.company.hold_reason).toBe("catch_all_unverified");
  const person = held.contacts.find((c) => c.full_name === "Robin Madeup")!;
  const patched = await page.request.patch(`/api/contacts/${person.id}`, { headers: api.headers, data: { linkedin_url: "https://www.linkedin.com/in/robin-madeup-e2e" } });
  expect(patched.ok(), await patched.text()).toBeTruthy();
  await api.write(`/api/contacts/${person.id}/linkedin`);
  await page.goto(`${home}/linkedin`);
  const again = page.getByRole("button", { name: "Find address again" });
  await expect(again).toBeVisible();
  await fits(page, "7-linkedin");
  // A LinkedIn message edited by hand that says a private word is warned on, and can still be saved.
  const warned = page.getByText("This says something you asked to keep private");
  await page.getByRole("button", { name: "Edit the message to Robin Madeup" }).click();
  await expect(warned).toHaveCount(0);
  const after = page.getByLabel("Message after they accept");
  await after.fill(`I ran project  falcon for two years.\n\n${await after.inputValue()}`);
  await expect(warned).toBeVisible();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("button", { name: "Save changes" })).toHaveCount(0);
  await expect(warned).toBeVisible();
  const retried = page.waitForResponse((r) => r.url().endsWith("/retry-email"));
  await again.click();
  expect((await retried).ok()).toBe(true);

  // ---- A note edited by hand that says a private word: warned, and Approve stays off
  const other = unique("corpmail");
  await api.write("/api/targets", { website: other, country: "US" });
  await runEngine(api);
  const mailed = (await api.read<{ items: { id: string }[] }>(`/api/companies?q=${other}`)).items[0];
  await api.write(`/api/companies/${mailed.id}/people`, { full_name: "Alex Madeup", title: "Head of Talent Acquisition" });
  await api.write(`/api/companies/${mailed.id}/retry`);
  await runEngine(api);
  await page.goto(`${home}/review`);
  const open = page.getByRole("button", { name: /Edit/ }).first();
  const editor = page.locator("[data-review-editor]");
  const warning = page.getByText("This says something you asked to keep private");
  await expect(editor.or(open).first()).toBeVisible();
  if (!(await editor.isVisible())) await open.click();
  await expect(warning).toHaveCount(0);
  await editor.fill(`I ran project  falcon for two years.\n\n${await editor.inputValue()}`);
  await expect(warning).toBeVisible();
  const approve = page.getByRole("button", { name: /Approve/ }).first();
  await expect(approve).toBeDisabled();
  await fits(page, "9-warning");
});

test("corporate job seeker: the job gate offers corporate choices", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  const first = await signIn(page);
  const made = await first.write<Schemas["MyWorkspace"]>("/api/me/workspaces", { name: `Corporate gate ${Date.now().toString(36)}`, kind: "job_seeker" });
  const api = await signIn(page, undefined, made.slug);
  const upload = await page.request.post("/api/candidate/sources/resume/upload", {
    headers: api.headers,
    multipart: { file: { name: "sam-sample.pdf", mimeType: "application/pdf", buffer: pdf(RESUME) } },
  });
  expect(upload.ok(), await upload.text()).toBeTruthy();
  await api.write("/api/setup/profile-draft");
  // The profile counts as confirmed, so the gate shows its form rather than the setup step.
  await page.route("**/api/setup", async (route) => {
    const response = await route.fetch();
    const setup = (await response.json()) as Schemas["SetupOut"];
    setup.items = setup.items.map((i) => (["sources", "profile", "signature"].includes(i.key) ? { ...i, status: "ok" } : i));
    return route.fulfill({ response, json: setup });
  });
  await page.goto(`${home(made.slug)}/`);
  await expect(page.getByRole("heading", { level: 1, name: "What are you looking for?" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Delhi NCR" }).first()).toBeVisible();
  await expect(page.getByText("Head of HR India")).toBeVisible();
  await expect(page.getByText("Start from an example")).toBeHidden();
  await expect(page.getByText("Company stage")).toHaveCount(0);
  await fits(page, "8-gate");
});

const home = (slug: string) => `/w/${slug}`;
