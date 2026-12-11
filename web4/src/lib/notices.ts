/**
 * What a notification says and where it leads. The server sends only its kind and data; the words
 * (in the workspace's own vocabulary) and the link are made here, for the bell and for Today.
 */
import { Check, CircleCheck, CircleX, FileText, Flame, Info, Pause, SearchCheck, ShieldAlert, TriangleAlert, UserPlus, X, type LucideIcon } from "lucide-react";
import type { Schemas } from "../api/client";
import { DICTIONARY, count, modeOf } from "../mode/dictionary";

export type Notice = Schemas["NotificationOut"];
export type Tone = "plain" | "attention" | "working" | "error" | "good";

/** Where a notice leads: a page in a workspace (with its search), a URL outside the workspaces, or nowhere. */
export type Target = { path: string; search?: Record<string, string> } | { url: string } | null;

export type Described = { title: string; detail: string; icon: LucideIcon; tone: Tone; to: Target };

export const num = (value: unknown): number => (typeof value === "number" ? value : 0);
export const str = (value: unknown): string | null => (typeof value === "string" && value ? value : null);

/** A staff alert's labelled facts (what failed, the error, its message, where, when, what to do); null for any other notice. */
export function alertFacts(n: Notice): [string, string][] | null {
  if (n.kind !== "platform_alert" || !Array.isArray(n.data.facts)) return null;
  const rows = (n.data.facts as unknown[]).filter(
    (f): f is [string, string] => Array.isArray(f) && f.length === 2 && typeof f[0] === "string" && typeof f[1] === "string",
  );
  return rows.length ? rows : null;
}

/** A staff alert as plain text to paste into a ticket or a chat. */
export const alertText = (title: string, summary: string, facts: [string, string][]): string =>
  [title, summary, "", ...facts.map(([label, value]) => `${label}: ${value}`)].join("\n");

/** What a notice says, in the words of the workspace it is about, and where it belongs. */
export function describe(n: Notice, kind: Schemas["WorkspaceKind"] | undefined): Described {
  const words = DICTIONARY[modeOf(kind)];
  const d = n.data;
  const records = words.records.toLowerCase();
  const draft = [words.message.toLowerCase(), words.messages.toLowerCase()];
  const workspace = str(d.workspace_name) ?? "a workspace";
  const run = str(d.run_id);
  switch (n.kind) {
    case "drafts_ready": {
      const hot = num(d.hot);
      return {
        title: `${count(num(d.drafts), draft[0], draft[1])} written`,
        detail: hot ? `${hot} of them above your hot line. See ${words.toApprove} for what is waiting now` : `See ${words.toApprove} for what is waiting now`,
        icon: FileText,
        tone: "plain",
        to: { path: "/review" },
      };
    }
    case "hot_lead": {
      const lead = str(d.company_id);
      return {
        title: `Hot ${words.record.toLowerCase()}: ${str(d.company) ?? "Not known"}`,
        detail: `Score ${num(d.fit)}, above your hot line of 75`,
        icon: Flame,
        tone: "attention",
        to: { path: lead ? `/leads/${lead}` : "/triage" },
      };
    }
    case "needs_attention": {
      const held = num(d.held);
      const failed = num(d.failed);
      const parts = [held ? `${held} held` : "", failed ? `${failed} stopped after every try` : ""].filter(Boolean);
      return {
        title: `${count(held + failed, words.record.toLowerCase(), records)} ${held + failed === 1 ? "needs" : "need"} you`,
        detail: parts.join(", ") || `Open ${words.needsYou}`,
        icon: TriangleAlert,
        tone: "attention",
        to: { path: "/attention" },
      };
    }
    case "auto_approved":
      return {
        title: `${count(num(d.approved), `cold ${draft[0]}`, `cold ${draft[1]}`)} approved for you`,
        detail: "Saved to your mailbox as drafts",
        icon: CircleCheck,
        tone: "good",
        to: { path: "/leads" },
      };
    case "run_finished":
      if (num(d.waiting) > 0)
        return {
          title: "Search paused: waiting on a service limit",
          detail: `${count(num(d.waiting), words.record.toLowerCase(), records)} will be tried again automatically${num(d.moved) ? `; ${count(num(d.moved), words.record.toLowerCase(), records)} checked, ${count(num(d.drafts), draft[0], draft[1])} written` : ""}`,
          icon: SearchCheck,
          tone: "attention",
          to: { path: run ? `/runs/${run}` : "/runs" },
        };
      return {
        title: "Search finished",
        detail: `${count(num(d.moved), words.record.toLowerCase(), records)} checked, ${count(num(d.drafts), draft[0], draft[1])} written`,
        icon: SearchCheck,
        tone: "working",
        to: { path: run ? `/runs/${run}` : "/runs" },
      };
    case "run_failed":
      return {
        title: "Search failed",
        detail: str(d.reason) ? `${str(d.reason)}. Try again from ${words.searches}` : `Try again from ${words.searches}`,
        icon: CircleX,
        tone: "error",
        to: { path: run ? `/runs/${run}` : "/runs" },
      };
    case "discovery_paused":
      return {
        title: `Discovery paused while ${count(num(d.waiting), draft[0], draft[1])} wait`,
        detail: `It starts again when fewer than ${num(d.limit) || num(d.waiting)} ${draft[1]} are waiting for you`,
        icon: Pause,
        tone: "attention",
        to: { path: "/runs" },
      };
    case "join_requested":
      return {
        title: `${str(d.name) ?? str(d.email) ?? "Someone"} asked to join`,
        detail: "Answer in Settings › Team",
        icon: UserPlus,
        tone: "plain",
        to: { path: "/settings", search: { tab: "team" } },
      };
    case "join_approved":
      return { title: `You can now open ${workspace}`, detail: "Your request to join was accepted", icon: Check, tone: "good", to: { path: "/" } };
    case "join_rejected":
      return { title: `${workspace} did not accept your request`, detail: "Ask an admin there to invite you", icon: X, tone: "plain", to: null };
    case "account":
      // The one-time chat apps announcement opens where an app is connected; any other account notice is about the plan.
      if (d.key === "chat_apps:announce") return { title: str(d.text) ?? "Connect a chat app", detail: "Open Chat apps", icon: Info, tone: "plain", to: { path: "/settings", search: { tab: "chat" } } };
      return { title: str(d.text) ?? "A notice about your account", detail: "See your plan", icon: Info, tone: "plain", to: { path: "/settings", search: { tab: "plan" } } };
    case "staff_reply": {
      const link = str(d.link);
      const thread = str(d.conversation_id);
      return {
        title: str(d.title) ?? str(d.text) ?? "The team replied",
        detail: str(d.title) ? (str(d.text) ?? "Open the conversation") : "Open the conversation",
        icon: Info,
        tone: "plain",
        to: link && link.startsWith("/") ? { url: link } : { path: "/settings", search: thread ? { tab: "messages", thread } : { tab: "messages" } },
      };
    }
    case "platform_alert": {
      const link = str(d.link);
      return {
        title: str(d.title) ?? "Something needs the platform team",
        detail: (str(d.text) ?? "").split("\n")[0],
        icon: ShieldAlert,
        tone: "error",
        to: { url: link && link.startsWith("/") ? link : "/admin" },
      };
    }
  }
}

export const TONE: Record<Tone, string> = {
  plain: "border border-line bg-surface text-ink-2",
  attention: "bg-attention-soft text-attention",
  working: "bg-working-soft text-working",
  error: "bg-error-soft text-error",
  good: "bg-good-soft text-good",
};

/** The icon colour for each tone, where a notice is a line rather than a badge. */
export const TONE_TEXT: Record<Tone, string> = { plain: "text-ink-2", attention: "text-attention", working: "text-working", error: "text-error", good: "text-good" };
