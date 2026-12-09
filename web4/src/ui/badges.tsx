import { AlertTriangle, Briefcase, Building2, Check, CircleHelp, Loader2, ShieldCheck, X } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../lib/cx";
import { useMode } from "../mode/ModeContext";
import { FitRing } from "./FitRing";
import { Tooltip } from "./Tooltip";
import { hint } from "../lib/hints";

export type StatusKind = "pass" | "fail" | "unknown" | "check" | "verified" | "working";

const STATUS = {
  pass: { icon: Check, word: "Pass", tone: "bg-good-soft text-good" },
  fail: { icon: X, word: "Fail", tone: "bg-error-soft text-error" },
  unknown: { icon: CircleHelp, word: "Unknown", tone: "bg-stopped-soft text-stopped" },
  check: { icon: AlertTriangle, word: "Needs check", tone: "bg-attention-soft text-attention" },
  verified: { icon: ShieldCheck, word: "Verified", tone: "bg-good-soft text-good" },
  working: { icon: Loader2, word: "Working", tone: "bg-working-soft text-working" },
} as const;

/** Colour is never the only signal: a status is always an icon and a word. */
export function StatusBadge({ kind, label, className }: { kind: StatusKind; label?: ReactNode; className?: string }) {
  const { icon: Icon, word, tone } = STATUS[kind];
  return (
    <Tooltip text={hint(`status.${kind}`)}>
      <span className={cx("inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full px-2.5 text-label font-semibold whitespace-nowrap", tone, className)}>
        <Icon className={cx("size-3.5", kind === "working" && "animate-spin")} aria-hidden />
        {label ?? word}
      </span>
    </Tooltip>
  );
}

/**
 * Which kind of workspace this is, in the top bar of every page. The accent colour marks only the
 * icon: teal on paper is under 4.5:1 as text, so the word is in ink.
 */
export function ModeBadge() {
  const { mode, words } = useMode();
  const Icon = mode === "job" ? Briefcase : Building2;
  return (
    <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-accent-mode-soft px-2.5 text-label font-semibold whitespace-nowrap text-ink">
      <Icon className="size-3.5 text-accent-mode" aria-hidden />
      {words.name}
    </span>
  );
}

/** A score is a ring with the number inside and its name beside it, never a number alone. */
export function ScoreChip({ value, minimum = null }: { value: number | null | undefined; minimum?: number | null }) {
  const { words } = useMode();
  return (
    <div className="flex items-center gap-2 text-right">
      <div className="text-label font-semibold text-muted">{words.score}</div>
      <FitRing score={value} minimum={minimum} size="sm" />
    </div>
  );
}
