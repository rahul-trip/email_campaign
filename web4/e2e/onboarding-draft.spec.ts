/**
 * Job seeker step 1 when the profile draft fails because the model is unavailable: the page says the
 * sources were read, "Add all found" adds every found link, and what the person types is saved on
 * Continue. Sources and the draft are route mocks; the profile save is captured, not sent.
 */
import type { Page } from "@playwright/test";
import { asJobSeeker, expect, type Schemas, signIn, test, track } from "./helpers";

type View = Schemas["CandidateSourcesOut"];
type Source = Schemas["CandidateSourceOut"];

const source = (id: string, kind: Source["kind"], url: string | null, filename: string | null = null): Source => ({
  id, kind, url, filename, characters: 900, facts: {}, read_at: "2026-12-08T09:00:00Z", error: null, counted: true,
});

/** A stateful stand-in for the sources: each added link becomes a source and leaves the found list. */
async function serveSources(page: Page) {
  const sources: Source[] = [source("s-1", "resume", null, "resume.pdf"), source("s-2", "website", "https://example.org")];
  let found: View["suggested_links"] = [
    { kind: "github", url: "https://github.com/someone-e2e", label: "GitHub" },
    { kind: "linkedin", url: "https://www.linkedin.com/in/someone-e2e", label: "LinkedIn" },
  ];
  const view = (): View => ({ sources, counted: 3, needed: 2, ready: true, counted_kinds: ["resume", "website"], limits: { github: 5, website: 5 }, suggested_links: found });
  const added: string[] = [];
  await page.route("**/api/candidate/sources**", async (route) => {
    const request = route.request();
    if (request.method() === "PUT") {
      const kind = request.url().split("/").pop() as Source["kind"];
      const { url } = request.postDataJSON() as { url: string };
      added.push(kind);
      sources.push(source(`s-${sources.length + 1}`, kind, url));
      found = (found ?? []).filter((l) => l.url !== url);
      return route.fulfill({ json: view() });
    }
    return route.fulfill({ json: view() });
  });
  return added;
}

test("a failed draft says the sources were read; Add all adds every link; typed boxes are saved", { tag: ["@onboarding"] }, async ({ page }) => {
  await track(page);
  await signIn(page);
  await asJobSeeker(page);
  const added = await serveSources(page);
  await page.route("**/api/setup/profile-draft", (route) =>
    route.request().method() === "GET"
      ? route.fulfill({ status: 204, body: "" })
      : route.fulfill({ json: { drafted: false, reason: "model_unavailable", fields: {}, pages: [] } }),
  );
  const saved: Record<string, unknown>[] = [];
  await page.route("**/api/settings/sender-profile", async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    saved.push(route.request().postDataJSON() as Record<string, unknown>);
    return route.fulfill({ json: saved.at(-1) }).catch(() => undefined); // the test may end first
  });

  await page.goto("/w/default/onboarding?step=1", { waitUntil: "networkidle" });

  // 1. The model was unavailable: say so, not "could not read your sources".
  const found = page.getByRole("region", { name: "What we found" });
  await expect(found.getByText(/Drafting is unavailable right now — your sources were read\./)).toBeVisible();
  await expect(found.getByText("We could not read your sources")).toHaveCount(0);

  // 2. Add all found adds both links, one after another, and never counts past the list.
  await page.getByRole("button", { name: "Add all found" }).click();
  await expect.poll(() => added).toEqual(["github", "linkedin"]);
  await expect(page.getByText(/Adding \d of 1…/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add all found" })).toHaveCount(0);

  // 3. What the person types in the boxes is saved when they go on.
  await found.getByLabel("Current title").fill("GenAI Architect");
  await found.getByLabel("Years").fill("12");
  await page.getByRole("button", { name: /^Continue to target roles/ }).click();
  await expect.poll(() => saved.length).toBeGreaterThan(0);
  expect(saved[0]).toMatchObject({ signature_title: "GenAI Architect", years: 12 });

  // 4. Target roles starts with the top suggestion (their own title, casing kept) picked.
  await expect(page).toHaveURL(/step=2/);
  await expect(page.getByRole("button", { name: "GenAI Architect", pressed: true })).toBeVisible();

  // 5. A passed step is a link back; going back keeps what was typed and the way forward open.
  const steps = page.getByRole("navigation", { name: "Setup steps" });
  await expect(steps.getByRole("button", { name: /Target roles/ })).toHaveAttribute("aria-current", "step");
  await steps.getByRole("button", { name: /Résumé/ }).click();
  await expect(page).toHaveURL(/step=1/);
  await expect(page.getByLabel("Current title")).toHaveValue("GenAI Architect");
  await steps.getByRole("button", { name: /Target roles/ }).click();
  await expect(page).toHaveURL(/step=2/);
  await expect(page.getByRole("button", { name: "GenAI Architect", pressed: true })).toBeVisible();

  // 6. What is typed is kept as a draft at once: a reload brings it back.
  await steps.getByRole("button", { name: /Résumé/ }).click();
  await page.getByLabel("Years").fill("13");
  await expect(page.getByRole("status", { name: "Draft" })).toHaveText("Saved");
  await page.reload({ waitUntil: "networkidle" });
  await expect(page.getByLabel("Years")).toHaveValue("13");
});
