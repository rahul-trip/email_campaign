import { addTarget, expect, runEngine, signIn, test, unique } from "./helpers";

// A flagged email is approved only after the person says they read the flag. The fake world's
// drafts pass every check, so the list answer is stood in with a flag on the email; the approval
// itself goes to the real server, which accepts it, so the request body is what is checked.
test("a flagged email asks for the flag to be read before it can be approved", async ({ page }) => {
  await signIn(page);
  await addTarget(page, { website: unique("flagged"), country: "US" });
  await runEngine(page);

  const flag = "The opening is about Islo, not about their company: it comes from industry background or another email.";
  await page.route(/\/api\/review(\?.*)?$/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const items = (await response.json()) as Record<string, any>[];
    for (const item of items) {
      item.flagged = true;
      item.message.lint_report = { flagged: true, issues: [{ rule: "borrowed_opener", message: flag }] };
    }
    return route.fulfill({ response, json: items });
  });

  await page.goto("/review");
  const callout = page.getByTestId("flag-issues");
  await expect(callout).toContainText("The opening is about Islo");
  const approve = page.getByRole("button", { name: "Approve", exact: true });
  await expect(approve).toBeDisabled();

  await page.getByLabel("I read what the checker flagged, and I approve this email anyway").check();
  await expect(approve).toBeEnabled();
  const request = page.waitForRequest((r) => r.url().includes("/approve") && r.method() === "POST");
  await approve.click();
  expect((await request).postDataJSON()).toMatchObject({ acknowledge_flag: true });
});

test("editing a flagged email counts as reading it", async ({ page }) => {
  await signIn(page);
  await addTarget(page, { website: unique("flag-edit"), country: "US" });
  await runEngine(page);
  await page.route(/\/api\/review(\?.*)?$/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const items = (await response.json()) as Record<string, any>[];
    for (const item of items) {
      item.flagged = true;
      item.message.lint_report = { flagged: true, issues: [{ rule: "borrowed_opener", message: "flag" }] };
    }
    return route.fulfill({ response, json: items });
  });
  await page.goto("/review");
  const text = page.getByLabel("Email text");
  const original = await text.inputValue();
  await text.fill(original.replace("Would one of the next two weeks", "Could one of the next two weeks"));
  await expect(page.getByTestId("flag-issues")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Approve with my edit" })).toBeEnabled();
});
