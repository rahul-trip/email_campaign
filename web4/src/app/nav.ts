import { useMailboxState } from "../lib/mailboxState";
import { BarChart3, Briefcase, Building2, CalendarDays, CircleCheckBig, FileText, ListChecks, MessageSquare, Search, Settings, TriangleAlert, type LucideIcon } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useRouterState } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { useCurrent } from "./session";
import { useCounts } from "../lib/usage";
import { useMode } from "../mode/ModeContext";

export type NavItem = { to: string; label: string; /** A shorter label for the phone menu. */ short?: string; icon: LucideIcon; badge?: number; /** What the badge counts, said after the number to a screen reader ("12 LinkedIn messages waiting"). */ waiting?: string; tone?: "plain" | "attention"; /** Its `data-tour` name (src/tour/steps.ts). */ tour?: string; /** A short warning shown as a pulsing dot with a tooltip (the mailbox is not working). */ warn?: string };

/** A longer accessible name and a tooltip for an item whose visible label is short. */
export type NavName = { name?: string; hint?: string };

/** "99+" past ninety-nine, so the badge never grows. */
export const badgeText = (n: number) => (n > 99 ? "99+" : String(n));

const seenKey = (workspace: string, user: string) => `outbound.companiesSeen.${workspace}.${user}`;
const read = (key: string) => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};

/**
 * Companies added since the person last opened the Companies page. The time is kept in this browser per
 * workspace and person (no server field); the first time there is none, it starts now, so nothing is new.
 */
function useNewCompanies(onPage: boolean): number {
  const { workspace, me } = useCurrent();
  const key = seenKey(workspace.id, me.user.id);
  const [seen, setSeen] = useState<string>(() => read(key) ?? new Date().toISOString());
  useEffect(() => setSeen(read(key) ?? new Date().toISOString()), [key]);
  useEffect(() => {
    if (!onPage) return;
    const now = new Date().toISOString();
    try {
      localStorage.setItem(key, now);
    } catch {
      /* private window: the badge simply resets on reload */
    }
    setSeen(now);
  }, [onPage, key]);
  const list = useQuery({
    queryKey: ["companies", "nav", "new"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { sort: "newest", limit: 100 } } })),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  });
  if (onPage) return 0;
  return (list.data?.items ?? []).filter((c) => c.created_at && c.created_at > seen).length;
}

/** The menu's places, in the workspace's words. Everything else is reached from inside them. */
export function useNav(): (NavItem & NavName)[] {
  const { words, mode } = useMode();
  const { review, needsYou } = useCounts();
  const mailbox = useMailboxState();
  const onPage = useRouterState({ select: (s) => /\/leads(\/|$)/.test(s.location.pathname.replace(/^\/w\/[^/]+/, "")) && !/\/leads\/[^/]+/.test(s.location.pathname.replace(/^\/w\/[^/]+/, "")) });
  const fresh = useNewCompanies(onPage);
  const linkedin = useQuery({
    queryKey: ["linkedin", "nav", "drafted"],
    queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state: "drafted", limit: 1 } } })).then((r) => r.total),
    refetchInterval: 20_000,
    refetchIntervalInBackground: false,
  });
  const items: (NavItem & NavName)[] = [
    { to: "/", label: words.home, icon: CalendarDays, tour: "nav-today" },
    { to: "/review", label: words.toApprove, icon: CircleCheckBig, badge: review, waiting: "waiting for approval", tone: "plain", tour: "nav-review" },
    { to: "/linkedin", label: words.linkedin, name: "LinkedIn network", hint: mode === "job" ? "Connect with relevant people on LinkedIn" : "Messages to send on LinkedIn", icon: MessageSquare, badge: linkedin.data ?? 0, waiting: mode === "job" ? "LinkedIn notes waiting" : "LinkedIn messages waiting", tone: "plain" },
    { to: "/attention", label: words.needsYou, icon: TriangleAlert, badge: needsYou, waiting: "need you", tone: "attention", tour: "nav-attention" },
    { to: "/leads", label: words.leads, icon: Building2, badge: fresh, waiting: "new since you last looked", tour: "nav-leads" },
    { to: "/runs", label: words.searches, icon: Search, tour: "nav-runs" },
    { to: "/campaigns", label: words.criteria, short: words.criteriaShort, icon: FileText, tour: "nav-campaigns" },
    // Owner, 2026-12-08: these are in the menu again (after the daily places, so the phone's bottom bar keeps its four).
    { to: "/triage", label: words.next, icon: ListChecks },
    { to: "/reports", label: words.reports, icon: BarChart3 },
    { to: "/settings", label: "Settings", icon: Settings, ...(mailbox && mailbox !== "ok" ? { warn: mailbox === "none" ? "Mailbox not connected. Connect it in Settings." : "Mailbox needs attention. Reconnect it in Settings." } : {}) },
  ];
  // Job Search has one place of its own: the open roles at the companies found.
  if (mode === "job") items.splice(4, 0, { to: "/jobs", label: words.jobs, icon: Briefcase });
  return items;
}

/** Whether `to` is the page at `pathname` (the router's path, with the workspace base). */
export const here = (pathname: string, base: string, to: string) => {
  const path = pathname.startsWith(base) ? pathname.slice(base.length) || "/" : pathname;
  return to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`);
};
