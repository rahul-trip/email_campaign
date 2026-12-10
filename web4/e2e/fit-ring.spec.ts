// The fit score as a ring: label names the band, the number is inside, nothing overflows at phone and desktop width.
import { expect, makeDrafts, signIn, test, unique, type ReviewItem, type Schemas } from "./helpers";

let draft: ReviewItem;
test.beforeAll(async ({ browser, baseURL }) => {
  const page = await browser.newPage({ baseURL });
  [draft] = await makeDrafts(await signIn(page), [unique("ring")]);
  await page.close();
});
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

const CASES: [number | null, string, string][] = [
  [82, "Fit score 82, hot", "82"],
  [64, "Fit score 64, warm", "64"],
  [null, "Fit score: not scored", "—"],
];

for (const width of [390, 1280]) {
  for (const [score, label, shown] of CASES) {
    test(`record page ring for ${score ?? "no score"} at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await signIn(page);
      const id = draft.company.id;
      await page.route(new RegExp(`/api/companies/${id}$`), async (route) => {
        if (route.request().method() !== "GET") return route.fallback();
        const response = await route.fetch();
        const data = (await response.json()) as Schemas["LeadOut"];
        data.company.fit_score = score;
        return route.fulfill({ response, json: data });
      });
      await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
      const ring = page.getByRole("img", { name: label });
      await expect(ring.first()).toBeVisible();
      await expect(ring.first()).toContainText(shown);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
      expect(overflow).toBe(false);
    });
  }
}

test("a homepage-only criterion source is plain text, a deep page is a link", async ({ page }) => {
  await signIn(page);
  const id = draft.company.id;
  await page.route(new RegExp(`/api/companies/${id}$`), async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const data = (await response.json()) as Schemas["LeadOut"];
    const home = data.company.domain;
    const crit = (cid: string, evidence: string, source: string) => ({
      id: cid, kind: "must_have", criterion: `Criterion ${cid}`, verdict: "met", evidence, source,
    });
    data.company.research = {
      ...(data.company.research ?? {}),
      qualification: {
        criteria: [
          crit("M1", "quote from the front page", `https://${home}/`),
          crit("M2", "quote from a deep page", `https://${home}/customers/leeds`),
        ],
      },
    };
    return route.fulfill({ response, json: data });
  });
  await page.goto(`/w/default/leads/${id}`, { waitUntil: "networkidle" });
  const front = page.locator("li", { hasText: "quote from the front page" }).first();
  await expect(front).toContainText("their website");
  await expect(front.locator("a")).toHaveCount(0);
  const deep = page.locator("li", { hasText: "quote from a deep page" }).first();
  await expect(deep.locator("a[target=_blank]")).toHaveAttribute("href", `https://${draft.company.domain}/customers/leeds`);
});
