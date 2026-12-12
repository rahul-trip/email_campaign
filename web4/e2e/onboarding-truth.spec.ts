/**
 * Onboarding confirms the profile as true when it saves, so each step that saves it waits for the
 * person's own tick: seller steps 1 and 3, job seeker step 3. Real server; nothing is saved here.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, signIn, test, track, writes } from "./helpers";

const STEPS = [
  { who: "seller", step: 1, button: /^Continue to Ideal Customer Profile/ },
  { who: "seller", step: 3, button: /^Show me qualified companies/ },
  { who: "job seeker", step: 3, button: /^Show me matching companies/ },
] as const;

const truth = (page: Page) => page.getByRole("checkbox", { name: /Everything here is true/ });

for (const { who, step, button } of STEPS) {
  test(`${who} step ${step}: Continue is off until "Everything here is true" is ticked`, { tag: ["@onboarding"] }, async ({ page }) => {
    await track(page);
    await signIn(page);
    if (who === "job seeker") await asJobSeeker(page);
    await page.goto(`/w/default/onboarding?step=${step}`, { waitUntil: "networkidle" });
    const go = page.getByRole("button", { name: button });
    await expect(go).toBeVisible();
    await expect(truth(page)).not.toBeChecked();
    await expect(go).toBeDisabled();

    // Submitting the form another way (Enter in a field) must save nothing while the box is clear.
    const form = page.locator("form").filter({ has: go });
    await form.evaluate((f: HTMLFormElement) => f.requestSubmit());
    expect(await writes(page)).toEqual([]);

    await truth(page).check();
    await expect(go).toBeEnabled();
    await truth(page).uncheck();
    await expect(go).toBeDisabled();
    await form.evaluate((f: HTMLFormElement) => f.requestSubmit());
    expect(await writes(page)).toEqual([]);
  });
}
