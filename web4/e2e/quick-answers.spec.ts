/**
 * One-tap answers (`quick_answers`) and the "Thinking" line. The fake vendors give no quick answers,
 * so the suggestions are a route mock; the model calls are held open to see the line, then released.
 */
import type { Page } from "@playwright/test";
import { addTarget, asJobSeeker, expect, signIn, test, track, unique } from "./helpers";

const field = (key: string, answers: { value: unknown; label: string }[]) => ({ key, label: key, suggestions: [], quick_answers: answers });

const source = (id: string, kind: string, url: string | null, filename: string | null) => ({ id, kind, url, filename, characters: 900, facts: {}, read_at: "2026-12-08T09:00:00Z", error: null, counted: true });
const SOURCES = {
  sources: [source("s-1", "resume", null, "resume.pdf"), source("s-2", "website", "https://example.org", null)],
  counted: 2, needed: 2, ready: true, counted_kinds: ["resume", "website"], limits: {}, suggested_links: [],
};

async function quick(page: Page) {
  await page.route("**/api/setup/suggestions", (route) =>
    route.fulfill({
      json: {
        track: "corporate",
        sections: [
          {
            key: "you",
            label: "You",
            fields: [
              field("years", [{ value: "7", label: "7 years" }, { value: "9", label: "9 years" }]),
              field("kind", [{ value: "Mid-size product company", label: "Mid-size product company" }]),
              field("avoid", [{ value: "No outsourcing firms", label: "No outsourcing firms" }]),
            ],
          },
        ],
      },
    }),
  );
}

test("quick-answer chips fill years on Settings profile", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await quick(page);
  await page.goto("/w/default/settings?tab=sender");
  const years = page.getByRole("spinbutton", { name: "Years of experience" });
  await years.fill("");
  await page.getByRole("group", { name: "Years of experience: quick answers" }).getByRole("button", { name: "9 years" }).click();
  await expect(years).toHaveValue("9");
});

test("quick-answer chips fill years on the Resume step", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await quick(page);
  await page.route("**/api/candidate/sources**", (route) => route.fulfill({ json: SOURCES }));
  await page.route("**/api/setup/profile-draft", (route) =>
    route.request().method() === "GET" ? route.fulfill({ status: 204, body: "" }) : route.fulfill({ json: { drafted: false, reason: "model_unavailable", fields: {}, pages: [] } }),
  );
  await page.goto("/w/default/onboarding?step=1");
  await page.getByRole("group", { name: "Years: quick answers" }).getByRole("button", { name: "7 years" }).click();
  await expect(page.getByLabel(/^Years/).first()).toHaveValue("7");
});

test("quick-answer chips offer kind and avoid on the Roles step", { tag: ["@quick"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await quick(page);
  await page.goto("/w/default/onboarding?step=2");
  await page.getByRole("group", { name: "Suggested must-haves" }).getByRole("button", { name: "Mid-size product company", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove Mid-size product company" })).toBeVisible(); // now a must-have
  await page.getByRole("group", { name: "Suggested deal-breakers" }).getByRole("button", { name: "No outsourcing firms", exact: true }).click();
  await expect(page.getByRole("button", { name: "Remove No outsourcing firms" })).toBeVisible();
});

test("Draft my profile again shows Thinking, then clears", { tag: ["@quick", "@thinking"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  let release: () => void = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route("**/api/setup/profile-draft", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await held;
    await route.fulfill({ json: { drafted: false, reason: "model_unavailable", fields: {}, pages: [] } });
  });
  await page.route("**/api/candidate/sources**", (route) => route.fulfill({ json: SOURCES }));
  await page.goto("/w/default/settings?tab=sender");
  await page.getByRole("button", { name: /Draft my profile again/ }).click();
  await expect(page.getByText("Reading your sources")).toBeVisible();
  release();
  await expect(page.getByText("Reading your sources")).toHaveCount(0);
});

test("Find people shows Thinking, then clears", { tag: ["@quick", "@thinking"] }, async ({ page }) => {
  await track(page);
  const api = await signIn(page);
  await addTarget(api, unique("quick-find"));
  let release: () => void = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route("**/api/companies/find-people", async (route) => {
    await held;
    await route.fulfill({ status: 422, contentType: "application/json", body: '{"detail":"no"}' });
  });
  await page.goto("/w/default/leads", { waitUntil: "networkidle" });
  await page.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: /^Find more people/ }).click();
  await page.getByRole("button", { name: /^Search \d/ }).click();
  await expect(page.getByText("Looking for people with those roles")).toBeVisible();
  release();
  await expect(page.getByText("Looking for people with those roles")).toHaveCount(0);
});

test("the Brief draft shows Thinking, then clears", { tag: ["@quick", "@thinking"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  let release: () => void = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route(/\/brief\/regenerate$/, async (route) => {
    await held;
    await route.fulfill({ status: 422, contentType: "application/json", body: '{"detail":"no"}' });
  });
  await page.goto("/w/default/campaigns");
  await page.getByRole("button", { name: /Draft/ }).first().click();
  await expect(page.getByText("Reading your company profile")).toBeVisible();
  release();
  await expect(page.getByText("Reading your company profile")).toHaveCount(0);
});
