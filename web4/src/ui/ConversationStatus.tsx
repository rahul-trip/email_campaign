import { Check, Clock, CornerDownLeft } from "lucide-react";
import { cx } from "../lib/cx";
import { statusWord } from "../lib/conversations";

/** Waiting is amber, answered blue, done green: each status colour with its icon and word, never the colour alone. */
const LOOK: Record<string, { icon: typeof Clock; tone: string }> = {
  waiting: { icon: Clock, tone: "bg-attention-soft text-attention" },
  open: { icon: Clock, tone: "bg-attention-soft text-attention" },
  answered: { icon: CornerDownLeft, tone: "bg-working-soft text-working" },
  done: { icon: Check, tone: "bg-good-soft text-good" },
};

export function ConversationStatus({ status, className }: { status: string; className?: string }) {
  const { icon: Icon, tone } = LOOK[status] ?? LOOK.waiting!;
  return (
    <span className={cx("inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full px-2.5 text-label font-semibold whitespace-nowrap", tone, className)}>
      <Icon className="size-3.5" aria-hidden />
      {statusWord(status)}
    </span>
  );
}

/** The kind of a row, as a quiet chip in ink: not a status, so no status colour. */
export const KindChip = ({ label, className }: { label: string; className?: string }) => (
  <span className={cx("inline-flex min-h-5 shrink-0 items-center rounded-md border border-line bg-surface-2 px-1.5 text-label font-semibold whitespace-nowrap text-ink-2", className)}>{label}</span>
);
