// The Don't contact list groups sites of one company, and the disabled Save says why. Profile served from memory.
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test, track } from "./helpers";

const SITES = ["walmart.com", "samsclub.com", "flipkart.com", "myntra.com", "phonepe.com"];
const SAVED = {
  signature_name: "Asha Verma",
  signature_title: "Total Rewards Specialist",
  years: 7,
  location: "Pune",
  roles_sought: ["Total Rewards Manager"],
  narrative: "I run pay programs.",
  private_terms: [],
  avoid_companies: SITES.map((domain) => ({ name: "Walmart", domain, relation: "current", avoid: false })),
  greeting: "Hi",
  reviewed_at: "2026-12-01T10:00:00+00:00",
};

async function open(page: Page) {
  const puts: Record<string, unknown>[] = [];
  await page.route(/\/api\/settings\/sender-profile$/, async (route) => {
    if (route.request().method() === "PUT") {
      puts.push(route.request().postDataJSON() as Record<string, unknown>);
      return route.fulfill({ json: { ...SAVED, ...puts.at(-1) } });
    }
    return route.fulfill({ json: SAVED });
  });
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  await page.goto("/w/default/settings?tab=sender", { waitUntil: "networkidle" });
  return puts;
}

test("sites of one company are one group with a master tick, a relation and per-site ticks", async ({ page }) => {
  const puts = await open(page);
  const group = page.getByTestId("avoid-group");
  await expect(group).toHaveCount(1);
  await expect(group.getByText("Walmart group")).toBeVisible();
  await expect(group.getByText("· 5 sites")).toBeVisible();
  await group.getByRole("checkbox", { name: /Walmart group/ }).check();
  await group.getByLabel("Current or former employer: Walmart group").selectOption("former");
  await group.getByRole("button", { name: "Show sites" }).click();
  await expect(group.getByRole("checkbox")).toHaveCount(6);
  await group.getByRole("checkbox", { name: /myntra\.com/ }).uncheck();
  await page.getByRole("checkbox", { name: /Saving confirms every part/ }).check();
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Saved and confirmed.")).toBeVisible();
  expect(puts.at(-1)?.avoid_companies).toEqual(SITES.map((domain) => ({ name: "Walmart", domain, relation: "former", avoid: domain !== "myntra.com" })));
});

test("a disabled Save says what to tick, and the words go with the tick", async ({ page }) => {
  await open(page);
  const save = page.getByRole("button", { name: "Confirm and save" });
  await expect(save).toBeDisabled();
  await expect(page.getByText("Tick “Everything here is true” to save.")).toBeVisible();
  await expect(save).toHaveAttribute("aria-describedby", "save-needs-tick");
  await page.getByRole("checkbox", { name: /Saving confirms every part/ }).check();
  await expect(page.getByText("Tick “Everything here is true” to save.")).toHaveCount(0);
  await expect(save).toBeEnabled();
});
