import type { Page } from "@playwright/test";
import { expect, test } from "./helpers";
import { inWorkspace, seekerWithNotes, seekerWorkspace, type Seeker } from "./seeker-helpers";

// A job seeker's screens are quiet: one set of type sizes, no sideways scroll, one main button at a
// time, and every field named. The proof page's reader preview (shown at its own true size) is left out.
const SIZES = new Set([12, 13, 14, 15, 17, 22]);
const VIEWPORTS = [
  { name: "375", width: 375, height: 800 },
  { name: "1440", width: 1440, height: 900 },
];
const THEMES = ["dark", "light"] as const;

type Where = { name: string; seeker: Seeker; path: string };

/** What the page holds that breaks a rule, read in the browser. */
async function audit(page: Page) {
  return page.evaluate(() => {
    const preview = '[data-true-size], [aria-label="The page as the reader sees it"]';
    const shown = (el: Element) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 1 && r.height > 1 && s.visibility !== "hidden" && s.display !== "none" && s.opacity !== "0";
    };
    // Font sizes of every element that holds text of its own.
    const sizes: Record<string, string[]> = {};
    for (const el of document.body.querySelectorAll("*")) {
      if (el.closest(preview) || !shown(el)) continue;
      const own = [...el.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim());
      if (!own) continue;
      const size = Math.round(parseFloat(getComputedStyle(el).fontSize) * 100) / 100;
      (sizes[String(size)] ??= []).push(`${el.tagName.toLowerCase()}: ${(el.textContent ?? "").trim().slice(0, 40)}`);
    }
    // The main buttons in view: buttons and links painted in the primary colour with words in them.
    const probe = document.createElement("div");
    probe.style.background = "var(--primary)";
    document.body.append(probe);
    const primary = getComputedStyle(probe).backgroundColor;
    probe.remove();
    const mains = [...document.querySelectorAll("button, a")]
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return shown(el) && !el.closest(preview) && el.getAttribute("role") !== "switch" && (el.textContent ?? "").trim() && getComputedStyle(el).backgroundColor === primary && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
      })
      .map((el) => (el.textContent ?? "").trim().slice(0, 40));
    // Fields with no name a screen reader can say.
    const unnamed = [...document.querySelectorAll("input, select, textarea")]
      .filter((el) => {
        const type = (el as HTMLInputElement).type;
        return !["hidden", "submit", "button", "image", "reset"].includes(type) && !el.closest(preview) && (shown(el) || type === "file" || type === "checkbox" || type === "radio");
      })
      .filter((el) => {
        const input = el as HTMLInputElement;
        const byIds = (el.getAttribute("aria-labelledby") ?? "").split(/\s+/).map((id) => document.getElementById(id)?.textContent ?? "").join("").trim();
        const labels = [...(input.labels ?? [])].map((l) => l.textContent ?? "").join("").trim();
        return !(el.getAttribute("aria-label")?.trim() || byIds || labels || el.getAttribute("title")?.trim());
      })
      .map((el) => `${el.tagName.toLowerCase()}[type=${(el as HTMLInputElement).type}] ${el.getAttribute("name") ?? el.id ?? ""}`);
    const scrollWidth = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
    return { sizes, mains, unnamed, overflow: scrollWidth - innerWidth };
  });
}

for (const viewport of VIEWPORTS) {
  for (const theme of THEMES) {
    test(`a job seeker's screens at ${viewport.name} wide in the ${theme} theme: one scale of type, no sideways scroll, one main button, every field named`, async ({ page }) => {
      test.setTimeout(240_000);
      await page.addInitScript((value) => localStorage.setItem("outbound.theme", value), theme);
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      const { seeker } = await seekerWithNotes(page, "dense");
      const company = (await (await page.request.get("/api/companies?limit=1", { headers: seeker.headers })).json()).items[0].id;
      const fresh = await seekerWorkspace(page, "fresh"); // nothing set up: its setup opens on Your résumé
      const pages: Where[] = [
        { name: "Today", seeker, path: "/" },
        { name: "Notes ready", seeker, path: "/review" },
        { name: "A company", seeker, path: `/leads/${company}` },
        { name: "Your résumé", seeker: fresh, path: "/onboarding" },
      ];
      const faults: string[] = [];
      for (const where of pages) {
        await page.goto(inWorkspace(where.seeker, where.path));
        await page.waitForLoadState("networkidle");
        await expect(page.locator("main").first()).toBeVisible();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        const found = await audit(page);
        expect(Object.keys(found.sizes).length, "the audit read some text").toBeGreaterThan(2);
        const at = `${where.name} (${viewport.name}, ${theme})`;
        if (found.overflow > 1) faults.push(`${at}: scrolls sideways by ${found.overflow}px`);
        for (const [size, who] of Object.entries(found.sizes)) {
          if (!SIZES.has(Math.round(Number(size)))) faults.push(`${at}: text at ${size}px, e.g. ${who.slice(0, 3).join(" | ")}`);
        }
        if (found.mains.length > 1) faults.push(`${at}: ${found.mains.length} main buttons in view: ${found.mains.join(" | ")}`);
        if (found.unnamed.length) faults.push(`${at}: fields without a name: ${found.unnamed.join(" | ")}`);
      }
      expect(faults, faults.join("\n")).toEqual([]);
    });
  }
}
