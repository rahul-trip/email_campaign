/**
 * What an emailed sign-in link cannot carry: where the person was going and which product they
 * chose. Kept in this browser for as long as the link lives, so the link lands where the password
 * would have. Opened in another browser, it starts at home.
 */
import type { Mode } from "../mode/dictionary";

const KEY = "outbound.signInLink";
const LIFE_MS = 15 * 60 * 1000;

export type LinkTarget = { email: string; next: string; mode: Mode | null };

/** Only a path on this site. */
export const safeNext = (next: string): string => (next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/");

export function saveLinkTarget(target: LinkTarget) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...target, at: Date.now() }));
  } catch {
    // storage refused: the link then opens home
  }
}

export function linkTarget(): LinkTarget | null {
  try {
    const found = JSON.parse(localStorage.getItem(KEY) ?? "null") as (LinkTarget & { at: number }) | null;
    if (!found || Date.now() - found.at > LIFE_MS) return null;
    return { email: found.email, next: safeNext(found.next), mode: found.mode };
  } catch {
    return null;
  }
}

export function forgetLinkTarget() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // nothing kept
  }
}
