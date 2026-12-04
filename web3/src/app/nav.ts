import type { LucideIcon } from "lucide-react";
import { BarChart3, Briefcase, ClipboardCheck, Crosshair, Flame, LayoutDashboard, Megaphone, Radar, Settings, ShieldCheck, TriangleAlert, UserPlus, Users } from "lucide-react";
import { SEEKER_JOBS, wordsFor, type Kind } from "../lib/words";

/** A sidebar entry. Paths are the same as web2's, so every old link and bookmark still opens. */
export type NavItem = { to: string; label: string; icon: LucideIcon; badge?: "review" | "attention" | "linkedin"; tour?: string };
export type NavGroup = { label: string; items: NavItem[] };

/** The sidebar in the words of the workspace's kind. Paths are the same for both kinds. */
export function navFor(kind?: Kind): NavGroup[] {
  const words = wordsFor(kind);
  return [
    {
      label: "Work",
      items: [
        { to: "/", label: words.today, icon: LayoutDashboard },
        { to: "/review", label: words.review, icon: ClipboardCheck, badge: "review" },
        { to: "/linkedin", label: words.linkedin, icon: Flame, badge: "linkedin" },
        { to: "/triage", label: words.triage, icon: Crosshair },
        { to: "/attention", label: words.attention, icon: TriangleAlert, badge: "attention" },
      ],
    },
    {
      label: words.leads,
      items: [
        { to: "/leads", label: words.leads, icon: Users },
        ...(kind === "job_seeker" ? [{ to: "/jobs", label: SEEKER_JOBS, icon: Briefcase }] : []),
        { to: "/targets", label: words.addLeads, icon: UserPlus },
        { to: "/runs", label: words.runs, icon: Radar },
        { to: "/campaigns", label: words.campaigns, icon: Megaphone },
      ],
    },
    {
      label: "Workspace",
      items: [
        { to: "/reports", label: "Reports", icon: BarChart3 },
        { to: "/compliance", label: "Policies & privacy", icon: ShieldCheck },
        { to: "/settings", label: "Settings", icon: Settings },
      ],
    },
  ];
}
