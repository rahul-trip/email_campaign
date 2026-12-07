/**
 * Today's feed is the bell's notices (lib/notices.ts) said in one line: the same words and links,
 * for the kinds about this workspace's own work. Joining and platform notices stay in the bell.
 */
import type { LucideIcon } from "lucide-react";
import type { Schemas } from "../../api/client";
import { describe as described, TONE_TEXT, type Notice, type Target } from "../../lib/notices";

export type { Notice };
export type Said = { title: string; icon: LucideIcon; tone: string; to: Target };

export const FEED_KINDS: ReadonlySet<Notice["kind"]> = new Set(["drafts_ready", "hot_lead", "needs_attention", "auto_approved", "run_finished", "run_failed", "discovery_paused", "account"]);

/** The bell's title, with its detail where the title alone says too little. */
export function describe(n: Notice, kind: Schemas["WorkspaceKind"] | undefined): Said {
  const d = described(n, kind);
  const withDetail = n.kind === "run_finished" || n.kind === "run_failed";
  return { title: withDetail && d.detail ? `${d.title}: ${d.detail}` : d.title, icon: d.icon, tone: TONE_TEXT[d.tone], to: d.to };
}
