import { ChevronDown, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";

/**
 * One part of the brief as a card that folds (screen 67): an icon, the title, a small count, and on
 * the right a one-line summary of what is set. Native <details> keeps keyboard and screen readers.
 */
export function Section({ icon: Icon, title, count, countTone = "plain", summary, open, hint, children }: { icon: LucideIcon; title: string; count?: string; countTone?: "plain" | "error"; summary?: string; open?: boolean; hint?: ReactNode; children: ReactNode }) {
  return (
    <details open={open} className="card group">
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 rounded-card px-5 py-3 hover:bg-surface-2 pointer-coarse:min-h-14 [&::-webkit-details-marker]:hidden">
        <Icon className={cx("size-5 shrink-0", countTone === "error" ? "text-error" : "text-ink-2")} aria-hidden />
        <span className="text-heading font-semibold text-ink">{title}</span>
        {count && <span className={cx("tnum inline-flex min-h-6 items-center rounded-full px-2 text-label font-semibold whitespace-nowrap", countTone === "error" ? "bg-error-soft text-error" : "bg-surface-2 text-ink-2")}>{count}</span>}
        <span className="min-w-0 flex-1 truncate text-right text-small text-ink-2">{summary}</span>
        <ChevronDown className="size-5 shrink-0 text-muted transition-transform duration-150 group-open:rotate-180" aria-hidden />
      </summary>
      <div className="border-t border-line p-5">
        {hint && <p className="mb-3 text-small text-muted">{hint}</p>}
        {children}
      </div>
    </details>
  );
}

/** "a · b · c", leaving out empty parts; at most `max` items of each list. */
export const summaryOf = (...parts: (string | string[] | null | undefined | false)[]): string =>
  parts
    .flatMap((p) => (Array.isArray(p) ? (p.length ? [p.length > 3 ? `${p.slice(0, 3).join(", ")} +${p.length - 3}` : p.join(", ")] : []) : p ? [p] : []))
    .join(" · ");
