import { Bug, CircleHelp, Clock, Heart, Info, Pencil, type LucideIcon } from "lucide-react";
import type { Words } from "../mode/dictionary";

export type Chip = { label: string; icon: LucideIcon };

/** The chip that belongs to the page, if it has one: what goes wrong most often there. */
export function pageChip(path: string): Chip | null {
  if (path === "/review") return { label: "This draft is off", icon: Pencil };
  if (/^\/leads\/[^/]+/.test(path)) return { label: "Wrong company details", icon: Pencil };
  if (path === "/runs" || path.startsWith("/runs/")) return { label: "These aren't good fits", icon: Pencil };
  return null;
}

const COMMON: Chip[] = [
  { label: "Something's broken", icon: Bug },
  { label: "This is confusing", icon: CircleHelp },
  { label: "Too slow", icon: Clock },
  { label: "Wrong information", icon: Info },
  { label: "I like this", icon: Heart },
];

/** The chips in order: the page's own first, then the five every page has. */
export function chipsFor(path: string): Chip[] {
  const own = pageChip(path);
  return own ? [own, ...COMMON] : COMMON;
}

/** The path inside the workspace: "/w/acme/leads/1" is "/leads/1". */
export const inside = (pathname: string, slug: string) => {
  const base = `/w/${encodeURIComponent(slug)}`;
  const rest = pathname.startsWith(base) ? pathname.slice(base.length) : pathname;
  return rest.replace(/\/+$/, "") || "/";
};

/** The page's name in the workspace's own words ("Approve", "Target list", "Company"). */
export function pageName(path: string, words: Words, nav: { to: string; label: string }[]): string {
  const listed = nav.find((n) => n.to === path);
  if (listed) return listed.label;
  if (path === "/") return words.home;
  if (/^\/leads\/[^/]+/.test(path)) return words.record;
  if (path.startsWith("/runs/")) return words.searches;
  if (path === "/settings") return "Settings";
  if (path === "/compliance") return "Do not contact";
  if (path === "/targets") return `Add ${words.records.toLowerCase()}`;
  return "This page";
}
