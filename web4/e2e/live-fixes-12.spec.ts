// Live fixes 12: the Settings profile of a corporate job seeker (employer proposals, About from roles,
// a refused field) and a note written before the profile changed. The profile is served from memory so
// the data is made up and nothing on the server changes.
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, makeDrafts, serveQueue, signIn, standIn, test, track, unique, type ReviewItem } from "./helpers";

type Profile = { [key: string]: unknown };
const SAVED: Profile = {
  signature_name: "Asha Verma",
  signature_title: "Total Rewards Specialist",
  years: 7,
  location: "Pune",
  roles_sought: ["Total Rewards Manager"],
  narrative: "I run pay programs. Looks for mid-level work in Operations Management, Process Management or Training & Development.",
  private_terms: [{ term: "Project Falcon", safe_phrase: "a pay review programme", quote: "" }],
  avoid_companies: [],
  avoid_proposals: [{ name: "Acme Industries", domain: "", relation: "current", avoid: false }],
  greeting: "Hi",
  reviewed_at: "2026-12-01T10:00:00+00:00",
};

/** Serve the sender profile from memory; a PUT merges into it unless `refuse` says to answer 422. */
async function serveProfile(page: Page, refuse?: { field: string; message: string }) {
  let profile: Profile = { ...SAVED };
  const puts: Profile[] = [];
  await page.route(/\/api\/settings\/sender-profile$/, async (route) => {
    if (route.request().method() === "PUT") {
      if (refuse) return route.fulfill({ status: 422, contentType: "application/json", json: { code: "validation_failed", detail: "Some fields are not valid.", errors: [refuse] } });
      const body = route.request().postDataJSON() as Profile;
      puts.push(body);
      delete profile.avoid_proposals;
      profile = { ...profile, ...body };
      return route.fulfill({ json: profile });
    }
    return route.fulfill({ json: profile });
  });
  return puts;
}

async function openProfile(page: Page) {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.goto("/w/default/settings?tab=sender", { waitUntil: "networkidle" });
}

test("a former-employer choice on a proposal is kept after a reload", async ({ page }) => {
  const puts = await serveProfile(page);
  await openProfile(page);
  const proposals = page.getByTestId("avoid-proposals");
  await expect(proposals.getByText("Acme Industries")).toBeVisible();
  await proposals.getByLabel("Current or former employer: Acme Industries").selectOption("former");
  await page.getByRole("checkbox", { name: /Saving confirms every part/ }).check();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Saved and confirmed.")).toBeVisible();
  expect(puts.at(-1)?.avoid_companies).toEqual([{ name: "Acme Industries", domain: "", relation: "former", avoid: false }]);
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByLabel("Current or former employer: Acme Industries")).toHaveValue("former");
});

test("an About text with a level shows From your roles, and nothing is saved until Save", async ({ page }) => {
  const puts = await serveProfile(page);
  await openProfile(page);
  const notice = page.getByTestId("about-from-roles");
  await expect(notice.getByText("From your roles")).toBeVisible();
  await notice.getByRole("button", { name: "Use this" }).click();
  await expect(page.getByLabel("About you")).toHaveValue(/Looks for Total Rewards Manager work\./);
  await expect(page.getByLabel("About you")).not.toHaveValue(/mid-level/);
  await expect(notice).toHaveCount(0);
  expect(puts).toEqual([]);
});

test("a refused over-long field is named, and a reload does not bring its text back", async ({ page }) => {
  await serveProfile(page, { field: "signature_title", message: "String should have at most 200 characters" });
  await openProfile(page);
  await page.getByLabel("Your headline").fill("x".repeat(250));
  await page.getByRole("checkbox", { name: /Saving confirms every part/ }).check();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Headline is too long (max 200 characters).")).toBeVisible();
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByLabel("Your headline")).toHaveValue("Total Rewards Specialist");
  await expect(page.getByText("Not saved yet")).toHaveCount(0);
});

test("a note written before the profile changed is flagged and can be rewritten", async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  const [template] = (await makeDrafts(api, [unique("stale")])) as [ReviewItem];
  await asJobSeeker(page);
  const item = standIn(template, 1, { flagged: true });
  item.message.lint_report = {
    flagged: true,
    issues: [{ rule: "profile_changed", message: "This was written before your profile changed. Rewrite it so it uses what your profile says now." }],
  };
  await serveQueue(page, [item]);
  await page.goto("/w/default/review", { waitUntil: "networkidle" });
  await expect(page.getByRole("list", { name: "What the checker flagged" }).getByText(/written before your profile changed/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Rewrite this note" })).toBeVisible();
});
