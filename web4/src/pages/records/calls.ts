/** Shared words for vendor and model calls, and the way to open one stage of the Journey. */

/** A call's outcome in plain words, when the call kept no words of its own. */
export const RESULT: Record<string, string> = { hit: "Done", miss: "Nothing found", error: "Failed", cache_hit: "Reused, no cost", blocked_by_cap: "Stopped by a limit" };
const GOOD = new Set(["valid", "verified", "found", "done"]);

/** What the call got, else its outcome in words. */
export const resultOf = (c: { outcome: string; got?: string | null }): string => c.got?.trim() || RESULT[c.outcome] || "Done";

/** The colour class for a result: green when it found or proved something, red when the call failed. */
export const resultTone = (c: { outcome: string }, result: string): string => (GOOD.has(result.toLowerCase()) ? "text-good" : c.outcome === "error" ? "text-error" : "text-ink");

/** The Journey section's id, and each stage's fold inside it. */
export const JOURNEY_ID = "journey";
export const stageAnchor = (key: string): string => `journey-stage-${key}`;

/**
 * Scroll to the Journey, or to one of its stages, and open that stage's fold. Opening the
 * `<details>` fires its toggle event, so the Journey's own state follows.
 */
export function openJourney(stageKey?: string): boolean {
  const target = document.getElementById(stageKey ? stageAnchor(stageKey) : JOURNEY_ID);
  if (!target) return false;
  if (target instanceof HTMLDetailsElement) target.open = true;
  const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
  const focusable = target instanceof HTMLDetailsElement ? target.querySelector("summary") : target.querySelector("h2");
  (focusable as HTMLElement | null)?.focus({ preventScroll: true });
  return true;
}
