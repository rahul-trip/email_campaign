import { BarChart3, Briefcase, Building2, CalendarDays, CircleCheckBig, FileText, ListChecks, MessageSquare, Search, Settings, TriangleAlert, type LucideIcon } from "lucide-react";
import { useCounts } from "../lib/usage";
import { useMode } from "../mode/ModeContext";

export type NavItem = { to: string; label: string; icon: LucideIcon; badge?: number; tone?: "plain" | "attention"; /** Its `data-tour` name (src/tour/steps.ts). */ tour?: string };

/** The menu's places, in the workspace's words. Everything else is reached from inside them. */
export function useNav(): NavItem[] {
  const { words, mode } = useMode();
  const { review, needsYou } = useCounts();
  const items: NavItem[] = [
    { to: "/", label: "Today", icon: CalendarDays, tour: "nav-today" },
    { to: "/review", label: words.toApprove, icon: CircleCheckBig, badge: review, tone: "plain", tour: "nav-review" },
    { to: "/attention", label: words.needsYou, icon: TriangleAlert, badge: needsYou, tone: "attention", tour: "nav-attention" },
    { to: "/leads", label: words.records, icon: Building2, tour: "nav-leads" },
    { to: "/runs", label: words.searches, icon: Search, tour: "nav-runs" },
    { to: "/campaigns", label: words.criteria, icon: FileText, tour: "nav-campaigns" },
    // Owner, 2026-12-08: these are in the menu again (after the daily places, so the phone's bottom bar keeps its four).
    { to: "/linkedin", label: "LinkedIn messages", icon: MessageSquare },
    { to: "/triage", label: "What to do next", icon: ListChecks },
    { to: "/reports", label: "Reports", icon: BarChart3 },
    { to: "/settings", label: "Settings", icon: Settings },
  ];
  // Job Search has one place of its own: the open roles at the companies found.
  if (mode === "job") items.splice(4, 0, { to: "/jobs", label: "Jobs", icon: Briefcase });
  return items;
}

/** Pages the menu does not list but the command palette reaches. */
export const MORE_PAGES: NavItem[] = [
  { to: "/linkedin", label: "LinkedIn messages", icon: MessageSquare },
  { to: "/triage", label: "What to do next", icon: ListChecks },
  { to: "/reports", label: "Reports", icon: BarChart3 },
];

/** Whether `to` is the page at `pathname` (the router's path, with the workspace base). */
export const here = (pathname: string, base: string, to: string) => {
  const path = pathname.startsWith(base) ? pathname.slice(base.length) || "/" : pathname;
  return to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`);
};
